"""The company settings and the neutral input built from the facts of vouchers, without Frappe: what is checked, how
each voucher and its rows look in the input, and that the format package accepts the result."""

import tempfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase

from kanzleibote_format import handover, model
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import findings
from kanzleibote import settings as company_settings
from kanzleibote.ledger_rows import Entry
from kanzleibote.vouchers import (
	VoucherFacts,
	booking_text,
	document_number,
	eu_vat_id,
	handover_input,
	kept,
	nothing_note,
	period_label,
	reversal,
	reversal_text,
)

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


def entry(name, number, debit="0", credit="0", party_type="", party="", against=("", ""), **values):
	party_account = {"Customer": ("Receivable", "Asset"), "Supplier": ("Payable", "Liability")}.get(
		party_type
	)
	account_type, root_type = party_account or ("", "")
	return Entry(
		name,
		f"Account {number or name}",
		number,
		Decimal(debit),
		Decimal(credit),
		party_type,
		party,
		values.pop("account_type", account_type),
		values.pop("root_type", root_type),
		*against,
		**values,
	)


def sales_invoice(files=(), name="ACC-SINV-2026-00001", **values):
	facts = {
		"doctype": "Sales Invoice",
		"name": name,
		"posting_date": date(2026, 11, 18),
		"entries": (
			entry(
				"GL1",
				"",
				debit="119.00",
				party_type="Customer",
				party="10001",
				against=("Sales Invoice", name),
			),
			entry("GL2", "8401", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
		),
		"party_type": "Customer",
		"party": "10001",
		"party_name": "Muster Kunde AG",
		"gross_amount": Decimal("119.00"),
		"net_amount": Decimal("100.00"),
		"tax_amount": Decimal("19.00"),
		"due_date": date(2026, 12, 2),
		"files": tuple(files),
	}
	return VoucherFacts(**{**facts, **values})


def journal_entry(**values):
	facts = {
		"doctype": "Journal Entry",
		"name": "ACC-JV-2026-00001",
		"posting_date": date(2026, 11, 30),
		"entries": (entry("GL1", "4970", debit="12.50"), entry("GL2", "1200", credit="12.50")),
	}
	return VoucherFacts(**{**facts, **values})


def build_input(*vouchers, settings=SETTINGS, notes=None, **values):
	return handover_input(
		"Muster Handel GmbH",
		date(2026, 1, 1),
		date(2026, 11, 1),
		date(2026, 11, 30),
		settings,
		vouchers,
		notes,
		**values,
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
					"clearing_account": "13600",
					"pairing_fallback": "guess",
					"cost_centers": {"Vertrieb": "KST 100"},
					"intra_community_accounts": "8125",
					"reverse_charge_pairs": {"1577": 1787},
				}
			)
		self.assertEqual(len(refused.exception.problems), 16)

	def test_settings_must_be_a_mapping(self):
		with self.assertRaises(HandoverRefused):
			company_settings.read(["no"])

	def test_the_settings_of_a_record_with_its_options_and_accounts_by_number(self):
		raw = company_settings.from_record(
			{
				"adviser_number": 1001,
				"client_number": 1,
				"account_length": 4,
				"chart": "SKR03",
				"store_version": "New",
				"batch_lock": 1,
				"document_state": "Inbox",
				"tax_accounts": ["1776", "1576"],
				"automatic_accounts": ["8400"],
				"automatic_accounts_mode": "Tax Key 40",
				"clearing_account": "1360",
				"pairing_fallback": "In Order",
				"intra_community_accounts": ["8125"],
				"cost_centers": {"Vertrieb - KBM": "100"},
				"reverse_charge_pairs": {"1577": "1787"},
			},
			"test",
		)
		chosen = company_settings.read(raw)
		self.assertEqual(
			(
				chosen.store_version,
				chosen.batch_lock,
				chosen.document_state,
				chosen.automatic_accounts_mode,
				chosen.pairing_fallback,
				chosen.purpose,
				chosen.clearing_account,
			),
			("new", True, "inbox", "key_40", "greedy", "test", "1360"),
		)
		self.assertEqual(raw["tax_accounts"], ["1576", "1776"])
		self.assertEqual(chosen.cost_centers, {"Vertrieb - KBM": "100"})
		self.assertEqual(chosen.intra_community_accounts, frozenset({"8125"}))
		self.assertEqual(chosen.reverse_charge_pairs, {"1577": "1787"})

	def test_an_option_the_form_does_not_offer_is_refused_by_read(self):
		raw = company_settings.from_record({**RAW, "store_version": "Neu", "pairing_fallback": None}, "real")
		self.assertEqual(
			(raw["store_version"], raw["clearing_account"], raw["cost_centers"], raw["reverse_charge_pairs"]),
			("Neu", "", {}, {}),
		)
		self.assertNotIn("pairing_fallback", raw)
		with self.assertRaises(HandoverRefused) as refused:
			company_settings.read(raw)
		self.assertEqual(len(refused.exception.problems), 1)
		self.assertIn("'store_version'", refused.exception.problems[0])


