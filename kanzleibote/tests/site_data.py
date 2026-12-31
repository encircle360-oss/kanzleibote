"""Invented data for the tests on a site: a company with ERPNext's standard chart of accounts and numbered accounts as
an SKR03 chart has them, customers and suppliers named by their debtor and creditor numbers, an item, price lists and
the fiscal year 2026; and helpers that submit the vouchers a hand-over reads. Every name is looked up before it is
made, so a second run finds it; `make` commits, because the data stands under every test class."""

from contextlib import contextmanager

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import getdate
from frappe.utils.nestedset import get_root_of

from kanzleibote.tests.pdfs import minimal_pdf

COMPANY = "Kanzleibote Muster GmbH"
# A second company with the same chart, numbers, parties and bill numbers, which a hand-over of the first never reads.
SECOND_COMPANY = "Kanzleibote Zweite GmbH"
SECOND_ABBR = "KBZ"
ABBR = "KBM"
CUSTOMER = "10001"
CUSTOMER_NAME = "Muster Kunde AG"
SUPPLIER = "70001"
SUPPLIER_NAME = "Muster Lieferant GmbH"
ITEM = "KANZLEIBOTE-LEISTUNG"
SELLING = "Kanzleibote Verkauf"
BUYING = "Kanzleibote Einkauf"
# Account name, number, parent group of the standard chart, root type, account type. The names carry a prefix, since
# the German setup of ERPNext makes tax accounts of its own, without numbers, under names such as "Umsatzsteuer 19 %".
ACCOUNTS = (
	("KB Erlöse 19 %", "8401", "Direct Income", "Income", "Income Account"),
	("KB Erlöse 7 %", "8300", "Direct Income", "Income", "Income Account"),
	("KB Erlöse 19 % Automatik", "8400", "Direct Income", "Income", "Income Account"),
	("KB Gewährte Skonti", "8730", "Direct Income", "Income", "Income Account"),
	("KB Umsatzsteuer 19 %", "1776", "Duties and Taxes", "Liability", "Tax"),
	("KB Umsatzsteuer 7 %", "1771", "Duties and Taxes", "Liability", "Tax"),
	("KB Umsatzsteuer 13b", "1787", "Duties and Taxes", "Liability", "Tax"),
	("KB Vorsteuer 19 %", "1576", "Duties and Taxes", "Liability", "Tax"),
	("KB Vorsteuer 13b", "1577", "Duties and Taxes", "Liability", "Tax"),
	("KB Bürobedarf", "4930", "Indirect Expenses", "Expense", "Expense Account"),
	("KB Nebenkosten des Geldverkehrs", "4970", "Indirect Expenses", "Expense", "Expense Account"),
	("KB Bank", "1200", "Bank Accounts", "Asset", "Bank"),
	("KB Kasse", "1000", "Cash In Hand", "Asset", "Cash"),
	("KB Erhaltene Anzahlungen", "1710", "Current Liabilities", "Liability", "Receivable"),
	("KB Verbindlichkeiten aus Lohn und Gehalt", "1740", "Current Liabilities", "Liability", "Payable"),
	("KB Verbindlichkeiten Lohnsteuer", "1741", "Duties and Taxes", "Liability", ""),
	("KB Verbindlichkeiten soziale Sicherheit", "1742", "Current Liabilities", "Liability", ""),
	("KB Geldtransit", "1360", "Current Assets", "Asset", ""),
	("KB Gehälter", "4120", "Indirect Expenses", "Expense", "Expense Account"),
	("KB Gesetzliche soziale Aufwendungen", "4130", "Indirect Expenses", "Expense", "Expense Account"),
	("KB Saldenvorträge", "9000", "Current Assets", "Asset", "Temporary"),
)
SETTINGS = {
	"adviser_number": 1001,
	"client_number": 1,
	"account_length": 4,
	"chart": "SKR03",
	"automatic_accounts": ["8400"],
	"tax_accounts": ["1571", "1576", "1577", "1771", "1776", "1787"],
	"reverse_charge_pairs": {"1577": "1787"},
}
PDF = minimal_pdf("An invented supplier invoice")


