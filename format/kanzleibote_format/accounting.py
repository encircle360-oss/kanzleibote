"""The accounting checks of a hand-over: every voucher balances, no row moves one account against itself, and no row
lets the import compute tax twice.

Tax keys work only on accounts without an automatic tax function (the vendor's tax key table, docs/en/handover.md,
"Accounting checks"). A voucher that books its tax explicitly on a tax account must therefore use neither tax keys nor
automatic accounts, except an automatic account with tax key 40, which lifts the automatic function.
"""

from decimal import Decimal

from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Booking, Period

LIFT_AUTOMATIC = "40"


def check(period: Period) -> None:
	"""Refuse booking rows that do not balance per voucher or would let the import compute tax twice."""
	problems: list[str] = []
	company = period.company
	by_voucher: dict[str, list[Booking]] = {}
	for booking in period.bookings:
		by_voucher.setdefault(booking.voucher_id, []).append(booking)

	personal_length = company.account_length + 1
	for booking in period.bookings:
		where = f"bookings[{booking.index}]"
		if booking.account == booking.contra_account:
			problems.append(
				f"{where}: account and contra account are both {booking.account}; a row must move two different "
				"accounts"
			)
		elif len(booking.account) == len(booking.contra_account) == personal_length:
			period.warnings.append(
				f"{where}: personal account {booking.account} against personal account {booking.contra_account}; "
				"whether the tax office's import takes such a row is not verified, a clearing account between "
				"them is the safe way"
			)
		accounts = {booking.account, booking.contra_account}
		automatic = accounts & company.automatic_accounts
		on_tax_account = accounts & company.tax_accounts
		if booking.tax_key and booking.tax_key != LIFT_AUTOMATIC and automatic:
			problems.append(
				f"{where}: tax key {booking.tax_key} on automatic account {sorted(automatic)}; tax keys work only "
				"on accounts without an automatic function"
			)
		if booking.tax_key and on_tax_account:
			problems.append(f"{where}: tax key {booking.tax_key} on tax account {sorted(on_tax_account)}")

	for voucher in period.vouchers:
		rows = by_voucher.get(voucher.id, [])
		where = f"voucher {voucher.id} ({voucher.number})"
		if not rows:
			period.warnings.append(f"{where}: has no booking row; its document is handed over but not linked")
			continue
		if any({row.account, row.contra_account} & company.tax_accounts for row in rows):
			problems += _explicit_tax_problems(rows, company.automatic_accounts)
		if voucher.partner_account:
			effect = _effect_on(voucher.partner_account, rows)
			expected = voucher.gross_amount if voucher.kind == "outgoing_invoice" else -voucher.gross_amount
			if voucher.settled:
				# Paid within the voucher itself, as a sale at the till: the partner account ends where it began.
				expected = Decimal(0)
			if voucher.kind == "other":
				expected = (
					effect
					if effect in (voucher.gross_amount, -voucher.gross_amount)
					else voucher.gross_amount
				)
			if effect != expected:
				problems.append(
					f"{where}: rows move {abs(effect)} {_direction(effect)} on partner account "
					f"{voucher.partner_account}, but the voucher's gross amount requires {abs(expected)} "
					f"{_direction(expected)}; the voucher does not balance"
				)
		else:
			total = sum((row.amount for row in rows), Decimal(0))
			if total != voucher.gross_amount:
				problems.append(
					f"{where}: rows add up to {total}, the voucher's gross amount is {voucher.gross_amount}; "
					"the voucher does not balance"
				)
	if problems:
		raise HandoverRefused(problems)


def _explicit_tax_problems(rows: list[Booking], automatic_accounts: frozenset[str]) -> list[str]:
	problems = []
	for row in rows:
		automatic = {row.account, row.contra_account} & automatic_accounts
		if automatic and row.tax_key != LIFT_AUTOMATIC:
			problems.append(
				f"bookings[{row.index}]: the voucher books its tax explicitly on a tax account, but this row uses "
				f"automatic account {sorted(automatic)} without tax key 40; the import would compute the tax a "
				"second time"
			)
		if row.tax_key and row.tax_key != LIFT_AUTOMATIC:
			problems.append(
				f"bookings[{row.index}]: tax key {row.tax_key} in a voucher that also books its tax explicitly; "
				"the import would compute the tax a second time"
			)
	return problems


def _effect_on(account: str, rows: list[Booking]) -> Decimal:
	"""The net movement of the rows on an account; positive is debit."""
	effect = Decimal(0)
	for row in rows:
		# A general reversal moves its amount against the side it names.
		debit_on_account = (row.side == "S") != row.general_reversal
		if row.account == account:
			effect += row.amount if debit_on_account else -row.amount
		if row.contra_account == account:
			effect += -row.amount if debit_on_account else row.amount
	return effect


def _direction(amount: Decimal) -> str:
	return "debit" if amount >= 0 else "credit"
