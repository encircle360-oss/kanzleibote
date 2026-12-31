"""A voucher cancelled after its hand-over, on a site with the immutable ledger: its reversal is booked on the day of
the cancellation, and the regular hand-over of that period carries it as the rows the tax office has, turned around,
linked to the original document id, with the original's Belegfeld 1 and a booking text that names the cancellation;
no new id and no new image. Cancelled before any hand-over within one period, a voucher is left out as before; an
amended voucher is a voucher of its own with an id of its own."""

import csv
import io
import json
from unittest import mock

import frappe
from frappe.utils import add_days, get_first_day, get_last_day, getdate, today

from kanzleibote import building, registry
from kanzleibote.tests import site_data
from kanzleibote.tests.test_handover import HandoverTestCase


def setUpModule():
	site_data.make()


def batch_rows(doc) -> list[list[str]]:
	(batch,) = [row for row in doc.files if row.kind == "Batch"]
	content = frappe.get_doc("File", batch.file).get_content(encodings=[])
	return list(csv.reader(io.StringIO(content.decode("cp1252"), newline=""), delimiter=";"))[2:]


class CancellationTest(HandoverTestCase):
	def setUp(self):
		super().setUp()
		self.today = getdate(today())
		self.first = get_first_day(self.today)
		self.earlier = add_days(self.first, -10)

	def regular_of_the_earlier_month(self, purchase):
		doc = self.handover(str(get_first_day(self.earlier)), str(get_last_day(self.earlier)))
		doc = self.submit(self.build(doc))
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		return doc

	def this_month(self):
		return self.build(self.handover(str(self.first), str(self.today)))

	def test_cancelled_within_its_period_before_any_hand_over_it_is_left_out(self):
		invoice = site_data.purchase_invoice(str(self.today), [site_data._tax("1576", rate=19)])
		site_data.attach(invoice, "rechnung.pdf")
		invoice.reload()
		invoice.cancel()
		other = site_data.purchase_invoice(str(self.today), [site_data._tax("1576", rate=19)])
		site_data.attach(other, "andere.pdf")
		doc = self.this_month()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual([row.voucher_no for row in doc.vouchers], [other.name])
		self.assertTrue(any(row["code"] == "cancelled_left_out" for row in self.findings(doc)))

	def test_handed_over_then_cancelled_it_goes_out_reversed_in_the_later_period(self):
		invoice = site_data.purchase_invoice(
			str(self.earlier), [site_data._tax("1576", rate=19)], bill_no="RE-2026-7001"
		)
		site_data.attach(invoice, "RE-2026-7001.pdf")
		first = self.regular_of_the_earlier_month(invoice)
		(issued,) = frappe.get_all("Document Store ID", filters={"voucher_no": invoice.name}, pluck="name")
		original_rows = [
			booking
			for booking in json.loads(first.input_json)["bookings"]
			if booking["voucher"].endswith(invoice.name)
		]

		invoice.reload()
		invoice.cancel()
		doc = self.this_month()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		(row,) = doc.vouchers
		self.assertEqual(
			(row.voucher_no, row.change_kind, row.document_id), (invoice.name, registry.REVERSAL, issued)
		)
		data = json.loads(doc.input_json)
		(voucher,) = data["vouchers"]
		self.assertEqual((voucher["reversal"], voucher["gross_amount"]), (True, "-119.00"))
		self.assertNotIn("file", voucher)
		self.assertEqual(
			[
				(b["amount"], b["side"], b["account"], b["contra_account"], b["document_number"])
				for b in data["bookings"]
			],
			[
				(
					b["amount"],
					"H" if b["side"] == "S" else "S",
					b["account"],
					b["contra_account"],
					b["document_number"],
				)
				for b in original_rows
			],
		)
		self.assertEqual({b["date"] for b in data["bookings"]}, {str(self.today)})
		self.assertTrue(all(b["text"].startswith("Storno ") for b in data["bookings"]))
		self.assertEqual({b["document_number"] for b in data["bookings"]}, {"RE-2026-7001"})

		doc = self.submit(doc)
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		self.assertEqual([row.kind for row in doc.files], ["Batch"])
		self.assertEqual({row[19] for row in batch_rows(doc)}, {f'BEDI "{issued}"'})
		self.assertEqual(frappe.db.count("Document Store ID", {"voucher_no": invoice.name}), 1)
		self.assertEqual(frappe.db.get_value("Document Store ID", issued, "state"), registry.HANDED_OVER)

	def test_an_amended_voucher_is_a_voucher_of_its_own_with_its_own_id(self):
		invoice = site_data.purchase_invoice(
			str(self.earlier), [site_data._tax("1576", rate=19)], bill_no="RE-2026-7002"
		)
		site_data.attach(invoice, "RE-2026-7002.pdf")
		self.regular_of_the_earlier_month(invoice)
		(original_id,) = frappe.get_all(
			"Document Store ID", filters={"voucher_no": invoice.name}, pluck="name"
		)
		invoice.reload()
		invoice.cancel()
		amended = frappe.copy_doc(invoice)
		amended.update(
			{
				"amended_from": invoice.name,
				"docstatus": 0,
				"posting_date": str(self.today),
				"bill_date": str(self.today),
				"due_date": str(self.today),
				"payment_schedule": [],
			}
		)
		amended.insert(ignore_permissions=True)
		amended.submit()
		site_data.attach(amended, "RE-2026-7002-neu.pdf", site_data.minimal_pdf("The amended invoice"))

		doc = self.submit(self.this_month())
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		kinds = {row.voucher_no: (row.change_kind, row.document_id) for row in doc.vouchers}
		self.assertEqual(kinds[invoice.name], (registry.REVERSAL, original_id))
		self.assertEqual(kinds[amended.name][0], registry.NEW)
		self.assertNotEqual(kinds[amended.name][1], original_id)
		self.assertTrue(kinds[amended.name][1])


