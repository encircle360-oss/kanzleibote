"""The neutral input of the format package from what the read side found in ERPNext, without Frappe.

The read side (reading.py) collects for each submitted voucher of the period its facts: kind, number, date, party,
amounts, document images and general ledger entries. This module turns them into the input format
`kanzleibote-handover/1` of kanzleibote-format, one voucher with its rows each (ledger_rows.py), and collects every
problem, so that one refusal names all of them."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from kanzleibote_format.batch import BOOKING_TEXT_MAX, DOCUMENT_FIELD_1, EU_VAT_ID
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import INPUT_FORMAT, TEST_PREFIX, month_end

from kanzleibote import ledger_rows
from kanzleibote.settings import Settings

KINDS = {
	"Sales Invoice": "outgoing_invoice",
	"Purchase Invoice": "incoming_invoice",
	"Journal Entry": "other",
	"Payment Entry": "other",
}
INVOICES = ("Sales Invoice", "Purchase Invoice")


@dataclass(frozen=True)
class VoucherFacts:
	doctype: str
	name: str
	posting_date: date
	entries: tuple[ledger_rows.Entry, ...]
	party_type: str = ""
	party: str = ""
	party_name: str = ""
	bill_no: str = ""
	# The amount the voucher moves on its party: the grand total of an invoice (negative for a return), the party
	# amount of a payment; None for a voucher without party, whose rows add up to the sum of its debit entries.
	gross_amount: Decimal | None = None
	net_amount: Decimal | None = None
	tax_amount: Decimal | None = None
	due_date: date | None = None
	text: str = ""
	files: tuple[str, ...] = field(default_factory=tuple)
	bill_date: date | None = None
	tax_id: str = ""
	is_opening: bool = False

	@property
	def ref(self) -> str:
		return f"{self.doctype} {self.name}"


def period_label(date_from: date, date_to: date) -> str:
	"""YYYY-MM for a calendar month, else both dates."""
	if date_from.day == 1 and date_to == month_end(date_from):
		return date_from.strftime("%Y-%m")
	return f"{date_from:%Y%m%d}-{date_to:%Y%m%d}"


REVERSAL_TEXT = "Storno"
NETS_TO_ZERO = "its ledger entries net to zero; nothing to hand over"
OPENING_NOT_FIRST_DAY = (
	"{0}: is marked as opening but is dated {1}, not on the first day of the fiscal year ({2}); an opening voucher "
	"belongs on that day, so confirm that this one is one"
)
NOTHING_AT_ALL = "nothing to hand over in this period"
NOTHING_BUT_LEFT_OUT = (
	"nothing to hand over in this period: {0} voucher(s) left out, and the hand-over carries no file"
)
NOTHING_OF_THIS_PERIOD = "nothing of this period itself to hand over; the hand-over carries late vouchers or reversals of earlier periods"
OPENINGS_LEFT_OUT = (
	"{0} opening voucher(s) left out ({1}): the tax office carries the opening balances and the open items of the "
	"earlier years in its own books, so entries marked as opening are not handed over"
)
# What a reversal leaves out of its original: the files it links instead, and the due date of an invoice it cancels.
NOT_REVERSED = ("file", "attachments", "due_date", "document_missing_reason", "keeps_document")
FILE_KEYS = ("file", "attachments", "document_missing_reason")


def reversal_text(text: str) -> str:
	"""The booking text of a reversed row names the cancellation; a test period's text keeps its prefix first."""
	if text.upper().startswith(TEST_PREFIX):
		text = f"{TEST_PREFIX} {REVERSAL_TEXT} {text[len(TEST_PREFIX) :].strip()}"
	else:
		text = f"{REVERSAL_TEXT} {text}"
	return text[:BOOKING_TEXT_MAX]


def _negated(amount: str) -> str:
	value = -Decimal(amount)
	return f"{value:.2f}" if value else "0.00"


def reversal(
	original: Mapping, bookings: Iterable[Mapping], day: date, general: bool = False
) -> tuple[dict, list[dict]]:
	"""A voucher handed over before and cancelled since, as the input of the period of its cancellation: the rows the
	tax office has, turned around and dated on the day of the cancellation, with the original's Belegfeld 1; the
	voucher with the opposite amounts, without file, marked as a reversal so that its rows link its document. As a
	general reversal the rows also carry the batch format's marker, with which the import posts each as a negative
	amount on the side of the row it reverses."""
	voucher = {key: value for key, value in original.items() if key not in NOT_REVERSED}
	voucher.update(date=day.isoformat(), reversal=True, gross_amount=_negated(original["gross_amount"]))
	for key in ("net_amount", "tax_amount"):
		if key in original:
			voucher[key] = _negated(original[key])
	rows = [
		{
			**{key: value for key, value in booking.items() if key != "due_date"},
			"side": "H" if booking["side"] == "S" else "S",
			"date": day.isoformat(),
			"text": reversal_text(booking["text"]),
			**({"general_reversal": True} if general else {}),
		}
		for booking in bookings
	]
	return voucher, rows


