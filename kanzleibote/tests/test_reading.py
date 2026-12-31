"""The read side on a site with ERPNext: each kind of voucher becomes the rows the rule promises (docs/en/erpnext.md),
compared with rows written by hand; the batch balances per voucher, and what cannot be handed over without guessing is
refused per voucher with its reason. Each test books in a month, or a few days, of its own, so that the period it reads
holds only its own vouchers."""

import csv
import io
import os
import zipfile
from datetime import datetime

import frappe
from frappe.utils import add_days, get_first_day, today
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import reading
from kanzleibote.tests import site_data
from kanzleibote.tests.site_data import SETTINGS, SiteTestCase, account, released


def setUpModule():
	site_data.make()


def nothing_handed_over(vouchers) -> dict:
	return {}


def read(company, first, last, settings, handed_over=nothing_handed_over, **values):
	"""The read side with the records of earlier hand-overs a test gives, none by default."""
	return reading.read(company, first, last, settings, handed_over, **values)


def build(company, first, last, settings, handed_over=nothing_handed_over, state=None, **values):
	"""Read and build with the state of document ids a test gives, none by default."""
	return reading.build(company, first, last, settings, handed_over, lambda sources: state, **values)


def records_of(built) -> dict:
	"""What a hand-over built here handed over, as the app's records of submitted hand-overs give it."""
	return {
		key.removeprefix("source:"): {
			"period": entry["period"],
			"handover": "KBM-TEST",
			"sha256": entry["sha256"],
			"document_id": entry["guid"],
		}
		for key, entry in built.handover.document_ids.vouchers.items()
	}


def month(number: int) -> tuple[str, str]:
	first = f"2026-{number:02d}-01"
	return first, str(frappe.utils.get_last_day(first))


def rows_of(data: dict, voucher: str | None = None) -> list[tuple[str, str, str, str, str]]:
	return [
		(b["amount"], b["side"], b["account"], b["contra_account"], b["tax_key"])
		for b in data["bookings"]
		if voucher is None or b["voucher"] == voucher
	]


def batch_rows(built) -> list[list[str]]:
	batch = next(file for file in built.handover.files if file.name.endswith(".csv"))
	return list(csv.reader(io.StringIO(batch.data().decode("cp1252"), newline=""), delimiter=";"))[2:]


