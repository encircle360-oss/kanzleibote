"""The read side: the input of a hand-over for a company and a period, from ERPNext's own records.

It reads the general ledger entries of the period, grouped by voucher, and for each voucher its document: submitted
Sales Invoices, Purchase Invoices, Journal Entries and Payment Entries. The document images are the stored PDF of a
Sales Invoice, which the apps of the family keep in the attach field `invoice_pdf`, and the files attached to the other
vouchers. A hand-over needs ERPNext's immutable ledger, so that a voucher handed over is never changed in place: a
cancellation stays a reversal of its own. What it cannot hand over without guessing it refuses, per voucher, with the
reason and the way out. The company numbers come as an explicit argument (settings.py), and what earlier hand-overs
handed over comes from a lookup the caller gives, for the vouchers of the period only: the app reads it from the
records of its submitted hand-overs. Nothing is written to the site, and every kind of record is read with one query
per period, not one per voucher.
"""

import copy
import dataclasses
import json
import os
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal

import frappe
import kanzleibote_format
from frappe.query_builder import Field
from frappe.query_builder.functions import Sum
from frappe.utils import getdate
from kanzleibote_format import accounting, batch, document_files, handover, model
from kanzleibote_format.document_ids import DocumentIds
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import findings, messages, vouchers
from kanzleibote import settings as company_settings
from kanzleibote.ledger_rows import Entry
from kanzleibote.settings import GENERAL
from kanzleibote.vouchers import INVOICES, KINDS, VoucherFacts, handover_input

# The attach field the apps of the family keep the PDF of a submitted Sales Invoice in, stored at submit.
STORED_PDF_FIELD = "invoice_pdf"
DOCTYPES = tuple(KINDS)
# The tax office closes the year in its own program, so the closing entries ERPNext books are no part of a hand-over.
YEAR_END_CLOSING = "Period Closing Voucher"
YEAR_END_CLOSING_LEFT_OUT = (
	"closes the fiscal year in ERPNext; the tax office closes the year in its own program, so its entries are left "
	"out of the hand-over"
)
UNSUPPORTED = {
	"Expense Claim": "expense claims are not handed over; book the claim as a Journal Entry or Purchase Invoice",
}
STOCK = (
	"Stock Entry",
	"Purchase Receipt",
	"Delivery Note",
	"Stock Reconciliation",
	"Landed Cost Voucher",
	"Asset Capitalization",
	"Subcontracting Receipt",
)
GL_FIELDS = (
	"name",
	"posting_date",
	"voucher_type",
	"voucher_no",
	"account",
	"debit",
	"credit",
	"party_type",
	"party",
	"against_voucher_type",
	"against_voucher",
	"cost_center",
	"is_opening",
)
VOUCHER_FIELDS = {
	"Sales Invoice": (
		"customer",
		"customer_name",
		"base_net_total",
		"base_total_taxes_and_charges",
		"due_date",
		"tax_id",
	),
	"Purchase Invoice": (
		"supplier",
		"supplier_name",
		"bill_no",
		"bill_date",
		"base_net_total",
		"base_total_taxes_and_charges",
		"due_date",
		"tax_id",
	),
	"Journal Entry": ("user_remark", "title"),
	"Payment Entry": (
		"party_type",
		"party",
		"party_name",
		"remarks",
		"payment_type",
		"base_total_allocated_amount",
		"unallocated_amount",
		"source_exchange_rate",
		"target_exchange_rate",
	),
}
IMMUTABLE_LEDGER_OFF = (
	"the immutable ledger is off (Accounts Settings, enable_immutable_ledger): without it a cancellation removes the "
	"entries of a voucher the tax office may already have, so no hand-over is built. Turn it on before the first "
	"hand-over"
)
INVOICE_TOTALS = ("base_grand_total", "base_rounded_total", "disable_rounded_total")


# What earlier hand-overs handed over of the vouchers asked for, by "<voucher type> <name>": the period, the hand-over,
# the SHA-256 of each file handed over and the document id, None for a voucher handed over without one.
HandedOver = Callable[[list[tuple[str, str]]], Mapping[str, Mapping]]


