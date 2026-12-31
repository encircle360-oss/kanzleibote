"""The general ledger entries of one voucher as the rows of the booking batch, without Frappe.

ERPNext books tax explicitly on tax accounts. The rows therefore carry no tax key, every row is on an account without
an automatic tax function, and a tax entry is a row of its own; a row on an account the settings list as automatic is
refused, or written with tax key 40 ("Aufhebung der Automatik") when the settings say so. The rule
(docs/en/erpnext.md, "From ledger entries to rows"):

1. Each entry gets a ledger number: an entry with a Customer or Supplier on a receivable account of the assets or a
   payable account of the liabilities the party's name, which in this family of apps is the debtor or creditor number
   (account length + 1 digits, in the range of its party type); any other entry its account's number (at most account
   length digits), also an advance in a separate party account and an entry with a party of another type (Employee,
   Shareholder, …), which has no personal account at the tax office.
2. Its amount is debit minus credit in the company's currency. Entries are netted per ledger number (and cost centre),
   so that no row moves one account against itself; a party keeps its amounts per invoice it refers to.
3. A star: one ledger number is the centre and every other one gets one row against it. The centre is the voucher's
   one party; without a party a ledger number that alone forms one side, a bank or cash account first; without that
   the clearing account of the settings. Where no centre exists, the old pairing in order is used only when the
   settings allow it, with a warning; otherwise the voucher is refused. A party that is not the centre gets one row per
   invoice it settles, each with its reference.
4. Input and output tax of the same amount on accounts the settings name as a reverse charge pair form a row of their
   own instead of two rows against the centre.
5. When the party refers to several invoices (a payment of several invoices, or of an invoice and a credit note), its
   rows are split per invoice, so that each row carries the invoice it settles.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType

from kanzleibote.settings import GREEDY, KEY_40, Settings

# Stored with every hand-over; it changes whenever the same ledger entries would give other rows.
RULE_VERSION = "2"
PARTY_TYPES = ("Customer", "Supplier")
LIFT_AUTOMATIC = "40"
PARTY_ACCOUNTS = {("Receivable", "Asset"), ("Payable", "Liability")}
MONEY_ACCOUNTS = ("Bank", "Cash")
OWN_PARTY = "it carries a customer or supplier of this voucher"
PROFIT_AND_LOSS = ("Income", "Expense")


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
	account_type: str = ""
	root_type: str = ""
	against_voucher_type: str = ""
	against_voucher: str = ""
	cost_center: str = ""


@dataclass(frozen=True)
class Row:
	amount: Decimal
	side: str
	account: str
	contra_account: str
	tax_key: str = ""
	# The voucher a party row settles, (doctype, name); None for a row of the voucher itself.
	against: tuple[str, str] | None = None
	cost_center: str = ""


@dataclass
class _Group:
	ledger_number: str
	is_party: bool = False
	is_money: bool = False
	is_tax: bool = False
	cost_center: str = ""
	amount: Decimal = Decimal(0)
	# For a party: the amount per voucher it refers to.
	items: dict[tuple[str, str] | None, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class Result:
	rows: list[Row]
	problems: list[str]
	warnings: list[str]


def personal_range(party_type: str, settings: Settings) -> range:
	"""Debtors and creditors in both charts: 10000 to 69999 and 70000 to 99999 at account length 4."""
	unit = 10**settings.account_length
	return range(unit, 7 * unit) if party_type == "Customer" else range(7 * unit, 10 * unit)


def is_party_entry(entry: Entry) -> bool:
	"""A Customer or Supplier on a receivable or payable account, which has a personal account at the tax office; a
	party of any other type (Employee, Shareholder, …) has none, and its entry is one on the account itself."""
	return (
		entry.party_type in PARTY_TYPES
		and bool(entry.party)
		and (entry.account_type, entry.root_type) in PARTY_ACCOUNTS
	)


def on_collective_account(entry: Entry, collective: Mapping[str, str]) -> bool:
	"""A party of another type on a receivable or payable account that customers or suppliers use: at the tax office
	that account is the collective account of the debtors or creditors, fed only through their personal accounts."""
	return (
		bool(entry.party)
		and not is_party_entry(entry)
		and (entry.account_type, entry.root_type) in PARTY_ACCOUNTS
		and entry.account in collective
	)


def ledger_number(
	entry: Entry, settings: Settings, collective: Mapping[str, str] = MappingProxyType({})
) -> tuple[str, str | None]:
	"""The ledger number of an entry and the problem with it, if any."""
	if on_collective_account(entry, collective):
		return "", (
			f"entry {entry.name}: {entry.party_type} {entry.party!r} is booked on {entry.account!r}, the receivable "
			f"or payable account of the customers or suppliers ({collective[entry.account]}), which the tax office "
			"feeds only through their personal accounts"
		)
	if is_party_entry(entry):
		if not re.fullmatch(rf"[1-9]\d{{{settings.personal_length - 1}}}", entry.party):
			return "", (
				f"entry {entry.name}: {entry.party_type} {entry.party!r} is no debtor or creditor number; the name "
				f"of the party must be its number of {settings.personal_length} digits (account length + 1)"
			)
		numbers = personal_range(entry.party_type, settings)
		if int(entry.party) not in numbers:
			kind = "debtor" if entry.party_type == "Customer" else "creditor"
			return "", (
				f"entry {entry.name}: {entry.party_type} {entry.party} is outside the {kind} numbers of "
				f"{settings.chart}, {numbers.start} to {numbers.stop - 1}; rename it to a {kind} number"
			)
		return entry.party, None
	number = entry.account_number or ""
	if not re.fullmatch(r"\d+", number) or int(number) == 0 or len(number) > settings.account_length:
		return "", (
			f"entry {entry.name}: account {entry.account!r} has no account number of at most "
			f"{settings.account_length} digits (it has {number!r}); set its account number in the chart of accounts"
		)
	return number, None


def _cost_center(entry: Entry, settings: Settings, problems: list[str]) -> str:
	"""KOST1 for an entry of the profit and loss accounts, when the settings map cost centres."""
	if not settings.cost_centers or entry.root_type not in PROFIT_AND_LOSS or not entry.cost_center:
		return ""
	code = settings.cost_centers.get(entry.cost_center)
	if code is None:
		problems.append(
			f"entry {entry.name}: cost centre {entry.cost_center!r} has no KOST1 code in the settings' cost_centers"
		)
		return ""
	return code


def _groups(
	entries: Iterable[Entry], settings: Settings, problems: list[str], collective: Mapping[str, str]
) -> list[_Group]:
	entries = list(entries)
	collective = {
		**{entry.account: OWN_PARTY for entry in entries if is_party_entry(entry)},
		**collective,
	}
	groups: dict[tuple[str, str], _Group] = {}
	for entry in entries:
		number, problem = ledger_number(entry, settings, collective)
		if problem:
			problems.append(problem)
			continue
		amount = entry.debit - entry.credit
		party = is_party_entry(entry)
		cost_center = "" if party else _cost_center(entry, settings, problems)
		group = groups.setdefault(
			(number, cost_center),
			_Group(
				number,
				is_party=party,
				is_money=not party and entry.account_type in MONEY_ACCOUNTS,
				is_tax=not party and number in settings.tax_accounts,
				cost_center=cost_center,
			),
		)
		group.amount += amount
		if party:
			against = (
				(entry.against_voucher_type, entry.against_voucher)
				if entry.against_voucher_type and entry.against_voucher
				else None
			)
			group.items[against] = group.items.get(against, Decimal(0)) + amount
	for group in groups.values():
		group.items = {key: value for key, value in group.items.items() if value}
	return [group for group in groups.values() if group.amount or group.items]


def _order(group: _Group) -> tuple:
	return (0 if group.is_party else 2 if group.is_tax else 1, group.ledger_number, group.cost_center)


def _row(amount: Decimal, group: _Group, centre: str, against=None) -> Row:
	"""The row that moves amount (debit positive) on the group's ledger number against the centre."""
	return Row(
		abs(amount), "S" if amount > 0 else "H", group.ledger_number, centre, "", against, group.cost_center
	)


