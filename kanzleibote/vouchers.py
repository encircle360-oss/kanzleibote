"""The neutral input of the format package from what the read side found in ERPNext, without Frappe.

The read side (reading.py) collects for each submitted voucher of the period its facts: kind, number, date, party,
amounts, document images and general ledger entries. This module turns them into the input format
`kanzleibote-handover/1` of kanzleibote-format, one voucher with its rows each (ledger_rows.py), and collects every
problem, so that one refusal names all of them."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from kanzleibote_format.batch import BOOKING_TEXT_MAX, DOCUMENT_FIELD_1
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import INPUT_FORMAT, month_end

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


def period_label(date_from: date, date_to: date) -> str:
	"""YYYY-MM for a calendar month, else both dates."""
	if date_from.day == 1 and date_to == month_end(date_from):
		return date_from.strftime("%Y-%m")
	return f"{date_from:%Y%m%d}-{date_to:%Y%m%d}"


def document_number(facts: VoucherFacts) -> str:
	"""Belegfeld 1: the supplier's bill number of a Purchase Invoice where it fits the field, else the voucher's
	name."""
	if facts.doctype == "Purchase Invoice" and facts.bill_no and DOCUMENT_FIELD_1.fullmatch(facts.bill_no):
		return facts.bill_no
	return facts.name


def booking_text(facts: VoucherFacts) -> str:
	return " ".join((facts.text or facts.party_name or facts.name).split())[:BOOKING_TEXT_MAX]


def handover_input(
	company: str,
	fiscal_year_start: date,
	date_from: date,
	date_to: date,
	settings: Settings,
	vouchers: Iterable[VoucherFacts],
	notes: list[str] | None = None,
) -> dict:
	"""The input of the format package; HandoverRefused with every problem of every voucher."""
	problems: list[str] = []
	notes = notes if notes is not None else []
	voucher_inputs: list[dict] = []
	bookings: list[dict] = []
	for facts in vouchers:
		where = f"{facts.doctype} {facts.name}"
		found, voucher_problems = ledger_rows.rows(list(facts.entries), settings)
		problems += [f"{where}: {problem}" for problem in voucher_problems]
		if voucher_problems:
			continue
		if not found:
			notes.append(f"{where}: its ledger entries are all zero; nothing to hand over")
			continue
		voucher_id = where
		gross = facts.gross_amount
		if gross is None:
			gross = sum((row.amount for row in found), Decimal(0))
		voucher = {
			"id": voucher_id,
			"kind": KINDS[facts.doctype],
			"number": facts.name,
			"date": facts.posting_date.isoformat(),
			"partner_name": facts.party_name,
			"gross_amount": f"{gross:.2f}",
			"currency": "EUR",
		}
		if facts.party_type in ledger_rows.PARTY_TYPES and facts.party:
			voucher["partner_account"] = facts.party
		if (
			facts.net_amount is not None
			and facts.tax_amount is not None
			and facts.net_amount + facts.tax_amount == gross
		):
			voucher["net_amount"] = f"{facts.net_amount:.2f}"
			voucher["tax_amount"] = f"{facts.tax_amount:.2f}"
		if facts.due_date:
			voucher["due_date"] = facts.due_date.isoformat()
		if not facts.party_name:
			voucher["designation"] = facts.text or facts.name
		if facts.files:
			voucher["file"] = facts.files[0]
			voucher["attachments"] = list(facts.files[1:])
		else:
			notes.append(f"{where}: no document image found; its rows carry no document link")
		voucher_inputs.append(voucher)
		bookings += [
			{
				"voucher": voucher_id,
				"amount": f"{row.amount:.2f}",
				"side": row.side,
				"account": row.account,
				"contra_account": row.contra_account,
				"tax_key": row.tax_key,
				"date": facts.posting_date.isoformat(),
				"document_number": document_number(facts),
				"text": booking_text(facts),
			}
			for row in found
		]
	if problems:
		raise HandoverRefused(problems)
	label = period_label(date_from, date_to)
	return {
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
		"batch": {"description": f"Buchungsstapel {label}"[:30], "lock": settings.batch_lock},
		"documents": {"state": settings.document_state},
		"vouchers": voucher_inputs,
		"bookings": bookings,
	}