@dataclass
class ReadResult:
	data: dict
	notes: list[str] = field(default_factory=list)
	# The File record of each document image of the input, by its path.
	files: dict[str, str] = field(default_factory=dict)


@dataclass
class Built:
	"""A hand-over with the exact input it was built from, the version of the format package that built it, the
	File record of each document image and the notes and warnings as rows (findings.py)."""

	handover: handover.Handover
	data: dict
	format_version: str
	files: dict[str, str]
	findings: list[dict]


def _decimal(value) -> Decimal:
	return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _gross(doctype: str, row) -> Decimal | None:
	"""What the voucher moves on its party, in the company's currency."""
	if doctype in INVOICES:
		total = row.base_grand_total
		if not row.disable_rounded_total and row.base_rounded_total:
			total = row.base_rounded_total
		return _decimal(total)
	if doctype == "Payment Entry" and row.party_type in ("Customer", "Supplier"):
		# ERPNext's own party amount (PaymentEntry.set_difference_amount): what is allocated plus what is not.
		rate = row.source_exchange_rate if row.payment_type == "Receive" else row.target_exchange_rate
		return _decimal(
			Decimal(str(row.base_total_allocated_amount or 0))
			+ Decimal(str(row.unallocated_amount or 0)) * Decimal(str(rate or 1))
		)
	return None


def _vouchers(doctype: str, names: list[str]) -> dict[str, frappe._dict]:
	"""The fields the hand-over needs of the vouchers of one type, in one query."""
	if not names:
		return {}
	fields = ["name", "docstatus", "posting_date", "is_opening", *VOUCHER_FIELDS[doctype]]
	if doctype in INVOICES:
		fields += INVOICE_TOTALS
		if doctype == "Sales Invoice" and frappe.get_meta(doctype).has_field(STORED_PDF_FIELD):
			fields.append(STORED_PDF_FIELD)
	return {row.name: row for row in frappe.get_all(doctype, filters={"name": ["in", names]}, fields=fields)}


def _files(by_type: Mapping[str, Iterable[str]]) -> dict[tuple[str, str], list[frappe._dict]]:
	"""The files attached to the vouchers, oldest first, in one query per voucher type."""
	found: dict[tuple[str, str], list] = defaultdict(list)
	for doctype, names in by_type.items():
		names = list(names)
		if not names:
			continue
		for row in frappe.get_all(
			"File",
			filters={"attached_to_doctype": doctype, "attached_to_name": ["in", names], "is_folder": 0},
			fields=["name", "file_url", "file_name", "attached_to_name"],
			order_by="creation asc, name asc",
		):
			found[(doctype, row.attached_to_name)].append(row)
	return found


def _full_path(file_url: str) -> str:
	"""The path on disk of a file of the site by its URL, as frappe's File.get_full_path finds it; "" for a file that
	is no file of the site."""
	for prefix, folder in (("/private/files/", "private"), ("/files/", "public")):
		if (file_url or "").startswith(prefix):
			return os.path.abspath(frappe.get_site_path(folder, "files", file_url[len(prefix) :]))
	return ""


def _images(
	ref: str,
	candidates: list,
	recorded: list[str],
	notes: list[str],
) -> tuple[str, ...]:
	"""The document images of a voucher: files of an allowed type, and once the voucher was handed over the files of
	its first hand-over, found by their SHA-256; a file attached later is left out with a note."""
	paths = []
	for file in candidates:
		path = _full_path(file.file_url)
		extension = (file.file_name or file.file_url or "").rsplit(".", 1)[-1].lower()
		if not path:
			notes.append(f"{ref}: attached file {file.file_name!r} is no file of the site; left out")
			continue
		if extension not in document_files.STRICT_TYPES:
			notes.append(
				f"{ref}: attached file {file.file_name!r} is of a type the document store does not take; left out"
			)
			continue
		paths.append(path)
	if not recorded:
		return tuple(paths)
	by_digest = {document_files.digest(path): path for path in paths}
	if not all(digest in by_digest for digest in recorded):
		return tuple(paths)
	later = [path for digest, path in by_digest.items() if digest not in recorded]
	if later:
		notes.append(
			f"{ref}: {len(later)} file(s) attached after its first hand-over are left out; its document id stands for "
			"the files handed over then"
		)
	return tuple(by_digest[digest] for digest in recorded)