class SiteTestCase(IntegrationTestCase):
	"""Each test leaves the site as it found it: Frappe rolls back only at the end of the class, so what a test makes
	is rolled back when it ends. A hand-over needs the immutable ledger, so each test runs with it on."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)
		frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", 1)


def released(*documents) -> dict[str, str]:
	"""The release of vouchers without a document image, as a caller gives it."""
	return {f"{document.doctype} {document.name}": "Beispiel ohne Beleg" for document in documents}


# The company the helpers book in; use_company switches it for a block.
ACTIVE = {"company": COMPANY}


@contextmanager
def use_company(company: str):
	before = ACTIVE["company"]
	ACTIVE["company"] = company
	try:
		yield
	finally:
		ACTIVE["company"] = before


def account(number: str) -> str:
	return frappe.db.get_value("Account", {"account_number": number, "company": ACTIVE["company"]}, "name")


def cost_center() -> str:
	return frappe.get_cached_value("Company", ACTIVE["company"], "cost_center")


def unnumbered_cash() -> str:
	"""The cash account of the standard chart, which has no account number."""
	return frappe.db.get_value(
		"Account",
		{
			"company": ACTIVE["company"],
			"account_type": "Cash",
			"is_group": 0,
			"account_number": ["is", "not set"],
		},
		"name",
	)


def leaf(doctype: str) -> str:
	found = frappe.db.get_value(doctype, {"is_group": 0}, "name", order_by="name")
	if found:
		return found
	field = frappe.scrub(doctype)
	return (
		frappe.get_doc(
			{"doctype": doctype, f"{field}_name": "Kanzleibote", f"parent_{field}": get_root_of(doctype)}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make() -> None:
	"""Everything the tests of the site stand on; committed."""
	from erpnext.setup.setup_wizard.operations.install_fixtures import install
	from frappe.desk.page.setup_wizard.install_fixtures import update_genders

	if not frappe.db.exists("Item Group", {"is_group": 0}):
		update_genders()
		install("Germany")
	for company, abbr in ((COMPANY, ABBR), (SECOND_COMPANY, SECOND_ABBR)):
		if not frappe.db.exists("Company", company):
			frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": company,
					"abbr": abbr,
					"default_currency": "EUR",
					"country": "Germany",
					"create_chart_of_accounts_based_on": "Standard Template",
					"chart_of_accounts": "Standard",
				}
			).insert(ignore_permissions=True)
	# 2026 for the vouchers of the tests, and the current year for the reversals of cancellations, which the
	# immutable ledger books on the day of the cancellation.
	for year in sorted({2026, getdate().year}):
		if not frappe.db.exists("Fiscal Year", {"year_start_date": f"{year}-01-01"}):
			frappe.get_doc(
				{
					"doctype": "Fiscal Year",
					"year": f"Kanzleibote {year}",
					"year_start_date": f"{year}-01-01",
					"year_end_date": f"{year}-12-31",
				}
			).insert(ignore_permissions=True)
	for company in (COMPANY, SECOND_COMPANY):
		for name, number, parent, root_type, account_type in ACCOUNTS:
			if frappe.db.exists("Account", {"account_number": number, "company": company}):
				continue
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": name,
					"account_number": number,
					"parent_account": frappe.db.get_value(
						"Account", {"account_name": parent, "company": company, "is_group": 1}, "name"
					),
					"company": company,
					"root_type": root_type,
					"account_type": account_type,
				}
			).insert(ignore_permissions=True)
	for doctype, number, name in (
		("Customer", CUSTOMER, CUSTOMER_NAME),
		("Supplier", SUPPLIER, SUPPLIER_NAME),
		("Supplier", "Muster Ohne Nummer", "Muster Ohne Nummer"),
	):
		if frappe.db.exists(doctype, number):
			continue
		values = {"doctype": doctype, frappe.scrub(doctype) + "_name": name}
		if doctype == "Customer":
			values |= {"customer_group": leaf("Customer Group"), "territory": leaf("Territory")}
		else:
			values |= {"supplier_group": leaf("Supplier Group")}
		frappe.get_doc(values).insert(ignore_permissions=True, set_name=number)
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_group": leaf("Item Group"),
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)
	for name, selling in ((SELLING, 1), (BUYING, 0)):
		if not frappe.db.exists("Price List", name):
			frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": name,
					"currency": "EUR",
					"selling": selling,
					"buying": 1 - selling,
					"enabled": 1,
				}
			).insert(ignore_permissions=True)
	for company, client_number in ((COMPANY, 1), (SECOND_COMPANY, 2)):
		tax_adviser_settings(company, client_number)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the data stands under every test class


TAX_ACCOUNTS = ("1576", "1577", "1771", "1776", "1787")


def tax_adviser_settings(company: str = COMPANY, client_number: int = 1):
	"""The Tax Adviser Settings of a company with the numbers of SETTINGS, its accounts linked by number."""
	if frappe.db.exists("Tax Adviser Settings", company):
		return frappe.get_doc("Tax Adviser Settings", company)
	with use_company(company):
		return frappe.get_doc(
			{
				"doctype": "Tax Adviser Settings",
				"company": company,
				"adviser_number": 1001,
				"client_number": client_number,
				"account_length": 4,
				"chart": "SKR03",
				"tax_accounts": [{"account": account(number)} for number in TAX_ACCOUNTS],
				"automatic_accounts": [{"account": account("8400")}],
				"reverse_charge_pairs": [
					{"input_tax_account": account("1577"), "output_tax_account": account("1787")}
				],
			}
		).insert(ignore_permissions=True)


def make_user(email: str, roles: list[str], companies: list[str] = ()) -> str:
	"""A desk user with the roles, limited by User Permission to the companies given."""
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Kanzleibote",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
	for company in companies:
		frappe.get_doc(
			{"doctype": "User Permission", "user": email, "allow": "Company", "for_value": company}
		).insert(ignore_permissions=True)
	return email


@contextmanager
def as_user(email: str):
	before = frappe.session.user
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user(before)


def _item(rate, account_field: str, number: str, qty: float = 1, **values) -> dict:
	return {
		"item_code": ITEM,
		"qty": qty,
		"rate": rate,
		"uom": "Nos",
		"conversion_factor": 1,
		account_field: account(number),
		"cost_center": cost_center(),
		**values,
	}


def _tax(number: str, rate=0, amount=None, deduct: bool = False) -> dict:
	row = {
		"charge_type": "On Net Total" if amount is None else "Actual",
		"account_head": account(number),
		"description": f"Steuer {number}",
		"cost_center": cost_center(),
		"rate": rate,
	}
	if amount is not None:
		row["tax_amount"] = amount
	if deduct:
		row |= {"category": "Total", "add_deduct_tax": "Deduct"}
	return row


def sales_invoice(posting_date: str, items: list[dict], taxes: list[dict], submit: bool = True, **values):
	document = frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"company": ACTIVE["company"],
			"customer": CUSTOMER,
			"posting_date": posting_date,
			"set_posting_time": 1,
			"due_date": posting_date,
			"currency": "EUR",
			"conversion_rate": 1,
			"selling_price_list": SELLING,
			"price_list_currency": "EUR",
			"plc_conversion_rate": 1,
			"disable_rounded_total": 1,
			"debit_to": frappe.get_cached_value("Company", ACTIVE["company"], "default_receivable_account"),
			"items": items,
			"taxes": taxes,
			**values,
		}
	).insert(ignore_permissions=True)
	if submit:
		document.submit()
	return document


def simple_sales_invoice(posting_date: str, **values):
	return sales_invoice(
		posting_date, [_item(100, "income_account", "8401")], [_tax("1776", rate=19)], **values
	)


def purchase_invoice(
	posting_date: str, taxes: list[dict], supplier: str = SUPPLIER, submit: bool = True, **values
):
	document = frappe.get_doc(
		{
			"doctype": "Purchase Invoice",
			"company": ACTIVE["company"],
			"supplier": supplier,
			"posting_date": posting_date,
			"set_posting_time": 1,
			"bill_date": posting_date,
			"due_date": posting_date,
			"currency": "EUR",
			"conversion_rate": 1,
			"buying_price_list": BUYING,
			"price_list_currency": "EUR",
			"plc_conversion_rate": 1,
			"disable_rounded_total": 1,
			"credit_to": frappe.get_cached_value("Company", ACTIVE["company"], "default_payable_account"),
			"items": [_item(100, "expense_account", "4930")],
			"taxes": taxes,
			**values,
		}
	).insert(ignore_permissions=True)
	if submit:
		document.submit()
	return document


def attach(document, file_name: str, content: bytes = PDF):
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"content": content,
			"is_private": 1,
			"attached_to_doctype": document.doctype,
			"attached_to_name": document.name,
		}
	).insert(ignore_permissions=True)


def employee(first_name: str) -> str:
	"""An employee of the active company, invented."""
	found = frappe.db.get_value("Employee", {"first_name": first_name, "company": ACTIVE["company"]})
	if found:
		return found
	return (
		frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": first_name,
				"last_name": "Muster",
				"gender": frappe.get_all("Gender", pluck="name", limit=1)[0],
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2020-01-01",
				"company": ACTIVE["company"],
				"status": "Active",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def journal_entry(posting_date: str, lines: list[tuple[str, float, float]], **values):
	"""Lines of (account, debit, credit)."""
	document = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"company": ACTIVE["company"],
			"posting_date": posting_date,
			"voucher_type": "Journal Entry",
			"user_remark": "Umbuchung Beispiel",
			"accounts": [
				{
					"account": name,
					"debit_in_account_currency": debit,
					"credit_in_account_currency": credit,
					"cost_center": cost_center(),
				}
				for name, debit, credit in lines
			],
			**values,
		}
	).insert(ignore_permissions=True)
	document.submit()
	return document


def payment_with_discount(invoice, posting_date: str, received: float, deductions: list[tuple[str, float]]):
	"""A payment of the invoice that receives less than its total; the rest is booked as deductions."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	payment = get_payment_entry("Sales Invoice", invoice.name, bank_account=account("1200"))
	payment.posting_date = posting_date
	payment.reference_no = "KB-ZAHLUNG-1"
	payment.reference_date = posting_date
	payment.paid_amount = payment.received_amount = received
	for number, amount in deductions:
		payment.append(
			"deductions", {"account": account(number), "cost_center": cost_center(), "amount": amount}
		)
	payment.insert(ignore_permissions=True)
	payment.submit()
	return payment


