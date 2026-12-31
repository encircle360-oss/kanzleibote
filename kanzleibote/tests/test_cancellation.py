"""A voucher cancelled after its hand-over, on a site with the immutable ledger: its reversal is booked on the day of
the cancellation, and the regular hand-over of that period carries it as the rows the tax office has, turned around,
linked to the original document id, with the original's Belegfeld 1 and a booking text that names the cancellation;
no new id and no new image. Cancelled before any hand-over within one period, a voucher is left out as before; an
amended voucher is a voucher of its own with an id of its own."""

import csv
import io
import json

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


class LateReversalTest(HandoverTestCase):
	"""A reversal dated in a period a submitted hand-over covered before goes out with the next regular hand-over, in a
	batch of its own for that period. The immutable ledger books a reversal on the day of the cancellation; a test
	moves its entries into the period it needs, as a cancellation booked back into that period would date them."""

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
			[(r[1], r[6], r[9], r[117]) for r in rows],
			[(b["side"], b["account"], "2508", "1") for b in originals],
		)

	def test_a_voucher_handed_over_in_a_test_hand_over_only_has_no_late_reversal(self):
		invoice = self.voucher("2026-08-14", "RE-2026-8003")
		august = self.handed_over("2026-08-01", "2026-08-31")
		self.cancel_on(invoice, "2026-08-26")
		self.assertEqual(len(building.late_reversals(site_data.COMPANY, "2026-09-01")), 1)
		frappe.db.set_value("Handover", august.name, "purpose", registry.TEST)
		self.assertEqual(building.late_reversals(site_data.COMPANY, "2026-09-01"), [])

	def test_another_account_length_or_ledger_rule_refuses_the_reversal_until_a_person_releases_it(self):
		invoice = self.voucher("2026-08-16", "RE-2026-8004")
		august = self.handed_over("2026-08-01", "2026-08-31")
		frappe.db.set_value("Handover", august.name, "ledger_rule_version", "0")
		self.cancel_on(invoice, "2026-08-27")
		self.voucher("2026-09-16", "RE-2026-9004")
		doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refused,) = [row for row in self.findings(doc) if row["code"] == "reversal_refused"]
		self.assertIn("ledger rule 0", refused["text"])
		(row,) = doc.vouchers
		row.release_reason = "Storno bei der Kanzlei gebucht"
		doc.save()
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		rows = {row.voucher_no: row.change_kind for row in doc.vouchers}
		self.assertEqual(rows[invoice.name], registry.LEFT_OUT)
		self.assertFalse([row for row in doc.files if "Storno" in (row.file_name or "")])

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