class LateBase(HandoverTestCase):
	"""Helpers for hand-overs of earlier periods; a test class takes them from here, so that no test runs twice."""

	def voucher(self, day: str, bill_no: str):
		invoice = site_data.purchase_invoice(day, [site_data._tax("1576", rate=19)], bill_no=bill_no)
		site_data.attach(invoice, f"{bill_no}.pdf")
		return invoice

	def handed_over(self, date_from: str, date_to: str, purpose: str = registry.REGULAR):
		doc = self.submit(self.build(self.handover(date_from, date_to, purpose=purpose)))
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		return doc

	def cancel_on(self, invoice, day: str) -> None:
		originals = frappe.get_all("GL Entry", filters={"voucher_no": invoice.name}, pluck="name")
		invoice.reload()
		invoice.cancel()
		reversing = frappe.get_all(
			"GL Entry", filters={"voucher_no": invoice.name, "name": ["not in", originals]}, pluck="name"
		)
		self.assertTrue(reversing)
		for name in reversing:
			frappe.db.set_value("GL Entry", name, "posting_date", day)

	def late_rows(self, doc, name: str) -> list[list[str]]:
		(row,) = [row for row in doc.files if row.file_name == name]
		self.assertEqual(row.kind, "Batch")
		content = frappe.get_doc("File", row.file).get_content(encodings=[])
		return list(csv.reader(io.StringIO(content.decode("cp1252"), newline=""), delimiter=";"))[2:]

	def stored_length(self, doc, length: int) -> None:
		data = json.loads(doc.input_json)
		data["company"]["account_length"] = length
		frappe.db.set_value("Handover", doc.name, "input_json", json.dumps(data))


