"""The read side: the input of a hand-over for a company and a period, from ERPNext's own records.

It reads the general ledger entries of the period that are not cancelled, grouped by voucher, and for each voucher
its document: submitted Sales Invoices, Purchase Invoices, Journal Entries and Payment Entries. The document images are
the stored PDF of a Sales Invoice, which the apps of the family keep in the attach field `invoice_pdf`, and the files
attached to the other vouchers. What it cannot hand over without guessing it refuses with the reason: ledger entries
of other voucher types, a cancelled voucher whose entries stay in the ledger, and a voucher cancelled after it was
handed over. The company numbers come as an explicit argument (settings.py). Nothing is written to the site.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

import frappe
from frappe.utils import getdate
from kanzleibote_format import handover, model
from kanzleibote_format.document_ids import DocumentIds
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import settings as company_settings
from kanzleibote.ledger_rows import Entry
from kanzleibote.vouchers import INVOICES, KINDS, VoucherFacts, handover_input

# The attach field the apps of the family keep the PDF of a submitted Sales Invoice in, stored at submit.
STORED_PDF_FIELD = "invoice_pdf"
DOCTYPES = tuple(KINDS)


@dataclass
class ReadResult:
	data: dict
	notes: list[str] = field(default_factory=list)


def _decimal(value) -> Decimal:
	return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def stored_pdf(document) -> str | None:
	"""The path of the stored PDF of a Sales Invoice: the file named in its field invoice_pdf and attached to it, or
	None when the field is missing, empty or names no file of the invoice."""
	url = document.get(STORED_PDF_FIELD)
	if not url:
		return None
	found = frappe.get_all(
		"File",
		filters={"file_url": url, "attached_to_doctype": document.doctype, "attached_to_name": document.name},
		pluck="name",
		order_by="creation desc, name desc",
		limit=1,
	)
	return frappe.get_doc("File", found[0]).get_full_path() if found else None


def attached_files(doctype: str, name: str) -> tuple[str, ...]:
	"""The paths of the files attached to a voucher, oldest first."""
	names = frappe.get_all(
		"File",
		filters={"attached_to_doctype": doctype, "attached_to_name": name, "is_folder": 0},
		pluck="name",
		order_by="creation asc, name asc",
	)
	return tuple(frappe.get_doc("File", file).get_full_path() for file in names)


def _entries(doctype: str, name: str, account_numbers: dict[str, str]) -> tuple[Entry, ...]:
	rows = frappe.get_all(
		"GL Entry",
		filters={"voucher_type": doctype, "voucher_no": name, "is_cancelled": 0},
		fields=["name", "account", "debit", "credit", "party_type", "party"],
		order_by="name asc",
	)
	return tuple(
		Entry(
			name=row.name,
			account=row.account,
			account_number=account_numbers.get(row.account) or "",
			debit=_decimal(row.debit),
			credit=_decimal(row.credit),
			party_type=row.party_type or "",
			party=row.party or "",
		)
		for row in rows
	)


def _gross(document) -> Decimal | None:
	"""What the voucher moves on its party, in the company's currency."""
	if document.doctype in INVOICES:
		total = document.base_grand_total
		if not document.get("disable_rounded_total") and document.get("base_rounded_total"):
			total = document.base_rounded_total
		return _decimal(total)
	if document.doctype == "Payment Entry" and document.party_type in ("Customer", "Supplier"):
		# ERPNext's own party amount (PaymentEntry.set_difference_amount): what is allocated plus what is not.
		rate = (
			document.source_exchange_rate
			if document.payment_type == "Receive"
			else document.target_exchange_rate
		)
		return _decimal(
			Decimal(str(document.base_total_allocated_amount or 0))
			+ Decimal(str(document.unallocated_amount or 0)) * Decimal(str(rate or 1))
		)
	return None


def facts(document, account_numbers: dict[str, str], notes: list[str]) -> VoucherFacts:
	doctype = document.doctype
	party_type = party = party_name = text = ""
	due_date = None
	net = tax = None
	if doctype == "Sales Invoice":
		party_type, party, party_name = "Customer", document.customer, document.customer_name
		path = stored_pdf(document)
		files = (path,) if path else ()
		if not path:
			notes.append(f"Sales Invoice {document.name}: no stored PDF in the field {STORED_PDF_FIELD}")
	elif doctype == "Purchase Invoice":
		party_type, party, party_name = "Supplier", document.supplier, document.supplier_name
		files = attached_files(doctype, document.name)
	else:
		files = attached_files(doctype, document.name)
		if doctype == "Payment Entry":
			party_type, party, party_name = (
				document.party_type or "",
				document.party or "",
				document.party_name or "",
			)
			text = document.get("remarks") if not party_name else ""
		else:
			text = document.get("user_remark") or document.get("title") or ""
	if doctype in INVOICES:
		net, tax = _decimal(document.base_net_total), _decimal(document.base_total_taxes_and_charges)
		due_date = getdate(document.due_date) if document.get("due_date") else None
	return VoucherFacts(
		doctype=doctype,
		name=document.name,
		posting_date=getdate(document.posting_date),
		entries=_entries(doctype, document.name, account_numbers),
		party_type=party_type,
		party=party,
		party_name=party_name,
		bill_no=document.get("bill_no") or "",
		gross_amount=_gross(document),
		net_amount=net,
		tax_amount=tax,
		due_date=due_date,
		text=text or "",
		files=files,
	)


