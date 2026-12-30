"""The pages for the tax office on a site with ERPNext: two website users, each with access to one of two companies
whose vouchers carry the same numbers. A person of office A never sees company B; direct calls of /api/resource and
frappe.client are refused, so is a guessed file or row; every download is logged; a person sets only what the row
allows; a desk user gets no row."""

import frappe

from kanzleibote import building, messages, portal
from kanzleibote.tests import site_data
from kanzleibote.tests.test_handover import HandoverTestCase
from kanzleibote.www import tax_office as index

OFFICE_A = "kanzlei-a@example.com"
OFFICE_B = "kanzlei-b@example.com"


def setUpModule():
	site_data.make()


def website_user(email: str) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Kanzlei",
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		).insert(ignore_permissions=True)
	return email


def outgoing_account() -> None:
	"""The site's outgoing e-mail account; the tests never send the queue."""
	if not frappe.db.exists("Email Account", "Kanzleibote Outgoing"):
		account = frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": "Kanzleibote Outgoing",
				"email_id": "kanzleibote@example.com",
				"enable_outgoing": 1,
				"default_outgoing": 1,
				"smtp_server": "smtp.example.com",
				"smtp_port": 587,
				"awaiting_password": 1,
			}
		)
		account.flags.ignore_validate = True
		account.insert(ignore_permissions=True)


def access(user: str, company: str, **values):
	return frappe.get_doc(
		{"doctype": "Tax Adviser Access", "user": user, "company": company, **values}
	).insert(ignore_permissions=True)


