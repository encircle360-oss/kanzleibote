"""The general ledger entries of one voucher as the rows of the booking batch, without Frappe.

ERPNext books tax explicitly on tax accounts. The rows therefore carry no tax key, every row is on an account without
an automatic tax function, and a tax entry is a row of its own; a row on an account the settings list as automatic is
refused, or written with tax key 40 ("Aufhebung der Automatik") when the settings say so. The rule
(docs/en/erpnext.md, "From ledger entries to rows"):

1. Each entry gets a ledger number: a party entry of a Customer or Supplier the party's name, which in this family of
   apps is the debtor or creditor number (account length + 1 digits); any other entry the account's number (at most
   account length digits).
2. Its amount is debit minus credit in the company's currency; entries of zero are left out. The debit side and the
   credit side must be equal.
3. When one side has exactly one entry, that entry is the contra account of every row, one row per entry of the other
   side; when both sides have one entry each, the party entry is the contra account, else the credit entry.
4. Otherwise both sides are put in order (party entries first, then entries on accounts that are no tax accounts, then
   tax accounts; within each by ledger number, then by the entry's name) and paired: each row takes the smaller of the
   open amounts of the first debit and the first credit entry, so that no row has more than one entry on each side and
   there are at most n + m - 1 rows. Expense pairs with the creditor and input tax with output tax, as a reverse
   charge purchase needs.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from kanzleibote.settings import KEY_40, Settings

PARTY_TYPES = ("Customer", "Supplier")
LIFT_AUTOMATIC = "40"


@dataclass(frozen=True)
class Entry:
	"""One general ledger entry as the rule needs it."""

	name: str
	account: str
	account_number: str
	debit: Decimal
	credit: Decimal
	party_type: str = ""
	party: str = ""


@dataclass(frozen=True)
class Row:
	amount: Decimal
	side: str
	account: str
	contra_account: str
	tax_key: str = ""


@dataclass(frozen=True)
class _Numbered:
	entry: Entry
	ledger_number: str
	amount: Decimal
	is_party: bool
	is_tax: bool


def ledger_number(entry: Entry, settings: Settings) -> tuple[str, str | None]:
	"""The ledger number of an entry and the problem with it, if any."""
	if entry.party_type or entry.party:
		if entry.party_type not in PARTY_TYPES:
			return "", (
				f"entry {entry.name}: party type {entry.party_type!r} of party {entry.party!r} has no debtor or "
				"creditor number; only Customer and Supplier are handed over"
			)
		if not re.fullmatch(rf"[1-9]\d{{{settings.personal_length - 1}}}", entry.party):
			return "", (
				f"entry {entry.name}: {entry.party_type} {entry.party!r} is no debtor or creditor number; the name "
				f"of the party must be its number of {settings.personal_length} digits (account length + 1)"
			)
		return entry.party, None
	number = entry.account_number or ""
	if not re.fullmatch(r"\d+", number) or int(number) == 0 or len(number) > settings.account_length:
		return "", (
			f"entry {entry.name}: account {entry.account!r} has no account number of at most "
			f"{settings.account_length} digits (it has {number!r}); set its account number in the chart of accounts"
		)
	return number, None


def _order(item: _Numbered) -> tuple:
	return (0 if item.is_party else 2 if item.is_tax else 1, item.ledger_number, item.entry.name)


def rows(entries: list[Entry], settings: Settings) -> tuple[list[Row], list[str]]:
	"""The rows of one voucher and the problems that refuse it; on a problem the rows are empty."""
	problems: list[str] = []
	numbered: list[_Numbered] = []
	for entry in entries:
		number, problem = ledger_number(entry, settings)
		if problem:
			problems.append(problem)
			continue
		amount = entry.debit - entry.credit
		if amount:
			is_party = bool(entry.party)
			is_tax = not is_party and number in settings.tax_accounts
			numbered.append(_Numbered(entry, number, amount, is_party, is_tax))
	automatic = sorted(
		{item.ledger_number for item in numbered if not item.is_party} & settings.automatic_accounts
	)
	if automatic and settings.automatic_accounts_mode != KEY_40:
		problems.append(
			f"accounts {', '.join(automatic)} are automatic accounts in the adviser's chart; ERPNext books the tax "
			"explicitly, so the import would compute it a second time. Make them accounts without automatic "
			"function at the tax office, or allow tax key 40 in the settings"
		)
	debit = sorted((item for item in numbered if item.amount > 0), key=_order)
	credit = sorted((item for item in numbered if item.amount < 0), key=_order)
	debit_total = sum((item.amount for item in debit), Decimal(0))
	credit_total = -sum((item.amount for item in credit), Decimal(0))
	# An entry without ledger number is left out above, so the sides are compared only when every entry has one.
	if not problems and debit_total != credit_total:
		problems.append(f"debit {debit_total} and credit {credit_total} of the entries are not equal")
	if problems or not debit:
		return [], problems
	return _with_tax_keys(_pair(debit, credit), settings), []


def _pair(debit: list[_Numbered], credit: list[_Numbered]) -> list[Row]:
	if len(debit) == 1 and len(credit) == 1 and debit[0].is_party and not credit[0].is_party:
		return _single_debit(debit, credit)
	if len(credit) == 1:
		return _single(debit, credit)
	if len(debit) == 1:
		return _single_debit(debit, credit)
	return _greedy(debit, credit)


def _single(debit: list[_Numbered], credit: list[_Numbered]) -> list[Row]:
	"""The one credit entry is the contra account; one row per debit entry."""
	(contra,) = credit
	return [Row(item.amount, "S", item.ledger_number, contra.ledger_number) for item in debit]


def _single_debit(debit: list[_Numbered], credit: list[_Numbered]) -> list[Row]:
	"""The one debit entry is the contra account; one row per credit entry."""
	(contra,) = debit
	return [Row(-item.amount, "H", item.ledger_number, contra.ledger_number) for item in credit]


def _greedy(debit: list[_Numbered], credit: list[_Numbered]) -> list[Row]:
	result: list[Row] = []
	debit_index = credit_index = 0
	debit_open, credit_open = debit[0].amount, -credit[0].amount
	while debit_index < len(debit) and credit_index < len(credit):
		amount = min(debit_open, credit_open)
		result.append(Row(amount, "S", debit[debit_index].ledger_number, credit[credit_index].ledger_number))
		debit_open -= amount
		credit_open -= amount
		if not debit_open:
			debit_index += 1
			debit_open = debit[debit_index].amount if debit_index < len(debit) else Decimal(0)
		if not credit_open:
			credit_index += 1
			credit_open = -credit[credit_index].amount if credit_index < len(credit) else Decimal(0)
	return result


def _with_tax_keys(found: list[Row], settings: Settings) -> list[Row]:
	"""Tax key 40 on each row that touches an automatic account; reached only when the settings allow it."""
	return [
		Row(row.amount, row.side, row.account, row.contra_account, LIFT_AUTOMATIC)
		if {row.account, row.contra_account} & settings.automatic_accounts
		else row
		for row in found
	]
