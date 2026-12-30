"""The numbers of a company that the hand-over needs and ERPNext does not keep, without Frappe.

Adviser and client number, the length of the general ledger accounts, the chart, the version of the vendor's document
store, the automatic and tax accounts of the adviser's chart, how a row on an automatic account is handled, the
clearing account, the cost centre codes and the accounts of intra-community supplies have no record in ERPNext yet.
The read side therefore takes them as an explicit argument, a mapping that `read` checks (docs/en/erpnext.md,
"Company numbers")."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import CHARTS, DOCUMENT_STATES, PURPOSES, STORE_VERSIONS

REFUSE = "refuse"
KEY_40 = "key_40"
AUTOMATIC_ACCOUNT_MODES = (REFUSE, KEY_40)
GREEDY = "greedy"
PAIRING_FALLBACKS = (REFUSE, GREEDY)


@dataclass(frozen=True)
class Settings:
	adviser_number: int
	client_number: int
	account_length: int
	chart: str
	automatic_accounts: frozenset[str]
	tax_accounts: frozenset[str]
	store_version: str = "previous"
	automatic_accounts_mode: str = REFUSE
	batch_lock: bool = False
	document_state: str = "filed"
	purpose: str = "real"
	clearing_account: str = ""
	pairing_fallback: str = REFUSE
	cost_centers: Mapping[str, str] = field(default_factory=dict)
	intra_community_accounts: frozenset[str] = frozenset()
	reverse_charge_pairs: Mapping[str, str] = field(default_factory=dict)

	@property
	def personal_length(self) -> int:
		"""Debtor and creditor numbers have one digit more than the general ledger accounts."""
		return self.account_length + 1


def _integer(raw: Mapping, key: str, low: int, high: int, problems: list[str]) -> int:
	value = raw.get(key)
	if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
		problems.append(f"settings: '{key}' must be an integer {low}..{high}")
		return low
	return value


def _choice(raw: Mapping, key: str, choices, default: str, problems: list[str]) -> str:
	value = raw.get(key, default)
	if value not in choices:
		problems.append(f"settings: '{key}' must be one of {tuple(choices)}")
		return default
	return value


def _accounts(raw: Mapping, key: str, problems: list[str], required: bool = True) -> frozenset[str]:
	value = raw.get(key, None if required else [])
	if not isinstance(value, list | tuple | set | frozenset) or not all(
		isinstance(account, str) and re.fullmatch(r"\d{1,9}", account) for account in value
	):
		problems.append(f"settings: '{key}' must be a list of account numbers as strings of digits")
		return frozenset()
	return frozenset(value)


def _clearing_account(raw: Mapping, account_length: int, problems: list[str]) -> str:
	value = raw.get("clearing_account", "")
	if value != "" and not (
		isinstance(value, str) and re.fullmatch(rf"[1-9]\d{{0,{account_length - 1}}}", value)
	):
		problems.append(
			f"settings: 'clearing_account' must be an account number of at most {account_length} digits as a string"
		)
		return ""
	return value


def _cost_centers(raw: Mapping, problems: list[str]) -> dict[str, str]:
	value = raw.get("cost_centers", {})
	if not isinstance(value, Mapping) or not all(
		isinstance(name, str) and isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9]{1,8}", code)
		for name, code in value.items()
	):
		problems.append(
			"settings: 'cost_centers' must map ERPNext cost centres to KOST1 codes of 1 to 8 letters and digits"
		)
		return {}
	return dict(value)


def _reverse_charge_pairs(raw: Mapping, problems: list[str]) -> dict[str, str]:
	value = raw.get("reverse_charge_pairs", {})
	if not isinstance(value, Mapping) or not all(
		isinstance(paid, str)
		and isinstance(owed, str)
		and re.fullmatch(r"\d{1,9}", paid)
		and re.fullmatch(r"\d{1,9}", owed)
		for paid, owed in value.items()
	):
		problems.append(
			"settings: 'reverse_charge_pairs' must map input tax accounts to output tax accounts, as strings of digits"
		)
		return {}
	return dict(value)


def read(raw: Mapping) -> Settings:
	"""The settings of a company, refused with every problem when a value is missing or wrong."""
	if not isinstance(raw, Mapping):
		raise HandoverRefused(["settings: must be a mapping"])
	problems: list[str] = []
	lock = raw.get("batch_lock", False)
	if not isinstance(lock, bool):
		problems.append("settings: 'batch_lock' must be true or false")
	settings = Settings(
		adviser_number=_integer(raw, "adviser_number", 1001, 9999999, problems),
		client_number=_integer(raw, "client_number", 1, 99999, problems),
		account_length=_integer(raw, "account_length", 4, 8, problems),
		chart=_choice(raw, "chart", CHARTS, "SKR03", problems),
		automatic_accounts=_accounts(raw, "automatic_accounts", problems),
		tax_accounts=_accounts(raw, "tax_accounts", problems),
		store_version=_choice(raw, "store_version", STORE_VERSIONS, "previous", problems),
		automatic_accounts_mode=_choice(
			raw, "automatic_accounts_mode", AUTOMATIC_ACCOUNT_MODES, REFUSE, problems
		),
		batch_lock=lock is True,
		document_state=_choice(raw, "document_state", DOCUMENT_STATES, "filed", problems),
		purpose=_choice(raw, "purpose", PURPOSES, "real", problems),
		clearing_account=_clearing_account(
			raw, raw.get("account_length") if raw.get("account_length") in (4, 5, 6, 7, 8) else 4, problems
		),
		pairing_fallback=_choice(raw, "pairing_fallback", PAIRING_FALLBACKS, REFUSE, problems),
		cost_centers=_cost_centers(raw, problems),
		intra_community_accounts=_accounts(raw, "intra_community_accounts", problems, required=False),
		reverse_charge_pairs=_reverse_charge_pairs(raw, problems),
	)
	if problems:
		raise HandoverRefused(problems)
	return settings
