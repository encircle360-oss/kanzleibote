"""The read side on a site with ERPNext: each kind of voucher becomes the rows the rule promises (docs/en/erpnext.md),
the batch balances per voucher, and what cannot be handed over without guessing is refused with its reason. Each test
books in a month of its own, so that the period it reads holds only its own vouchers."""

import csv
import io
import zipfile
from datetime import datetime

import frappe
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import reading
from kanzleibote.tests import site_data
from kanzleibote.tests.site_data import SETTINGS, SiteTestCase, account


def setUpModule():
	site_data.make()


def month(number: int) -> tuple[str, str]:
	first = f"2026-{number:02d}-01"
	return first, str(frappe.utils.get_last_day(first))


def rows_of(data: dict) -> list[tuple[str, str, str, str, str]]:
	return [
		(b["amount"], b["side"], b["account"], b["contra_account"], b["tax_key"]) for b in data["bookings"]
	]


class InvoicesTest(SiteTestCase):
	def test_a_simple_sales_invoice(self):
		first, last = month(1)
		invoice = site_data.simple_sales_invoice("2026-01-05")
		result = reading.read(site_data.COMPANY, first, last, SETTINGS)
		self.assertEqual(
			rows_of(result.data), [("100.00", "H", "8401", "10001", ""), ("19.00", "H", "1776", "10001", "")]
		)
		(voucher,) = result.data["vouchers"]
		self.assertEqual(
			(voucher["kind"], voucher["number"], voucher["partner_account"], voucher["gross_amount"]),
			("outgoing_invoice", invoice.name, "10001", "119.00"),
		)
		self.assertEqual(result.data["company"]["fiscal_year_start"], "2026-01-01")
		self.assertEqual({b["document_number"] for b in result.data["bookings"]}, {invoice.name})
		self.assertEqual({b["text"] for b in result.data["bookings"]}, {site_data.CUSTOMER_NAME})
		self.assertIn(f"Sales Invoice {invoice.name}: no stored PDF in the field invoice_pdf", result.notes)

	def test_a_split_sales_invoice_with_two_incomes_and_two_tax_rates(self):
		first, last = month(2)
		site_data.sales_invoice(
			"2026-02-05",
			[site_data._item(100, "income_account", "8401"), site_data._item(50, "income_account", "8300")],
			[site_data._tax("1776", amount=19), site_data._tax("1771", amount=3.5)],
		)
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(
			sorted(rows_of(data)),
			sorted(
				[
					("100.00", "H", "8401", "10001", ""),
					("50.00", "H", "8300", "10001", ""),
					("19.00", "H", "1776", "10001", ""),
					("3.50", "H", "1771", "10001", ""),
				]
			),
		)
		self.assertEqual(data["vouchers"][0]["gross_amount"], "172.50")

	def test_a_sales_credit_note(self):
		first, last = month(3)
		invoice = site_data.simple_sales_invoice("2026-03-02")
		site_data.sales_invoice(
			"2026-03-09",
			[site_data._item(100, "income_account", "8401", qty=-1)],
			[site_data._tax("1776", rate=19)],
			is_return=1,
			return_against=invoice.name,
		)
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		credit_note = data["vouchers"][1]
		self.assertEqual(credit_note["gross_amount"], "-119.00")
		self.assertEqual(
			rows_of(data)[2:],
			[("100.00", "S", "8401", "10001", ""), ("19.00", "S", "1776", "10001", "")],
		)

	def test_a_purchase_invoice_with_its_attachment(self):
		first, last = month(4)
		invoice = site_data.purchase_invoice(
			"2026-04-07", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
		)
		attached = site_data.attach(invoice, "RE-2026-0815.pdf")
		result = reading.read(site_data.COMPANY, first, last, SETTINGS)
		self.assertEqual(
			rows_of(result.data), [("100.00", "S", "4930", "70001", ""), ("19.00", "S", "1576", "70001", "")]
		)
		(voucher,) = result.data["vouchers"]
		self.assertEqual(voucher["file"], attached.get_full_path())
		self.assertEqual((voucher["kind"], voucher["gross_amount"]), ("incoming_invoice", "119.00"))
		self.assertEqual({b["document_number"] for b in result.data["bookings"]}, {"RE-2026-0815"})

		built = reading.build(site_data.COMPANY, first, last, SETTINGS, created_at=datetime(2026, 5, 2, 9))
		names = built.names()
		self.assertEqual(names, ["package-2026-04.zip", "EXTF_Buchungsstapel_2026-04.csv"])
		package = zipfile.ZipFile(io.BytesIO(built.files[0].data()))
		self.assertEqual(len(package.namelist()), 2)
		batch = list(
			csv.reader(io.StringIO(built.files[1].data().decode("cp1252"), newline=""), delimiter=";")
		)
		document_id = next(iter(built.document_ids.documents.values()))["guid"]
		self.assertEqual({row[19] for row in batch[2:]}, {f'BEDI "{document_id}"'})

		unlinked = reading.build(
			site_data.COMPANY,
			first,
			last,
			{**SETTINGS, "store_version": "new"},
			created_at=datetime(2026, 5, 2, 9),
		)
		self.assertIsNone(unlinked.document_ids)
		self.assertEqual(unlinked.names(), ["RE-2026-0815.pdf", "EXTF_Buchungsstapel_2026-04.csv"])
		rows = list(
			csv.reader(io.StringIO(unlinked.files[1].data().decode("cp1252"), newline=""), delimiter=";")
		)
		self.assertEqual({(row[10], row[19]) for row in rows[2:]}, {("RE-2026-0815", "")})

	def test_a_reverse_charge_purchase(self):
		first, last = month(5)
		site_data.purchase_invoice(
			"2026-05-04", [site_data._tax("1577", rate=19), site_data._tax("1787", rate=19, deduct=True)]
		)
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(
			rows_of(data), [("100.00", "S", "4930", "70001", ""), ("19.00", "S", "1577", "1787", "")]
		)
		self.assertEqual(data["vouchers"][0]["gross_amount"], "100.00")

	def test_the_stored_pdf_of_a_sales_invoice(self):
		invoice = site_data.simple_sales_invoice("2026-01-20")
		self.assertIsNone(reading.stored_pdf(invoice))
		stored = site_data.attach(invoice, "invoice.pdf")
		invoice.invoice_pdf = stored.file_url
		self.assertEqual(reading.stored_pdf(invoice), stored.get_full_path())
		invoice.invoice_pdf = "/private/files/somewhere-else.pdf"
		self.assertIsNone(reading.stored_pdf(invoice))