class InvoicesTest(SiteTestCase):
	def test_a_simple_sales_invoice(self):
		first, last = month(1)
		invoice = site_data.simple_sales_invoice("2026-01-05")
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn(f"Sales Invoice {invoice.name}: has no document image", refused.exception.problems[0])
		result = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice))
		self.assertEqual(
			rows_of(result.data), [("100.00", "H", "8401", "10001", ""), ("19.00", "H", "1776", "10001", "")]
		)
		(voucher,) = result.data["vouchers"]
		self.assertEqual(
			(voucher["kind"], voucher["number"], voucher["partner_account"], voucher["gross_amount"]),
			("outgoing_invoice", invoice.name, "10001", "119.00"),
		)
		self.assertEqual(voucher["source"], f"Sales Invoice {invoice.name}")
		self.assertEqual(voucher["document_missing_reason"], "Beispiel ohne Beleg")
		self.assertEqual(result.data["company"]["fiscal_year_start"], "2026-01-01")
		self.assertEqual({b["document_number"] for b in result.data["bookings"]}, {invoice.name})
		self.assertEqual({b["text"] for b in result.data["bookings"]}, {site_data.CUSTOMER_NAME})
		self.assertEqual({b["due_date"] for b in result.data["bookings"]}, {"2026-01-05"})
		self.assertIn(f"Sales Invoice {invoice.name}: no stored PDF in the field invoice_pdf", result.notes)

	def test_a_split_sales_invoice_with_two_incomes_and_two_tax_rates(self):
		first, last = month(2)
		invoice = site_data.sales_invoice(
			"2026-02-05",
			[site_data._item(100, "income_account", "8401"), site_data._item(50, "income_account", "8300")],
			[site_data._tax("1776", amount=19), site_data._tax("1771", amount=3.5)],
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice)).data
		self.assertEqual(
			rows_of(data),
			[
				("50.00", "H", "8300", "10001", ""),
				("100.00", "H", "8401", "10001", ""),
				("3.50", "H", "1771", "10001", ""),
				("19.00", "H", "1776", "10001", ""),
			],
		)
		self.assertEqual(data["vouchers"][0]["gross_amount"], "172.50")

	def test_a_sales_invoice_with_a_discount_account(self):
		"""The discount is booked against the debtor, never against output tax, and the tax row moves all of it."""
		first, last = "2026-02-20", "2026-02-22"
		frappe.db.set_single_value("Selling Settings", "enable_discount_accounting", 1)
		invoice = site_data.sales_invoice(
			"2026-02-21",
			[
				site_data._item(
					950,
					"income_account",
					"8401",
					price_list_rate=1000,
					discount_amount=50,
					discount_account=account("8730"),
				)
			],
			[site_data._tax("1776", rate=19)],
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice)).data
		self.assertEqual(
			rows_of(data),
			[
				("1000.00", "H", "8401", "10001", ""),
				("50.00", "S", "8730", "10001", ""),
				("180.50", "H", "1776", "10001", ""),
			],
		)
		self.assertEqual(data["vouchers"][0]["gross_amount"], "1130.50")

	def test_a_sales_credit_note_settles_its_invoice(self):
		first, last = month(3)
		invoice = site_data.simple_sales_invoice("2026-03-02")
		credit_note = site_data.sales_invoice(
			"2026-03-09",
			[site_data._item(100, "income_account", "8401", qty=-1)],
			[site_data._tax("1776", rate=19)],
			is_return=1,
			return_against=invoice.name,
			update_outstanding_for_self=0,
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice, credit_note)).data
		voucher = f"Sales Invoice {credit_note.name}"
		self.assertEqual(
			rows_of(data, voucher),
			[("100.00", "S", "8401", "10001", ""), ("19.00", "S", "1776", "10001", "")],
		)
		self.assertEqual(data["vouchers"][1]["gross_amount"], "-119.00")
		self.assertEqual(
			{b["document_number"] for b in data["bookings"] if b["voucher"] == voucher}, {invoice.name}
		)

	def test_a_purchase_invoice_with_its_attachment(self):
		first, last = month(4)
		invoice = site_data.purchase_invoice(
			"2026-04-07", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815", bill_date="2026-04-03"
		)
		attached = site_data.attach(invoice, "RE-2026-0815.pdf")
		site_data.attach(invoice, "notiz.txt", b"invented note")
		result = read(site_data.COMPANY, first, last, SETTINGS)
		self.assertEqual(
			rows_of(result.data), [("100.00", "S", "4930", "70001", ""), ("19.00", "S", "1576", "70001", "")]
		)
		(voucher,) = result.data["vouchers"]
		self.assertEqual(voucher["file"], os.path.abspath(attached.get_full_path()))
		self.assertEqual(voucher["attachments"], [])
		self.assertEqual(voucher["document_date"], "2026-04-03")
		self.assertTrue(
			any("'notiz.txt' is of a type the document store does not take" in n for n in result.notes)
		)
		self.assertEqual((voucher["kind"], voucher["gross_amount"]), ("incoming_invoice", "119.00"))
		self.assertEqual({b["document_number"] for b in result.data["bookings"]}, {"RE-2026-0815"})

		built = build(
			site_data.COMPANY, first, last, SETTINGS, created_at=datetime(2026, 5, 2, 9), require_schema=False
		)
		self.assertEqual(built.handover.names(), ["package-2026-04.zip", "EXTF_Buchungsstapel_2026-04.csv"])
		package = zipfile.ZipFile(io.BytesIO(built.handover.files[0].data()))
		self.assertEqual(len(package.namelist()), 2)
		self.assertEqual(built.files, {os.path.abspath(attached.get_full_path()): attached.name})
		self.assertEqual(built.data, result.data)
		self.assertTrue(built.format_version)
		state = built.handover.document_ids.to_state()
		(entry,) = state["vouchers"].values()
		self.assertEqual({row[19] for row in batch_rows(built)}, {f'BEDI "{entry["guid"]}"'})
		self.assertEqual(list(state["vouchers"]), [f"source:Purchase Invoice {invoice.name}"])

		unlinked = build(
			site_data.COMPANY,
			first,
			last,
			{**SETTINGS, "store_version": "new"},
			created_at=datetime(2026, 5, 2, 9),
		)
		self.assertEqual(
			{entry["guid"] for entry in unlinked.handover.document_ids.vouchers.values()}, {None}
		)
		self.assertEqual(unlinked.handover.names(), ["RE-2026-0815.pdf", "EXTF_Buchungsstapel_2026-04.csv"])
		self.assertEqual({(row[10], row[19]) for row in batch_rows(unlinked)}, {("RE-2026-0815", "")})

		# A file attached after the hand-over does not change the voucher: its id stands for the files of then.
		site_data.attach(invoice, "nachtrag.pdf", site_data.minimal_pdf("A later page"))
		again = read(site_data.COMPANY, first, last, SETTINGS, lambda vouchers: records_of(built))
		self.assertEqual(again.data["vouchers"][0]["file"], os.path.abspath(attached.get_full_path()))
		self.assertTrue(any("attached after its first hand-over are left out" in n for n in again.notes))

	def test_a_build_requires_the_vendors_schema_by_default(self):
		first, last = "2026-04-20", "2026-04-22"
		invoice = site_data.purchase_invoice("2026-04-21", [site_data._tax("1576", rate=19)])
		site_data.attach(invoice, "rechnung.pdf")
		before = os.environ.get("KANZLEIBOTE_XSD_DIR")
		os.environ["KANZLEIBOTE_XSD_DIR"] = frappe.get_site_path("private", "kanzleibote-no-schema")
		try:
			with self.assertRaises(HandoverRefused) as refused:
				build(site_data.COMPANY, first, last, SETTINGS)
			self.assertIn("which this build requires", refused.exception.problems[0])
		finally:
			if before is None:
				os.environ.pop("KANZLEIBOTE_XSD_DIR")
			else:
				os.environ["KANZLEIBOTE_XSD_DIR"] = before

	def test_a_reverse_charge_purchase(self):
		first, last = month(5)
		invoice = site_data.purchase_invoice(
			"2026-05-04", [site_data._tax("1577", rate=19), site_data._tax("1787", rate=19, deduct=True)]
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice)).data
		self.assertEqual(
			rows_of(data), [("100.00", "S", "4930", "70001", ""), ("19.00", "S", "1577", "1787", "")]
		)
		self.assertEqual(data["vouchers"][0]["gross_amount"], "100.00")

	def test_a_purchase_invoice_paid_in_cash_at_once(self):
		first, last = "2026-05-20", "2026-05-22"
		invoice = site_data.purchase_invoice(
			"2026-05-21",
			[site_data._tax("1576", rate=19)],
			is_paid=1,
			mode_of_payment="Cash",
			cash_bank_account=account("1000"),
			paid_amount=119,
			base_paid_amount=119,
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice)).data
		self.assertEqual(
			rows_of(data), [("100.00", "S", "4930", "1000", ""), ("19.00", "S", "1576", "1000", "")]
		)
		(voucher,) = data["vouchers"]
		self.assertEqual((voucher["partner_account"], voucher["settled_in_voucher"]), ("70001", True))

	def test_the_stored_pdf_of_a_sales_invoice(self):
		invoice = site_data.simple_sales_invoice("2026-01-20")
		stored = site_data.attach(invoice, "invoice.pdf")
		row = frappe._dict(
			frappe.get_all("Sales Invoice", filters={"name": invoice.name}, fields=["*"])[0],
			invoice_pdf=stored.file_url,
		)
		files = frappe.get_all(
			"File",
			filters={"attached_to_name": invoice.name},
			fields=["name", "file_url", "file_name", "attached_to_name"],
		)
		notes: list[str] = []
		self.assertEqual(
			reading.facts("Sales Invoice", row, (), files, [], notes, False).files,
			(os.path.abspath(stored.get_full_path()),),
		)
		row.invoice_pdf = "/private/files/somewhere-else.pdf"
		self.assertEqual(reading.facts("Sales Invoice", row, (), files, [], notes, False).files, ())
		self.assertEqual(reading._full_path("https://example.invalid/x.pdf"), "")


