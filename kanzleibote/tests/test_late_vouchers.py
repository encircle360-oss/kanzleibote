"""A voucher posted into a period after its regular hand-over was built goes out by itself with the next regular
hand-over, in a batch of its own for that period with its true posting date, its image and its document id, and
never twice: not with two drafts open, not when the carrying hand-over is cancelled and built again, not when the
earlier period is built again. A voucher posted late and cancelled before it went out goes out not at all."""

import json
from unittest import mock

import frappe

from kanzleibote import api, building, reading, registry
from kanzleibote.tests import site_data
from kanzleibote.tests.test_cancellation import LateBase

LATE_BATCH = "EXTF_Buchungsstapel_2026-09-Nachtrag.csv"


def setUpModule():
	site_data.make()


class LateVoucherBase(LateBase):
	"""Helpers for late vouchers."""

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

	def ledger_entry(self, voucher_type: str, voucher_no: str, day: str) -> None:
		"""A posted voucher of a type the app does not hand over, with one ledger entry, written straight to the
		database: such vouchers need setups the tests do not have."""
		frappe.get_doc(
			{"doctype": voucher_type, "name": voucher_no, "company": site_data.COMPANY, "docstatus": 1}
		).db_insert()
		for account, debit, credit in (
			(site_data.account("4930"), 10, 0),
			(site_data.account("1200"), 0, 10),
		):
			frappe.get_doc(
				{
					"doctype": "GL Entry",
					"company": site_data.COMPANY,
					"posting_date": day,
					"account": account,
					"debit": debit,
					"credit": credit,
					"debit_in_account_currency": debit,
					"credit_in_account_currency": credit,
					"voucher_type": voucher_type,
					"voucher_no": voucher_no,
					"is_cancelled": 0,
				}
			).db_insert()

	def zero_journal(self, name: str, day: str, number: str = "4930") -> None:
		"""A posted Journal Entry whose ledger entries net to zero on one account, written straight to the database:
		ERPNext merges such entries away when it posts them itself."""
		frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"name": name,
				"company": site_data.COMPANY,
				"posting_date": day,
				"voucher_type": "Journal Entry",
				"title": "Nullbuchung",
				"docstatus": 1,
			}
		).db_insert()
		for debit, credit in ((10, 0), (0, 10)):
			frappe.get_doc(
				{
					"doctype": "GL Entry",
					"company": site_data.COMPANY,
					"posting_date": day,
					"account": site_data.account(number),
					"debit": debit,
					"credit": credit,
					"debit_in_account_currency": debit,
					"credit_in_account_currency": credit,
					"voucher_type": "Journal Entry",
					"voucher_no": name,
					"is_cancelled": 0,
				}
			).db_insert()


class LateVoucherTest(LateVoucherBase):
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
		self.assertEqual(
			[(r[0], r[1], r[6], r[7], r[9], r[19]) for r in rows],
			[
				(
					b["amount"].replace(".", ","),
					b["side"],
					b["account"],
					b["contra_account"],
					"1509",
					f'BEDI "{row.document_id}"',
				)
				for b in part["bookings"]
			],
		)
		self.assertEqual({b["voucher"] for b in part["bookings"]}, {f"Purchase Invoice {invoice.name}"})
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

	def test_the_year_end_closing_is_never_late(self):
		self.september()
		self.ledger_entry("Period Closing Voucher", "KB-PCV-0001", "2026-09-30")
		self.assertEqual(building.late_vouchers(site_data.COMPANY, "2026-10-01"), [])
		doc = self.october()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))

	def test_a_late_voucher_of_a_kind_not_handed_over_refuses_like_in_its_period_until_it_is_cancelled(self):
		self.september()
		self.ledger_entry("Stock Entry", "KB-STE-0001", "2026-09-21")
		doc = self.october()
		self.assertEqual(doc.build_status, "Refused")
		self.assertTrue(
			[
				r
				for r in self.findings(doc)
				if "KB-STE-0001" in r["voucher"] + r["detail"] and "stock vouchers" in r["detail"]
			],
			self.findings(doc),
		)
		(row,) = [
			row for row in api.waiting(site_data.COMPANY) if row["voucher"] == "Stock Entry KB-STE-0001"
		]
		self.assertEqual((row["kind"], row["period"]), (registry.LATE_VOUCHER, "2026-09"))
		self.assertIn("stock vouchers", row["note"])
		frappe.db.set_value("Stock Entry", "KB-STE-0001", "docstatus", 2)
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))

	def test_a_voucher_whose_entries_were_created_before_the_hand_over_was_built_is_found(self):
		september = self.september()
		invoice = self.late("RE-2026-9107")
		earlier = frappe.utils.add_to_date(september.built_at, seconds=-30)
		frappe.db.sql("update `tabGL Entry` set creation=%s where voucher_no=%s", (earlier, invoice.name))
		doc = self.october()
		self.assertEqual(self.kinds(doc)[invoice.name], registry.LATE_VOUCHER)

	def test_plain_documents_of_a_late_part_carry_its_period_and_mark(self):
		frappe.db.set_value("Tax Adviser Settings", site_data.COMPANY, "store_version", "New")
		self.september()
		self.late("RE-1001")
		current = site_data.purchase_invoice(
			"2026-10-04", [site_data._tax("1576", rate=19)], bill_no="RE-1001"
		)
		site_data.attach(current, "RE-1001-oktober.pdf")
		doc = self.submit(self.october())
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		names = [row.file_name for row in doc.files if row.kind == "Plain Document"]
		self.assertIn("RE-1001.pdf", names)
		self.assertIn("RE-1001_2026-09-Nachtrag.pdf", names)
		self.assertEqual(len(names), len(set(names)))

	def test_what_waits_is_shown_only_to_who_may_read_the_settings_of_the_company(self):
		self.september()
		self.late()
		stranger = site_data.make_user(
			"kanzleibote-waiting@example.com", ["Kanzleibote User"], [site_data.SECOND_COMPANY]
		)
		with site_data.as_user(stranger), self.assertRaises(frappe.PermissionError):
			api.waiting(site_data.COMPANY)


