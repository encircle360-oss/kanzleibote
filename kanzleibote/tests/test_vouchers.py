"""The company settings and the neutral input built from the facts of vouchers, without Frappe: what is checked, how
each voucher and its rows look in the input, and that the format package accepts the result."""

import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from kanzleibote_format import handover, model
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import settings as company_settings
from kanzleibote.ledger_rows import Entry
from kanzleibote.vouchers import VoucherFacts, booking_text, document_number, handover_input, period_label

RAW = {
	"adviser_number": 1001,
	"client_number": 1,
	"account_length": 4,
	"chart": "SKR03",
	"automatic_accounts": ["8400"],
	"tax_accounts": ["1576", "1776"],
}
SETTINGS = company_settings.read(RAW)
PDF = b"%PDF-1.4\n%invented\n"


def entry(name, number, debit="0", credit="0", party_type="", party=""):
	return Entry(
		name, f"Account {number or name}", number, Decimal(debit), Decimal(credit), party_type, party
	)


def sales_invoice(files=(), name="ACC-SINV-2026-00001", **values):
	return VoucherFacts(
		doctype="Sales Invoice",
		name=name,
		posting_date=date(2026, 11, 18),
		entries=(
			entry("GL1", "", debit="119.00", party_type="Customer", party="10001"),
			entry("GL2", "8401", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
		),
		party_type="Customer",
		party="10001",
		party_name="Muster Kunde AG",
		gross_amount=Decimal("119.00"),
		net_amount=Decimal("100.00"),
		tax_amount=Decimal("19.00"),
		due_date=date(2026, 12, 2),
		files=tuple(files),
		**values,
	)


def journal_entry(**values):
	return VoucherFacts(
		doctype="Journal Entry",
		name="ACC-JV-2026-00001",
		posting_date=date(2026, 11, 30),
		entries=(entry("GL1", "4970", debit="12.50"), entry("GL2", "1200", credit="12.50")),
		**values,
	)


def build_input(*vouchers, settings=SETTINGS, notes=None):
	return handover_input(
		"Muster Handel GmbH",
		date(2026, 1, 1),
		date(2026, 11, 1),
		date(2026, 11, 30),
		settings,
		vouchers,
		notes,
	)


class SettingsTest(TestCase):
	def test_the_settings_are_read_with_their_defaults(self):
		self.assertEqual(SETTINGS.personal_length, 5)
		self.assertEqual(
			(
				SETTINGS.store_version,
				SETTINGS.automatic_accounts_mode,
				SETTINGS.document_state,
				SETTINGS.purpose,
			),
			("previous", "refuse", "filed", "real"),
		)

	def test_every_wrong_value_is_named(self):
		with self.assertRaises(HandoverRefused) as refused:
			company_settings.read(
				{
					"adviser_number": True,
					"client_number": 0,
					"account_length": 9,
					"chart": "SKR49",
					"automatic_accounts": "8400",
					"tax_accounts": [1576],
					"store_version": "neu",
					"automatic_accounts_mode": "ignore",
					"batch_lock": "yes",
					"document_state": "archive",
					"purpose": "demo",
				}
			)
		self.assertEqual(len(refused.exception.problems), 11)

	def test_settings_must_be_a_mapping(self):
		with self.assertRaises(HandoverRefused):
			company_settings.read(["no"])


class InputTest(TestCase):
	def test_an_invoice_becomes_a_voucher_with_its_rows(self):
		data = build_input(sales_invoice(files=["/files/a.pdf", "/files/b.pdf"]))
		(voucher,) = data["vouchers"]
		self.assertEqual(
			voucher,
			{
				"id": "Sales Invoice ACC-SINV-2026-00001",
				"kind": "outgoing_invoice",
				"number": "ACC-SINV-2026-00001",
				"date": "2026-11-18",
				"partner_name": "Muster Kunde AG",
				"partner_account": "10001",
				"gross_amount": "119.00",
				"currency": "EUR",
				"net_amount": "100.00",
				"tax_amount": "19.00",
				"due_date": "2026-12-02",
				"file": "/files/a.pdf",
				"attachments": ["/files/b.pdf"],
			},
		)
		self.assertEqual(
			[
				(b["amount"], b["side"], b["account"], b["contra_account"], b["tax_key"])
				for b in data["bookings"]
			],
			[("100.00", "H", "8401", "10001", ""), ("19.00", "H", "1776", "10001", "")],
		)
		self.assertEqual({b["text"] for b in data["bookings"]}, {"Muster Kunde AG"})
		self.assertEqual(data["company"]["fiscal_year_start"], "2026-01-01")
		self.assertEqual(data["period"], "2026-11")

	def test_the_format_package_builds_the_hand_over_from_the_input(self):
		with tempfile.TemporaryDirectory() as folder:
			pdf = Path(folder) / "invoice.pdf"
			pdf.write_bytes(PDF)
			period = model.load(build_input(sales_invoice(files=[str(pdf)]), journal_entry()))
			built = handover.build_package(period, created_at=datetime(2026, 12, 1, 9))
		self.assertEqual(built.documents, 1)
		self.assertEqual(built.bookings, 3)
		self.assertTrue(any("has no document image" in warning for warning in built.warnings))

	def test_a_voucher_without_party_or_image(self):
		notes: list[str] = []
		data = build_input(journal_entry(text="Kontoführung November"), notes=notes)
		(voucher,) = data["vouchers"]
		self.assertEqual(voucher["designation"], "Kontoführung November")
		self.assertEqual(voucher["gross_amount"], "12.50")
		self.assertNotIn("partner_account", voucher)
		self.assertNotIn("file", voucher)
		self.assertIn("no document image found", notes[0])

	def test_net_and_tax_only_where_they_add_up_to_the_gross_amount(self):
		(voucher,) = build_input(sales_invoice(), notes=[])["vouchers"]
		self.assertIn("net_amount", voucher)
		rounded = VoucherFacts(**{**sales_invoice().__dict__, "tax_amount": Decimal("18.99")})
		(voucher,) = build_input(rounded)["vouchers"]
		self.assertNotIn("net_amount", voucher)

	def test_a_voucher_whose_entries_are_zero_is_left_out_with_a_note(self):
		notes: list[str] = []
		zero = VoucherFacts("Journal Entry", "ACC-JV-2026-00002", date(2026, 11, 2), (entry("GL1", "4000"),))
		data = build_input(journal_entry(), zero, notes=notes)
		self.assertEqual(len(data["vouchers"]), 1)
		self.assertTrue(any("all zero" in note for note in notes))

	def test_every_problem_of_every_voucher_refuses_the_input(self):
		broken = VoucherFacts(
			"Journal Entry",
			"ACC-JV-2026-00003",
			date(2026, 11, 3),
			(entry("GL1", "", debit="1.00"), entry("GL2", "1200", credit="1.00")),
		)
		with self.assertRaises(HandoverRefused) as refused:
			build_input(broken, sales_invoice(name="ACC-SINV-2026-00002"))
		problems = refused.exception.problems
		self.assertTrue(problems[0].startswith("Journal Entry ACC-JV-2026-00003: entry GL1:"))
		self.assertTrue(all(problem.startswith("Journal Entry ACC-JV-2026-00003: ") for problem in problems))

	def test_settings_reach_the_company_and_batch(self):
		chosen = company_settings.read(
			{**RAW, "batch_lock": True, "store_version": "new", "document_state": "inbox", "purpose": "test"}
		)
		data = build_input(journal_entry(), settings=chosen)
		self.assertEqual(data["batch"], {"description": "Buchungsstapel 2026-11", "lock": True})
		self.assertEqual((data["purpose"], data["documents"]), ("test", {"state": "inbox"}))
		self.assertEqual(data["company"]["store_version"], "new")


class FieldsTest(TestCase):
	def test_document_number(self):
		facts = VoucherFacts("Purchase Invoice", "ACC-PINV-2026-00001", date(2026, 11, 3), ())
		self.assertEqual(document_number(facts), "ACC-PINV-2026-00001")
		self.assertEqual(
			document_number(VoucherFacts(**{**facts.__dict__, "bill_no": "RE-77812"})), "RE-77812"
		)
		self.assertEqual(
			document_number(VoucherFacts(**{**facts.__dict__, "bill_no": "RE 77812/ä"})),
			"ACC-PINV-2026-00001",
		)
		self.assertEqual(document_number(journal_entry(bill_no="X-1")), "ACC-JV-2026-00001")

	def test_booking_text(self):
		self.assertEqual(booking_text(journal_entry()), "ACC-JV-2026-00001")
		self.assertEqual(booking_text(journal_entry(text="  Miete\n Dezember  ")), "Miete Dezember")
		self.assertEqual(len(booking_text(journal_entry(text="x" * 80))), 60)

	def test_period_label(self):
		self.assertEqual(period_label(date(2026, 11, 1), date(2026, 11, 30)), "2026-11")
		self.assertEqual(period_label(date(2026, 10, 1), date(2026, 12, 31)), "20261001-20261231")
		self.assertEqual(period_label(date(2026, 11, 2), date(2026, 11, 30)), "20261102-20261130")
