"""Delivery through the connector on a site with ERPNext, against the fake connector of interface 1 on loopback: a
submitted hand-over hands its package in once, whatever is called again, the states come back through the check and
the sweep, a refusal keeps its reason and code, the description guards company and kind before anything goes out, and
the token appears in no row, message or log."""

import secrets
from unittest import mock

import frappe
import frappe.client
from frappe.utils import add_to_date, now_datetime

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

	def age(self, row: str, minutes: int = 0, days: int = 0) -> None:
		"""Let the last check and the first trouble of a file lie in the past."""
		when = add_to_date(now_datetime(), minutes=-minutes, days=-days)
		values = {"checked_at": when}
		if frappe.db.get_value("Handover File", row, "retry_since"):
			values["retry_since"] = when
		if frappe.db.get_value("Handover File", row, "handed_in_at"):
			values["handed_in_at"] = when
		frappe.db.set_value("Handover File", row, values)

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
		self.assertEqual(self.package(doc.name).state, "Ready", "the sweep waits before it tries again")
		self.age(row.name, minutes=30)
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


class SubmittedFieldsTest(DeliveryTestCase):
	def test_an_api_update_of_a_delivery_field_on_a_submitted_hand_over_is_refused(self):
		doc = self.submitted("2026-09-13")
		manager = site_data.make_user(
			"kanzleibote-delivery-manager@example.com", ["Kanzleibote Manager"], [site_data.COMPANY]
		)
		for field, value in (("attempt", 5), ("state", "Accepted"), ("connector_item_id", "b" * 32)):
			with self.subTest(field=field):
				data = frappe.get_doc("Handover", doc.name).as_dict()
				row = next(row for row in data["files"] if row["kind"] == handover_rules.PACKAGE)
				row[field] = value
				with site_data.as_user(manager), self.assertRaises(frappe.UpdateAfterSubmitError):
					frappe.client.save(data)
				self.assertNotEqual(frappe.db.get_value("Handover File", row["name"], field), value)


class SubmitTest(DeliveryTestCase):
	def test_submit_queues_the_delivery_after_its_commit(self):
		self.enqueued.clear()
		doc = self.submitted("2026-09-12")
		(job,) = [job for job in self.enqueued if job.get("job_id") == f"kanzleibote-delivery-{doc.name}"]
		self.assertEqual((job["name"], job["enqueue_after_commit"]), (doc.name, True))
		self.assertIs(building.schema_required(), False)


