"""Delivery through the connector on a site with ERPNext, against the fake connector of interface 1 on loopback: a
submitted hand-over hands its package in once, whatever is called again, the states come back through the check and
the sweep, a refusal keeps its reason and code, the description guards company and kind before anything goes out, and
the token appears in no row, message or log."""

import secrets
from unittest import mock

import frappe

from kanzleibote import api, building, connector, delivery, handover_rules
from kanzleibote.tests import site_data
from kanzleibote.tests.fake_connector import FakeConnector
from kanzleibote.tests.test_handover import HandoverTestCase

COMPANY_KEY = "1001-1"


def setUpModule():
	site_data.make()


class DeliveryTestCase(HandoverTestCase):
	def setUp(self):
		super().setUp()
		patcher = mock.patch.object(delivery, "commit")
		patcher.start()
		self.addCleanup(patcher.stop)
		self.token = secrets.token_urlsafe(32)
		self.fake = FakeConnector(
			self.token, {COMPANY_KEY: {"package": "folder", "invoice-in": "mail", "other": "folder"}}
		)
		self.fake.__enter__()
		self.addCleanup(self.fake.__exit__)
		settings = frappe.get_doc("Kanzleibote Settings")
		settings.update({"connector_url": self.fake.url, "connector_token": self.token})
		settings.save(ignore_permissions=True)
		self.route(route_package=handover_rules.CONNECTOR)

	def route(self, **values):
		settings = frappe.get_doc("Tax Adviser Settings", site_data.COMPANY)
		settings.update(values)
		settings.save(ignore_permissions=True)

	def submitted(self, day: str, bill_no: str = "RE-2026-1201"):
		purchase = site_data.purchase_invoice(day, [site_data._tax("1576", rate=19)], bill_no=bill_no)
		site_data.attach(purchase, f"{bill_no}.pdf")
		doc = self.submit(self.build(self.handover(day[:8] + "01", day)))
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		return doc

	def package(self, name: str):
		doc = frappe.get_doc("Handover", name)
		return {row.kind: row for row in doc.files}[handover_rules.PACKAGE]


