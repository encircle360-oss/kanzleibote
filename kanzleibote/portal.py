"""The pages for the tax office: its people are website users of the site, never desk users, with no permission on
Handover or File. What they see and download is decided by their Tax Adviser Access rows alone: the submitted
hand-overs of the companies an enabled row names. Every file goes out through one method, `download`, which checks
the row and that the file belongs to a submitted hand-over of that company, and logs the download in Frappe's Access
Log. A person sets only what the row allows: the lock on import of the company's batches and the notification on a
new hand-over."""

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.utils import cint, get_url

from kanzleibote import messages

ACCESS = "Tax Adviser Access"
HANDOVER = "Handover"
WEBSITE_USER = "Website User"
PAGE = "/tax-office"
ROW_FIELDS = ["name", "company", "may_set_batch_lock", "may_set_notification", "notify_on_new_handover"]


def refuse() -> None:
	frappe.throw(_(messages.PORTAL_REFUSED), frappe.PermissionError)


def is_website_user(user: str) -> bool:
	return user != "Guest" and frappe.db.get_value("User", user, ["user_type", "enabled"]) == (
		WEBSITE_USER,
		1,
	)


def access_rows(user: str | None = None) -> list:
	"""The enabled rows of a website user; none for anybody else."""
	user = user or frappe.session.user
	if not is_website_user(user):
		return []
	return frappe.get_all(
		ACCESS, filters={"user": user, "enabled": 1}, fields=ROW_FIELDS, order_by="company asc"
	)


def access_for(company: str):
	rows = [row for row in access_rows() if row.company == company]
	if not rows:
		refuse()
	return rows[0]


def companies() -> list[dict]:
	"""What the pages show: per company of an enabled row its submitted hand-overs, newest period first, each with
	its files, and what the person may set."""
	found = []
	for row in access_rows():
		handovers = frappe.get_all(
			HANDOVER,
			filters={"company": row.company, "docstatus": 1},
			fields=["name", "period", "purpose", "date_from", "date_to"],
			order_by="date_from desc, name desc",
		)
		files = frappe.get_all(
			"Handover File",
			filters={"parenttype": HANDOVER, "parent": ["in", [h.name for h in handovers] or [""]]},
			fields=["name", "parent", "file_name", "kind", "size"],
			order_by="idx asc",
		)
		for handover in handovers:
			handover.files = [file for file in files if file.parent == handover.name]
		found.append(
			{
				"company": row.company,
				"handovers": handovers,
				"may_set_batch_lock": row.may_set_batch_lock,
				"may_set_notification": row.may_set_notification,
				"batch_lock": cint(frappe.db.get_value("Tax Adviser Settings", row.company, "batch_lock")),
				"notify_on_new_handover": row.notify_on_new_handover,
			}
		)
	return found


@frappe.whitelist(methods=["GET"])
def download(handover: str, row: str) -> None:
	"""One file of a submitted hand-over of a company the person's enabled row names; anything else is refused
	alike, so that a guess learns nothing."""
	parent = frappe.db.get_value(HANDOVER, handover, ["company", "docstatus"], as_dict=True)
	if not parent or parent.docstatus != 1:
		refuse()
	access_for(parent.company)
	file = frappe.db.get_value(
		"Handover File",
		{"name": row, "parent": handover, "parenttype": HANDOVER},
		["file", "file_name"],
		as_dict=True,
	)
	if not file or not file.file:
		refuse()
	content = frappe.get_doc("File", file.file).get_content(encodings=[])
	make_access_log(
		doctype=HANDOVER,
		document=handover,
		method="Download",
		file_type=file.file_name.rsplit(".", 1)[-1].lower(),
		page=file.file_name,
	)
	frappe.local.response.filename = file.file_name
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	frappe.local.flags.commit = True


@frappe.whitelist(methods=["POST"])
def save_preferences(
	company: str, batch_lock: str | int | None = None, notify_on_new_handover: str | int | None = None
) -> str:
	"""What the row lets the person set: the lock on import of the company's batches, and the notification."""
	row = access_for(company)
	if batch_lock is not None:
		if not row.may_set_batch_lock:
			refuse()
		frappe.db.set_value("Tax Adviser Settings", company, "batch_lock", cint(batch_lock))
	if notify_on_new_handover is not None:
		if not row.may_set_notification:
			refuse()
		frappe.db.set_value(ACCESS, row.name, "notify_on_new_handover", cint(notify_on_new_handover))
	return _(messages.PORTAL_SAVED)


def notify(name: str) -> None:
	"""An e-mail to each person whose row asks for it, when a regular hand-over of the company is submitted."""
	handover = frappe.db.get_value(
		HANDOVER, name, ["company", "period", "purpose", "docstatus"], as_dict=True
	)
	if not handover or handover.docstatus != 1 or handover.purpose != "Regular":
		return
	users = frappe.get_all(
		ACCESS, filters={"company": handover.company, "enabled": 1, "notify_on_new_handover": 1}, pluck="user"
	)
	recipients = [user for user in users if is_website_user(user)]
	if not recipients:
		return
	try:
		frappe.sendmail(
			recipients=recipients,
			subject=_(messages.PORTAL_MAIL_SUBJECT).format(handover.company, handover.period),
			message=_(messages.PORTAL_MAIL_TEXT).format(handover.company, handover.period, get_url(PAGE)),
			reference_doctype=HANDOVER,
			reference_name=name,
		)
	except frappe.OutgoingEmailError:
		frappe.log_error(title=_(messages.PORTAL_MAIL_FAILED).format(name))