class PortalTest(HandoverTestCase):
	def setUp(self):
		super().setUp()
		purchase = site_data.purchase_invoice(
			"2026-11-04", [site_data._tax("1576", rate=19)], bill_no="RE-2026-1104"
		)
		site_data.attach(purchase, "RE-2026-1104.pdf")
		with site_data.use_company(site_data.SECOND_COMPANY):
			other = site_data.purchase_invoice(
				"2026-11-04", [site_data._tax("1576", rate=19)], bill_no="RE-2026-1104"
			)
			site_data.attach(other, "RE-2026-1104.pdf")
		self.own = self.submit(self.build(self.handover("2026-11-01", "2026-11-30")))
		self.other = self.submit(
			self.build(self.handover("2026-11-01", "2026-11-30", company=site_data.SECOND_COMPANY))
		)
		self.assertEqual((self.own.docstatus, self.other.docstatus), (1, 1))
		website_user(OFFICE_A)
		website_user(OFFICE_B)
		self.row = access(OFFICE_A, site_data.COMPANY, may_set_notification=1)
		access(OFFICE_B, site_data.SECOND_COMPANY)

	def page(self, user: str) -> frappe._dict:
		with site_data.as_user(user):
			return index.get_context(frappe._dict())

	def test_a_person_of_office_a_sees_and_downloads_only_company_a(self):
		context = self.page(OFFICE_A)
		self.assertEqual([entry["company"] for entry in context.companies], [site_data.COMPANY])
		(handover,) = context.companies[0]["handovers"]
		self.assertEqual(handover.name, self.own.name)
		self.assertEqual(
			sorted(file.file_name for file in handover.files), sorted(row.file_name for row in self.own.files)
		)
		self.assertEqual(
			[entry["company"] for entry in self.page(OFFICE_B).companies], [site_data.SECOND_COMPANY]
		)

		row = self.own.files[0]
		before = frappe.db.count("Access Log", {"reference_document": self.own.name, "user": OFFICE_A})
		with site_data.as_user(OFFICE_A):
			portal.download(self.own.name, row.name)
		self.assertEqual(frappe.local.response.filename, row.file_name)
		self.assertEqual(len(frappe.local.response.filecontent), row.size)
		self.assertEqual(
			frappe.db.count("Access Log", {"reference_document": self.own.name, "user": OFFICE_A}), before + 1
		)
		self.assertEqual(frappe.local.response_headers.get("Cache-Control"), "no-store")

	def test_a_replaced_copy_is_refused_with_the_sentence_of_the_desk(self):
		row = self.own.files[0]
		with open(frappe.get_doc("File", row.file).get_full_path(), "wb") as file:
			file.write(b"another content")
		with site_data.as_user(OFFICE_A), self.assertRaises(frappe.ValidationError) as refused:
			portal.download(self.own.name, row.name)
		self.assertEqual(str(refused.exception), messages.FILE_CHANGED.format(row.file_name, self.own.name))

	def test_a_test_hand_over_is_not_shown(self):
		frappe.db.set_value("Handover", self.own.name, "purpose", "Test", update_modified=False)
		self.assertEqual(self.page(OFFICE_A).companies[0]["handovers"], [])
		with site_data.as_user(OFFICE_A), self.assertRaises(frappe.PermissionError):
			portal.download(self.own.name, self.own.files[0].name)

	def test_everything_else_is_refused_alike(self):
		other_row = self.other.files[0]
		with site_data.as_user(OFFICE_A):
			for handover, row in (
				(self.other.name, other_row.name),
				(self.own.name, other_row.name),
				(self.own.name, "no-such-row"),
				("KBM-1999-01", self.own.files[0].name),
			):
				with self.subTest(handover=handover, row=row), self.assertRaises(frappe.PermissionError):
					portal.download(handover, row)
		frappe.db.set_value("Tax Adviser Access", self.row.name, "enabled", 0)
		with site_data.as_user(OFFICE_A), self.assertRaises(frappe.PermissionError):
			portal.download(self.own.name, self.own.files[0].name)
		self.assertEqual(self.page(OFFICE_A).companies, [])
		with site_data.as_user("Guest"), self.assertRaises(frappe.PermissionError):
			portal.download(self.own.name, self.own.files[0].name)
		refused = frappe.get_all(
			"Access Log",
			filters={"user": OFFICE_A, "method": portal.REFUSED_METHOD},
			fields=["reference_document", "page"],
		)
		self.assertIn(
			{"reference_document": f"KBM-1999-01 / {self.own.files[0].name}", "page": None}, refused
		)
		self.assertIn({"reference_document": f"{self.own.name} / {portal.NOT_A_NAME}", "page": None}, refused)

	def test_direct_calls_of_the_api_are_refused(self):
		file = frappe.get_doc("File", self.own.files[0].file)
		with site_data.as_user(OFFICE_A):
			for call in (
				lambda: frappe.client.get("Handover", self.own.name),
				lambda: frappe.client.get_list("Handover"),
				lambda: frappe.client.get_list("Handover File", parent="Handover"),
				lambda: frappe.client.get("Tax Adviser Access", self.row.name),
				lambda: frappe.client.get_value("Document Store ID", "name", {"company": site_data.COMPANY}),
				lambda: frappe.get_doc("Handover", self.own.name).check_permission("read"),
			):
				with self.assertRaises(frappe.PermissionError):
					call()
			self.assertFalse(frappe.has_permission("File", "read", doc=file))
			self.assertFalse(frappe.has_permission("Handover", "read", doc=self.own.name))

	def test_a_guessed_file_url_is_refused(self):
		from frappe.utils.response import download_private_file
		from werkzeug.exceptions import Forbidden

		for row in self.own.files:
			file = frappe.get_doc("File", row.file)
			self.assertTrue(file.is_private)
			with self.subTest(file=row.file_name), site_data.as_user(OFFICE_A), self.assertRaises(Forbidden):
				download_private_file(file.file_url)

	def test_a_person_sets_only_what_the_row_allows(self):
		with site_data.as_user(OFFICE_A):
			self.assertEqual(
				portal.save_preferences(site_data.COMPANY, notify_on_new_handover=1), messages.PORTAL_SAVED
			)
			with self.assertRaises(frappe.PermissionError):
				portal.save_preferences(site_data.COMPANY, batch_lock=1)
			with self.assertRaises(frappe.PermissionError):
				portal.save_preferences(site_data.SECOND_COMPANY, notify_on_new_handover=1)
		self.assertEqual(
			frappe.db.get_value("Tax Adviser Access", self.row.name, "notify_on_new_handover"), 1
		)
		self.assertEqual(frappe.db.get_value("Tax Adviser Settings", site_data.COMPANY, "batch_lock"), 0)
		frappe.db.set_value("Tax Adviser Access", self.row.name, "may_set_batch_lock", 1)
		with site_data.as_user(OFFICE_A):
			portal.save_preferences(site_data.COMPANY, batch_lock=1)
		self.assertEqual(frappe.db.get_value("Tax Adviser Settings", site_data.COMPANY, "batch_lock"), 1)
		version = frappe.get_all(
			"Version",
			filters={"ref_doctype": "Tax Adviser Settings", "docname": site_data.COMPANY},
			fields=["owner", "data"],
			order_by="creation desc",
			limit=1,
		)[0]
		self.assertEqual(version.owner, OFFICE_A)
		self.assertIn("batch_lock", version.data)
		comments = frappe.get_all(
			"Comment",
			filters={"reference_doctype": "Tax Adviser Settings", "reference_name": site_data.COMPANY},
			pluck="content",
		)
		self.assertIn(messages.PORTAL_SET_BY.format(OFFICE_A), comments)

	def test_a_new_regular_hand_over_is_mailed_to_who_asked(self):
		outgoing_account()
		frappe.db.set_value("Tax Adviser Access", self.row.name, "notify_on_new_handover", 1)
		frappe.db.delete("Email Queue", {"reference_name": self.own.name})
		portal.notify(self.own.name)
		(queued,) = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Handover", "reference_name": self.own.name},
			pluck="name",
		)
		recipients = frappe.get_all("Email Queue Recipient", filters={"parent": queued}, pluck="recipient")
		self.assertEqual(recipients, [OFFICE_A])
		portal.notify(self.other.name)
		self.assertFalse(frappe.db.exists("Email Queue", {"reference_name": self.other.name}))

	def test_a_desk_user_gets_no_row_and_no_page(self):
		desk = site_data.make_user("kanzlei-desk@example.com", ["Accounts User"])
		with self.assertRaises(frappe.ValidationError):
			access(desk, site_data.COMPANY)
		with self.assertRaises(frappe.ValidationError):
			access(OFFICE_A, site_data.COMPANY)
		self.assertEqual(self.page(desk).companies, [])
		with site_data.as_user("Guest"), self.assertRaises(frappe.Redirect):
			index.get_context(frappe._dict())

	def test_the_role_of_the_tax_office_follows_the_enabled_rows(self):
		self.assertIn(portal.ROLE, frappe.get_roles(OFFICE_A))
		self.assertEqual(frappe.db.get_value("User", OFFICE_A, "user_type"), "Website User")
		self.assertEqual(frappe.db.get_value("Role", portal.ROLE, "desk_access"), 0)
		second = access(OFFICE_A, site_data.SECOND_COMPANY)
		self.row.reload()
		self.row.enabled = 0
		self.row.save(ignore_permissions=True)
		self.assertIn(portal.ROLE, frappe.get_roles(OFFICE_A))
		frappe.delete_doc("Tax Adviser Access", second.name, ignore_permissions=True)
		self.assertNotIn(portal.ROLE, frappe.get_roles(OFFICE_A))
		self.assertEqual(self.page(OFFICE_A).companies, [])
		self.row.reload()
		self.row.enabled = 1
		self.row.save(ignore_permissions=True)
		self.assertIn(portal.ROLE, frappe.get_roles(OFFICE_A))

	def test_a_kanzleibote_manager_keeps_the_rows_and_the_role_follows(self):
		manager = site_data.make_user("kanzlei-manager@example.com", ["Kanzleibote Manager"])
		self.assertNotIn("System Manager", frappe.get_roles(manager))
		person = website_user("kanzlei-c@example.com")
		with site_data.as_user(manager):
			row = frappe.get_doc(
				{"doctype": "Tax Adviser Access", "user": person, "company": site_data.COMPANY}
			).insert()
			self.assertIn(portal.ROLE, frappe.get_roles(person))
			row.enabled = 0
			row.save()
			self.assertNotIn(portal.ROLE, frappe.get_roles(person))
			row.enabled = 1
			row.save()
			self.assertIn(portal.ROLE, frappe.get_roles(person))
			frappe.delete_doc("Tax Adviser Access", row.name)
			self.assertNotIn(portal.ROLE, frappe.get_roles(person))
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc("User", person).save()

	def test_a_crafted_name_is_logged_as_a_placeholder_in_a_plain_field(self):
		crafted = '<img src=x onerror="alert(1)">'
		with site_data.as_user(OFFICE_A):
			for handover, row in ((self.own.name, crafted), (crafted, self.own.files[0].name)):
				with self.assertRaises(frappe.PermissionError):
					portal.download(handover, row)
		logged = frappe.get_all(
			"Access Log",
			filters={"user": OFFICE_A, "method": portal.REFUSED_METHOD},
			fields=["reference_document", "page", "file_type", "report_name"],
		)
		self.assertTrue(logged)
		self.assertFalse(
			[entry for entry in logged if any(crafted in str(value) for value in entry.values())]
		)
		self.assertFalse([entry for entry in logged if entry.page])
		self.assertIn(
			f"{self.own.name} / {portal.NOT_A_NAME}", [entry.reference_document for entry in logged]
		)
		self.assertIn(
			f"{portal.NOT_A_NAME} / {self.own.files[0].name}", [entry.reference_document for entry in logged]
		)

	def test_a_replaced_copy_is_logged_as_refused(self):
		row = self.own.files[0]
		with open(frappe.get_doc("File", row.file).get_full_path(), "wb") as file:
			file.write(b"another content")
		with site_data.as_user(OFFICE_A), self.assertRaises(frappe.ValidationError):
			portal.download(self.own.name, row.name)
		self.assertTrue(
			frappe.db.exists(
				"Access Log",
				{
					"user": OFFICE_A,
					"method": portal.REFUSED_METHOD,
					"reference_document": f"{self.own.name} / {row.name}",
				},
			)
		)

	def test_a_website_user_without_the_role_sees_nothing(self):
		frappe.get_doc("User", OFFICE_A).remove_roles(portal.ROLE)
		self.assertEqual(self.page(OFFICE_A).companies, [])
		with site_data.as_user(OFFICE_A), self.assertRaises(frappe.PermissionError):
			portal.download(self.own.name, self.own.files[0].name)

	def test_submit_queues_the_mail_after_its_commit(self):
		self.enqueued.clear()
		purchase = site_data.purchase_invoice("2026-12-04", [site_data._tax("1576", rate=19)])
		site_data.attach(purchase, "rechnung.pdf")
		doc = self.submit(self.build(self.handover("2026-12-01", "2026-12-05")))
		self.assertEqual(doc.docstatus, 1, self.findings(doc))
		(job,) = [job for job in self.enqueued if job.get("job_id") == f"kanzleibote-notify-{doc.name}"]
		self.assertEqual((job["name"], job["enqueue_after_commit"]), (doc.name, True))
		self.assertIs(building.schema_required(), False)