def _tax_pairs(
	groups: list[_Group], settings: Settings, warnings: list[str]
) -> tuple[list[Row], list[_Group]]:
	"""The tax entries the settings name as a reverse charge pair (input tax account to output tax account) with the
	same amount as one row each, input tax against output tax. Without such a pair, offsetting tax entries go against
	the centre like any other entry, with a note."""
	rows: list[Row] = []
	debit = [group for group in groups if group.is_tax and group.amount > 0]
	credit = [group for group in groups if group.is_tax and group.amount < 0]
	used: set[int] = set()
	for paid in debit:
		for owed in credit:
			if (
				id(owed) not in used
				and owed.amount == -paid.amount
				and settings.reverse_charge_pairs.get(paid.ledger_number) == owed.ledger_number
			):
				used |= {id(paid), id(owed)}
				rows.append(_row(paid.amount, paid, owed.ledger_number))
				break
	for paid in (group for group in debit if id(group) not in used):
		for owed in (group for group in credit if id(group) not in used):
			if owed.amount == -paid.amount:
				warnings.append(
					f"tax entries on {paid.ledger_number} and {owed.ledger_number} offset each other; they are booked "
					"against the centre, since reverse_charge_pairs in the settings does not name them as a reverse "
					"charge pair"
				)
	return rows, [group for group in groups if id(group) not in used]