class PaymentsAndJournalsTest(SiteTestCase):
	def test_a_payment_with_an_early_payment_discount_and_tax_correction(self):
		first, last = month(6)
		invoice = site_data.simple_sales_invoice("2026-06-01")
		site_data.payment_with_discount(invoice, "2026-06-08", 116.62, [("8730", 2.00), ("1776", 0.38)])
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		payment = (
			data["vouchers"][1] if data["vouchers"][0]["kind"] == "outgoing_invoice" else data["vouchers"][0]
		)
		self.assertEqual(
			(payment["kind"], payment["partner_account"], payment["gross_amount"]),
			("other", "10001", "119.00"),
		)
		payment_rows = [
			row
			for row, b in zip(rows_of(data), data["bookings"], strict=True)
			if b["voucher"] == payment["id"]
		]
		self.assertEqual(
			payment_rows,
			[
				("116.62", "S", "1200", "10001", ""),
				("2.00", "S", "8730", "10001", ""),
				("0.38", "S", "1776", "10001", ""),
			],
		)

	def test_a_journal_entry_with_several_debit_and_credit_lines(self):
		first, last = month(7)
		site_data.journal_entry(
			"2026-07-10",
			[
				(account("4930"), 50, 0),
				(account("4970"), 70, 0),
				(account("1200"), 0, 100),
				(account("1000"), 0, 20),
			],
		)
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(
			rows_of(data),
			[
				("20.00", "S", "4930", "1000", ""),
				("30.00", "S", "4930", "1200", ""),
				("70.00", "S", "4970", "1200", ""),
			],
		)
		(voucher,) = data["vouchers"]
		self.assertEqual((voucher["gross_amount"], voucher["designation"]), ("120.00", "Umbuchung Beispiel"))

	def test_a_journal_entry_with_one_line_on_each_side(self):
		first, last = month(8)
		site_data.journal_entry("2026-08-31", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)])
		data = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(rows_of(data), [("12.50", "S", "4970", "1200", "")])


