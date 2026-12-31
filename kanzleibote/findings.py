"""The refusals and warnings of a build as rows of a table, without Frappe: the voucher each one names, a code, the
sentence and the way out the desk shows.

The read side names a voucher at the start of its sentence as "<voucher type> <name>: ...", the format package as
"voucher <id> (<number>): ...", where the id is the same "<voucher type> <name>"; a sentence about the whole period
names no voucher. The code comes from the sentence, so that the desk can offer the way out that fits it there instead
of the arguments of the functions the sentence was written for."""

import re
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from kanzleibote import messages

REFUSAL = "refusal"
WARNING = "warning"
# A sentence no pattern names: a warning stays a plain note, a refusal gets the generic way out.
NOTE = "note"
REFUSED = "refused"
READ_SIDE = re.compile(r"^(?P<doctype>[A-Z][A-Za-z]*(?: [A-Z][A-Za-z]*)*) (?P<name>\S+): (?P<text>.*)$", re.S)
INDEXED = re.compile(r"^vouchers\[(?P<index>\d+)\]: (?P<text>.*)$", re.S)
FORMAT_PACKAGE = re.compile(r"^voucher (?P<voucher>.+?) \((?P<number>[^()]*)\): (?P<text>.*)$", re.S)
# Code, pattern of the sentence, way out on the desk ("" where the sentence names it).
CODES = (
	("released", r"released with the reason", ""),
	("reversal_refused", r"its reversal is refused", messages.WAY_OUT_REVERSAL_BY_HAND),
	("late_in_closed_year", r"which a Period Closing Voucher has closed", ""),
	("late_reversal", r"late reversal;", ""),
	("late_voucher", r"^late vouchers:|went out late, for this period", ""),
	("reversal_out", r"already; it is left out of this period", ""),
	("kept", r"this period keeps the rows|goes out again with the rows handed over before", ""),
	("reversed", r"its rows go out reversed|reverses the voucher handed over before", ""),
	("no_document_link", r"carry no document link|has no booking row", ""),
	("no_image", r"has no document image|an invoice without a document image", messages.WAY_OUT_NO_IMAGE),
	("cancelled_after_handover", r"is cancelled since", messages.WAY_OUT_CANCELLED_AFTER_HANDOVER),
	(
		"cancelled_across_periods",
		r"only part of it, the original or its reversal",
		messages.WAY_OUT_CANCELLED_ACROSS_PERIODS,
	),
	("immutable_ledger", r"the immutable ledger is off", messages.WAY_OUT_IMMUTABLE_LEDGER),
	("schema_invalid", r"fails the vendor's schema", messages.WAY_OUT_SCHEMA_INVALID),
	("schema_missing", r"cannot be checked against the vendor's schema", messages.WAY_OUT_SCHEMA),
	("in_regular_handover", r"is in the submitted regular hand-over", messages.WAY_OUT_IN_REGULAR),
	("changed", r"changed since the last build", messages.WAY_OUT_CHANGED),
	("id_again", r"written by a build that did not confirm its files", messages.WAY_OUT_ID_AGAIN),
	("settings", r"^settings: ", messages.WAY_OUT_SETTINGS),
	("connector", r"^connector: ", messages.WAY_OUT_CONNECTOR),
	("failed", re.escape(messages.BUILD_FAILED), messages.WAY_OUT_FAILED),
	("correction", r"^correction hand-overs are not built yet", messages.WAY_OUT_CORRECTION),
	("reversal_in_handover", r"its reversal is in the submitted hand-over", messages.WAY_OUT_BUILD_AGAIN),
	("file_not_found", r"file not found: ", messages.WAY_OUT_FILE_NOT_FOUND),
	("file_type", r"is not allowed \(allowed: ", messages.WAY_OUT_FILE_TYPE),
	("file_empty", r"file .* is empty$", messages.WAY_OUT_FILE_EMPTY),
	("file_too_large", r"the limit is 20 MB per file", messages.WAY_OUT_FILE_TOO_LARGE),
	("not_a_pdf", r"has the extension \.pdf but is not a PDF", messages.WAY_OUT_NOT_A_PDF),
	("too_many_files", r"files, at most .* per document", messages.WAY_OUT_TOO_MANY_FILES),
	("date_outside_period", r"lies outside the period", messages.WAY_OUT_DATE_OUTSIDE),
	("duplicate_source", r"duplicate source", messages.WAY_OUT_DUPLICATE_SOURCE),
	("state_missing", r"the state of document ids does not hold", messages.WAY_OUT_STATE_MISSING),
	("legacy_entry", r"from before vouchers carried a source", messages.WAY_OUT_LEGACY_ENTRY),
	("files_changed_since_id", r"its files changed since document id", messages.WAY_OUT_FILES_SINCE_ID),
	(
		"collective_account",
		r"which the tax office feeds only through their personal accounts",
		messages.WAY_OUT_COLLECTIVE,
	),
	(
		"party_number",
		r"is no debtor or creditor number|is outside the .* numbers of",
		messages.WAY_OUT_PARTY_NUMBER,
	),
	("account_number", r"has no account number of at most", messages.WAY_OUT_ACCOUNT_NUMBER),
	("cost_centre", r"has no KOST1 code", messages.WAY_OUT_COST_CENTRE),
	("automatic_account", r"are automatic accounts in the adviser's chart", messages.WAY_OUT_AUTOMATIC),
	("unbalanced", r"of the entries are not equal", messages.WAY_OUT_UNBALANCED),
	("no_centre", r"have no centre|neither may be the centre", messages.WAY_OUT_NO_CENTRE),
	("opening_left_out", r"opening voucher\(s\) left out", ""),
	("opening_not_first_day", r"is marked as opening but is dated", messages.WAY_OUT_OPENING_RELEASE),
	("nothing_to_hand_over", r"^nothing to hand over in this period|^nothing of this period itself", ""),
	("opening_cancelled", r"an opening voucher, cancelled; left out", ""),
	("currency", r"only EUR is handed over", messages.WAY_OUT_CURRENCY),
	("unsupported_type", r"has ledger entries in the period", messages.WAY_OUT_UNSUPPORTED),
	("intra_community", r"is no VAT id of another EU member state", messages.WAY_OUT_VAT_ID),
	("no_stored_pdf", r"no stored PDF", ""),
	("later_files", r"attached after its first hand-over", ""),
	("file_left_out", r"; left out$", ""),
	("nets_to_zero", r"net to zero", ""),
	("year_end_closing", r"closes the fiscal year in ERPNext; the tax office closes the year", ""),
	("bill_number", r"does not fit Belegfeld 1", ""),
	(
		"cancelled_left_out",
		r"cancelled within the period|settled outside the hand-over|cancelled before it went out",
		"",
	),
	("schema_skipped", r"was not checked against the vendor's schema", ""),
)
# The codes whose voucher a person releases with a reason on the hand-over, and how.
WITHOUT_IMAGE = "Without Image"
SETTLED_CANCELLATION = "Settled Cancellation"
OPENING_ENTRY = "Opening Entry"
RELEASES = {
	"no_image": WITHOUT_IMAGE,
	"cancelled_after_handover": SETTLED_CANCELLATION,
	"cancelled_across_periods": SETTLED_CANCELLATION,
	"reversal_refused": SETTLED_CANCELLATION,
	"opening_not_first_day": OPENING_ENTRY,
}