class RetryTest(DeliveryTestCase):
	def test_a_file_never_placed_goes_in_again_with_the_same_key_by_the_sweep(self):
		doc = self.submitted("2026-10-12")
		delivery.deliver(doc.name)
		first = self.package(doc.name)
		self.fake.settle(first.connector_item_id, "not_placed")
		delivery.check(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.retry_count), ("Not Placed", 1))
		delivery.sweep()
		self.assertEqual(len(self.fake.items), 1, "the sweep waits before it hands the file in again")
		self.age(row.name, minutes=30)
		delivery.sweep()
		row = self.package(doc.name)
		self.assertEqual((row.state, row.idempotency_key), ("Waiting", first.idempotency_key))
		self.assertNotEqual(row.connector_item_id, first.connector_item_id)
		self.assertIn(first.connector_item_id, row.history)
		self.assertEqual(len(self.fake.items), 2)

	def test_a_refused_file_goes_in_again_with_a_new_key_only_when_a_person_asks(self):
		doc = self.submitted("2026-10-13")
		delivery.deliver(doc.name)
		first = self.package(doc.name)
		self.fake.settle(
			first.connector_item_id, "failed", reason="refused", code="DCO01301", removed_from_folder=True
		)
		delivery.check(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code), ("Failed", "DCO01301"))
		self.assertIn("taken out of the watched folder", row.reason)
		delivery.sweep()
		self.assertEqual(self.package(doc.name).connector_item_id, first.connector_item_id)
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.attempt), ("Waiting", 1))
		self.assertNotEqual(row.idempotency_key, first.idempotency_key)
		self.assertNotEqual(row.connector_item_id, first.connector_item_id)
		self.assertIn(first.connector_item_id, row.history)
		self.assertIn("DCO01301", row.history)

	def test_a_file_never_placed_for_two_days_stops_and_says_so(self):
		doc = self.submitted("2026-10-18")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.fake.settle(row.connector_item_id, "not_placed")
		delivery.check(doc.name)
		self.age(row.name, days=3)
		delivery.sweep()
		row = self.package(doc.name)
		self.assertEqual(row.state, "Refused")
		self.assertIn("two days", row.reason)
		self.assertEqual(len(self.fake.items), 1)
		delivery.deliver(doc.name, retry_refused=True)
		self.assertEqual(self.package(doc.name).state, "Waiting")

	def test_the_history_keeps_the_last_twenty_lines_and_counts_the_dropped_ones(self):
		row = frappe._dict(connector_item_id="a" * 32, state="Not Placed", code="", reason="", history="")
		for _ in range(25):
			delivery.remember(row)
		lines = row.history.splitlines()
		self.assertEqual(len(lines), 21)
		self.assertEqual(lines[0], "5 earlier lines dropped")
		delivery.remember(row)
		self.assertEqual(row.history.splitlines()[0], "6 earlier lines dropped")
		self.assertEqual(len(row.history.splitlines()), 21)

	def test_a_failed_file_asked_again_and_refused_by_the_description_gets_a_new_item_next_time(self):
		doc = self.submitted("2026-10-19")
		delivery.deliver(doc.name)
		first = self.package(doc.name)
		self.fake.settle(first.connector_item_id, "failed", reason="refused", code="DCO01301")
		delivery.check(doc.name)
		self.fake.companies = {COMPANY_KEY: {"other": "folder"}}
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code, row.attempt), ("Refused", delivery.DESCRIBE, 1))
		self.assertFalse(row.connector_item_id)
		self.assertIn(first.connector_item_id, row.history)
		self.fake.companies = {COMPANY_KEY: {"package": "folder", "invoice-in": "mail", "other": "folder"}}
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.attempt), ("Waiting", 1))
		self.assertNotEqual(row.connector_item_id, first.connector_item_id)
		self.assertNotEqual(row.idempotency_key, first.idempotency_key)

	def test_a_failed_item_the_connector_delivered_since_is_not_handed_in_again(self):
		doc = self.submitted("2026-10-21")
		delivery.deliver(doc.name)
		first = self.package(doc.name)
		self.fake.settle(first.connector_item_id, "failed", reason="refused", code="DCO01301")
		delivery.check(doc.name)
		self.assertEqual(self.package(doc.name).state, "Failed")
		self.fake.settle(first.connector_item_id, "uploaded")
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual(
			(row.state, row.attempt, row.connector_item_id), ("Uploaded", 0, first.connector_item_id)
		)
		self.assertIn("not handed in again", row.reason)
		self.assertEqual(len(self.fake.items), 1)

	def test_a_failed_item_is_not_handed_in_again_while_the_connector_cannot_be_asked(self):
		doc = self.submitted("2026-10-22")
		delivery.deliver(doc.name)
		first = self.package(doc.name)
		self.fake.settle(first.connector_item_id, "failed", reason="refused", code="DCO01301")
		delivery.check(doc.name)
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", "http://127.0.0.1:9")
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.attempt, row.code), ("Failed", 0, delivery.UNREACHABLE))
		self.assertEqual(row.connector_item_id, first.connector_item_id)
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", self.fake.url)
		self.fake.items[first.connector_item_id]["company"] = "1001-9"
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.attempt), ("Failed", 0))
		self.assertIn("not handed in again", row.reason)
		self.assertEqual(len(self.fake.items), 1)

	def test_a_person_asking_again_after_the_sweep_gave_up_starts_a_new_two_days(self):
		doc = self.submitted("2026-10-20")
		self.fake.refuse_next = (503, "internal_error", "write failed")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.age(row.name, days=3)
		delivery.sweep()
		self.assertEqual(self.package(doc.name).state, "Refused")
		self.fake.refuse_next = (503, "internal_error", "write failed")
		delivery.deliver(doc.name, retry_refused=True)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.retry_count), ("Ready", 1))
		self.assertNotIn("two days", row.reason)

	def test_a_temporary_refusal_stays_ready_and_is_tried_again_after_a_pause(self):
		doc = self.submitted("2026-10-14")
		self.fake.refuse_next = (503, "folder_not_usable", "the folder is on another device")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code, row.retry_count), ("Ready", "folder_not_usable", 1))
		delivery.sweep()
		self.assertEqual(self.package(doc.name).retry_count, 1)
		self.age(row.name, minutes=30)
		delivery.sweep()
		self.assertEqual(self.package(doc.name).state, "Waiting")

	def test_temporary_refusals_stop_after_two_days_and_say_so(self):
		doc = self.submitted("2026-10-15")
		self.fake.refuse_next = (503, "internal_error", "write failed")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.age(row.name, days=3)
		self.fake.refuse_next = (503, "internal_error", "write failed")
		delivery.sweep()
		row = self.package(doc.name)
		self.assertEqual(row.state, "Refused")
		self.assertIn("two days", row.reason)

	def test_no_result_after_seven_days_stops_the_checks_and_says_so(self):
		doc = self.submitted("2026-10-16")
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.fake.settle(row.connector_item_id, "gone")
		delivery.check(doc.name)
		self.assertEqual(self.package(doc.name).state, "Gone")
		self.age(row.name, days=8)
		delivery.check(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code), ("Gone", delivery.NO_RESULT))
		self.assertIn("seven days", row.reason)
		requests = len(self.fake.requests)
		delivery.sweep()
		self.assertEqual(len(self.fake.requests), requests)

	def test_a_redirecting_address_gets_nothing(self):
		doc = self.submitted("2026-10-17")
		self.fake.redirect_to = "http://127.0.0.1:9"
		delivery.deliver(doc.name)
		row = self.package(doc.name)
		self.assertEqual((row.state, row.code), ("Ready", delivery.UNREACHABLE))
		self.assertIn("redirect", row.reason)


