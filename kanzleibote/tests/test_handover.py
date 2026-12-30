"""A hand-over on a site with ERPNext, from its settings to the download: a draft for a company and a period, the
build in its job with the refusals as rows and the release of an invoice without image, the submit that commits the
document ids before it stores the files, the download, the registry that keeps one live id per voucher in the
database, two companies with the same numbers and a person who may act for one of them only.

The jobs run here in the test's own transaction: the commit between the ids and the files is replaced by nothing,
and the vendor's schema is not required, since the CI fetches it for the format package only."""

import json
import os
from unittest import mock

import frappe
from kanzleibote_format import batch

from kanzleibote import api, building, connections, handover_rules, registry
from kanzleibote.findings import SETTLED_CANCELLATION, WITHOUT_IMAGE
from kanzleibote.tests import site_data
from kanzleibote.tests.site_data import SiteTestCase, account

MANAGER, USER = "Kanzleibote Manager", "Kanzleibote User"


def setUpModule():
	site_data.make()


class HandoverTestCase(SiteTestCase):
	def setUp(self):
		super().setUp()
		for target, value in (("schema_required", False), ("commit_ids", None)):
			patcher = mock.patch.object(building, target, return_value=value)
			patcher.start()
			self.addCleanup(patcher.stop)
		self.enqueued = []
		patcher = mock.patch(
			"frappe.enqueue", side_effect=lambda *args, **kwargs: self.enqueued.append(kwargs)
		)
		patcher.start()
		self.addCleanup(patcher.stop)

	def handover(self, date_from: str, date_to: str, company: str = site_data.COMPANY, **values):
		return frappe.get_doc(
			{"doctype": "Handover", "company": company, "date_from": date_from, "date_to": date_to, **values}
		).insert(ignore_permissions=True)

	def build(self, doc):
		building.build(doc.name, doc.company)
		return frappe.get_doc("Handover", doc.name)

	def submit(self, doc):
		building.submit(doc.name, doc.company)
		return frappe.get_doc("Handover", doc.name)

	def findings(self, doc) -> list[dict]:
		return json.loads(doc.findings or "[]")