def _centre(groups: list[_Group], settings: Settings) -> _Group | str | None:
	parties = [group for group in groups if group.is_party and group.items]
	if len(parties) == 1:
		return parties[0]
	debit = [group for group in groups if group.amount > 0]
	credit = [group for group in groups if group.amount < 0]
	alone = [side[0] for side in (credit, debit) if len(side) == 1]
	money = [group for group in alone if group.is_money]
	if len(parties) > 1:
		# A party may not be the centre of another party: one of the two invoice references would be lost.
		return settings.clearing_account or (money[0] if money else None)
	if money:
		return money[0]
	if alone:
		return alone[0]
	return settings.clearing_account or None


def _party_rows(centre: _Group, others: list[_Group]) -> list[Row]:
	"""The rows of the other entries against the party, split per invoice the party refers to: the entries other
	than the largest go to the first invoice in the direction of the party's movement, the largest takes the rest of
	each invoice."""
	items = sorted(centre.items.items(), key=_item_order)
	if len(items) <= 1:
		against = items[0][0] if items else None
		return [_row(group.amount, group, centre.ledger_number, against) for group in others]
	anchor = max(others, key=lambda group: abs(group.amount))
	first = next(
		(key for key, amount in items if (amount > 0) == (centre.amount > 0)),
		items[0][0],
	)
	rows: list[Row] = []
	assigned = Decimal(0)
	for group in others:
		if group is not anchor:
			rows.append(_row(group.amount, group, centre.ledger_number, first))
			assigned += group.amount
	for key, amount in items:
		rest = -amount - (assigned if key == first else Decimal(0))
		if rest:
			rows.append(_row(rest, anchor, centre.ledger_number, key))
	return rows


def _greedy(groups: list[_Group]) -> list[Row]:
	debit = sorted((group for group in groups if group.amount > 0), key=_order)
	credit = sorted((group for group in groups if group.amount < 0), key=_order)
	result: list[Row] = []
	debit_index = credit_index = 0
	debit_open, credit_open = debit[0].amount, -credit[0].amount
	while debit_index < len(debit) and credit_index < len(credit):
		amount = min(debit_open, credit_open)
		result.append(
			Row(
				amount,
				"S",
				debit[debit_index].ledger_number,
				credit[credit_index].ledger_number,
				cost_center=debit[debit_index].cost_center,
			)
		)
		debit_open -= amount
		credit_open -= amount
		if not debit_open:
			debit_index += 1
			debit_open = debit[debit_index].amount if debit_index < len(debit) else Decimal(0)
		if not credit_open:
			credit_index += 1
			credit_open = -credit[credit_index].amount if credit_index < len(credit) else Decimal(0)
	return result