def kept(original: Mapping, bookings: Iterable[Mapping]) -> tuple[dict, list[dict]]:
	"""A voucher handed over before, cancelled since and reversed in a later hand-over, as the input of its own
	period built anew: its rows as they went out, linked to its document, without file."""
	voucher = {key: value for key, value in original.items() if key not in FILE_KEYS}
	voucher["keeps_document"] = True
	return voucher, [dict(booking) for booking in bookings]


def batch_description(label: str, purpose: str) -> str:
	"""Header field 15; a test period's batch says so first, as the format package demands."""
	description = f"Buchungsstapel {label}"
	if purpose == "test":
		description = f"{TEST_PREFIX} {description}"
	return description[:30]


def document_number(facts: VoucherFacts) -> str:
	"""Belegfeld 1: the supplier's bill number of a Purchase Invoice where it fits the field, else the voucher's
	name."""
	if facts.doctype == "Purchase Invoice" and facts.bill_no and DOCUMENT_FIELD_1.fullmatch(facts.bill_no):
		return facts.bill_no
	return facts.name


def booking_text(facts: VoucherFacts) -> str:
	return " ".join((facts.text or facts.party_name or facts.name).split())[:BOOKING_TEXT_MAX]


def _row_text(facts: VoucherFacts, settles_other: bool) -> str:
	"""A row that settles another voucher names the settling voucher, a payment's number, in its text."""
	if not settles_other:
		return booking_text(facts)
	name = " ".join((facts.party_name or facts.text or "").split())
	room = BOOKING_TEXT_MAX - len(facts.name) - 1
	return f"{name[:room].rstrip()} {facts.name}".strip() if room > 0 else facts.name[:BOOKING_TEXT_MAX]


def eu_vat_id(tax_id: str) -> str:
	"""The partner's VAT id as field 40 takes it, or "" when it is none of an EU member state other than Germany."""
	cleaned = re.sub(r"[\s.-]", "", tax_id or "").upper()
	if cleaned.startswith("GR"):
		cleaned = "EL" + cleaned[2:]
	if cleaned[:2] == "DE" or not EU_VAT_ID.fullmatch(cleaned):
		return ""
	return cleaned


def _voucher_rows(
	facts: VoucherFacts,
	found: list[ledger_rows.Row],
	settings: Settings,
	references: Mapping[tuple[str, str], str],
	problems: list[str],
) -> list[dict]:
	own = (facts.doctype, facts.name)
	bookings = []
	for row in found:
		settles_other = row.against is not None and row.against != own
		number = document_number(facts)
		if settles_other:
			number = references.get(row.against) or (
				row.against[1] if DOCUMENT_FIELD_1.fullmatch(row.against[1]) else document_number(facts)
			)
		booking = {
			"amount": f"{row.amount:.2f}",
			"side": row.side,
			"account": row.account,
			"contra_account": row.contra_account,
			"tax_key": row.tax_key,
			"date": facts.posting_date.isoformat(),
			"document_number": number,
			"text": _row_text(facts, settles_other),
		}
		if row.cost_center:
			booking["cost_center"] = row.cost_center
		if facts.doctype in INVOICES and facts.due_date:
			booking["due_date"] = facts.due_date.isoformat()
		if (
			facts.doctype == "Sales Invoice"
			and {row.account, row.contra_account} & settings.intra_community_accounts
		):
			vat_id = eu_vat_id(facts.tax_id)
			if not vat_id:
				problems.append(
					f"{facts.ref}: books on an account the settings list for intra-community supplies, but the "
					f"invoice's tax id {facts.tax_id!r} is no VAT id of another EU member state"
				)
			booking["eu_vat_id"] = vat_id
		bookings.append(booking)
	return bookings


def nothing_note(data: Mapping) -> str | None:
	"""The note of a hand-over whose own period goes out with no voucher, once its late parts are known: nothing at
	all, only vouchers left out, or nothing of the period itself beside late vouchers or reversals of earlier
	periods; None when the period itself hands something over."""
	if data["vouchers"]:
		return None
	if any(part["vouchers"] for key in ("late_vouchers", "late_reversals") for part in data.get(key) or []):
		return NOTHING_OF_THIS_PERIOD
	left_out = data.get("left_out") or []
	return NOTHING_BUT_LEFT_OUT.format(len(left_out)) if left_out else NOTHING_AT_ALL


