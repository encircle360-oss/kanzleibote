"""What installing, migrating and removing the app do beyond what Frappe does with the module.

Installing and migrating are refused on a Frappe or ERPNext older than the app needs (requirements.py). They make the
roles Kanzleibote Manager, Kanzleibote User and Kanzleibote Portal User (the tax office's website users, without
desk) when they are missing, and fetch the vendor's schema of document.xml
into the bench's sites folder when it is not there yet; a server that cannot reach the vendor's portal is told how to
fetch it later. Removing the app is refused while hand-overs exist, unless the site configuration says so: a
hand-over and its document ids are records a company may have to keep. It then takes away what the app made: Frappe
drops the tables of its DocTypes and removes the module with its workspace and sidebar; this module removes the rail
entry, the block, the files stored on hand-overs, the history and timeline entries of the app's DocTypes, the encrypted
token of the connector, the scheduled sweep and the roles with every assignment and permission of them. The schema folder serves every site of the bench and stays."""

import os

import click
import frappe
from kanzleibote_format import schema

from kanzleibote import messages, requirements
from kanzleibote.about import BLOCK
from kanzleibote.commands import folder

APP = "kanzleibote"
SIDEBAR = "Kanzleibote"
MANAGER_ROLE = "Kanzleibote Manager"
USER_ROLE = "Kanzleibote User"
PORTAL_ROLE = "Kanzleibote Portal User"
ROLES = (MANAGER_ROLE, USER_ROLE, PORTAL_ROLE)
# The role of the tax office's website users opens no desk.
WITHOUT_DESK = (PORTAL_ROLE,)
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
# The key of the site configuration that allows removing the app while hand-overs exist.
REMOVE_HANDOVERS = "kanzleibote_remove_handovers"
SCHEMA_NOT_FETCHED = (
	"Kanzleibote could not fetch the vendor's schema of document.xml ({0}); every hand-over is checked against it. "
	"Run bench kanzleibote-fetch-schema once the server reaches the vendor's portal."
)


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


def after_install():
	ensure_roles()
	fetch_schema()


def after_migrate():
	ensure_roles()
	fetch_schema()


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc(
				{"doctype": "Role", "role_name": role, "desk_access": int(role not in WITHOUT_DESK)}
			).insert(ignore_permissions=True)


def fetch_schema() -> None:
	"""The schema once per bench; a failed fetch leaves the install standing and says how to fetch it later."""
	if schema.unavailable_reason(folder()) is None:
		return
	try:
		schema.fetch(target=folder())
	except schema.SchemaUnavailable as error:
		click.secho(SCHEMA_NOT_FETCHED.format(error), fg="yellow")


def before_uninstall():
	"""The rows of the files stored on hand-overs go in the transaction of the removal and the files on the disk only
	once it is committed, so that a dry run, which commits nothing, deletes nothing."""
	count = frappe.db.count("Handover")
	if count and not frappe.conf.get(REMOVE_HANDOVERS):
		frappe.throw(frappe._(messages.UNINSTALL_REFUSED).format(count))
	names = frappe.get_all("File", filters={"attached_to_doctype": ("in", DOCTYPES)}, pluck="name")
	paths = [frappe.get_doc("File", name).get_full_path() for name in names]
	if names:
		frappe.db.delete("File", {"name": ("in", names)})
		frappe.db.after_commit.add(lambda: remove_from_disk(paths))


def remove_from_disk(paths: list[str]) -> None:
	for path in paths:
		if os.path.exists(path):
			os.remove(path)


def after_uninstall():
	"""Frappe deletes the sidebar without its on_trash, which would drop the rows of the rail that lead to it."""
	from frappe.desk.doctype.dock.dock import remove_sidebar_rows

	remove_sidebar_rows(SIDEBAR)
	for dock in frappe.get_all("Dock", filters={"app": APP}, pluck="name"):
		frappe.delete_doc("Dock", dock, ignore_permissions=True, force=True)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, ignore_permissions=True, force=True)
	for doctype in DOCTYPES:
		frappe.db.delete("Version", {"ref_doctype": doctype})
		frappe.db.delete("Comment", {"reference_doctype": doctype})
		# Frappe keeps the values of password fields in __Auth and those of a single DocType in Singles.
		frappe.db.delete("__Auth", {"doctype": doctype})
		frappe.db.delete("Singles", {"doctype": doctype})
	for job in frappe.get_all("Scheduled Job Type", filters={"method": ["like", f"{APP}.%"]}, pluck="name"):
		frappe.db.delete("Scheduled Job Log", {"scheduled_job_type": job})
		frappe.delete_doc("Scheduled Job Type", job, ignore_permissions=True, force=True)
	for role in ROLES:
		frappe.db.delete("Has Role", {"role": role})
		frappe.db.delete("Custom DocPerm", {"role": role})
		frappe.db.delete("DocPerm", {"role": role})
		if frappe.db.exists("Role", role):
			frappe.delete_doc("Role", role, ignore_permissions=True, force=True)
	frappe.clear_cache()