@dataclass(frozen=True)
class Finding:
	voucher: str
	level: str
	code: str
	# What happened; the whole sentence is the detail, whose way out the desk replaces by its own.
	text: str
	detail: str
	way_out: str


def code_of(text: str) -> tuple[str, str]:
	for code, pattern, way_out in CODES:
		if re.search(pattern, text):
			return code, way_out
	return NOTE, ""


def parse(sentence: str, level: str, vouchers: Sequence[str] = ()) -> Finding:
	"""One sentence of the read side, the format package or the app as a row; vouchers are the ids of the input's
	vouchers in their order, by which the format package names a voucher as vouchers[n]."""
	voucher, text = "", sentence
	if (match := INDEXED.match(sentence)) and int(match["index"]) < len(vouchers):
		voucher, text = vouchers[int(match["index"])], match["text"]
	elif match := FORMAT_PACKAGE.match(sentence):
		voucher, text = match["voucher"], match["text"]
	elif match := READ_SIDE.match(sentence):
		voucher, text = f"{match['doctype']} {match['name']}", match["text"]
	code, way_out = code_of(text)
	if code == NOTE and level == REFUSAL:
		code, way_out = REFUSED, messages.WAY_OUT_REFUSED
	shown = re.split(r"; |\. ", text, maxsplit=1)[0] if way_out else text
	return Finding(voucher, level, code, shown, text, way_out)


def table(
	problems: Iterable[str] = (), warnings: Iterable[str] = (), vouchers: Sequence[str] = ()
) -> list[dict]:
	"""The rows of the table of findings, refusals first, each in the order given."""
	rows = [parse(problem, REFUSAL, vouchers) for problem in problems]
	rows += [parse(warning, WARNING, vouchers) for warning in warnings]
	return [asdict(row) for row in rows]


def release_candidates(rows: Iterable[dict]) -> list[tuple[str, str, str]]:
	"""(voucher type, name, kind of release) of each voucher a refusal lets a person release with a reason, once."""
	found: dict[str, tuple[str, str, str]] = {}
	for row in rows:
		kind = RELEASES.get(row["code"])
		match = READ_SIDE.match(f"{row['voucher']}: x") if row["voucher"] else None
		if kind and match and row["level"] == REFUSAL:
			found.setdefault(row["voucher"], (match["doctype"], match["name"], kind))
	return list(found.values())
