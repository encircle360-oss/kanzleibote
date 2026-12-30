"""Steps of the CI job around the Frappe tests: the parts of the app on the site after install and migrate, and the
site after the app is removed.

bench execute runs only methods of installed apps, so the steps run from the directory sites of the bench as
`../env/bin/python -m kanzleibote.tests.ci <site> <step>`. A step fails with an AssertionError."""

import sys

import frappe

APP = "kanzleibote"
MODULE = "Kanzleibote"
BLOCK = "Über Kanzleibote"


def check_the_site_with_the_app():
	"""After install and migrate: each part of the app exists once, and the app made no DocType and no custom
	field; the format package it reads with is installed beside it."""
	import kanzleibote_format

	assert APP in frappe.get_installed_apps()
	assert kanzleibote_format.__version__
	assert frappe.db.exists("Module Def", MODULE)
	assert frappe.db.count("Workspace", {"module": MODULE}) == 1
	assert frappe.db.count("Sidebar", {"module": MODULE}) == 1
	assert frappe.db.count("Dock", {"app": APP}) == 1
	assert frappe.db.count("Custom HTML Block", {"name": BLOCK}) == 1
	assert not frappe.db.exists("DocType", {"module": MODULE})
	assert not frappe.db.exists("Custom Field", {"module": MODULE})
	assert not frappe.db.exists("Report", {"module": MODULE})


def check_the_site_without_the_app():
	"""After bench uninstall-app kanzleibote: the module and what hangs on it are gone, the rest works."""
	assert APP not in frappe.get_installed_apps()
	assert not frappe.db.exists("Module Def", MODULE)
	assert not frappe.db.exists("Workspace", MODULE)
	assert not frappe.db.exists("Sidebar", MODULE)
	assert not frappe.db.exists("Custom HTML Block", BLOCK)
	assert not frappe.db.exists("Dock Item", {"link_type": "Sidebar", "link_to": MODULE})
	assert not frappe.db.exists("Dock", {"app": APP})

	from frappe.desk.doctype.dock.dock import resolve_app_dock

	rail = resolve_app_dock("erpnext")
	assert ("Sidebar", MODULE) not in [(item.get("link_type"), item.get("link_to")) for item in rail]


def main(site: str, step: str):
	frappe.init(site)
	frappe.connect()
	try:
		{
			"check_the_site_with_the_app": check_the_site_with_the_app,
			"check_the_site_without_the_app": check_the_site_without_the_app,
		}[step]()
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:])