class DownloadLimitTest(HandoverTestCase):
	def test_the_own_counter_lets_no_burst_through_and_keeps_its_minute(self):
		calls = []
		limited = portal.per_user_limit(lambda: calls.append(1))
		frappe.cache.delete(portal.download_key())
		self.addCleanup(frappe.cache.delete, portal.download_key())
		limited()
		frappe.cache.expire(portal.download_key(), 5)
		for _ in range(portal.LIMIT - 1):
			limited()
		self.assertLessEqual(
			frappe.cache.ttl(portal.download_key()), 5, "only the first call sets the minute"
		)
		with self.assertRaises(frappe.TooManyRequestsError):
			limited()
		self.assertEqual(len(calls), portal.LIMIT)
		self.assertEqual(int(frappe.cache.get(portal.download_key())), portal.LIMIT + 1)

	def test_a_count_without_expiry_gets_one(self):
		limited = portal.per_user_limit(lambda: None)
		frappe.cache.delete(portal.download_key())
		self.addCleanup(frappe.cache.delete, portal.download_key())
		frappe.cache.incrby(portal.download_key(), 3)
		self.assertEqual(frappe.cache.ttl(portal.download_key()), -1)
		limited()
		self.assertTrue(0 < frappe.cache.ttl(portal.download_key()) <= 60)
		self.assertEqual(int(frappe.cache.get(portal.download_key())), 4)