class FlowTest(HandoverTestCase):
	def test_from_the_draft_to_the_download(self):
		invoice = site_data.simple_sales_invoice("2026-01-05")
		purchase = site_data.purchase_invoice(
			"2026-01-07", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
		)
		image = site_data.attach(purchase, "RE-2026-0815.pdf")
		doc = self.handover("2026-01-01", "2026-01-31")
		self.assertEqual((doc.name, doc.period, doc.build_status), ("KBM-2026-01", "2026-01", "Not Built"))

		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Refused")
		(refusal,) = [row for row in self.findings(doc) if row["level"] == "refusal"]
		self.assertEqual((refusal["voucher"], refusal["code"]), (f"Sales Invoice {invoice.name}", "no_image"))
		self.assertTrue(refusal["way_out"])
		(row,) = doc.vouchers
		self.assertEqual(
			(row.voucher_type, row.voucher_no, row.release_kind, row.release_reason),
			("Sales Invoice", invoice.name, WITHOUT_IMAGE, None),
		)
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 0)

		row.release_reason = "Rechnung nur auf Papier"
		doc.save()
		self.assertEqual((doc.vouchers[0].released_by, doc.build_status), ("Administrator", "Not Built"))
		self.assertTrue(doc.vouchers[0].released_at)

		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		rows = {row.voucher_no: row for row in doc.vouchers}
		self.assertEqual(rows[invoice.name].release_reason, "Rechnung nur auf Papier")
		self.assertFalse(rows[invoice.name].content_hash)
		self.assertEqual((rows[purchase.name].change_kind, rows[purchase.name].document_id), ("New", None))
		self.assertEqual(len(registry.hashes(rows[purchase.name].content_hash)), 1)
		self.assertEqual((rows[purchase.name].row_count, float(rows[purchase.name].amount)), (2, 119.0))
		data = json.loads(doc.input_json)
		self.assertEqual({voucher["number"] for voucher in data["vouchers"]}, {invoice.name, purchase.name})
		self.assertEqual(json.loads(doc.file_records), {os.path.abspath(image.get_full_path()): image.name})
		self.assertTrue(doc.format_version and doc.ledger_rule_version and doc.input_hash and doc.fingerprint)
		self.assertFalse(doc.files_created_at)
		self.assertTrue(any(row["code"] == "released" for row in self.findings(doc)))
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 0)

		with self.assertRaises(frappe.ValidationError):
			doc.submit()

		api.submit(doc.name)
		self.assertEqual(self.enqueued[-1]["name"], doc.name)
		doc = self.submit(doc)
		self.assertEqual(doc.docstatus, 1)
		self.assertTrue(doc.files_created_at)
		(issued,) = frappe.get_all("Document Store ID", filters={"company": site_data.COMPANY}, fields=["*"])
		self.assertEqual(
			(issued.voucher_type, issued.voucher_no, issued.state, issued.issued_by, issued.purpose),
			("Purchase Invoice", purchase.name, registry.HANDED_OVER, doc.name, registry.REGULAR),
		)
		self.assertEqual(
			issued.live_key,
			registry.live_key(site_data.COMPANY, "Purchase Invoice", purchase.name, registry.REGULAR),
		)
		self.assertEqual(
			{row.voucher_no: row.document_id for row in doc.vouchers}[purchase.name], issued.name
		)
		files = {row.kind: row for row in doc.files}
		self.assertEqual(sorted(files), [handover_rules.BATCH, handover_rules.PACKAGE])
		self.assertEqual(files[handover_rules.BATCH].file_name, batch.file_name("2026-01"))
		stored = frappe.get_doc("File", files[handover_rules.BATCH].file)
		self.assertEqual(
			(stored.is_private, stored.attached_to_doctype, stored.attached_to_name),
			(1, "Handover", doc.name),
		)
		with open(stored.get_full_path(), "rb") as file:
			self.assertIn(f'"{issued.name}"', file.read().decode("cp1252"))

		api.download(doc.name, files[handover_rules.PACKAGE].name)
		self.assertEqual(frappe.local.response.filename, files[handover_rules.PACKAGE].file_name)
		self.assertEqual(len(frappe.local.response.filecontent), files[handover_rules.PACKAGE].size)
		self.assertEqual(
			frappe.db.get_value("Handover File", files[handover_rules.PACKAGE].name, "state"), "Downloaded"
		)
		api.download(doc.name)
		self.assertEqual(frappe.local.response.filename, f"{doc.name}.zip")
		self.assertEqual(doc.currency, "EUR")
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("File", files[handover_rules.BATCH].file)

		with self.assertRaises(frappe.ValidationError):
			self.handover("2026-01-15", "2026-02-15")

	def test_a_change_after_the_build_needs_another_build(self):
		purchase = site_data.purchase_invoice("2026-02-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.build(self.handover("2026-02-01", "2026-02-28"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		later = site_data.purchase_invoice("2026-02-10", [site_data._tax("1576", rate=19)])
		site_data.attach(later, "spaeter.pdf")
		doc = self.submit(doc)
		self.assertEqual((doc.docstatus, doc.build_status), (0, "Not Built"))
		self.assertEqual(self.findings(doc)[0]["code"], "changed")
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 0)
		doc = self.submit(self.build(doc))
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 2)

	def test_a_voucher_of_a_submitted_regular_hand_over_goes_into_no_other(self):
		purchase = site_data.purchase_invoice("2026-03-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		first = self.submit(self.build(self.handover("2026-03-01", "2026-03-15")))
		self.assertEqual(first.docstatus, 1)
		frappe.db.set_value("Handover", first.name, {"date_to": "2026-03-02"}, update_modified=False)
		second = self.build(self.handover("2026-03-03", "2026-03-31"))
		self.assertEqual(second.build_status, "Refused")
		(refusal,) = self.findings(second)
		self.assertEqual(
			(refusal["code"], refusal["voucher"]),
			("in_regular_handover", f"Purchase Invoice {purchase.name}"),
		)

	def test_a_cancelled_hand_over_keeps_its_ids_and_the_next_one_repeats_them(self):
		purchase = site_data.purchase_invoice("2026-04-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		first = self.submit(self.build(self.handover("2026-04-01", "2026-04-30")))
		first.cancel()
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("Handover", first.name)
		(issued,) = frappe.get_all("Document Store ID", filters={"company": site_data.COMPANY}, pluck="name")
		second = self.build(self.handover("2026-04-01", "2026-04-30"))
		self.assertEqual(second.name, "KBM-2026-04-2")
		(row,) = second.vouchers
		self.assertEqual((row.change_kind, row.document_id), (registry.REPEATED, issued))
		second = self.submit(second)
		self.assertEqual(second.vouchers[0].document_id, issued)
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 1)

	def test_a_settled_cancellation_is_released_and_left_out(self):
		"""The invoice is cancelled today, so its reversal falls outside the period of its original."""
		invoice = site_data.simple_sales_invoice("2026-05-04")
		invoice.reload()
		invoice.cancel()
		purchase = site_data.purchase_invoice("2026-05-06", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.build(self.handover("2026-05-01", "2026-05-31"))
		self.assertEqual(doc.build_status, "Refused")
		self.assertEqual(self.findings(doc)[0]["code"], "cancelled_across_periods")
		(row,) = doc.vouchers
		self.assertEqual(row.release_kind, SETTLED_CANCELLATION)
		row.release_reason = "Storno bei der Kanzlei gebucht"
		doc.save()
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		rows = {row.voucher_no: row for row in doc.vouchers}
		self.assertEqual(
			(rows[invoice.name].change_kind, rows[invoice.name].release_reason),
			(registry.LEFT_OUT, "Storno bei der Kanzlei gebucht"),
		)
		self.assertEqual(rows[purchase.name].change_kind, registry.NEW)
		self.assertNotIn(
			invoice.name, {voucher["number"] for voucher in json.loads(doc.input_json)["vouchers"]}
		)
		doc = self.submit(doc)
		# ERPNext refuses deleting a cancelled voucher while the immutable ledger is on; the app refuses it as well,
		# for a site that turns the ledger off later.
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("Sales Invoice", invoice.name)
		frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", 0)
		with self.assertRaises(frappe.ValidationError) as refused:
			frappe.delete_doc("Sales Invoice", invoice.name)
		self.assertIn(doc.name, str(refused.exception))
		self.assertTrue(frappe.db.exists("Sales Invoice", invoice.name))

	def test_a_correction_is_refused_with_its_sentence(self):
		purchase = site_data.purchase_invoice("2026-06-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		regular = self.submit(self.build(self.handover("2026-06-01", "2026-06-30")))
		correction = self.handover("2026-06-01", "2026-06-30", purpose="Correction", corrects=regular.name)
		self.assertEqual(correction.name, "KBM-2026-06-C1")
		correction = self.build(correction)
		self.assertEqual(self.findings(correction)[0]["code"], "correction")
		with self.assertRaises(frappe.ValidationError):
			self.handover("2026-06-01", "2026-06-30", purpose="Correction")

	def test_the_new_store_version_hands_plain_files_without_ids(self):
		purchase = site_data.purchase_invoice(
			"2026-07-03", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0901"
		)
		image = site_data.attach(purchase, "beleg.pdf")
		frappe.db.set_value("Tax Adviser Settings", site_data.COMPANY, "store_version", "New")
		doc = self.submit(self.build(self.handover("2026-07-01", "2026-07-31")))
		self.assertEqual((doc.docstatus, doc.store_version), (1, "new"))
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 0)
		plain = {row.kind: row for row in doc.files}[handover_rules.PLAIN_DOCUMENT]
		self.assertEqual((plain.file_name, plain.source_file), ("RE-2026-0901.pdf", image.name))
		self.assertEqual(doc.vouchers[0].document_id, None)

		# The hand-over keeps its own copy: what happens to the voucher's attachment does not change what went out.
		copy = frappe.get_doc("File", plain.file)
		self.assertNotEqual(copy.name, image.name)
		self.assertEqual(
			(copy.attached_to_doctype, copy.attached_to_name, copy.is_private), ("Handover", doc.name, 1)
		)
		frappe.db.delete("File", image.name)
		api.download(doc.name, plain.name)
		self.assertEqual(frappe.local.response.filename, "RE-2026-0901.pdf")

		with open(copy.get_full_path(), "wb") as file:
			file.write(site_data.minimal_pdf("Another document"))
		with self.assertRaises(frappe.ValidationError) as refused:
			api.download(doc.name, plain.name)
		self.assertIn("RE-2026-0901.pdf", str(refused.exception))
		with self.assertRaises(frappe.ValidationError):
			api.download(doc.name)

	def test_documents_another_system_delivers_leave_the_hand_over(self):
		purchase = site_data.purchase_invoice("2026-08-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		settings = frappe.get_doc("Tax Adviser Settings", site_data.COMPANY)
		settings.route_incoming_invoices = handover_rules.ELSEWHERE
		with self.assertRaises(frappe.ValidationError):
			settings.save()
		settings.reload()
		settings.route_incoming_invoices = handover_rules.ELSEWHERE
		settings.incoming_invoices_elsewhere_confirmed = 1
		settings.save()
		doc = self.submit(self.build(self.handover("2026-08-01", "2026-08-31")))
		self.assertEqual([row.kind for row in doc.files], [handover_rules.BATCH])
		self.assertEqual(frappe.db.count("Document Store ID", {"company": site_data.COMPANY}), 0)


class RegistryTest(HandoverTestCase):
	def issue(self, name: str, voucher_no: str, state: str = registry.ISSUED):
		return frappe.get_doc(
			{
				"doctype": "Document Store ID",
				"name": name,
				"company": site_data.COMPANY,
				"purpose": registry.REGULAR,
				"state": state,
				"voucher_type": "Journal Entry",
				"voucher_no": voucher_no,
				"content_hash": "aa",
			}
		).insert(ignore_permissions=True, set_name=name)

	def test_the_database_keeps_one_live_id_per_voucher(self):
		entry = site_data.journal_entry(
			"2026-09-02", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)]
		)
		first = self.issue("11111111-1111-4111-8111-111111111111", entry.name)
		with self.assertRaises(frappe.UniqueValidationError):
			self.issue("22222222-2222-4222-8222-222222222222", entry.name)
		first.state = registry.SUPERSEDED
		with self.assertRaises(frappe.ValidationError):
			first.save(ignore_permissions=True)
		first.reload()
		first.state = registry.SUPERSEDED
		first.flags.supersede = True
		first.save(ignore_permissions=True)
		self.assertIsNone(frappe.db.get_value("Document Store ID", first.name, "live_key"))
		self.issue("33333333-3333-4333-8333-333333333333", entry.name, registry.SUPERSEDED)
		self.issue("44444444-4444-4444-8444-444444444444", entry.name)
		self.assertEqual(
			frappe.db.count("Document Store ID", {"voucher_no": entry.name, "live_key": ["is", "set"]}), 1
		)

	def test_an_id_changes_only_from_issued_to_handed_over(self):
		entry = site_data.journal_entry(
			"2026-09-04", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)]
		)
		issued = self.issue("77777777-7777-4777-8777-777777777771", entry.name)
		for field, value in (
			("content_hash", "bb"),
			("voucher_no", "ACC-JV-OTHER"),
			("company", site_data.SECOND_COMPANY),
			("issued_by", "KBM-1999-01"),
		):
			with self.subTest(field=field):
				changed = frappe.get_doc("Document Store ID", issued.name)
				changed.set(field, value)
				changed.flags.ignore_links = True
				with self.assertRaises(frappe.ValidationError):
					changed.save(ignore_permissions=True)
		issued.reload()
		issued.state = registry.HANDED_OVER
		issued.save(ignore_permissions=True)
		issued.reload()
		issued.state = registry.ISSUED
		with self.assertRaises(frappe.ValidationError):
			issued.save(ignore_permissions=True)

	def test_nobody_deletes_or_renames_an_id(self):
		entry = site_data.journal_entry(
			"2026-09-03", [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)]
		)
		issued = self.issue("55555555-5555-4555-8555-555555555555", entry.name)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Document Store ID", issued.name, force=True)
		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			frappe.rename_doc(
				"Document Store ID", issued.name, "66666666-6666-4666-8666-666666666666", force=True
			)
		self.assertTrue(frappe.db.exists("Document Store ID", issued.name))

	def test_the_vouchers_show_their_ids_through_their_connections(self):
		for doctype in ("Sales Invoice", "Purchase Invoice", "Journal Entry", "Payment Entry"):
			with self.subTest(doctype=doctype):
				data = frappe.get_meta(doctype).get_dashboard_data()
				self.assertEqual(data.non_standard_fieldnames[connections.REGISTRY], "voucher_no")
				self.assertEqual(data.dynamic_links["voucher_no"], [doctype, "voucher_type"])
				self.assertIn(
					connections.REGISTRY, [item for group in data.transactions for item in group["items"]]
				)