class PaymentsAndJournalsTest(SiteTestCase):
	def test_a_payment_with_an_early_payment_discount_and_tax_correction(self):
		first, last = month(6)
		invoice = site_data.simple_sales_invoice("2026-06-01")
		payment = site_data.payment_with_discount(
			invoice, "2026-06-08", 116.62, [("8730", 2.00), ("1776", 0.38)]
		)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice)).data
		voucher = f"Payment Entry {payment.name}"
		(found,) = [v for v in data["vouchers"] if v["id"] == voucher]
		self.assertEqual(
			(found["kind"], found["partner_account"], found["gross_amount"]), ("other", "10001", "119.00")
		)
		self.assertEqual(
			rows_of(data, voucher),
			[
				("116.62", "S", "1200", "10001", ""),
				("2.00", "S", "8730", "10001", ""),
				("0.38", "S", "1776", "10001", ""),
			],
		)
		rows = [b for b in data["bookings"] if b["voucher"] == voucher]
		self.assertEqual({b["document_number"] for b in rows}, {invoice.name})
		self.assertEqual({b["text"] for b in rows}, {f"{site_data.CUSTOMER_NAME} {payment.name}"})

	def test_several_invoices_in_one_payment(self):
		first, last = "2026-06-20", "2026-06-24"
		one = site_data.simple_sales_invoice("2026-06-20")
		two = site_data.sales_invoice(
			"2026-06-21", [site_data._item(200, "income_account", "8401")], [site_data._tax("1776", rate=19)]
		)
		payment = site_data.payment_of([one, two], "2026-06-23", [119, 238], 357)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(one, two)).data
		voucher = f"Payment Entry {payment.name}"
		self.assertEqual(
			[
				(b["amount"], b["side"], b["account"], b["contra_account"], b["document_number"])
				for b in data["bookings"]
				if b["voucher"] == voucher
			],
			[("119.00", "S", "1200", "10001", one.name), ("238.00", "S", "1200", "10001", two.name)],
		)

	def test_an_invoice_and_a_credit_note_in_one_payment(self):
		first, last = "2026-06-25", "2026-06-29"
		invoice = site_data.sales_invoice(
			"2026-06-25", [site_data._item(200, "income_account", "8401")], [site_data._tax("1776", rate=19)]
		)
		credit_note = site_data.sales_invoice(
			"2026-06-26",
			[site_data._item(100, "income_account", "8401", qty=-1)],
			[site_data._tax("1776", rate=19)],
			is_return=1,
			return_against=invoice.name,
			update_outstanding_for_self=1,
		)
		payment = site_data.payment_of([invoice, credit_note], "2026-06-28", [238, -119], 119)
		data = read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice, credit_note)).data
		voucher = f"Payment Entry {payment.name}"
		rows = [
			(b["amount"], b["side"], b["account"], b["contra_account"], b["document_number"])
			for b in data["bookings"]
			if b["voucher"] == voucher
		]
		self.assertEqual(
			rows,
			[
				("238.00", "S", "1200", "10001", invoice.name),
				("119.00", "H", "1200", "10001", credit_note.name),
			],
		)
		self.assertFalse(any(b["account"] == b["contra_account"] for b in data["bookings"]))

	def test_an_advance_in_a_separate_party_account_stays_on_its_account(self):
		first, last = "2026-07-20", "2026-07-22"
		frappe.db.set_value(
			"Company",
			site_data.COMPANY,
			{
				"book_advance_payments_in_separate_party_account": 1,
				"default_advance_received_account": account("1710"),
			},
		)
		payment = site_data.advance_received("2026-07-21", 119)
		data = read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(rows_of(data), [("119.00", "H", "1710", "1200", "")])
		(voucher,) = data["vouchers"]
		self.assertEqual(voucher["id"], f"Payment Entry {payment.name}")
		self.assertNotIn("partner_account", voucher)

	def test_a_journal_entry_with_several_debit_and_credit_lines(self):
		"""Two money accounts and two expenses have no centre: refused, through a clearing account, or paired in
		order with a warning."""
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
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn("have no centre", refused.exception.problems[0])
		data = read(site_data.COMPANY, first, last, {**SETTINGS, "clearing_account": "1360"}).data
		self.assertEqual(
			rows_of(data),
			[
				("20.00", "H", "1000", "1360", ""),
				("100.00", "H", "1200", "1360", ""),
				("50.00", "S", "4930", "1360", ""),
				("70.00", "S", "4970", "1360", ""),
			],
		)
		result = read(site_data.COMPANY, first, last, {**SETTINGS, "pairing_fallback": "greedy"})
		self.assertEqual(
			rows_of(result.data),
			[
				("20.00", "S", "4930", "1000", ""),
				("30.00", "S", "4930", "1200", ""),
				("70.00", "S", "4970", "1200", ""),
			],
		)
		self.assertTrue(any("pair them in order" in note for note in result.notes))
		(voucher,) = result.data["vouchers"]
		self.assertEqual((voucher["gross_amount"], voucher["designation"]), ("120.00", "Umbuchung Beispiel"))

	def test_a_journal_entry_with_one_line_on_each_side_and_its_cost_centre(self):
		first, last = month(8)
		site_data.journal_entry("2026-08-31", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)])
		data = read(site_data.COMPANY, first, last, SETTINGS).data
		self.assertEqual(rows_of(data), [("12.50", "S", "4970", "1200", "")])
		self.assertNotIn("cost_center", data["bookings"][0])
		mapped = {**SETTINGS, "cost_centers": {site_data.cost_center(): "100"}}
		data = read(site_data.COMPANY, first, last, mapped).data
		self.assertEqual(data["bookings"][0]["cost_center"], "100")

	def test_an_opening_entry_on_another_day_is_refused_and_left_out_once_released(self):
		first, last = "2026-08-10", "2026-08-12"
		entry = site_data.journal_entry(
			"2026-08-11", [(account("1200"), 500, 0), (account("1000"), 0, 500)], is_opening="Yes"
		)
		site_data.journal_entry("2026-08-11", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)])
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn("is marked as opening but is dated 2026-08-11", refused.exception.problems[0])
		result = read(
			site_data.COMPANY, first, last, SETTINGS, settled_cancellations=[f"Journal Entry {entry.name}"]
		)
		self.assertEqual(result.data["left_out"], [f"Journal Entry {entry.name}"])
		self.assertTrue([note for note in result.notes if note.startswith("1 opening voucher(s)")])