def handover_input(
	company: str,
	fiscal_year_start: date,
	date_from: date,
	date_to: date,
	settings: Settings,
	vouchers: Iterable[VoucherFacts],
	notes: list[str] | None = None,
	references: Mapping[tuple[str, str], str] | None = None,
	releases: Mapping[str, str] | None = None,
	linked: Iterable[tuple[dict, list[dict]]] = (),
	collective: Mapping[str, str] = MappingProxyType({}),
	released_openings: Iterable[str] = (),
) -> dict:
	"""The input of the format package; HandoverRefused with every problem of every voucher. references gives the
	Belegfeld 1 of the invoices that payments settle, releases the reason for each voucher released without a
	document image, by "<doctype> <name>". A voucher whose entries net to zero is named under left_out, so that the
	hand-over records it as left out and no later build takes it as late. collective names the receivable and
	payable accounts the company uses for customers and suppliers (ledger_rows.rows). A voucher marked as opening
	is left out when it is dated on the first day of the fiscal year or a person released it (released_openings);
	on any other day it is refused, since an opening voucher belongs on that first day."""
	problems: list[str] = []
	notes = notes if notes is not None else []
	references = references or {}
	releases = releases or {}
	voucher_inputs: list[dict] = []
	bookings: list[dict] = []
	nets_to_zero: list[str] = []
	openings: list[str] = []
	linked = list(linked)
	for facts in vouchers:
		where = facts.ref
		if facts.is_opening:
			if facts.posting_date == fiscal_year_start or where in set(released_openings):
				openings.append(where)
			else:
				problems.append(OPENING_NOT_FIRST_DAY.format(where, facts.posting_date, fiscal_year_start))
			continue
		result = ledger_rows.rows(list(facts.entries), settings, collective)
		problems += [f"{where}: {problem}" for problem in result.problems]
		notes += [f"{where}: {warning}" for warning in result.warnings]
		if result.problems:
			continue
		found = result.rows
		if not found:
			notes.append(f"{where}: {NETS_TO_ZERO}")
			nets_to_zero.append(where)
			continue
		if (
			facts.doctype == "Purchase Invoice"
			and facts.bill_no
			and not DOCUMENT_FIELD_1.fullmatch(facts.bill_no)
		):
			notes.append(
				f"{where}: bill number {facts.bill_no!r} does not fit Belegfeld 1 (at most 36 of A-Z a-z 0-9 _ $ & % "
				"* + - /); the voucher's name is used instead"
			)
		has_party = facts.party_type in ledger_rows.PARTY_TYPES and any(
			facts.party in (row.account, row.contra_account) for row in found
		)
		gross = facts.gross_amount
		if gross is None or not (has_party or facts.doctype in INVOICES):
			gross = sum((row.amount for row in found), Decimal(0))
		voucher = {
			"id": where,
			"source": where,
			"kind": KINDS[facts.doctype],
			"number": facts.name,
			"document_number": document_number(facts),
			"date": facts.posting_date.isoformat(),
			"partner_name": facts.party_name,
			"gross_amount": f"{gross:.2f}",
			"currency": "EUR",
		}
		if has_party or (facts.doctype in INVOICES and facts.party):
			voucher["partner_account"] = facts.party
		if facts.doctype in INVOICES and not has_party:
			voucher["settled_in_voucher"] = True
		if (
			facts.net_amount is not None
			and facts.tax_amount is not None
			and facts.net_amount + facts.tax_amount == gross
		):
			voucher["net_amount"] = f"{facts.net_amount:.2f}"
			voucher["tax_amount"] = f"{facts.tax_amount:.2f}"
		if facts.due_date:
			voucher["due_date"] = facts.due_date.isoformat()
		if facts.bill_date:
			voucher["document_date"] = facts.bill_date.isoformat()
		if not facts.party_name:
			voucher["designation"] = facts.text or facts.name
		if facts.files:
			voucher["file"] = facts.files[0]
			voucher["attachments"] = list(facts.files[1:])
		elif where in releases:
			voucher["document_missing_reason"] = releases[where]
		elif facts.doctype in INVOICES:
			problems.append(
				f"{where}: has no document image; attach it, or release the invoice with a reason under "
				f"releases[{where!r}]"
			)
			continue
		else:
			notes.append(f"{where}: no document image found; its rows carry no document link")
		voucher_inputs.append(voucher)
		bookings += [
			{"voucher": where, **booking}
			for booking in _voucher_rows(facts, found, settings, references, problems)
		]
	if openings:
		notes.append(OPENINGS_LEFT_OUT.format(len(openings), ", ".join(openings)))
	if problems:
		raise HandoverRefused(problems)
	for voucher, rows in linked:
		voucher_inputs.append(voucher)
		bookings += rows
	label = period_label(date_from, date_to)
	left_out = [*openings, *nets_to_zero]
	extra = {"left_out": left_out} if left_out else {}
	return {
		**extra,
		"format": INPUT_FORMAT,
		"period": label,
		"date_from": date_from.isoformat(),
		"date_to": date_to.isoformat(),
		"purpose": settings.purpose,
		"company": {
			"name": company,
			"adviser_number": settings.adviser_number,
			"client_number": settings.client_number,
			"fiscal_year_start": fiscal_year_start.isoformat(),
			"account_length": settings.account_length,
			"chart": settings.chart,
			"automatic_accounts": sorted(settings.automatic_accounts),
			"tax_accounts": sorted(settings.tax_accounts),
			"store_version": settings.store_version,
		},
		"batch": {"description": batch_description(label, settings.purpose), "lock": settings.batch_lock},
		"documents": {"state": settings.document_state},
		"vouchers": voucher_inputs,
		"bookings": bookings,
	}
