"""Invented data for the tests on a site: a company with ERPNext's standard chart of accounts and numbered accounts as
an SKR03 chart has them, customers and suppliers named by their debtor and creditor numbers, an item, price lists and
the fiscal year 2026; and helpers that submit the vouchers a hand-over reads. Every name is looked up before it is
made, so a second run finds it; `make` commits, because the data stands under every test class."""

from contextlib import contextmanager

import frappe
from frappe.tests import IntegrationTestCase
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
)
SETTINGS = {
	"adviser_number": 1001,
	"client_number": 1,
	"account_length": 4,
	"chart": "SKR03",
	"automatic_accounts": ["8400"],
	"tax_accounts": ["1571", "1576", "1577", "1771", "1776", "1787"],
}
PDF = minimal_pdf("An invented supplier invoice")


class SiteTestCase(IntegrationTestCase):
	"""Each test leaves the site as it found it: Frappe rolls back only at the end of the class, so what a test makes
	is rolled back when it ends."""

	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.db.rollback)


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
	if not frappe.db.exists("Fiscal Year", {"year_start_date": "2026-01-01"}):
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": "Kanzleibote 2026",
				"year_start_date": "2026-01-01",
				"year_end_date": "2026-12-31",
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
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the data stands under every test class


def _item(rate, account_field: str, number: str, qty: float = 1) -> dict:
	return {
		"item_code": ITEM,
		"qty": qty,
		"rate": rate,
		"uom": "Nos",
		"conversion_factor": 1,
		account_field: account(number),
		"cost_center": cost_center(),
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


def purchase_invoice(posting_date: str, taxes: list[dict], supplier: str = SUPPLIER, **values):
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


def journal_entry(posting_date: str, lines: list[tuple[str, float, float]]):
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
