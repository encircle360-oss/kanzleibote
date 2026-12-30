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

from kanzleibote import registry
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