def facts(
	doctype: str,
	row,
	entries: tuple[Entry, ...],
	files: list,
	recorded: list[str],
	notes: list[str],
	is_opening: bool,
) -> VoucherFacts:
	ref = f"{doctype} {row.name}"
	party_type = party = party_name = text = ""
	if doctype == "Sales Invoice":
		party_type, party, party_name = "Customer", row.customer, row.customer_name
		url = row.get(STORED_PDF_FIELD)
		stored = [file for file in files if url and file.file_url == url][-1:]
		if not stored:
			notes.append(f"{ref}: no stored PDF in the field {STORED_PDF_FIELD}")
		files = stored
	elif doctype == "Purchase Invoice":
		party_type, party, party_name = "Supplier", row.supplier, row.supplier_name
	elif doctype == "Payment Entry":
		party_type, party, party_name = row.party_type or "", row.party or "", row.party_name or ""
		text = row.remarks if not party_name else ""
	else:
		text = row.user_remark or row.title or ""
	invoice = doctype in INVOICES
	return VoucherFacts(
		doctype=doctype,
		name=row.name,
		posting_date=getdate(row.posting_date),
		entries=entries,
		party_type=party_type,
		party=party,
		party_name=party_name,
		bill_no=row.get("bill_no") or "",
		gross_amount=_gross(doctype, row),
		net_amount=_decimal(row.base_net_total) if invoice else None,
		tax_amount=_decimal(row.base_total_taxes_and_charges) if invoice else None,
		due_date=getdate(row.due_date) if invoice and row.due_date else None,
		text=text or "",
		files=_images(ref, files, recorded, notes),
		bill_date=getdate(row.bill_date) if row.get("bill_date") else None,
		tax_id=row.get("tax_id") or "",
		is_opening=is_opening,
	)


def _nets_to_zero(entries: Iterable) -> bool:
	totals: dict[str, Decimal] = defaultdict(Decimal)
	for entry in entries:
		totals[entry.account] += _decimal(entry.debit) - _decimal(entry.credit)
	return not any(totals.values())


def unsupported(doctype: str) -> str:
	if doctype in UNSUPPORTED:
		return UNSUPPORTED[doctype]
	if doctype in STOCK:
		return "stock vouchers of perpetual inventory are not handed over; the app supports bookkeeping without it"
	return "vouchers of this type are not handed over"


def _cancelled(
	ref: str,
	handed_over: Mapping | None,
	entries: list,
	settled: set[str],
	notes: list[str],
	original_in_period: bool = False,
) -> str | None:
	"""The problem with a cancelled voucher whose entries are in the period, or None when it is left out."""
	if ref in settled:
		notes.append(
			f"{ref}: cancelled; its cancellation is settled outside the hand-over, so its entries are left out"
		)
		return None
	if not handed_over and _nets_to_zero(entries):
		notes.append(f"{ref}: cancelled within the period; it and its reversal are left out")
		return None
	if handed_over:
		where = (
			"this period holds its original entries, which the tax office already has"
			if original_in_period
			else "its reversal is in this period"
		)
		return (
			f"{ref}: was handed over in period {handed_over.get('period')} and is cancelled since; {where}. A cancellation after a hand-over goes out as a correction, which is not built yet. Book the "
			"reversal at the tax office by hand and pass the voucher in settled_cancellations to leave its entries out"
		)
	return (
		f"{ref}: is cancelled and only part of it, the original or its reversal, falls into this period. Pass it in "
		"settled_cancellations to leave out both, the voucher and its reversal, in every period"
	)


