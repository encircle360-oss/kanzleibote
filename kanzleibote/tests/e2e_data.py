"""The hand-overs the browser tests open and photograph, on the CI's site after the Frappe tests, with the invented
company of the site tests: a draft whose build was refused for an invoice without image, a built draft that waits for
its submit, and a submitted hand-over with its files and document ids. Committed; their names go as JSON into the file
`path` for the browser tests.

	bench --site test_site execute kanzleibote.tests.e2e_data.make --kwargs "{'path': 'e2e.json'}"

The builds here do not require the vendor's schema, since the CI fetches it for the format package only."""

import secrets
from pathlib import Path
from unittest import mock

import frappe

from kanzleibote import building
from kanzleibote.tests import site_data

# The person whose desk is German in the pictures of the German user guide; her password is made for each run.
GERMAN_USER = "kanzleibote-de@example.com"
GERMAN_ROLES = ("Kanzleibote Manager", "Accounts Manager", "System Manager")


def handover(date_from: str, date_to: str) -> str:
	return (
		frappe.get_doc(
			{"doctype": "Handover", "company": site_data.COMPANY, "date_from": date_from, "date_to": date_to}
		)
		.insert(ignore_permissions=True)
		.name
	)


def release(name: str, voucher_no: str) -> None:
	"""The release of an invoice without image, as a person enters it after the refused build."""
	doc = frappe.get_doc("Handover", name)
	for row in doc.vouchers:
		if row.voucher_no == voucher_no:
			row.release_reason = "Rechnung nur auf Papier"
	doc.save()


def german_user() -> str:
	from frappe.utils.password import update_password

	site_data.make_user(GERMAN_USER, list(GERMAN_ROLES))
	frappe.db.set_value("User", GERMAN_USER, "language", "de")
	password = secrets.token_urlsafe(24)
	update_password(GERMAN_USER, password)
	return password


def tax_office_users() -> dict[str, tuple[str, str]]:
	"""A website user of the tax office per language with access to the company, and a password made for the run."""
	from frappe.utils.password import update_password

	users = {}
	for language in ("en", "de"):
		email = f"kanzlei-{language}@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "Kanzlei",
					"send_welcome_email": 0,
					"user_type": "Website User",
					"language": language,
				}
			).insert(ignore_permissions=True)
		if not frappe.db.exists("Tax Adviser Access", {"user": email, "company": site_data.COMPANY}):
			frappe.get_doc(
				{
					"doctype": "Tax Adviser Access",
					"user": email,
					"company": site_data.COMPANY,
					"may_set_batch_lock": 1,
					"may_set_notification": 1,
				}
			).insert(ignore_permissions=True)
		password = secrets.token_urlsafe(24)
		update_password(email, password)
		users[language] = (email, password)
	return users


def make(path: str) -> None:
	site_data.make()
	# The desk sends a person to the setup wizard until every app counts as set up.
	frappe.db.set_value(
		"Installed Application", {"app_name": ("in", ["frappe", "erpnext"])}, "is_setup_complete", 1
	)
	frappe.db.set_single_value("System Settings", "setup_complete", 1)
	frappe.db.set_single_value("System Settings", "time_zone", "Europe/Berlin")
	frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", 1)
	password = german_user()
	with mock.patch.object(building, "schema_required", return_value=False):
		site_data.simple_sales_invoice("2026-11-04")
		purchase = site_data.purchase_invoice(
			"2026-11-06", [site_data._tax("1576", rate=19)], bill_no="RE-2026-1106"
		)
		site_data.attach(purchase, "RE-2026-1106.pdf")
		refused = handover("2026-11-01", "2026-11-30")
		building.build(refused, site_data.COMPANY)

		purchase = site_data.purchase_invoice(
			"2026-09-08", [site_data._tax("1576", rate=19)], bill_no="RE-2026-0908"
		)
		site_data.attach(purchase, "RE-2026-0908.pdf")
		built = handover("2026-09-01", "2026-09-30")
		building.build(built, site_data.COMPANY)

		invoice = site_data.simple_sales_invoice("2026-10-05")
		purchase = site_data.purchase_invoice(
			"2026-10-07", [site_data._tax("1576", rate=19)], bill_no="RE-2026-1007"
		)
		site_data.attach(purchase, "RE-2026-1007.pdf")
		site_data.journal_entry(
			"2026-10-31",
			[(site_data.account("4970"), 12.5, 0), (site_data.account("1200"), 0, 12.5)],
			user_remark="Kontoführung Oktober",
		)
		submitted = handover("2026-10-01", "2026-10-31")
		building.build(submitted, site_data.COMPANY)
		release(submitted, invoice.name)
		building.build(submitted, site_data.COMPANY)
		building.submit(submitted, site_data.COMPANY)
	tax_office = tax_office_users()
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the browser reads in requests of its own
	Path(path).write_text(
		frappe.as_json(
			{
				"company": site_data.COMPANY,
				"german_user": GERMAN_USER,
				"german_password": password,
				"tax_office": tax_office,
				"refused": refused,
				"built": built,
				"submitted": submitted,
				"purchase": purchase.name,
				"states": {
					name: frappe.db.get_value("Handover", name, ["build_status", "docstatus"])
					for name in (refused, built, submitted)
				},
			}
		),
		encoding="utf-8",
	)