def _handed_over_and_cancelled(company: str, ids: Mapping | None) -> list[str]:
	"""The vouchers of a state of document ids that were cancelled since they were handed over."""
	problems = []
	if not ids:
		return problems
	kinds = {"outgoing_invoice": ("Sales Invoice",), "incoming_invoice": ("Purchase Invoice",)}
	for key in sorted(ids.get("documents", {})):
		kind, _, number = key.partition("|")
		for doctype in kinds.get(kind, ("Journal Entry", "Payment Entry")):
			if frappe.db.get_value(doctype, {"name": number, "company": company}, "docstatus") == 2:
				problems.append(
					f"{doctype} {number}: was handed over and is cancelled since; a cancellation after a hand-over "
					"needs a later entry, which the proposed data model is to record, so it is not guessed here"
				)
	return problems


def read(
	company: str,
	date_from,
	date_to,
	settings: Mapping,
	document_ids: Mapping | None = None,
) -> ReadResult:
	"""The input of the hand-over of a company for a period, with notes; HandoverRefused with every problem."""
	date_from, date_to = getdate(date_from), getdate(date_to)
	chosen = company_settings.read(settings)
	problems: list[str] = []
	notes: list[str] = []
	currency = frappe.db.get_value("Company", company, "default_currency")
	if currency != "EUR":
		raise HandoverRefused([f"company {company}: its currency is {currency!r}; only EUR is handed over"])
	from erpnext.accounts.utils import get_fiscal_year

	fiscal_year_start = getdate(get_fiscal_year(date_from, company=company)[1])

	vouchers = frappe.get_all(
		"GL Entry",
		filters={"company": company, "is_cancelled": 0, "posting_date": ["between", [date_from, date_to]]},
		fields=["voucher_type", "voucher_no"],
		distinct=True,
		order_by="voucher_type asc, voucher_no asc",
	)
	account_numbers = dict(
		frappe.get_all(
			"Account", filters={"company": company}, fields=["name", "account_number"], as_list=True
		)
	)
	found: list[VoucherFacts] = []
	for row in vouchers:
		where = f"{row.voucher_type} {row.voucher_no}"
		if row.voucher_type not in DOCTYPES:
			problems.append(
				f"{where}: has ledger entries in the period, but vouchers of this type are not handed over"
			)
			continue
		document = frappe.get_doc(row.voucher_type, row.voucher_no)
		if document.docstatus != 1:
			problems.append(
				f"{where}: is cancelled, but its entries stay in the ledger (immutable ledger); a cancellation "
				"needs the proposed data model, so it is not guessed here"
			)
			continue
		found.append(facts(document, account_numbers, notes))
	for doctype in DOCTYPES:
		for name in frappe.get_all(
			doctype,
			filters={"company": company, "docstatus": 2, "posting_date": ["between", [date_from, date_to]]},
			pluck="name",
			order_by="name asc",
		):
			notes.append(f"{doctype} {name}: cancelled with its reversal in the ledger; not handed over")
	problems += _handed_over_and_cancelled(company, document_ids)
	try:
		data = handover_input(company, fiscal_year_start, date_from, date_to, chosen, found, notes)
	except HandoverRefused as exc:
		problems += exc.problems
	if problems:
		raise HandoverRefused(problems)
	return ReadResult(data, notes)


def build(
	company: str,
	date_from,
	date_to,
	settings: Mapping,
	document_ids: Mapping | None = None,
	created_at=None,
) -> handover.Handover:
	"""The hand-over itself: the package and the batch, or for a data set on the new store version the batch without
	links next to the plain files named by invoice number. The caller keeps the new state of the document ids
	(Handover.document_ids, None for the new store version) once the files are delivered."""
	result = read(company, date_from, date_to, settings, document_ids)
	period = model.load(result.data)
	period.warnings.extend(result.notes)
	ids = DocumentIds.from_state(document_ids, period.company.client, period.purpose)
	return handover.build_package(period, ids, created_at=created_at)