class RefusalsTest(SiteTestCase):
	def test_an_account_without_number_is_refused(self):
		first, last = month(9)
		entry = site_data.journal_entry(
			"2026-09-15", [(account("4970"), 5, 0), (site_data.unnumbered_cash(), 0, 5)]
		)
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		problem = refused.exception.problems[0]
		self.assertTrue(problem.startswith(f"Journal Entry {entry.name}: entry "))
		self.assertIn("has no account number", problem)

	def test_a_supplier_whose_name_is_no_creditor_number_is_refused(self):
		first, last = month(10)
		site_data.purchase_invoice(
			"2026-10-05", [site_data._tax("1576", rate=19)], supplier="Muster Ohne Nummer"
		)
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn("is no debtor or creditor number", refused.exception.problems[0])

	def test_an_automatic_account_is_refused_unless_key_40_is_allowed(self):
		first, last = month(11)
		invoice = site_data.sales_invoice(
			"2026-11-03", [site_data._item(100, "income_account", "8400")], [site_data._tax("1776", rate=19)]
		)
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS, releases=released(invoice))
		self.assertIn("8400 are automatic accounts", refused.exception.problems[0])
		data = read(
			site_data.COMPANY,
			first,
			last,
			{**SETTINGS, "automatic_accounts_mode": "key_40"},
			releases=released(invoice),
		).data
		self.assertEqual(
			rows_of(data), [("100.00", "H", "8400", "10001", "40"), ("19.00", "H", "1776", "10001", "")]
		)

	def test_a_hand_over_needs_the_immutable_ledger(self):
		frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", 0)
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, *month(1), SETTINGS)
		self.assertIn("the immutable ledger is off", refused.exception.problems[0])

	def test_cancellations_with_the_immutable_ledger(self):
		"""Cancelled within the period: left out. Cancelled after a hand-over or across periods: refused per voucher,
		with the way out, which leaves its entries out."""
		day = today()
		first = str(get_first_day(day))
		invoice = site_data.simple_sales_invoice(day)
		invoice.reload()
		invoice.cancel()
		ref = f"Sales Invoice {invoice.name}"
		result = read(site_data.COMPANY, first, day, SETTINGS)
		self.assertEqual(result.data["vouchers"], [])
		self.assertIn(f"{ref}: cancelled within the period; it and its reversal are left out", result.notes)

		records = {ref: {"period": "2026-09", "handover": "KBM-2026-09", "sha256": [], "document_id": None}}

		def handed_over(vouchers):
			self.assertIn(("Sales Invoice", invoice.name), vouchers)
			return records

		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, day, SETTINGS, handed_over)
		self.assertIn(
			f"{ref}: was handed over in period 2026-09 and is cancelled since", refused.exception.problems[0]
		)
		self.assertIn("settled_cancellations", refused.exception.problems[0])
		result = read(site_data.COMPANY, first, day, SETTINGS, handed_over, settled_cancellations=[ref])
		self.assertTrue(any("settled outside the hand-over" in note for note in result.notes))

	def test_a_handed_over_period_rebuilt_after_a_later_cancellation_names_its_original_entries(self):
		earlier = add_days(get_first_day(today()), -20)
		invoice = site_data.simple_sales_invoice(str(earlier))
		invoice.reload()
		invoice.cancel()
		ref = f"Sales Invoice {invoice.name}"
		records = {ref: {"period": "earlier", "handover": "KBM-EARLIER", "sha256": [], "document_id": None}}
		first, last = str(get_first_day(earlier)), str(frappe.utils.get_last_day(earlier))
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS, lambda vouchers: records)
		self.assertIn("this period holds its original entries", refused.exception.problems[0])
		self.assertNotIn("its reversal is in this period", refused.exception.problems[0])

	def test_a_record_of_another_voucher_type_with_the_same_name_is_not_this_vouchers(self):
		"""A Journal Entry and a Payment Entry may share a name; the records of earlier hand-overs are asked for and
		found by voucher type and name."""
		day = today()
		entry = site_data.journal_entry(day, [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)])
		entry.reload()
		entry.cancel()
		asked = []

		def handed_over(vouchers):
			asked.extend(vouchers)
			return {
				f"Payment Entry {entry.name}": {
					"period": "2026-09",
					"handover": "KBM-2026-09",
					"sha256": [],
					"document_id": None,
				}
			}

		result = read(site_data.COMPANY, str(get_first_day(day)), day, SETTINGS, handed_over)
		self.assertIn(("Journal Entry", entry.name), asked)
		self.assertIn(
			f"Journal Entry {entry.name}: cancelled within the period; it and its reversal are left out",
			result.notes,
		)

	def test_a_voucher_cancelled_in_a_later_period_is_refused_in_its_own(self):
		earlier = add_days(get_first_day(today()), -20)
		invoice = site_data.simple_sales_invoice(str(earlier))
		invoice.reload()
		invoice.cancel()
		first, last = str(get_first_day(earlier)), str(frappe.utils.get_last_day(earlier))
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, first, last, SETTINGS)
		self.assertIn(
			"only part of it, the original or its reversal, falls into this period",
			refused.exception.problems[0],
		)

	def test_vouchers_of_other_types_are_refused_with_the_reason(self):
		self.assertIn("perpetual inventory", reading.unsupported("Stock Entry"))
		self.assertIn("expense claims are not handed over", reading.unsupported("Expense Claim"))
		self.assertEqual(reading.unsupported("Asset Repair"), "vouchers of this type are not handed over")

	def test_a_company_in_another_currency_is_refused(self):
		currency = frappe.db.get_value("Company", site_data.COMPANY, "default_currency")
		frappe.db.set_value("Company", site_data.COMPANY, "default_currency", "USD", update_modified=False)
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, *month(1), SETTINGS)
		self.assertIn("only EUR", refused.exception.problems[0])
		frappe.db.set_value("Company", site_data.COMPANY, "default_currency", currency, update_modified=False)

	def test_wrong_settings_are_refused_before_anything_is_read(self):
		with self.assertRaises(HandoverRefused) as refused:
			read(site_data.COMPANY, *month(1), {**SETTINGS, "account_length": 3})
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
		one = read(site_data.COMPANY, first, last, SETTINGS, releases=released(*own[:2])).data
		two = read(site_data.SECOND_COMPANY, first, last, second_settings, releases=released(*other[:2])).data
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

		built_one = build(
			site_data.COMPANY,
			first,
			last,
			SETTINGS,
			created_at=datetime(2026, 5, 2, 9),
			releases=released(*own[:2]),
			require_schema=False,
		)
		built_two = build(
			site_data.SECOND_COMPANY,
			first,
			last,
			second_settings,
			created_at=datetime(2026, 5, 2, 9),
			releases=released(*other[:2]),
			require_schema=False,
		)
		self.assertEqual(
			(built_one.handover.document_ids.client, built_two.handover.document_ids.client),
			("1001/1", "1001/2"),
		)
		with self.assertRaises(HandoverRefused) as refused:
			build(
				site_data.SECOND_COMPANY,
				first,
				last,
				second_settings,
				state=built_one.handover.document_ids.to_state(),
				releases=released(*other[:2]),
				require_schema=False,
			)
		self.assertIn("belongs to client '1001/1'", refused.exception.problems[0])
