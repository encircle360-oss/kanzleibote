"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Installing and migrating are refused on a Frappe or ERPNext older than the app needs (requirements.py). The app makes
no DocType, no custom field and no record of its own beyond its module; removing it takes away the rail entry and the
block Über Kanzleibote, which Frappe does not remove with the module."""

import frappe

from kanzleibote import requirements
from kanzleibote.about import BLOCK

APP = "kanzleibote"
SIDEBAR = "Kanzleibote"


def require_versions() -> None:
	"""Refuse with one sentence naming the minimum, instead of failing later on the site."""
	import erpnext

	for name, version, minimum, too_old in (
		("Frappe", frappe.__version__, requirements.MINIMUM_FRAPPE, requirements.FRAPPE_TOO_OLD),
		("ERPNext", erpnext.__version__, requirements.MINIMUM_ERPNEXT, requirements.TOO_OLD),
	):
		found = requirements.problem(version, minimum)
		if found == requirements.UNREADABLE:
			frappe.throw(frappe._(requirements.UNREADABLE_TEXT).format(name, version, minimum))
		if found == requirements.OLD:
			frappe.throw(frappe._(too_old).format(minimum, version))


def before_install():
	require_versions()


def before_migrate():
	require_versions()


def after_uninstall():
	"""Frappe deletes the sidebar without its on_trash, which would drop the rows of the rail that lead to it."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	frappe.clear_cache()