class CompaniesTest(HandoverTestCase):
	def test_two_companies_with_the_same_numbers_and_a_person_of_one(self):
		own = site_data.purchase_invoice(
			"2026-10-03", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
		)
		site_data.attach(own, "RE-2026-0815.pdf")
		with site_data.use_company(site_data.SECOND_COMPANY):
			other = site_data.purchase_invoice(
				"2026-10-03", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0815"
			)
			site_data.attach(other, "RE-2026-0815.pdf")
		one = self.submit(self.build(self.handover("2026-10-01", "2026-10-31")))
		two = self.submit(
			self.build(self.handover("2026-10-01", "2026-10-31", company=site_data.SECOND_COMPANY))
		)
		self.assertEqual((one.name, two.name), ("KBM-2026-10", "KBZ-2026-10"))
		self.assertEqual([row.voucher_no for row in one.vouchers], [own.name])
		self.assertEqual([row.voucher_no for row in two.vouchers], [other.name])
		self.assertEqual(json.loads(two.input_json)["company"]["client_number"], 2)
		ids = frappe.get_all(
			"Document Store ID",
			fields=["company", "voucher_no"],
			filters={"voucher_no": ["in", [own.name, other.name]]},
		)
		self.assertEqual(
			sorted((row.company, row.voucher_no) for row in ids),
			sorted([(site_data.COMPANY, own.name), (site_data.SECOND_COMPANY, other.name)]),
		)

		person = site_data.make_user("kanzleibote-user@example.com", [USER], [site_data.COMPANY])
		with site_data.as_user(person):
			self.assertEqual(
				frappe.get_list("Handover", pluck="name", filters={"period": "2026-10"}), [one.name]
			)
			self.assertEqual(
				{row.company for row in frappe.get_list("Document Store ID", fields=["company"])},
				{site_data.COMPANY},
			)
			api.download(one.name)
			with self.assertRaises(frappe.PermissionError):
				api.download(two.name)
			with self.assertRaises(frappe.PermissionError):
				api.build(two.name)
			with self.assertRaises(frappe.PermissionError):
				api.create_accounting_period(one.name)

		stranger = site_data.make_user("kanzleibote-stranger@example.com", ["Accounts User"])
		with site_data.as_user(stranger), self.assertRaises(frappe.PermissionError):
			api.download(one.name)

	def test_a_company_without_settings_builds_nothing(self):
		frappe.delete_doc("Tax Adviser Settings", site_data.SECOND_COMPANY, ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			self.handover("2026-11-01", "2026-11-30", company=site_data.SECOND_COMPANY)

	def test_the_settings_take_only_the_companys_own_accounts_with_a_number(self):
		settings = frappe.get_doc("Tax Adviser Settings", site_data.COMPANY)
		with site_data.use_company(site_data.SECOND_COMPANY):
			settings.append("tax_accounts", {"account": account("1576")})
		with self.assertRaises(frappe.ValidationError):
			settings.save()
		settings.reload()
		settings.clearing_account = site_data.unnumbered_cash()
		with self.assertRaises(frappe.ValidationError):
			settings.save()
		settings.reload()
		mapping = settings.as_mapping("real")
		self.assertEqual(mapping["tax_accounts"], sorted(site_data.TAX_ACCOUNTS))
		self.assertEqual(mapping["reverse_charge_pairs"], {"1577": "1787"})


class AccountingPeriodTest(HandoverTestCase):
	def test_an_accounting_period_from_a_submitted_hand_over_when_asked(self):
		purchase = site_data.purchase_invoice("2026-11-03", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.submit(self.build(self.handover("2026-11-01", "2026-11-30")))
		self.assertFalse(
			frappe.db.exists("Accounting Period", {"company": site_data.COMPANY, "start_date": "2026-11-01"})
		)
		message = api.create_accounting_period(doc.name)
		period = frappe.db.get_value("Handover", doc.name, "accounting_period")
		self.assertIn(period, message)
		self.assertEqual(
			frappe.db.get_value(
				"Accounting Period", period, ["start_date", "end_date", "company"], as_dict=True
			),
			{
				"start_date": frappe.utils.getdate("2026-11-01"),
				"end_date": frappe.utils.getdate("2026-11-30"),
				"company": site_data.COMPANY,
			},
		)
		with self.assertRaises(frappe.ValidationError):
			api.create_accounting_period(doc.name)