class SettingsTest(DeliveryTestCase):
	def test_a_new_address_clears_the_token(self):
		settings = frappe.get_doc("Kanzleibote Settings")
		settings.connector_url = "https://connector.example.com"
		settings.save(ignore_permissions=True)
		self.assertFalse(
			frappe.get_doc("Kanzleibote Settings").get_password("connector_token", raise_exception=False)
		)
		settings = frappe.get_doc("Kanzleibote Settings")
		settings.update({"connector_url": self.fake.url, "connector_token": self.token})
		settings.save(ignore_permissions=True)
		self.assertEqual(frappe.get_doc("Kanzleibote Settings").get_password("connector_token"), self.token)

	def test_an_address_with_a_user_or_password_is_refused(self):
		settings = frappe.get_doc("Kanzleibote Settings")
		settings.connector_url = "https://someone:secret@connector.example.com"
		with self.assertRaises(frappe.ValidationError):
			settings.save(ignore_permissions=True)

	def test_a_build_passes_with_a_warning_when_the_connector_cannot_be_reached(self):
		frappe.db.set_single_value("Kanzleibote Settings", "connector_url", "http://127.0.0.1:9")
		purchase = site_data.purchase_invoice("2026-11-12", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertIn("connector", [row["code"] for row in self.findings(doc) if row["level"] == "warning"])

	def test_a_build_is_refused_only_for_the_kinds_whose_folder_is_unusable(self):
		self.fake.unusable = {COMPANY_KEY: {"package": "another device"}}
		purchase = site_data.purchase_invoice("2026-12-12", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.build(self.handover("2026-12-01", "2026-12-14"))
		self.assertEqual(doc.build_status, "Refused")
		self.assertIn("folder of kind 'package'", self.findings(doc)[0]["text"])
		self.fake.unusable = {COMPANY_KEY: {"invoice-in": "another device"}}
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