class InputTest(TestCase):
	def test_an_invoice_becomes_a_voucher_with_its_rows(self):
		data = build_input(sales_invoice(files=["/files/a.pdf", "/files/b.pdf"]))
		(voucher,) = data["vouchers"]
		self.assertEqual(
			voucher,
			{
				"id": "Sales Invoice ACC-SINV-2026-00001",
				"source": "Sales Invoice ACC-SINV-2026-00001",
				"kind": "outgoing_invoice",
				"number": "ACC-SINV-2026-00001",
				"document_number": "ACC-SINV-2026-00001",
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
		(voucher,) = build_input(sales_invoice(files=["/f/a.pdf"]), notes=[])["vouchers"]
		self.assertIn("net_amount", voucher)
		rounded = VoucherFacts(
			**{**sales_invoice(files=["/f/a.pdf"]).__dict__, "tax_amount": Decimal("18.99")}
		)
		(voucher,) = build_input(rounded)["vouchers"]
		self.assertNotIn("net_amount", voucher)

	def test_a_voucher_whose_entries_are_zero_is_left_out_with_a_note(self):
		notes: list[str] = []
		zero = VoucherFacts("Journal Entry", "ACC-JV-2026-00002", date(2026, 11, 2), (entry("GL1", "4000"),))
		data = build_input(journal_entry(), zero, notes=notes)
		self.assertEqual(len(data["vouchers"]), 1)
		self.assertTrue(any("net to zero; nothing to hand over" in note for note in notes))

	def test_every_problem_of_every_voucher_refuses_the_input(self):
		broken = VoucherFacts(
			"Journal Entry",
			"ACC-JV-2026-00003",
			date(2026, 11, 3),
			(entry("GL1", "", debit="1.00"), entry("GL2", "1200", credit="1.00")),
		)
		with self.assertRaises(HandoverRefused) as refused:
			build_input(broken, sales_invoice(files=["/f/a.pdf"], name="ACC-SINV-2026-00002"))
		problems = refused.exception.problems
		self.assertTrue(problems[0].startswith("Journal Entry ACC-JV-2026-00003: entry GL1:"))
		self.assertTrue(all(problem.startswith("Journal Entry ACC-JV-2026-00003: ") for problem in problems))

	def test_settings_reach_the_company_and_batch(self):
		chosen = company_settings.read(
			{**RAW, "batch_lock": True, "store_version": "new", "document_state": "inbox", "purpose": "test"}
		)
		data = build_input(journal_entry(), settings=chosen)
		self.assertEqual(data["batch"], {"description": "TEST Buchungsstapel 2026-11", "lock": True})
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


PAYMENT = "ACC-PAY-2026-00001"


def payment(*settled, **values):
	"""A payment of 357.00 for the invoices settled, (name, amount) each."""
	facts = {
		"doctype": "Payment Entry",
		"name": PAYMENT,
		"posting_date": date(2026, 11, 25),
		"entries": (
			entry("GL1", "1200", debit="357.00", account_type="Bank", root_type="Asset"),
			*(
				entry(
					f"GL{n}",
					"",
					credit=amount,
					party_type="Customer",
					party="10001",
					against=("Sales Invoice", name),
				)
				for n, (name, amount) in enumerate(settled, start=2)
			),
		),
		"party_type": "Customer",
		"party": "10001",
		"party_name": "Muster Kunde AG",
		"gross_amount": Decimal("357.00"),
	}
	return VoucherFacts(**{**facts, **values})


class AssemblyTest(TestCase):
	def test_payment_rows_carry_the_invoice_in_belegfeld_1_and_the_payment_in_the_text(self):
		data = build_input(
			payment(("ACC-SINV-2026-00001", "119.00"), ("RE 2026/ä", "238.00")),
			references={("Sales Invoice", "ACC-SINV-2026-00001"): "AR-2026-0001"},
		)
		self.assertEqual(
			[(b["amount"], b["document_number"], b["text"]) for b in data["bookings"]],
			[
				("119.00", "AR-2026-0001", f"Muster Kunde AG {PAYMENT}"),
				("238.00", PAYMENT, f"Muster Kunde AG {PAYMENT}"),
			],
		)
		self.assertEqual(data["vouchers"][0]["partner_account"], "10001")

	def test_a_long_partner_name_is_cut_before_the_payment_number(self):
		long = payment(("ACC-SINV-2026-00001", "357.00"), party_name="Sehr lange Beispielfirma " * 4)
		(row,) = build_input(long)["bookings"]
		self.assertTrue(row["text"].endswith(f" {PAYMENT}") and len(row["text"]) <= 60)
		(row,) = build_input(VoucherFacts(**{**long.__dict__, "name": "P" * 61}))["bookings"]
		self.assertEqual(row["text"], "P" * 60)

	def test_a_payment_whose_party_is_not_in_its_rows_has_no_partner_account(self):
		advance = payment(
			entries=(
				entry("GL1", "1200", debit="357.00", account_type="Bank", root_type="Asset"),
				entry(
					"GL2",
					"1710",
					credit="357.00",
					party_type="Customer",
					party="10001",
					account_type="Receivable",
					root_type="Liability",
				),
			)
		)
		(voucher,) = build_input(advance)["vouchers"]
		self.assertNotIn("partner_account", voucher)
		self.assertEqual(voucher["gross_amount"], "357.00")

	def test_an_invoice_paid_in_its_own_voucher_is_marked_settled(self):
		paid = sales_invoice(
			files=["/f/a.pdf"],
			entries=(
				entry("GL1", "", debit="119.00", party_type="Customer", party="10001"),
				entry("GL2", "8401", credit="100.00"),
				entry("GL3", "1776", credit="19.00"),
				entry("GL4", "", credit="119.00", party_type="Customer", party="10001"),
				entry("GL5", "1000", debit="119.00", account_type="Cash", root_type="Asset"),
			),
		)
		data = build_input(paid)
		(voucher,) = data["vouchers"]
		self.assertEqual((voucher["partner_account"], voucher["settled_in_voucher"]), ("10001", True))
		self.assertEqual({b["contra_account"] for b in data["bookings"]}, {"1000"})

	def test_an_invoice_without_image_is_refused_unless_released(self):
		with self.assertRaises(HandoverRefused) as refused:
			build_input(sales_invoice())
		self.assertIn("releases['Sales Invoice ACC-SINV-2026-00001']", refused.exception.problems[0])
		data = build_input(
			sales_invoice(), releases={"Sales Invoice ACC-SINV-2026-00001": "Rechnung nur in Papier"}
		)
		self.assertEqual(data["vouchers"][0]["document_missing_reason"], "Rechnung nur in Papier")

	def test_opening_entries_on_the_first_day_of_the_fiscal_year_are_left_out_with_one_note(self):
		notes: list[str] = []
		opening = journal_entry(is_opening=True, posting_date=date(2026, 1, 1))
		data = build_input(opening, journal_entry(name="ACC-JV-2026-00002"), notes=notes)
		self.assertNotIn(opening.ref, [voucher["source"] for voucher in data["vouchers"]])
		self.assertEqual(data["left_out"], [opening.ref])
		(note,) = [note for note in notes if "opening" in note]
		self.assertTrue(note.startswith("1 opening voucher(s)"))
		self.assertEqual(findings.parse(note, findings.WARNING).code, "opening_left_out")

	def test_an_opening_entry_on_another_day_is_refused_until_a_person_releases_it(self):
		opening = journal_entry(is_opening=True)
		with self.assertRaises(HandoverRefused) as refused:
			build_input(opening, journal_entry(name="ACC-JV-2026-00002"))
		(problem,) = refused.exception.problems
		row = findings.parse(problem, findings.REFUSAL)
		self.assertEqual(row.code, "opening_not_first_day")
		self.assertTrue(row.way_out)
		self.assertEqual(
			findings.release_candidates([findings.asdict(row)]),
			[("Journal Entry", opening.name, findings.OPENING_ENTRY)],
		)
		data = build_input(opening, journal_entry(name="ACC-JV-2026-00002"), released_openings=[opening.ref])
		self.assertEqual(data["left_out"], [opening.ref])

	def test_a_period_with_nothing_to_hand_over_says_so_in_each_case(self):
		notes: list[str] = []
		data = build_input(journal_entry(is_opening=True, posting_date=date(2026, 1, 1)), notes=notes)
		self.assertEqual(data["vouchers"], [])
		self.assertFalse([note for note in notes if note.startswith("nothing")])
		self.assertEqual(
			nothing_note(data),
			"nothing to hand over in this period: 1 voucher(s) left out, and the hand-over carries no file",
		)
		self.assertEqual(nothing_note({**data, "left_out": []}), "nothing to hand over in this period")
		late = {**data, "late_vouchers": [{"vouchers": [{"id": "x"}]}]}
		self.assertEqual(
			nothing_note(late),
			"nothing of this period itself to hand over; the hand-over carries late vouchers or reversals of "
			"earlier periods",
		)
		self.assertIsNone(nothing_note(build_input(journal_entry())))
		for note in (nothing_note(data), nothing_note(late), nothing_note({**data, "left_out": []})):
			self.assertEqual(findings.parse(note, findings.WARNING).code, "nothing_to_hand_over")

	def test_a_bill_number_that_does_not_fit_belegfeld_1_gives_a_note(self):
		notes: list[str] = []
		bill = VoucherFacts(
			"Purchase Invoice",
			"ACC-PINV-2026-00001",
			date(2026, 11, 3),
			(
				entry("GL1", "4930", debit="100.00"),
				entry(
					"GL2",
					"",
					credit="100.00",
					party_type="Supplier",
					party="70001",
					against=("Purchase Invoice", "ACC-PINV-2026-00001"),
				),
			),
			party_type="Supplier",
			party="70001",
			party_name="Muster Lieferant GmbH",
			bill_no="RE 0815/ä",
			gross_amount=Decimal("-100.00"),
			bill_date=date(2026, 10, 30),
			due_date=date(2026, 12, 3),
			files=("/f/b.pdf",),
		)
		data = build_input(bill, notes=notes)
		self.assertTrue(any("'RE 0815/ä' does not fit Belegfeld 1" in note for note in notes))
		self.assertEqual(data["vouchers"][0]["document_date"], "2026-10-30")
		self.assertEqual({b["due_date"] for b in data["bookings"]}, {"2026-12-03"})
		self.assertEqual({b["document_number"] for b in data["bookings"]}, {"ACC-PINV-2026-00001"})

	def test_an_intra_community_supply_carries_the_vat_id_in_field_40(self):
		chosen = company_settings.read({**RAW, "intra_community_accounts": ["8125"]})
		supply = sales_invoice(
			files=["/f/a.pdf"],
			entries=(
				entry("GL1", "", debit="100.00", party_type="Customer", party="10001"),
				entry("GL2", "8125", credit="100.00"),
			),
			tax_id="at u12345678",
			net_amount=None,
			tax_amount=None,
			gross_amount=Decimal("100.00"),
		)
		(row,) = build_input(supply, settings=chosen)["bookings"]
		self.assertEqual(row["eu_vat_id"], "ATU12345678")
		with self.assertRaises(HandoverRefused) as refused:
			build_input(VoucherFacts(**{**supply.__dict__, "tax_id": "DE123456789"}), settings=chosen)
		self.assertIn("no VAT id of another EU member state", refused.exception.problems[0])

	def test_the_vat_id_as_field_40_takes_it(self):
		self.assertEqual(eu_vat_id("GR 123456789"), "EL123456789")
		self.assertEqual(eu_vat_id("FR-12.345678901"), "FR12345678901")
		self.assertEqual(eu_vat_id("CH123456789"), "")
		self.assertEqual(eu_vat_id(""), "")

	def test_cost_centres_reach_the_rows(self):
		chosen = company_settings.read({**RAW, "cost_centers": {"Vertrieb - KBM": "100"}})
		facts = journal_entry(
			entries=(
				entry("GL1", "4970", debit="12.50", root_type="Expense", cost_center="Vertrieb - KBM"),
				entry("GL2", "1200", credit="12.50"),
			)
		)
		(row,) = build_input(facts, settings=chosen)["bookings"]
		self.assertEqual(row["cost_center"], "100")


ORIGINAL = {
	"id": "Purchase Invoice ACC-PINV-1",
	"source": "Purchase Invoice ACC-PINV-1",
	"kind": "incoming_invoice",
	"number": "ACC-PINV-1",
	"document_number": "RE-1",
	"date": "2026-11-03",
	"partner_name": "Muster Lieferant GmbH",
	"partner_account": "70001",
	"gross_amount": "119.00",
	"net_amount": "100.00",
	"tax_amount": "19.00",
	"currency": "EUR",
	"due_date": "2026-12-03",
	"file": "/files/re-1.pdf",
	"attachments": [],
}
ROW = {
	"voucher": "Purchase Invoice ACC-PINV-1",
	"side": "S",
	"contra_account": "70001",
	"tax_key": "",
	"date": "2026-11-03",
	"document_number": "RE-1",
	"text": "Muster Lieferant GmbH",
	"due_date": "2026-12-03",
}
ROWS = (
	dict(ROW, amount="100.00", account="4930", cost_center="100"),
	dict(ROW, amount="19.00", account="1576"),
)


class ReversalTest(TestCase):
	def test_the_rows_the_tax_office_has_turned_around_on_the_day_of_the_cancellation(self):
		voucher, rows = reversal(ORIGINAL, ROWS, date(2026, 12, 7))
		keys = ("id", "source", "date", "gross_amount", "net_amount", "tax_amount", "reversal")
		self.assertEqual(
			{key: voucher[key] for key in keys},
			{
				"id": "Purchase Invoice ACC-PINV-1",
				"source": "Purchase Invoice ACC-PINV-1",
				"date": "2026-12-07",
				"gross_amount": "-119.00",
				"net_amount": "-100.00",
				"tax_amount": "-19.00",
				"reversal": True,
			},
		)
		self.assertFalse({"file", "attachments", "due_date"} & set(voucher))
		self.assertEqual(
			[(r["amount"], r["side"], r["account"], r["date"], r["document_number"]) for r in rows],
			[("100.00", "H", "4930", "2026-12-07", "RE-1"), ("19.00", "H", "1576", "2026-12-07", "RE-1")],
		)
		self.assertEqual(rows[0]["text"], "Storno Muster Lieferant GmbH")
		self.assertEqual(rows[0]["cost_center"], "100")
		self.assertFalse(any("due_date" in row for row in rows))

	def test_a_general_reversal_swaps_the_sides_like_any_reversal_and_marks_each_row(self):
		_, rows = reversal(ORIGINAL, ROWS, date(2026, 12, 7), general=True)
		self.assertEqual(
			[(r["amount"], r["side"], r["account"], r["tax_key"], r["general_reversal"]) for r in rows],
			[(b["amount"], "H", b["account"], b["tax_key"], True) for b in ROWS],
		)

	def test_a_reversal_of_a_kept_voucher_is_a_reversal_only(self):
		voucher, _ = reversal({**ORIGINAL, "keeps_document": True}, ROWS, date(2026, 12, 7))
		self.assertTrue(voucher["reversal"])
		self.assertNotIn("keeps_document", voucher)

	def test_a_kept_voucher_goes_out_with_its_rows_and_without_its_file(self):
		voucher, rows = kept({**ORIGINAL, "file": "/a.pdf", "attachments": ["/b.pdf"]}, ROWS)
		self.assertTrue(voucher["keeps_document"])
		self.assertFalse({"file", "attachments", "reversal"} & set(voucher))
		self.assertEqual(voucher["gross_amount"], ORIGINAL["gross_amount"])
		self.assertEqual(rows, [dict(row) for row in ROWS])

	def test_reversals_as_a_setting(self):
		self.assertEqual(company_settings.read(RAW).reversals, company_settings.SWAPPED)
		raw = company_settings.from_record({**RAW, "reversals": "General Reversal"}, "real")
		self.assertEqual(company_settings.read(raw).reversals, company_settings.GENERAL)
		with self.assertRaises(HandoverRefused):
			company_settings.read({**RAW, "reversals": "upside down"})

	def test_the_booking_text_names_the_cancellation(self):
		self.assertEqual(reversal_text("Muster"), "Storno Muster")
		self.assertEqual(reversal_text("TEST Muster"), "TEST Storno Muster")
		self.assertEqual(len(reversal_text("x" * 80)), 60)

	def test_a_zero_amount_stays_without_sign_and_a_missing_amount_stays_missing(self):
		voucher, _ = reversal({**ORIGINAL, "gross_amount": "0.00"}, (), date(2026, 12, 7))
		self.assertEqual(voucher["gross_amount"], "0.00")
		without_net = {key: value for key, value in ORIGINAL.items() if key != "net_amount"}
		voucher, _ = reversal(without_net, (), date(2026, 12, 7))
		self.assertNotIn("net_amount", voucher)

	def test_reversals_go_into_the_input_after_the_vouchers_of_the_period(self):
		data = build_input(journal_entry(), linked=[reversal(ORIGINAL, ROWS, date(2026, 11, 20))])
		self.assertEqual([v.get("reversal", False) for v in data["vouchers"]], [False, True])
		self.assertEqual(data["bookings"][-1]["voucher"], "Purchase Invoice ACC-PINV-1")