class LateQueryTest(LateVoucherBase):
	def test_the_ledger_query_returns_only_vouchers_no_hand_over_carries(self):
		self.voucher("2026-09-04", "RE-2026-9201")
		self.voucher("2026-09-05", "RE-2026-9202")
		september = self.september()
		invoice = self.late("RE-2026-9203")
		covering = frappe.get_all(
			"Handover", filters={"name": september.name}, fields=["name", "date_from", "date_to"]
		)
		self.assertEqual(
			list(building.uncarried(site_data.COMPANY, covering)), [("Purchase Invoice", invoice.name)]
		)

	def test_a_voucher_whose_entries_net_to_zero_is_recorded_as_left_out_and_never_late(self):
		self.zero_journal("KB-JV-0001", "2026-09-06")
		september = self.september()
		row = next(row for row in september.vouchers if row.voucher_no == "KB-JV-0001")
		self.assertEqual(row.change_kind, registry.LEFT_OUT)
		self.assertEqual(building.late_vouchers(site_data.COMPANY, "2026-10-01"), [])

	def test_a_voucher_netting_to_zero_from_before_is_left_out_of_the_late_read_before_any_check(self):
		self.september()
		self.zero_journal("KB-JV-0002", "2026-09-07", "1200")
		frappe.db.set_value("Account", site_data.account("1200"), "account_number", "")
		doc = self.october()
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertNotIn("KB-JV-0002", [row.voucher_no for row in doc.vouchers])
		self.assertFalse([r for r in self.findings(doc) if "KB-JV-0002" in r["voucher"] + r["text"]])

	def test_a_late_voucher_of_a_type_not_handed_over_names_its_period(self):
		self.september()
		self.ledger_entry("Stock Entry", "KB-STE-0002", "2026-09-23")
		doc = self.october()
		(refusal,) = [r for r in self.findings(doc) if "KB-STE-0002" in r["voucher"] + r["text"]]
		self.assertIn("in the period 2026-09", refusal["text"])


class YearEndClosingTest(LateVoucherBase):
	def test_a_period_with_the_year_end_closing_builds_without_its_entries(self):
		invoice = self.voucher("2026-12-05", "RE-2026-1205")
		self.ledger_entry("Period Closing Voucher", "KB-PCV-0002", "2026-12-30")
		doc = self.build(self.handover("2026-12-01", "2026-12-30"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual([row.voucher_no for row in doc.vouchers], [invoice.name])
		data = json.loads(doc.input_json)
		self.assertFalse([b for b in data["bookings"] if "KB-PCV-0002" in b["voucher"]])
		(note,) = [row for row in self.findings(doc) if row["code"] == "year_end_closing"]
		self.assertIn("KB-PCV-0002", note["voucher"] + note["text"])
		doc = self.submit(doc)
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		(batch,) = [row for row in doc.files if row.kind == "Batch"]
		content = frappe.get_doc("File", batch.file).get_content(encodings=[]).decode("cp1252")
		self.assertNotIn("KB-PCV-0002", content)
		self.assertEqual(len(content.splitlines()) - 2, len(data["bookings"]))