def rows(
	entries: list[Entry], settings: Settings, collective: Mapping[str, str] = MappingProxyType({})
) -> Result:
	"""The rows of one voucher, the problems that refuse it and the warnings; on a problem the rows are empty.
	collective names the receivable and payable accounts the company uses for customers and suppliers, each with
	the reason it counts; the accounts of the voucher's own customer and supplier entries count too."""
	problems: list[str] = []
	warnings: list[str] = []
	groups = sorted(_groups(entries, settings, problems, collective), key=_order)
	automatic = sorted(
		{group.ledger_number for group in groups if not group.is_party} & settings.automatic_accounts
	)
	if automatic and settings.automatic_accounts_mode != KEY_40:
		problems.append(
			f"accounts {', '.join(automatic)} are automatic accounts in the adviser's chart; ERPNext books the tax "
			"explicitly, so the import would compute it a second time. Make them accounts without automatic "
			"function at the tax office, or allow tax key 40 in the settings"
		)
	debit_total = sum((group.amount for group in groups if group.amount > 0), Decimal(0))
	credit_total = -sum((group.amount for group in groups if group.amount < 0), Decimal(0))
	# An entry without ledger number is left out above, so the sides are compared only when every entry has one.
	if not problems and debit_total != credit_total:
		problems.append(f"debit {debit_total} and credit {credit_total} of the entries are not equal")
	if problems:
		return Result([], problems, [])
	found = _star(groups, settings, problems, warnings)
	if problems:
		return Result([], problems, [])
	return Result(_with_tax_keys(found, settings), [], warnings)


def _star(groups: list[_Group], settings: Settings, problems: list[str], warnings: list[str]) -> list[Row]:
	if not any(group.amount for group in groups):
		parties = [group for group in groups if group.items]
		if parties:
			warnings.append(
				f"its entries on {parties[0].ledger_number} net to zero; what it matches in ERPNext is not matched "
				"at the tax office"
			)
		return []
	centre = _centre(groups, settings)
	if centre is None and len([group for group in groups if group.is_party and group.items]) > 1:
		problems.append(
			"its entries are on two parties; neither may be the centre, since the other's invoice reference would be "
			"lost. Give a clearing_account in the settings, through which each party keeps its own reference"
		)
		return []
	if centre is None:
		if settings.pairing_fallback != GREEDY:
			problems.append(
				"its entries have no centre: no single party, no single bank or cash account and no entry that "
				"alone forms one side. Give a clearing_account in the settings, or allow the pairing in order with "
				"pairing_fallback: greedy"
			)
			return []
		warnings.append(
			"its entries have no centre; the rows pair them in order, which balances but may pair entries that "
			"belong to different business events"
		)
		return _greedy(groups)
	centre_number = centre if isinstance(centre, str) else centre.ledger_number
	others = [group for group in groups if group is not centre]
	paired, others = _tax_pairs(others, settings, warnings)
	if isinstance(centre, _Group) and centre.is_party:
		return [*_party_rows(centre, others), *paired] if others else paired
	rows: list[Row] = []
	for group in others:
		if group.is_party:
			# A party that is not the centre keeps the reference of each invoice it settles in a row of its own.
			rows += [
				_row(amount, group, centre_number, against)
				for against, amount in sorted(group.items.items(), key=_item_order)
			]
		else:
			rows.append(_row(group.amount, group, centre_number))
	return [*rows, *paired]


def _item_order(item) -> tuple[str, str]:
	return ("", "") if item[0] is None else item[0]


def _with_tax_keys(found: list[Row], settings: Settings) -> list[Row]:
	"""Tax key 40 on each row that touches an automatic account; reached only when the settings allow it."""
	return [
		Row(
			row.amount,
			row.side,
			row.account,
			row.contra_account,
			LIFT_AUTOMATIC,
			row.against,
			row.cost_center,
		)
		if {row.account, row.contra_account} & settings.automatic_accounts
		else row
		for row in found
	]