def collective_accounts(company: str) -> dict[str, str]:
	"""The receivable and payable accounts of the company that customers or suppliers use, each with the reason it
	counts: its default receivable and payable account, the accounts the customers, suppliers and their groups name
	for it, and every such account on which a customer or supplier is moved by a voucher whose entries for that party
	do not net to zero within the voucher. A paid invoice keeps counting, since its payment is another voucher; a
	mistake cancelled since nets to zero within its own voucher, its entry and reversal both under it."""
	found: dict[str, str] = {}
	entry = frappe.qb.DocType("GL Entry")
	account = frappe.qb.DocType("Account")
	balance = Sum(entry.debit - entry.credit)
	open_items = (
		frappe.qb.from_(entry)
		.join(account)
		.on(entry.account == account.name)
		.select(entry.account)
		.where(
			(entry.company == company)
			& (entry.is_cancelled == 0)
			& (entry.party_type.isin(["Customer", "Supplier"]))
			& (account.account_type.isin(["Receivable", "Payable"]))
		)
		.groupby(entry.account, entry.voucher_type, entry.voucher_no, entry.party_type, entry.party)
		.having(balance != 0)
	)
	for name in (
		frappe.qb.from_(open_items).select(Field("account", table=open_items)).distinct().run(pluck=True)
	):
		found[name] = "it carries entries of customers or suppliers"
	for row in frappe.get_all(
		"Party Account",
		filters={
			"company": company,
			"parenttype": ["in", ["Customer", "Supplier", "Customer Group", "Supplier Group"]],
		},
		fields=["account", "parenttype", "parent"],
	):
		if row.account:
			found[row.account] = f"it is named for the company on {row.parenttype} {row.parent}"
	defaults = (
		frappe.db.get_value(
			"Company", company, ["default_receivable_account", "default_payable_account"], as_dict=True
		)
		or {}
	)
	for default, kind in (
		("default_receivable_account", "receivable"),
		("default_payable_account", "payable"),
	):
		if defaults.get(default):
			found[defaults[default]] = f"it is the company's default {kind} account"
	return found


def _not_turnable(ref: str, record: Mapping, length: int) -> str | None:
	"""The problem with turning around the rows a voucher went out with: the stored input does not hold them, or they
	went out with another account length than the batch they would go into."""
	if not record.get("voucher"):
		return (
			f"{ref}: the stored input of hand-over {record.get('handover')} does not hold the voucher; its reversal "
			"is refused, since the rows the tax office has are unknown"
		)
	stored = record.get("account_length")
	if stored is None or stored == length:
		return None
	return (
		f"{ref}: went out in hand-over {record.get('handover')} with account length {stored}, and the batch its "
		f"reversal would go into has account length {length}; its reversal is refused, since its rows cannot be "
		"turned around as the tax office has them"
	)


def closed_year_note(period: str, year: str) -> str:
	return messages.LATE_IN_CLOSED_YEAR.format(period, year)


def _late_inputs(
	data: dict, late: Iterable[Mapping], chosen, notes: list[str], problems: list[str]
) -> list[dict]:
	"""The late reversals as inputs of their own, one per period a submitted hand-over covered before, each the
	input of a batch for that period."""
	from erpnext.accounts.utils import get_fiscal_year

	groups: dict[tuple, dict] = {}
	for entry in late:
		record, ref = entry["record"], entry["ref"]
		length = record.get("account_length") or chosen.account_length
		group = groups.get((entry["date_from"], entry["date_to"]))
		problem = _not_turnable(ref, record, group["company"]["account_length"] if group else length)
		if problem:
			problems.append(problem)
			continue
		period = vouchers.period_label(entry["date_from"], entry["date_to"])
		label = f"{period}-{vouchers.REVERSAL_TEXT}"
		group = groups.setdefault(
			(entry["date_from"], entry["date_to"]),
			{
				**{key: data[key] for key in ("format", "purpose", "documents")},
				"period": label,
				"date_from": entry["date_from"].isoformat(),
				"date_to": entry["date_to"].isoformat(),
				"company": {
					**data["company"],
					"account_length": length,
					"fiscal_year_start": getdate(
						get_fiscal_year(entry["date_from"], company=data["company"]["name"])[1]
					).isoformat(),
				},
				"batch": {
					"description": vouchers.batch_description(label, data["purpose"]),
					"lock": data["batch"]["lock"],
				},
				"handover": entry["handover"],
				"belongs_to": period,
				"origins": {},
				"vouchers": [],
				"bookings": [],
			},
		)
		voucher, rows = vouchers.reversal(
			record["voucher"], record.get("bookings") or [], entry["day"], chosen.reversals == GENERAL
		)
		group["vouchers"].append(voucher)
		group["bookings"] += rows
		group["origins"][voucher["source"]] = record.get("handover")
		if entry.get("closed_year") and not group.get("closed_year"):
			group["closed_year"] = entry["closed_year"]
			notes.append(closed_year_note(period, entry["closed_year"]))
		notes.append(
			f"{ref}: late reversal; it went out in hand-over {record.get('handover')} and is cancelled since, its "
			f"reversal is dated {entry['day']} in period {period}, which hand-over {entry['handover']} handed "
			"over before, so its rows go out reversed in a batch of their own for that period"
		)
	return list(groups.values())


