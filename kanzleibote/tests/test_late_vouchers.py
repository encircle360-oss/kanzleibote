"""A voucher posted into a period after its regular hand-over was built goes out by itself with the next regular
hand-over, in a batch of its own for that period with its true posting date, its image and its document id, and
never twice: not with two drafts open, not when the carrying hand-over is cancelled and built again, not when the
earlier period is built again. A voucher posted late and cancelled before it went out goes out not at all."""

import json
from unittest import mock

import frappe

from kanzleibote import api, building, reading, registry
from kanzleibote.tests import site_data
from kanzleibote.tests.test_cancellation import LateReversalTest

LATE_BATCH = "EXTF_Buchungsstapel_2026-09-Nachtrag.csv"


def setUpModule():
	site_data.make()


class LateVoucherTest(LateReversalTest):
	def september(self):
		self.voucher("2026-09-03", "RE-2026-9101")
		return self.handed_over("2026-09-01", "2026-09-30")

	def late(self, bill_no: str = "RE-2026-9102"):
		return self.voucher("2026-09-15", bill_no)

	def october(self):
		self.voucher("2026-10-03", "RE-2026-1101")
		return self.build(self.handover("2026-10-01", "2026-10-31"))

	def kinds(self, doc) -> dict[str, str]:
		return {row.voucher_no: row.change_kind for row in doc.vouchers}

	def test_a_voucher_posted_into_a_handed_over_period_goes_out_late_once(self):
		september = self.september()
		invoice = self.late()
		doc = self.october()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((row.change_kind, row.reversal_period), (registry.LATE_VOUCHER, "2026-09"))
		notes = [r["text"] for r in self.findings(doc) if r["code"] == "late_voucher"]
		self.assertTrue([text for text in notes if "1 voucher(s)" in text and "2026-09" in text], notes)
		data = json.loads(doc.input_json)
		(part,) = data["late_vouchers"]
		self.assertEqual(
			(part["period"], part["belongs_to"], part["handover"]),
			("2026-09-Nachtrag", "2026-09", september.name),
		)
		self.assertEqual([v["source"] for v in part["vouchers"]], [f"Purchase Invoice {invoice.name}"])
		self.assertTrue(part["vouchers"][0]["file"])

		doc = self.submit(doc)
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertTrue(row.document_id)
		names = {row.file_name: row.kind for row in doc.files}
		self.assertEqual(names[LATE_BATCH], "Batch")
		self.assertEqual(names["package-2026-09-Nachtrag.zip"], "Package")
		rows = self.late_rows(doc, LATE_BATCH)
		self.assertEqual({(r[9], r[19]) for r in rows}, {("1509", f'BEDI "{row.document_id}"')})
		self.assertEqual(
			frappe.db.get_value("Document Store ID", row.document_id, "state"), registry.HANDED_OVER
		)
		state = registry.state(
			building.client_of(data),
			doc.purpose,
			building.live_ids(
				doc.company, doc.purpose, [registry.split(v["source"]) for v in reading.all_vouchers(data)]
			),
			{},
		)
		again = reading.assemble(
			data, [], json.loads(doc.file_records), state, doc.files_created_at, require_schema=False
		)
		stored = {
			row.file_name: frappe.get_doc("File", row.file).get_content(encodings=[]) for row in doc.files
		}
		rebuilt = {file.name: file.data() for file in again.handover.files}
		self.assertEqual(rebuilt[LATE_BATCH], stored[LATE_BATCH])

		self.voucher("2026-11-03", "RE-2026-1201")
		later = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(later.build_status, "Built", self.findings(later))
		self.assertNotIn(invoice.name, self.kinds(later))
		self.assertFalse(json.loads(later.input_json).get("late_vouchers"))

	def test_a_late_voucher_of_a_closed_fiscal_year_is_warned_about_not_refused(self):
		self.september()
		self.late()
		with mock.patch.object(building, "closed_fiscal_year", return_value="Kanzleibote 2026"):
			doc = self.october()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		(warning,) = [r for r in self.findings(doc) if r["code"] == "late_in_closed_year"]
		self.assertEqual(warning["level"], "warning")
		self.assertIn("Kanzleibote 2026", warning["text"])

	def test_two_drafts_open_at_once_carry_it_once(self):
		self.september()
		invoice = self.late()
		october = self.october()
		self.voucher("2026-11-03", "RE-2026-1202")
		november = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(self.kinds(october)[invoice.name], registry.LATE_VOUCHER)
		self.assertEqual(self.kinds(november)[invoice.name], registry.LATE_VOUCHER)
		self.assertEqual(self.submit(october).docstatus, 1)
		november = self.submit(november)
		self.assertEqual(november.docstatus, 0)
		self.assertTrue([r for r in self.findings(november) if october.name in r["text"]])
		november = self.build(november)
		self.assertEqual(november.build_status, "Built", self.findings(november))
		self.assertNotIn(invoice.name, self.kinds(november))

	def test_the_carrying_hand_over_cancelled_and_built_again_carries_it_again_once(self):
		self.september()
		invoice = self.late()
		october = self.submit(self.october())
		october.cancel()
		again = self.build(self.handover("2026-10-01", "2026-10-31"))
		self.assertEqual(again.build_status, "Built", self.findings(again))
		self.assertEqual(
			[row.change_kind for row in again.vouchers if row.voucher_no == invoice.name],
			[registry.LATE_VOUCHER],
		)

	def test_a_correction_of_the_earlier_period_does_not_take_it_and_it_stays_late_once(self):
		september = self.september()
		invoice = self.late()
		correction = self.build(
			self.handover("2026-09-01", "2026-09-30", purpose=registry.CORRECTION, corrects=september.name)
		)
		self.assertEqual(correction.build_status, "Refused")
		doc = self.october()
		self.assertEqual(
			[row.change_kind for row in doc.vouchers if row.voucher_no == invoice.name],
			[registry.LATE_VOUCHER],
		)

	def test_the_earlier_period_built_again_takes_it_from_an_open_draft(self):
		september = self.september()
		invoice = self.late()
		october = self.october()
		self.assertEqual(self.kinds(october)[invoice.name], registry.LATE_VOUCHER)
		september.reload()
		september.cancel()
		rebuilt = self.submit(self.build(self.handover("2026-09-01", "2026-09-30")))
		self.assertEqual(rebuilt.docstatus, 1, self.findings(rebuilt))
		self.assertEqual(self.kinds(rebuilt)[invoice.name], registry.NEW)
		october = self.submit(october)
		self.assertEqual(october.docstatus, 0)
		october = self.build(october)
		self.assertNotIn(invoice.name, self.kinds(october))

	def test_the_earlier_period_built_again_leaves_out_what_went_out_late(self):
		september = self.september()
		invoice = self.late()
		october = self.submit(self.october())
		self.assertEqual(october.docstatus, 1, self.findings(october))
		september.reload()
		september.cancel()
		rebuilt = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(rebuilt.build_status, "Built", self.findings(rebuilt))
		self.assertNotIn(invoice.name, self.kinds(rebuilt))
		left_out = [r["text"] for r in self.findings(rebuilt) if r["code"] == "late_voucher"]
		self.assertTrue([text for text in left_out if october.name in text], left_out)

	def test_a_late_voucher_cancelled_before_it_went_out_goes_out_not_at_all(self):
		self.september()
		invoice = self.late("RE-2026-9103")
		self.cancel_on(invoice, "2026-10-05")
		doc = self.october()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertNotIn(invoice.name, self.kinds(doc))
		self.assertTrue([r for r in self.findings(doc) if r["code"] == "cancelled_left_out"])

	def test_a_late_voucher_cancelled_after_it_went_out_is_reversed(self):
		self.september()
		invoice = self.late("RE-2026-9104")
		october = self.submit(self.october())
		late_rows = [
			b
			for b in json.loads(october.input_json)["late_vouchers"][0]["bookings"]
			if b["voucher"].endswith(invoice.name)
		]
		self.cancel_on(invoice, "2026-11-05")
		self.voucher("2026-11-03", "RE-2026-1203")
		doc = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		row = next(row for row in doc.vouchers if row.voucher_no == invoice.name)
		self.assertEqual((row.change_kind, row.original_handover), (registry.REVERSAL, october.name))
		data = json.loads(doc.input_json)
		self.assertEqual(
			[(b["amount"], b["side"]) for b in data["bookings"] if b["voucher"].endswith(invoice.name)],
			[(b["amount"], "H" if b["side"] == "S" else "S") for b in late_rows],
		)

	def test_what_waits_for_the_next_hand_over(self):
		handed = self.voucher("2026-09-02", "RE-2026-9106")
		self.september()
		invoice = self.late()
		self.cancel_on(handed, "2026-09-20")
		rows = [{k: row[k] for k in ("voucher", "kind", "period")} for row in api.waiting(site_data.COMPANY)]
		self.assertEqual(
			rows,
			[
				{
					"voucher": f"Purchase Invoice {handed.name}",
					"kind": registry.LATE_REVERSAL,
					"period": "2026-09",
				},
				{
					"voucher": f"Purchase Invoice {invoice.name}",
					"kind": registry.LATE_VOUCHER,
					"period": "2026-09",
				},
			],
		)
