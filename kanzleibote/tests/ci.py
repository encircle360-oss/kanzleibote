"""Steps of the CI job around the Frappe tests: the parts of the app on the site after install and migrate, what the
app made that is still on the site when it is removed, and the site after the app is removed.

bench execute runs only methods of installed apps, so the steps run from the directory sites of the bench as
`../env/bin/python -m kanzleibote.tests.ci <site> <step>`. A step fails with an AssertionError."""

import sys

import frappe

APP = "kanzleibote"
MODULE = "Kanzleibote"
BLOCK = "Über Kanzleibote"
DOCTYPES = (
	"Tax Adviser Settings",
	"Tax Adviser Account",
	"Tax Adviser Account Pair",
	"Tax Adviser Cost Centre",
	"Handover",
	"Handover Voucher",
	"Handover File",
	"Document Store ID",
	"Kanzleibote Settings",
	"Tax Adviser Access",
)
SWEEP = "kanzleibote.delivery.sweep"
ROLES = ("Kanzleibote Manager", "Kanzleibote User", "Kanzleibote Portal User")
# The column of the registry that the database keeps unique.
UNIQUE_COLUMN = "live_key"
LEFT_ID = "99999999-9999-4999-8999-999999999999"


def check_the_site_with_the_app():
	"""After install and migrate: each part of the app exists once, its DocTypes and roles exist, the registry keeps
	its live key unique, and the app made no custom field; the format package it reads with is installed beside it."""
	import kanzleibote_format

	assert APP in frappe.get_installed_apps()
	assert kanzleibote_format.__version__
	assert frappe.db.exists("Module Def", MODULE)
	assert frappe.db.count("Workspace", {"module": MODULE}) == 1
	assert frappe.db.count("Sidebar", {"module": MODULE}) == 1
	assert frappe.db.count("Dock", {"app": APP}) == 1
	assert frappe.db.count("Custom HTML Block", {"name": BLOCK}) == 1
	assert sorted(frappe.get_all("DocType", filters={"module": MODULE}, pluck="name")) == sorted(DOCTYPES)
	for role in ROLES:
		assert frappe.db.count("Role", {"name": role}) == 1, role
	indexes = frappe.db.sql("show index from `tabDocument Store ID`", as_dict=True)
	unique = [row.Non_unique for row in indexes if row.Column_name == UNIQUE_COLUMN]
	assert unique == [0], indexes
	assert not frappe.db.exists("Custom Field", {"module": MODULE})
	assert not frappe.db.exists("Report", {"module": MODULE})
	assert frappe.db.get_value("Scheduled Job Type", {"method": SWEEP}, "cron_format") == "*/5 * * * *"


def leave_records_on_the_site():
	"""Before the removal: settings, a hand-over with a file stored on it, a document id and a user with a role of
	the app, so that the removal has to take them away."""
	from kanzleibote.tests import site_data
	from kanzleibote.tests.pdfs import minimal_pdf

	site_data.make()
	site_data.make_user("kanzleibote-manager@example.com", [ROLES[0]])
	handover = frappe.get_doc(
		{
			"doctype": "Handover",
			"company": site_data.COMPANY,
			"date_from": "2026-01-01",
			"date_to": "2026-01-31",
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "File",
			"file_name": "kept.pdf",
			"content": minimal_pdf("Kept"),
			"is_private": 1,
			"attached_to_doctype": "Handover",
			"attached_to_name": handover.name,
		}
	).insert(ignore_permissions=True)
	if not frappe.db.exists("Document Store ID", LEFT_ID):
		left = frappe.get_doc(
			{
				"doctype": "Document Store ID",
				"company": site_data.COMPANY,
				"purpose": "Regular",
				"state": "Issued",
				"voucher_type": "Journal Entry",
				"voucher_no": "KB-CI-1",
				"issued_by": handover.name,
			}
		)
		left.flags.ignore_links = True
		left.insert(ignore_permissions=True, set_name=LEFT_ID)
	settings = frappe.get_doc("Kanzleibote Settings")
	settings.update(
		{"connector_url": "http://127.0.0.1:8090", "connector_token": "kanzleibote-ci-token-0000000000000000"}
	)
	settings.save(ignore_permissions=True)
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a step of its own between two bench commands
	assert frappe.db.sql("select count(*) from `__Auth` where doctype = 'Kanzleibote Settings'")[0][0] == 1
	assert frappe.db.exists("Has Role", {"role": ROLES[0]})
	assert frappe.db.exists("File", {"attached_to_doctype": "Handover"})


def check_the_site_without_the_app():
	"""After bench uninstall-app kanzleibote: the module and what hangs on it are gone, the rest works."""
	assert APP not in frappe.get_installed_apps()
	assert not frappe.db.exists("Module Def", MODULE)
	assert not frappe.db.exists("Workspace", MODULE)
	assert not frappe.db.exists("Sidebar", MODULE)
	assert not frappe.db.exists("Custom HTML Block", BLOCK)
	assert not frappe.db.exists("Dock Item", {"link_type": "Sidebar", "link_to": MODULE})
	assert not frappe.db.exists("Dock", {"app": APP})
	for doctype in DOCTYPES:
		assert not frappe.db.exists("DocType", doctype), doctype
		assert not frappe.db.table_exists(doctype), doctype
		assert not frappe.db.exists("File", {"attached_to_doctype": doctype}), doctype
		assert not frappe.db.exists("Version", {"ref_doctype": doctype}), doctype
	for role in ROLES:
		assert not frappe.db.exists("Role", role), role
		assert not frappe.db.exists("Has Role", {"role": role}), role
	assert frappe.db.sql("select count(*) from `__Auth` where doctype = 'Kanzleibote Settings'")[0][0] == 0
	assert not frappe.db.exists("Singles", {"doctype": "Kanzleibote Settings"})
	assert not frappe.db.exists("Scheduled Job Type", {"method": ["like", "kanzleibote.%"]})

	from frappe.desk.doctype.dock.dock import resolve_app_dock

	rail = resolve_app_dock("erpnext")
	assert ("Sidebar", MODULE) not in [(item.get("link_type"), item.get("link_to")) for item in rail]


def main(site: str, step: str):
	frappe.init(site)
	frappe.connect()
	try:
		{
			"check_the_site_with_the_app": check_the_site_with_the_app,
			"leave_records_on_the_site": leave_records_on_the_site,
			"check_the_site_without_the_app": check_the_site_without_the_app,
		}[step]()
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:])