def read(
	company: str,
	date_from,
	date_to,
	settings: Mapping,
	handed_over: HandedOver,
	releases: Mapping[str, str] | None = None,
	settled_cancellations: Iterable[str] = (),
	late: Iterable[Mapping] = (),
	reversed_in: Callable[[list[str]], Mapping[str, Mapping]] | None = None,
	reversals_out: Callable[[list[str]], Mapping[str, str]] | None = None,
	only: set[tuple[str, str]] | None = None,
	covered: Callable[[object], str | None] | None = None,
	collective: Mapping[str, str] | None = None,
) -> ReadResult:
	"""The input of the hand-over of a company for a period, with notes; HandoverRefused with every problem.
	handed_over looks up what earlier hand-overs handed over of the vouchers of the period; a voucher handed over
	keeps the files it went out with, and its cancellation is refused instead of left out. releases gives the
	reason per voucher ("<doctype> <name>") released without a document image; settled_cancellations names
	cancelled vouchers whose entries are left out. late gives the late reversals (building.late_reversals), and
	reversed_in the reversal a submitted hand-over carries of a cancelled voucher whose original this period holds;
	reversals_out names the submitted hand-over that carries the reversal of a voucher already, which leaves it out.
	only limits the read to these vouchers (the late vouchers of an earlier period), and covered names the submitted
	hand-over whose period holds a day, so that a voucher posted late and cancelled before it went out is left out."""
	date_from, date_to = getdate(date_from), getdate(date_to)
	chosen = company_settings.read(settings)
	problems: list[str] = []
	notes: list[str] = []
	settled = set(settled_cancellations)
	currency = frappe.db.get_value("Company", company, "default_currency")
	if currency != "EUR":
		raise HandoverRefused([f"company {company}: its currency is {currency!r}; only EUR is handed over"])
	if not frappe.db.get_single_value("Accounts Settings", "enable_immutable_ledger"):
		raise HandoverRefused([IMMUTABLE_LEDGER_OFF])
	from erpnext.accounts.utils import get_fiscal_year

	fiscal_year_start = getdate(get_fiscal_year(date_from, company=company)[1])
	gl_entries = frappe.get_all(
		"GL Entry",
		filters={"company": company, "is_cancelled": 0, "posting_date": ["between", [date_from, date_to]]},
		fields=list(GL_FIELDS),
		order_by="voucher_type asc, voucher_no asc, name asc",
	)
	accounts = {
		row.name: row
		for row in frappe.get_all(
			"Account",
			filters={"company": company},
			fields=["name", "account_number", "account_type", "root_type"],
		)
	}
	by_voucher: dict[tuple[str, str], list] = defaultdict(list)
	for row in gl_entries:
		if only is None or (row.voucher_type, row.voucher_no) in only:
			by_voucher[(row.voucher_type, row.voucher_no)].append(row)
	names: dict[str, list[str]] = defaultdict(list)
	for doctype, name in by_voucher:
		if doctype in DOCTYPES:
			names[doctype].append(name)
		elif doctype == YEAR_END_CLOSING:
			notes.append(f"{doctype} {name}: {YEAR_END_CLOSING_LEFT_OUT}")
		else:
			problems.append(
				f"{doctype} {name}: has ledger entries in the period {vouchers.period_label(date_from, date_to)}; "
				f"{unsupported(doctype)}"
			)
	documents = {doctype: _vouchers(doctype, names[doctype]) for doctype in DOCTYPES}
	files = _files(names)
	records = handed_over([key for key in by_voucher if key[0] in DOCTYPES]) if by_voucher else {}
	found: list[VoucherFacts] = []
	linked: list[tuple[dict, list[dict]]] = []
	origins: dict[str, str] = {}
	cancelled_here = [
		f"{doctype} {name}"
		for (doctype, name) in by_voucher
		if doctype in DOCTYPES
		and documents[doctype][name].docstatus != 1
		and f"{doctype} {name}" not in records
		and date_from <= getdate(documents[doctype][name].posting_date) <= date_to
	]
	reversals_elsewhere = reversed_in(cancelled_here) if reversed_in and cancelled_here else {}
	for (doctype, name), rows in by_voucher.items():
		if doctype not in DOCTYPES:
			continue
		row = documents[doctype][name]
		ref = f"{doctype} {name}"
		record = records.get(ref)
		if row.docstatus != 1:
			original = date_from <= getdate(row.posting_date) <= date_to
			if record and not original and ref not in settled:
				carried = reversals_out([ref]).get(ref) if reversals_out else None
				if carried:
					notes.append(
						f"{ref}: its reversal went out in hand-over {carried} already; it is left out of this period"
					)
					continue
				problem = _not_turnable(ref, record, chosen.account_length)
				if problem:
					problems.append(problem)
					continue
				day = max(getdate(entry.posting_date) for entry in rows)
				voucher, reversed_rows = vouchers.reversal(
					record["voucher"], record.get("bookings") or [], day, chosen.reversals == GENERAL
				)
				linked.append((voucher, reversed_rows))
				origins[voucher["source"]] = record.get("handover")
				notes.append(
					f"{ref}: cancelled after its hand-over {record.get('handover')} of period {record.get('period')}; "
					"its rows go out reversed on the day of the cancellation, linked to its document"
				)
				continue
			if ref in reversals_elsewhere and ref not in settled:
				elsewhere = reversals_elsewhere[ref]
				voucher, kept_rows = vouchers.kept(elsewhere["voucher"], elsewhere["bookings"])
				linked.append((voucher, kept_rows))
				origins[voucher["source"]] = elsewhere["original"]
				notes.append(
					f"{ref}: cancelled, and its reversal went out in hand-over {elsewhere['handover']}; this period "
					f"keeps the rows hand-over {elsewhere['original']} handed over, the ones that reversal turned "
					"around, linked to its document"
				)
				continue
			cover = covered(row.posting_date) if covered and not record and not original else None
			if cover and ref not in settled and row.get("is_opening") == "Yes":
				notes.append(f"{ref}: an opening voucher, cancelled; left out")
				continue
			if cover and ref not in settled:
				notes.append(
					f"{ref}: posted into the period of hand-over {cover} after it was built and cancelled before it "
					"went out; it and its reversal are left out"
				)
				continue
			problem = _cancelled(ref, record, rows, settled, notes, original)
			if problem:
				problems.append(problem)
			continue
		if only is not None and _nets_to_zero(rows):
			continue
		if record and record.get("late"):
			notes.append(
				f"{ref}: went out late, for this period, in hand-over {record.get('handover')}; it is left out here"
			)
			continue
		entries = tuple(
			Entry(
				name=entry.name,
				account=entry.account,
				account_number=(accounts.get(entry.account) or {}).get("account_number") or "",
				debit=_decimal(entry.debit),
				credit=_decimal(entry.credit),
				party_type=entry.party_type or "",
				party=entry.party or "",
				account_type=(accounts.get(entry.account) or {}).get("account_type") or "",
				root_type=(accounts.get(entry.account) or {}).get("root_type") or "",
				against_voucher_type=entry.against_voucher_type or "",
				against_voucher=entry.against_voucher or "",
				cost_center=entry.cost_center or "",
			)
			for entry in rows
		)
		is_opening = row.get("is_opening") == "Yes" or any(entry.is_opening == "Yes" for entry in rows)
		recorded = list((record or {}).get("sha256") or []) if (record or {}).get("document_id") else []
		found.append(
			facts(
				doctype,
				row,
				entries,
				files.get((doctype, name), []),
				recorded,
				[] if is_opening else notes,
				is_opening,
			)
		)
	try:
		data = handover_input(
			company,
			fiscal_year_start,
			date_from,
			date_to,
			chosen,
			found,
			notes,
			references=_references(found),
			releases=releases,
			linked=linked,
			released_openings=settled,
			collective=collective_accounts(company) if collective is None else collective,
		)
		if origins:
			data["origins"] = origins
		late_inputs = _late_inputs(data, late, chosen, notes, problems)
		if late_inputs:
			data["late_reversals"] = late_inputs
	except HandoverRefused as exc:
		problems += exc.problems
	if problems:
		raise HandoverRefused(problems)
	paths = {
		_full_path(file.file_url): file.name
		for candidates in files.values()
		for file in candidates
		if file.file_url
	}
	images = {
		path
		for voucher in data["vouchers"]
		for path in (voucher.get("file"), *(voucher.get("attachments") or []))
		if path
	}
	return ReadResult(data, notes, {path: paths[path] for path in sorted(images)})