class DeliverTest(DeliveryTestCase):
	def test_a_package_goes_in_once_and_its_state_comes_back(self):
		doc = self.submitted("2026-01-12")
		self.assertEqual(self.package(doc.name).route, handover_rules.CONNECTOR)
		self.assertEqual(
			{row.route for row in doc.files if row.kind == handover_rules.BATCH}, {handover_rules.DOWNLOAD}
		)

		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.mode, row.state), ("folder", "Waiting"))
		self.assertEqual(row.idempotency_key, connector.idempotency_key(doc.name, row.name, row.file_hash))
		self.assertEqual(len(self.fake.items), 1)
		(item,) = self.fake.items.values()
		self.assertEqual(
			(item["company"], item["kind"], item["files"][0]["sha256"]),
			(COMPANY_KEY, "package", row.file_hash),
		)

		delivery.deliver(doc.name, retry_refused=True)
		# A job that handed the file in and stopped before it stored the item: the same key brings the same item.
		frappe.db.set_value("Handover File", row.name, {"connector_item_id": None, "state": "Ready"})
		delivery.deliver(doc.name)
		self.assertEqual(len(self.fake.items), 1)
		self.assertEqual(self.package(doc.name).connector_item_id, item["id"])

		self.fake.settle(item["id"], "uploaded")
		delivery.check(doc.name)
		row = self.package(doc.name)
		self.assertEqual(row.state, "Uploaded")
		self.assertTrue(row.checked_at)

	def test_a_refusal_keeps_its_reason_and_code_and_is_handed_in_again_on_request(self):
		doc = self.submitted("2026-02-12")
		self.fake.refuse_next = (
			409,
			"kind_not_supported_by_store",
			"the document store of 1001-1 takes no package",
		)
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual(
			(row.state, row.code, row.reason),
			("Refused", "kind_not_supported_by_store", "the document store of 1001-1 takes no package"),
		)
		delivery.sweep()
		self.assertEqual(self.package(doc.name).state, "Refused")
		delivery.deliver(doc.name, retry_refused=True)
		self.assertEqual(self.package(doc.name).state, "Waiting")

	def test_the_description_guards_the_company_before_anything_goes_out(self):
		doc = self.submitted("2026-03-12")
		frappe.db.set_value("Tax Adviser Settings", site_data.COMPANY, "client_number", 7)
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code), ("Refused", delivery.DESCRIBE))
		self.assertIn("does not allow company 1001-7", row.reason)
		self.assertEqual(self.fake.items, {})

	def test_a_build_is_refused_when_the_connector_does_not_take_its_files(self):
		self.fake.companies = {"1001-9": {"package": "folder"}}
		purchase = site_data.purchase_invoice("2026-04-12", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.build(self.handover("2026-04-01", "2026-04-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refusal,) = self.findings(doc)
		self.assertEqual(refusal["code"], "connector")
		self.assertIn("does not allow company 1001-1", refusal["text"])

	def test_an_unreachable_connector_leaves_the_file_ready_for_the_next_check(self):
		doc = self.submitted("2026-05-12")
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", "http://127.0.0.1:9")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code), ("Ready", delivery.UNREACHABLE))
		self.assertNotIn(self.token, row.reason)
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", self.fake.url)
		delivery.sweep()
		self.assertEqual(self.package(doc.name).state, "Waiting")

	def test_plain_documents_of_the_new_store_version_go_by_their_kind(self):
		frappe.db.set_value("Tax Adviser Settings", site_data.COMPANY, "store_version", "New")
		self.route(route_incoming_invoices=handover_rules.CONNECTOR)
		doc = self.submitted("2026-06-12", "RE-2026-0612")
		delivery.deliver(doc.name)
		doc.reload()
		plain = {row.kind: row for row in doc.files}[handover_rules.PLAIN_DOCUMENT]
		self.assertEqual((plain.file_name, plain.mode, plain.state), ("RE-2026-0612.pdf", "mail", "Sending"))
		(item,) = self.fake.items.values()
		self.assertEqual(item["kind"], "invoice-in")


class SecretTest(DeliveryTestCase):
	def test_the_token_is_shown_and_logged_nowhere(self):
		self.assertNotEqual(frappe.get_doc("Kanzleibote Settings").connector_token, self.token)
		self.assertEqual(frappe.get_doc("Kanzleibote Settings").get_password("connector_token"), self.token)
		doc = self.submitted("2026-07-12")
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", "http://127.0.0.1:9")
		delivery.deliver(doc.name)
		self.fake.refuse_next = (500, "internal_error", "write failed")
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", self.fake.url)
		delivery.deliver(doc.name, retry_refused=True)
		texts = [
			str(value)
			for row in frappe.get_all(
				"Handover File", filters={"parent": doc.name}, fields=["reason", "code"]
			)
			for value in row.values()
		]
		texts += frappe.get_all("Error Log", pluck="error")
		self.assertFalse([text for text in texts if self.token in text])
		self.assertTrue(
			all(
				request["headers"].get("Authorization") == f"Bearer {self.token}"
				for request in self.fake.requests
			)
		)


class PermissionTest(DeliveryTestCase):
	def test_only_a_person_of_the_company_hands_files_in_again(self):
		doc = self.submitted("2026-08-12")
		person = site_data.make_user(
			"kanzleibote-delivery@example.com", ["Kanzleibote User"], [site_data.SECOND_COMPANY]
		)
		with site_data.as_user(person), self.assertRaises(frappe.PermissionError):
			api.deliver(doc.name)
		stranger = site_data.make_user("kanzleibote-delivery-stranger@example.com", ["Accounts User"])
		with site_data.as_user(stranger), self.assertRaises(frappe.PermissionError):
			api.deliver(doc.name)
		self.enqueued.clear()
		api.deliver(doc.name)
		self.assertEqual(self.enqueued[-1]["name"], doc.name)
		self.assertTrue(self.enqueued[-1]["retry_refused"])


class SubmitTest(DeliveryTestCase):
	def test_submit_queues_the_delivery_after_its_commit(self):
		self.enqueued.clear()
		doc = self.submitted("2026-09-12")
		(job,) = [job for job in self.enqueued if job.get("job_id") == f"kanzleibote-delivery-{doc.name}"]
		self.assertEqual((job["name"], job["enqueue_after_commit"]), (doc.name, True))
		self.assertIs(building.schema_required(), False)