class RefusalsTest(SiteTestCase):
	def test_an_account_without_number_is_refused(self):
		first, last = month(9)
		entry = site_data.journal_entry(
			"2026-09-15", [(account("4970"), 5, 0), (site_data.unnumbered_cash(), 0, 5)]
		)
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, first, last, SETTINGS)
		problem = refused.exception.problems[0]
		self.assertTrue(problem.startswith(f"Journal Entry {entry.name}: entry "))
		self.assertIn("has no account number", problem)

	def test_a_supplier_whose_name_is_no_creditor_number_is_refused(self):
		first, last = month(10)
		site_data.purchase_invoice(
			"2026-10-05", [site_data._tax("1576", rate=19)], supplier="Muster Ohne Nummer"
		)
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn("is no debtor or creditor number", refused.exception.problems[0])

	def test_an_automatic_account_is_refused_unless_key_40_is_allowed(self):
		first, last = month(11)
		site_data.sales_invoice(
			"2026-11-03", [site_data._item(100, "income_account", "8400")], [site_data._tax("1776", rate=19)]
		)
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn("8400 are automatic accounts", refused.exception.problems[0])
		data = reading.read(
			site_data.COMPANY, first, last, {**SETTINGS, "automatic_accounts_mode": "key_40"}
		).data
		self.assertEqual(
			rows_of(data), [("100.00", "H", "8400", "10001", "40"), ("19.00", "H", "1776", "10001", "")]
		)

	def test_a_cancellation_within_the_period_and_after_a_hand_over(self):
		first, last = month(12)
		invoice = site_data.simple_sales_invoice("2026-12-01")
		state = {
			"format": "kanzleibote-document-ids/1",
			"client": "1001/1",
			"purpose": "real",
			"documents": {f"outgoing_invoice|{invoice.name}": {"guid": "X", "sha256": [], "issued": "x"}},
		}
		invoice.reload()
		invoice.cancel()
		immutable = frappe.db.get_single_value("Accounts Settings", "enable_immutable_ledger")
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, first, last, SETTINGS, state)
		self.assertIn("was handed over and is cancelled since", "\n".join(refused.exception.problems))
		if immutable:
			with self.assertRaises(HandoverRefused) as refused:
				reading.read(site_data.COMPANY, first, last, SETTINGS)
			self.assertIn("immutable ledger", refused.exception.problems[0])
		else:
			result = reading.read(site_data.COMPANY, first, last, SETTINGS)
			self.assertEqual(result.data["vouchers"], [])
			self.assertIn(
				f"Sales Invoice {invoice.name}: cancelled with its reversal in the ledger; not handed over",
				result.notes,
			)

	def test_a_company_in_another_currency_is_refused(self):
		currency = frappe.db.get_value("Company", site_data.COMPANY, "default_currency")
		frappe.db.set_value("Company", site_data.COMPANY, "default_currency", "USD", update_modified=False)
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, *month(1), SETTINGS)
		self.assertIn("only EUR", refused.exception.problems[0])
		frappe.db.set_value("Company", site_data.COMPANY, "default_currency", currency, update_modified=False)

	def test_wrong_settings_are_refused_before_anything_is_read(self):
		with self.assertRaises(HandoverRefused) as refused:
			reading.read(site_data.COMPANY, *month(1), {**SETTINGS, "account_length": 3})
		self.assertIn("'account_length'", refused.exception.problems[0])


class CompaniesTest(SiteTestCase):
	def test_two_companies_with_the_same_numbers_are_never_mixed(self):
		first, last = month(4)
		own = (
			site_data.simple_sales_invoice("2026-04-02"),
			site_data.purchase_invoice(
				"2026-04-03", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
			),
			site_data.journal_entry("2026-04-04", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)]),
		)
		with site_data.use_company(site_data.SECOND_COMPANY):
			other = (
				site_data.sales_invoice(
					"2026-04-02",
					[site_data._item(200, "income_account", "8401")],
					[site_data._tax("1776", rate=19)],
				),
				site_data.purchase_invoice(
					"2026-04-03", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
				),
				site_data.journal_entry("2026-04-04", [(account("4970"), 25, 0), (account("1200"), 0, 25)]),
			)
		second_settings = {**SETTINGS, "client_number": 2}
		one = reading.read(site_data.COMPANY, first, last, SETTINGS).data
		two = reading.read(site_data.SECOND_COMPANY, first, last, second_settings).data
		self.assertEqual({v["number"] for v in one["vouchers"]}, {document.name for document in own})
		self.assertEqual({v["number"] for v in two["vouchers"]}, {document.name for document in other})
		self.assertEqual(
			sorted(v["gross_amount"] for v in one["vouchers"]), sorted(["119.00", "119.00", "12.50"])
		)
		self.assertEqual(
			sorted(v["gross_amount"] for v in two["vouchers"]), sorted(["238.00", "119.00", "25.00"])
		)
		for data, company in ((one, site_data.COMPANY), (two, site_data.SECOND_COMPANY)):
			self.assertEqual(data["company"]["name"], company)
			bills = [b for b in data["bookings"] if b["document_number"] == "RE-2026-0815"]
			self.assertEqual({b["contra_account"] for b in bills}, {"70001"})
		self.assertEqual(one["company"]["client_number"], 1)
		self.assertEqual(two["company"]["client_number"], 2)

		built_one = reading.build(
			site_data.COMPANY, first, last, SETTINGS, created_at=datetime(2026, 5, 2, 9)
		)
		built_two = reading.build(
			site_data.SECOND_COMPANY, first, last, second_settings, created_at=datetime(2026, 5, 2, 9)
		)
		self.assertEqual((built_one.document_ids.client, built_two.document_ids.client), ("1001/1", "1001/2"))
		with self.assertRaises(HandoverRefused) as refused:
			reading.build(
				site_data.SECOND_COMPANY, first, last, second_settings, built_one.document_ids.to_state()
			)
		self.assertIn("belongs to client '1001/1'", refused.exception.problems[0])