def _references(found: list[VoucherFacts]) -> dict[tuple[str, str], str]:
	"""Belegfeld 1 of the Purchase Invoices the vouchers of the period settle: the supplier's bill number where it fits,
	in one query. A Sales Invoice's Belegfeld 1 is its name."""
	from kanzleibote_format.batch import DOCUMENT_FIELD_1

	wanted = {
		entry.against_voucher
		for facts_ in found
		for entry in facts_.entries
		if entry.against_voucher_type == "Purchase Invoice" and entry.against_voucher != facts_.name
	}
	if not wanted:
		return {}
	return {
		("Purchase Invoice", row.name): row.bill_no
		for row in frappe.get_all(
			"Purchase Invoice", filters={"name": ["in", sorted(wanted)]}, fields=["name", "bill_no"]
		)
		if row.bill_no and DOCUMENT_FIELD_1.fullmatch(row.bill_no)
	}


LATE_PARTS = ("late_vouchers", "late_reversals")
LATE_VOUCHERS_SUFFIX = "Nachtrag"
INDEXED_WARNING = re.compile(r"^vouchers\[(\d+)\]: ")


def late_parts(data: Mapping) -> list[dict]:
	"""The inputs of an input's batches for earlier periods: its late vouchers, then its late reversals."""
	return [part for key in LATE_PARTS for part in data.get(key) or []]