class LateReversalTest(LateBase):
	"""A reversal dated in a period a submitted hand-over covered before goes out with the next regular hand-over, in a
	batch of its own for that period. The immutable ledger books a reversal on the day of the cancellation; a test
	moves its entries into the period it needs, as a cancellation booked back into that period would date them."""

	def test_cancelled_after_the_later_period_went_out_it_goes_out_late_and_only_once(self):
		invoice = self.voucher("2026-08-10", "RE-2026-8001")
		august = self.handed_over("2026-08-01", "2026-08-31")
		(issued,) = frappe.get_all("Document Store ID", filters={"voucher_no": invoice.name}, pluck="name")
		self.voucher("2026-09-10", "RE-2026-9001")
		september = self.handed_over("2026-09-01", "2026-09-30")
		self.cancel_on(invoice, "2026-09-20")
		self.voucher("2026-10-10", "RE-2026-1001")

		doc = self.build(self.handover("2026-10-01", "2026-10-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertEqual(
			(row.change_kind, row.original_handover, row.reversal_period, row.document_id),
			(registry.LATE_REVERSAL, august.name, "2026-09", issued),
		)
		late = next(row for row in self.findings(doc) if row["code"] == "late_reversal")
		self.assertIn(august.name, late["text"])
		self.assertIn(september.name, late["text"])

		doc = self.submit(doc)
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		rows = self.late_rows(doc, "EXTF_Buchungsstapel_2026-09-Storno.csv")
		originals = [
			b for b in json.loads(august.input_json)["bookings"] if b["voucher"].endswith(invoice.name)
		]
		self.assertEqual(
			[(r[0], r[1], r[6], r[7], r[9], r[19]) for r in rows],
			[
				(
					b["amount"].replace(".", ","),
					"H" if b["side"] == "S" else "S",
					b["account"],
					b["contra_account"],
					"2009",
					f'BEDI "{issued}"',
				)
				for b in originals
			],
		)
		self.assertEqual(frappe.db.count("Document Store ID", {"voucher_no": invoice.name}), 1)

		self.voucher("2026-11-10", "RE-2026-1101")
		later = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(later.build_status, "Built", self.findings(later))
		self.assertNotIn(invoice.name, [row.voucher_no for row in later.vouchers])
		later = self.submit(later)
		self.assertEqual(later.docstatus, 1, self.findings(later))
		self.assertFalse([row for row in later.files if "Storno" in row.file_name])

	def test_a_cancellation_booked_back_into_a_handed_over_period_goes_out_late(self):
		frappe.db.set_value("Tax Adviser Settings", site_data.COMPANY, "reversals", "General Reversal")
		invoice = self.voucher("2026-08-12", "RE-2026-8002")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-25")
		self.voucher("2026-09-12", "RE-2026-9002")
		doc = self.submit(self.build(self.handover("2026-09-01", "2026-09-30")))
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((row.change_kind, row.reversal_period), (registry.LATE_REVERSAL, "2026-08"))
		rows = self.late_rows(doc, "EXTF_Buchungsstapel_2026-08-Storno.csv")
		originals = [
			b for b in json.loads(august.input_json)["bookings"] if b["voucher"].endswith(invoice.name)
		]
		self.assertEqual(
			[(r[0], r[1], r[6], r[7], r[8], r[9], r[117]) for r in rows],
			[
				(
					b["amount"].replace(".", ","),
					"H" if b["side"] == "S" else "S",
					b["account"],
					b["contra_account"],
					b.get("tax_key") or "",
					"2508",
					"1",
				)
				for b in originals
			],
		)

	def test_a_voucher_handed_over_in_a_test_hand_over_only_has_no_late_reversal(self):
		invoice = self.voucher("2026-08-14", "RE-2026-8003")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-26")
		self.assertEqual(len(building.late_reversals(site_data.COMPANY, "2026-09-01")), 1)
		frappe.db.set_value("Handover", august.name, "purpose", registry.TEST)
		self.assertEqual(building.late_reversals(site_data.COMPANY, "2026-09-01"), [])

	def test_another_account_length_refuses_the_reversal_until_a_person_releases_it(self):
		invoice = self.voucher("2026-08-16", "RE-2026-8004")
		august = self.handed_over("2026-08-01", "2026-08-31")
		frappe.db.set_value("Handover", august.name, "ledger_rule_version", "0")
		self.stored_length(august, 5)
		self.cancel_on(invoice, "2026-09-20")
		self.voucher("2026-09-16", "RE-2026-9004")
		doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refused,) = [row for row in self.findings(doc) if row["code"] == "reversal_refused"]
		self.assertIn("account length 5", refused["text"])
		(row,) = doc.vouchers
		row.release_reason = "Storno bei der Kanzlei gebucht"
		doc.save()
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		rows = {row.voucher_no: row.change_kind for row in doc.vouchers}
		self.assertEqual(rows[invoice.name], registry.LEFT_OUT)

	def test_another_ledger_rule_does_not_refuse_the_reversal(self):
		invoice = self.voucher("2026-08-17", "RE-2026-8006")
		august = self.handed_over("2026-08-01", "2026-08-31")
		frappe.db.set_value("Handover", august.name, "ledger_rule_version", "0")
		self.cancel_on(invoice, "2026-09-21")
		self.voucher("2026-09-17", "RE-2026-9006")
		doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))

	def test_a_late_batch_takes_the_stored_account_length_and_refuses_a_mixed_one(self):
		first = self.voucher("2026-07-10", "RE-2026-7101")
		july = self.handed_over("2026-07-01", "2026-07-31")
		self.stored_length(july, 5)
		second = self.voucher("2026-08-10", "RE-2026-8101")
		self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(first, "2026-08-20")
		self.voucher("2026-09-10", "RE-2026-9101")
		alone = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(alone.build_status, "Built", self.findings(alone))
		late = json.loads(alone.input_json)["late_reversals"][0]
		self.assertEqual(late["company"]["account_length"], 5)
		self.cancel_on(second, "2026-08-21")
		mixed = self.build(alone)
		self.assertEqual(mixed.build_status, "Refused")
		self.assertTrue([row for row in self.findings(mixed) if row["code"] == "reversal_refused"])

	def test_a_stored_input_without_the_voucher_refuses_its_late_reversal(self):
		invoice = self.voucher("2026-08-19", "RE-2026-8007")
		august = self.handed_over("2026-08-01", "2026-08-31")
		data = json.loads(august.input_json)
		data["vouchers"] = [v for v in data["vouchers"] if not v["source"].endswith(invoice.name)]
		frappe.db.set_value("Handover", august.name, "input_json", json.dumps(data))
		self.cancel_on(invoice, "2026-08-28")
		self.voucher("2026-09-19", "RE-2026-9007")
		doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refused,) = [row for row in self.findings(doc) if row["code"] == "reversal_refused"]
		self.assertIn("does not hold the voucher", refused["text"])

	def test_a_late_reversal_in_a_closed_fiscal_year_is_warned_about(self):
		invoice = self.voucher("2026-08-20", "RE-2026-8008")
		self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-29")
		self.voucher("2026-09-20", "RE-2026-9008")
		with mock.patch.object(building, "closed_fiscal_year", return_value="Kanzleibote 2026"):
			doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		(warning,) = [row for row in self.findings(doc) if row["code"] == "late_in_closed_year"]
		self.assertIn("Kanzleibote 2026", warning["text"])

	def test_two_open_drafts_with_the_same_late_reversal_submit_it_once(self):
		invoice = self.voucher("2026-08-21", "RE-2026-8009")
		self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-30")
		self.voucher("2026-09-21", "RE-2026-9009")
		september = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.voucher("2026-10-21", "RE-2026-1009")
		october = self.build(self.handover("2026-10-01", "2026-10-31"))
		for doc in (september, october):
			self.assertIn(registry.LATE_REVERSAL, [row.change_kind for row in doc.vouchers])
		self.assertEqual(self.submit(september).docstatus, 1)
		october = self.submit(october)
		self.assertEqual(october.docstatus, 0)
		(refused,) = [row["detail"] for row in self.findings(october) if september.name in row["detail"]]
		self.assertIn("build this hand-over again", refused)
		october = self.build(october)
		self.assertNotIn(invoice.name, [row.voucher_no for row in october.vouchers])

	def test_a_period_built_again_with_the_ordinary_reversal_and_a_draft_with_the_late_one_submit_it_once(
		self,
	):
		invoice = self.voucher("2026-07-22", "RE-2026-7010")
		self.handed_over("2026-07-01", "2026-07-31")
		self.voucher("2026-08-22", "RE-2026-8010")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-25")
		self.voucher("2026-09-22", "RE-2026-9010")
		september = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertIn(registry.LATE_REVERSAL, [row.change_kind for row in september.vouchers])
		august.reload()
		august.cancel()
		again = self.build(self.handover("2026-08-01", "2026-08-31"))
		self.assertIn(registry.REVERSAL, [row.change_kind for row in again.vouchers])
		self.assertEqual(self.submit(again).docstatus, 1, self.findings(again))
		september = self.submit(september)
		self.assertEqual(september.docstatus, 0)
		self.assertTrue(
			[row for row in self.findings(september) if "build this hand-over again" in row["detail"]]
		)

	def test_a_period_built_again_after_the_late_reversal_went_out_leaves_the_reversal_out(self):
		invoice = self.voucher("2026-07-24", "RE-2026-7012")
		self.handed_over("2026-07-01", "2026-07-31")
		self.voucher("2026-08-24", "RE-2026-8012")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-26")
		self.voucher("2026-09-24", "RE-2026-9012")
		september = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertIn(registry.LATE_REVERSAL, [row.change_kind for row in september.vouchers])
		august.reload()
		august.cancel()
		again = self.build(self.handover("2026-08-01", "2026-08-31"))
		self.assertIn(registry.REVERSAL, [row.change_kind for row in again.vouchers])
		september = self.submit(september)
		self.assertEqual(september.docstatus, 1, self.findings(september))
		again = self.build(again)
		self.assertEqual(again.build_status, "Built", self.findings(again))
		self.assertNotIn(invoice.name, [row.voucher_no for row in again.vouchers])
		notes = [row["text"] for row in self.findings(again) if row["code"] == "reversal_out"]
		self.assertTrue([text for text in notes if september.name in text], notes)
		self.assertEqual(self.submit(again).docstatus, 1, self.findings(again))

	def test_a_kept_voucher_can_be_reversed_again(self):
		invoice = self.voucher("2026-08-23", "RE-2026-8011")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-09-06")
		self.voucher("2026-09-23", "RE-2026-9011")
		september = self.handed_over("2026-09-01", "2026-09-30")
		august.reload()
		august.cancel()
		rebuilt = self.submit(self.build(self.handover("2026-08-01", "2026-08-31")))
		self.assertEqual(rebuilt.docstatus, 1, self.findings(rebuilt))
		september.reload()
		september.cancel()
		again = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(again.build_status, "Built", self.findings(again))
		row = next(row for row in again.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((row.change_kind, row.original_handover), (registry.REVERSAL, rebuilt.name))

	def test_the_original_period_built_again_after_its_reversal_went_out_keeps_the_rows_handed_over(self):
		invoice = self.voucher("2026-08-18", "RE-2026-8005")
		august = self.handed_over("2026-08-01", "2026-08-31")
		(issued,) = frappe.get_all("Document Store ID", filters={"voucher_no": invoice.name}, pluck="name")
		self.cancel_on(invoice, "2026-09-05")
		self.voucher("2026-09-18", "RE-2026-9005")
		september = self.handed_over("2026-09-01", "2026-09-30")
		reversal = next(row for row in september.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((reversal.change_kind, reversal.original_handover), (registry.REVERSAL, august.name))
		august.reload()
		august.cancel()

		doc = self.build(self.handover("2026-08-01", "2026-08-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((row.original_handover, row.document_id), (august.name, issued))
		kept = [row["text"] for row in self.findings(doc) if row["code"] == "kept"]
		self.assertTrue([text for text in kept if september.name in text and august.name in text], kept)
		data = json.loads(doc.input_json)
		voucher = next(v for v in data["vouchers"] if v["source"].endswith(invoice.name))
		self.assertTrue(voucher["keeps_document"])
		originals = [
			b for b in json.loads(august.input_json)["bookings"] if b["voucher"].endswith(invoice.name)
		]
		self.assertEqual([b for b in data["bookings"] if b["voucher"].endswith(invoice.name)], originals)
