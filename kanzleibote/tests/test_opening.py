"""The first hand-over after starting the books in ERPNext: the opening journal entry and the opening invoices,
marked as opening entries and dated on the first day of the books, are left out with one note and recorded as Left
Out, since the tax office carries the opening balances and the open items in its own books; a later payment of an
opening invoice goes out with that invoice's number; an opening entry dated in a later period is never late."""

import json

import frappe

from kanzleibote import api, building, delivery, portal, registry
from kanzleibote.tests import site_data
from kanzleibote.tests.test_handover import HandoverTestCase


def setUpModule():
	site_data.make()


class OpeningTest(HandoverTestCase):
	def opening_invoice(self, day: str, name: str):
		invoice = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": site_data.COMPANY,
				"customer": site_data.CUSTOMER,
				"posting_date": day,
				"set_posting_time": 1,
				"due_date": day,
				"is_opening": "Yes",
				"currency": "EUR",
				"conversion_rate": 1,
				"debit_to": frappe.get_cached_value(
					"Company", site_data.COMPANY, "default_receivable_account"
				),
				"items": [
					{
						"item_name": "Eröffnung",
						"description": "Eröffnungsposten",
						"qty": 1,
						"rate": 500,
						"uom": "Nos",
						"conversion_factor": 1,
						"income_account": site_data.account("9000"),
						"cost_center": site_data.cost_center(),
					}
				],
			}
		)
		invoice.insert(ignore_permissions=True, set_name=name)
		invoice.submit()
		return invoice

	def kinds(self, doc) -> dict[str, str]:
		return {row.voucher_no: row.change_kind for row in doc.vouchers}

	def test_the_opening_is_left_out_and_a_later_payment_names_the_opening_invoice(self):
		opening = site_data.journal_entry(
			"2026-01-01",
			[(site_data.account("1200"), 1000, 0), (site_data.account("9000"), 0, 1000)],
			is_opening="Yes",
		)
		invoice = self.opening_invoice("2026-01-01", "RE-2025-0815")
		other = site_data.journal_entry(
			"2026-01-05", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		doc = self.build(self.handover("2026-01-01", "2026-01-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		kinds = self.kinds(doc)
		self.assertEqual(
			(kinds[opening.name], kinds[invoice.name], kinds[other.name]),
			(registry.LEFT_OUT, registry.LEFT_OUT, registry.NEW),
		)
		(note,) = [row for row in self.findings(doc) if row["code"] == "opening_left_out"]
		self.assertIn("2 opening voucher(s)", note["text"])
		data = json.loads(doc.input_json)
		self.assertEqual([v["source"] for v in data["vouchers"]], [f"Journal Entry {other.name}"])
		self.assertEqual(self.submit(doc).docstatus, 1)

		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		payment = get_payment_entry("Sales Invoice", invoice.name, bank_account=site_data.account("1200"))
		payment.update(
			{"posting_date": "2026-02-10", "reference_no": "KB-ZAHLUNG-9", "reference_date": "2026-02-10"}
		)
		payment.insert(ignore_permissions=True)
		payment.submit()
		april = self.build(self.handover("2026-02-01", "2026-02-28"))
		self.assertEqual(april.build_status, "Built", self.findings(april))
		rows = [b for b in json.loads(april.input_json)["bookings"] if b["voucher"].endswith(payment.name)]
		self.assertEqual({b["document_number"] for b in rows}, {"RE-2025-0815"})

	def test_an_opening_entry_on_another_day_is_refused_until_a_person_releases_it_and_is_never_late(self):
		site_data.journal_entry(
			"2026-05-04", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		may = self.submit(self.build(self.handover("2026-05-01", "2026-05-31")))
		self.assertEqual(may.docstatus, 1, self.findings(may))
		correction = site_data.journal_entry(
			"2026-05-20",
			[(site_data.account("1200"), 50, 0), (site_data.account("9000"), 0, 50)],
			is_opening="Yes",
		)
		site_data.journal_entry(
			"2026-06-04", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		june = self.build(self.handover("2026-06-01", "2026-06-30"))
		self.assertEqual(june.build_status, "Refused")
		(refusal,) = [row for row in self.findings(june) if correction.name in row["voucher"]]
		self.assertEqual(refusal["code"], "opening_not_first_day")
		(row,) = [row for row in june.vouchers if row.voucher_no == correction.name]
		self.assertEqual(row.release_kind, "Opening Entry")
		row.release_reason = "Korrektur der Eröffnung nach dem Jahresabschluss"
		june.save()
		june = self.build(june)
		self.assertEqual(june.build_status, "Built", self.findings(june))
		self.assertEqual(self.kinds(june)[correction.name], registry.LEFT_OUT)
		self.assertEqual(self.submit(june).docstatus, 1, self.findings(june))
		self.assertEqual(building.late_vouchers(site_data.COMPANY, "2026-07-01"), [])

	def test_a_period_with_only_the_opening_is_built_and_submitted_without_files(self):
		opening = site_data.journal_entry(
			"2026-01-01",
			[(site_data.account("1200"), 1000, 0), (site_data.account("9000"), 0, 1000)],
			is_opening="Yes",
		)
		doc = self.build(self.handover("2026-01-01", "2026-01-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual(self.kinds(doc), {opening.name: registry.LEFT_OUT})
		(note,) = [row for row in self.findings(doc) if row["code"] == "nothing_to_hand_over"]
		self.assertIn("1 voucher(s) left out", note["text"])
		doc = self.submit(doc)
		self.assertEqual((doc.docstatus, len(doc.files)), (1, 0), self.findings(doc))
		with self.assertRaises(frappe.ValidationError) as refused:
			api.download(doc.name)
		self.assertIn("carries no file", str(refused.exception))
		delivery.deliver(doc.name)
		delivery.check(doc.name)
		frappe.db.delete("Email Queue", {"reference_name": doc.name})
		portal.notify(doc.name)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": doc.name}))
		site_data.journal_entry(
			"2026-01-10", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		site_data.journal_entry(
			"2026-02-04", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		february = self.build(self.handover("2026-02-01", "2026-02-28"))
		self.assertEqual(february.build_status, "Built", self.findings(february))
		self.assertTrue(json.loads(february.input_json).get("late_vouchers"))

	def test_an_empty_period_with_a_late_voucher_says_that_the_hand_over_carries_earlier_periods(self):
		site_data.journal_entry(
			"2026-01-05", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		self.assertEqual(self.submit(self.build(self.handover("2026-01-01", "2026-01-31"))).docstatus, 1)
		site_data.journal_entry(
			"2026-01-12", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		february = self.build(self.handover("2026-02-01", "2026-02-28"))
		self.assertEqual(february.build_status, "Built", self.findings(february))
		(note,) = [row for row in self.findings(february) if row["code"] == "nothing_to_hand_over"]
		self.assertTrue(note["text"].startswith("nothing of this period itself"), note)
		self.assertTrue(self.submit(february).files)

	def test_a_cancelled_opening_voucher_is_named_so(self):
		site_data.journal_entry(
			"2026-03-04", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		self.submit(self.build(self.handover("2026-03-01", "2026-03-31")))
		opening = site_data.journal_entry(
			"2026-03-20",
			[(site_data.account("1200"), 50, 0), (site_data.account("9000"), 0, 50)],
			is_opening="Yes",
		)
		originals = frappe.get_all("GL Entry", filters={"voucher_no": opening.name}, pluck="name")
		opening.reload()
		opening.cancel()
		for name in frappe.get_all(
			"GL Entry", filters={"voucher_no": opening.name, "name": ["not in", originals]}, pluck="name"
		):
			frappe.db.set_value("GL Entry", name, "posting_date", "2026-04-02")
		site_data.journal_entry(
			"2026-04-04", [(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)]
		)
		april = self.build(self.handover("2026-04-01", "2026-04-30"))
		self.assertEqual(april.build_status, "Built", self.findings(april))
		self.assertTrue(
			[row for row in self.findings(april) if row["code"] == "opening_cancelled"], self.findings(april)
		)