def all_vouchers(data: Mapping) -> list[dict]:
	"""The vouchers of an input and of its batches for earlier periods."""
	return [*data["vouchers"], *(v for part in late_parts(data) for v in part["vouchers"])]


def late_voucher_sources(data: Mapping) -> set[str]:
	return {voucher["source"] for part in data.get("late_vouchers") or [] for voucher in part["vouchers"]}


def _marked(file: handover.HandoverFile, label: str) -> handover.HandoverFile:
	"""A plain document of a late part with the part's period and mark in its name, as its batch and package carry
	them, so that no name of the late part meets a name of the hand-over's own period."""
	if file.name == batch.file_name(label) or file.name.startswith("package-"):
		return file
	stem, dot, extension = file.name.rpartition(".")
	return dataclasses.replace(
		file, name=f"{stem}_{label}{dot}{extension}" if dot else f"{file.name}_{label}"
	)


def _named(warnings: Iterable[str], part: Mapping) -> list[str]:
	"""The warnings of an input for an earlier period with each voucher named by its source, not by its place in
	that input."""
	return [
		INDEXED_WARNING.sub(lambda match: f"{part['vouchers'][int(match[1])]['source']}: ", warning)
		for warning in warnings
	]


def origins(data: Mapping) -> dict[str, str]:
	"""The original hand-over of each reversed or kept voucher of an input and its late reversals, by source."""
	found = dict(data.get("origins") or {})
	for late in late_parts(data):
		found.update(late.get("origins") or {})
	return found


