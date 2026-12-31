"""The registry of document ids and the record of what went out, as the format package reads them, without Frappe.

Two lookups feed a build, both limited to the vouchers of its period: the live document ids of the company
(`Document Store ID`, one row per id, whose name is the id) and the vouchers its submitted hand-overs handed over
(`Handover Voucher`), with or without an id. The format package takes both as one state of document ids; this module
writes that state from the rows and reads the ids a build issued back out of it. A live id carries the key that the
database keeps unique, so that a company has one live id per voucher and purpose, whatever builds run at once.
"""

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from kanzleibote_format.document_ids import SOURCE_PREFIX, STATE_FORMAT

from kanzleibote.vouchers import KINDS

ISSUED = "Issued"
HANDED_OVER = "Handed Over"
SUPERSEDED = "Superseded"
REGULAR = "Regular"
CORRECTION = "Correction"
TEST = "Test"
# The purpose of the format package for each purpose of a hand-over: a correction belongs to the data set of the regular ones.
FORMAT_PURPOSES = {REGULAR: "real", CORRECTION: "real", TEST: "test"}
# The purpose a document id is issued for: a correction uses the ids of the regular hand-overs.
ID_PURPOSES = {REGULAR: REGULAR, CORRECTION: REGULAR, TEST: TEST}
NEW = "New"
REPEATED = "Repeated"
LEFT_OUT = "Left Out"
REVERSAL = "Reversal"
LATE_REVERSAL = "Late Reversal"
LATE_VOUCHER = "Late Voucher"
REVERSALS = (REVERSAL, LATE_REVERSAL)


@dataclass(frozen=True)
class LiveId:
	"""A row of the registry that is not superseded."""

	name: str
	voucher_type: str
	voucher_no: str
	content_hash: str
	issued_at: str
	period: str
	state: str


@dataclass(frozen=True)
class HandedOver:
	"""A voucher of a submitted hand-over: where and with which files it went out."""

	voucher_type: str
	voucher_no: str
	handover: str
	period: str
	content_hash: str
	document_id: str = ""
	# The voucher and its rows as the hand-over's stored input has them, what a later reversal turns around.
	voucher: dict | None = None
	bookings: tuple[dict, ...] = ()
	# The account length the voucher's rows went out with.
	account_length: int | None = None
	# It went out late, in a batch of its own for its period inside a later hand-over.
	late: bool = False


def ref(voucher_type: str, voucher_no: str) -> str:
	return f"{voucher_type} {voucher_no}"


def split(voucher: str) -> tuple[str, str]:
	"""The voucher type and name of "<voucher type> <name>"; a name may hold spaces, a voucher type is one of the
	four the read side hands over."""
	for voucher_type in KINDS:
		if voucher.startswith(voucher_type + " "):
			return voucher_type, voucher[len(voucher_type) + 1 :]
	raise ValueError(f"{voucher!r} names no voucher of a type that is handed over")


def key(voucher_type: str, voucher_no: str) -> str:
	"""The key of a voucher in the state of the format package: the source the read side gives it."""
	return SOURCE_PREFIX + ref(voucher_type, voucher_no)


def live_key(company: str, voucher_type: str, voucher_no: str, purpose: str) -> str:
	"""The value the unique index holds for the one live id of a voucher; NULL once the id is superseded."""
	text = "\x1f".join((company, voucher_type, voucher_no, ID_PURPOSES[purpose]))
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def hashes(content_hash: str) -> list[str]:
	"""The SHA-256 of each file of a voucher, one per line, the document image first."""
	return [line.strip() for line in (content_hash or "").splitlines() if line.strip()]


def content_hash(digests: Iterable[str]) -> str:
	return "\n".join(digests)


def handed_over(records: Iterable[HandedOver]) -> dict[str, dict]:
	"""What the read side needs of each voucher handed over before: the earliest hand-over that has it."""
	found: dict[str, dict] = {}
	for record in records:
		found.setdefault(
			ref(record.voucher_type, record.voucher_no),
			{
				"period": record.period,
				"handover": record.handover,
				"sha256": hashes(record.content_hash),
				"document_id": record.document_id or None,
				"voucher": record.voucher,
				"bookings": list(record.bookings),
				"account_length": record.account_length,
				"late": record.late,
			},
		)
	return found


def state(client: str, purpose: str, live: Iterable[LiveId], records: Mapping[str, Mapping]) -> dict:
	"""The state of document ids of the vouchers of a period: their live ids, an id issued by a build whose files
	were never stored marked as pending, and the vouchers handed over without an id."""
	vouchers: dict[str, dict] = {}
	for row in live:
		vouchers[key(row.voucher_type, row.voucher_no)] = {
			"guid": row.name,
			"sha256": hashes(row.content_hash),
			"issued": row.issued_at,
			"period": row.period,
			**({"pending": True} if row.state == ISSUED else {}),
		}
	for voucher, record in records.items():
		entry = SOURCE_PREFIX + voucher
		if entry not in vouchers and not record.get("document_id"):
			vouchers[entry] = {
				"guid": None,
				"sha256": list(record.get("sha256") or []),
				"issued": "",
				"period": record.get("period", ""),
			}
	return {
		"format": STATE_FORMAT,
		"client": client,
		"purpose": FORMAT_PURPOSES[purpose],
		"vouchers": dict(sorted(vouchers.items())),
	}


def issued(entries: Mapping[str, Mapping], live: Iterable[LiveId]) -> list[tuple[str, str, str, list[str]]]:
	"""(id, voucher type, name, SHA-256 of its files) of each id in the state a build returned that the registry
	does not hold yet."""
	known = {row.name for row in live}
	found = []
	for entry_key, entry in sorted(entries.items()):
		guid = entry.get("guid")
		if not guid or guid in known or not entry_key.startswith(SOURCE_PREFIX):
			continue
		voucher_type, voucher_no = split(entry_key.removeprefix(SOURCE_PREFIX))
		found.append((guid, voucher_type, voucher_no, list(entry.get("sha256") or [])))
	return found


def change_kind(voucher: str, live: Iterable[LiveId]) -> str:
	"""New for a voucher the tax office gets for the first time, Repeated for one whose id went out before, in a
	hand-over that was cancelled since."""
	for row in live:
		if ref(row.voucher_type, row.voucher_no) == voucher and row.state == HANDED_OVER:
			return REPEATED
	return NEW