def payment_of(invoices: list, posting_date: str, allocations: list[float], received: float):
	"""One payment of several invoices (or an invoice and a credit note), each with its allocated amount."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	payment = get_payment_entry("Sales Invoice", invoices[0].name, bank_account=account("1200"))
	payment.posting_date = posting_date
	payment.reference_no = "KB-ZAHLUNG-2"
	payment.reference_date = posting_date
	payment.references = []
	for invoice, allocated in zip(invoices, allocations, strict=True):
		payment.append(
			"references",
			{
				"reference_doctype": "Sales Invoice",
				"reference_name": invoice.name,
				"total_amount": invoice.grand_total,
				"outstanding_amount": invoice.grand_total,
				"allocated_amount": allocated,
			},
		)
	payment.paid_amount = payment.received_amount = received
	payment.insert(ignore_permissions=True)
	payment.submit()
	return payment


def advance_received(posting_date: str, amount: float):
	"""A payment from the customer without invoice, booked on the separate account for advances received."""
	document = frappe.get_doc(
		{
			"doctype": "Payment Entry",
			"payment_type": "Receive",
			"company": ACTIVE["company"],
			"posting_date": posting_date,
			"party_type": "Customer",
			"party": CUSTOMER,
			"paid_from": account("1710"),
			"paid_to": account("1200"),
			"paid_from_account_currency": "EUR",
			"paid_to_account_currency": "EUR",
			"paid_amount": amount,
			"received_amount": amount,
			"source_exchange_rate": 1,
			"target_exchange_rate": 1,
			"reference_no": "KB-ANZAHLUNG-1",
			"reference_date": posting_date,
		}
	).insert(ignore_permissions=True)
	document.submit()
	return document