def late_periods(data: Mapping) -> dict[str, str]:
	"""The period label each late voucher and late reversal of an input belongs to, by source."""
	return {
		voucher["source"]: late["belongs_to"] for late in late_parts(data) for voucher in late["vouchers"]
	}


def _nothing(data: Mapping, notes: Iterable[str], document_ids: Mapping | None) -> handover.Handover:
	"""The hand-over of a period that holds nothing to hand over: no file, its notes, the state as it is."""
	company = data["company"]
	client = f"{company['adviser_number']}/{company['client_number']}"
	return handover.Handover(
		data["period"],
		handover.PACKAGE,
		(),
		DocumentIds.from_state(document_ids, client, data["purpose"]),
		list(notes),
		client=client,
		purpose=data["purpose"],
	)


def assemble(
	data: Mapping,
	notes: Iterable[str],
	files: Mapping[str, str],
	document_ids: Mapping | None,
	created_at=None,
	require_schema: bool = True,
) -> Built:
	"""The hand-over built from an input: the package and the batch, or for a data set on the new store version the
	batch without links next to the plain files named by invoice number. document_ids is the state of the document
	ids of the input's vouchers (registry.py). The document.xml must pass the vendor's schema, unless require_schema
	is turned off. The caller stores the ids of Handover.document_ids before any file leaves the build."""
	data = json.loads(json.dumps(data))
	created_at = created_at or handover.now()
	if data["vouchers"]:
		period = model.load(copy.deepcopy(data))
		period.warnings.extend(notes)
		ids = DocumentIds.from_state(document_ids, period.company.client, period.purpose)
		built = handover.build_package(period, ids, created_at=created_at, require_schema=require_schema)
	else:
		built = _nothing(data, notes, document_ids)
	for late in data.get("late_vouchers") or []:
		late_period = model.load(copy.deepcopy(late))
		late_built = handover.build_package(
			late_period,
			DocumentIds.from_state(
				built.document_ids.to_state(), late_period.company.client, late_period.purpose
			),
			created_at=created_at,
			require_schema=require_schema,
		)
		built.files += tuple(_marked(file, late_period.label) for file in late_built.files)
		built.document_ids = late_built.document_ids
		built.warnings += _named(late_built.warnings, late)
		built.documents += late_built.documents
		built.bookings += late_built.bookings
	for late in data.get("late_reversals") or []:
		late_period = model.load(copy.deepcopy(late))
		accounting.check(late_period)
		linked = late_period.company.store_version != "new"
		assigned, _ = DocumentIds.from_state(
			document_ids, late_period.company.client, late_period.purpose
		).assign(late_period, created_at, False, issue_ids=linked)
		content, warnings = batch.build(late_period, assigned, created_at)
		built.files += (handover.HandoverFile(batch.file_name(late_period.label), content),)
		built.warnings += _named([*late_period.warnings, *warnings], late)
		built.bookings += len(late_period.bookings)
	return Built(
		built,
		data,
		kanzleibote_format.__version__,
		dict(files),
		findings.table(warnings=built.warnings, vouchers=[voucher["id"] for voucher in all_vouchers(data)]),
	)


def build(
	company: str,
	date_from,
	date_to,
	settings: Mapping,
	handed_over: HandedOver,
	document_ids: Callable[[list[str]], Mapping | None],
	created_at=None,
	releases: Mapping[str, str] | None = None,
	settled_cancellations: Iterable[str] = (),
	require_schema: bool = True,
) -> Built:
	"""Read and assemble in one step; document_ids gives the state of the document ids of the sources of the input's
	vouchers."""
	result = read(company, date_from, date_to, settings, handed_over, releases, settled_cancellations)
	state = document_ids([voucher["source"] for voucher in all_vouchers(result.data)])
	return assemble(result.data, result.notes, result.files, state, created_at, require_schema)
