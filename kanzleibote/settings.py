"""The numbers of a company that the hand-over needs and ERPNext does not keep, without Frappe.

Adviser and client number, the length of the general ledger accounts, the chart, the version of the vendor's document
store, the automatic and tax accounts of the adviser's chart and how a row on an automatic account is handled have no
field in ERPNext yet. The read side therefore takes them as an explicit argument, a mapping that `read` checks; where
they are proposed to live is on the page ERPNext (docs/en/erpnext.md, "Company numbers")."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import CHARTS, DOCUMENT_STATES, PURPOSES, STORE_VERSIONS

REFUSE = "refuse"
KEY_40 = "key_40"
AUTOMATIC_ACCOUNT_MODES = (REFUSE, KEY_40)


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


def _accounts(raw: Mapping, key: str, problems: list[str]) -> frozenset[str]:
	value = raw.get(key)
	if not isinstance(value, list | tuple | set | frozenset) or not all(
		isinstance(account, str) and re.fullmatch(r"\d{1,9}", account) for account in value
	):
		problems.append(f"settings: '{key}' must be a list of account numbers as strings of digits")
		return frozenset()
	return frozenset(value)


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
	)
	if problems:
		raise HandoverRefused(problems)
	return settings
