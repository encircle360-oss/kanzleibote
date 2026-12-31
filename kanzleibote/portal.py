"""The pages for the tax office: its people are website users of the site, never desk users, with no permission on
Handover or File. What they see and download is decided by their Tax Adviser Access rows alone: the submitted regular
hand-overs (and corrections) of the companies an enabled row names; a test hand-over is not shown. Every file goes
out through one method, `download`, which checks the row, that the file belongs to such a hand-over of that company
and that it is still the copy that went out (the check of the desk's download), and logs every attempt in Frappe's
Access Log, a refused one too. A person sets only what the row allows: the lock on import of the company's batches,
changed through the settings document so that its history names the person, and the notification on a new
hand-over."""

import functools
import inspect
import re

import frappe
from frappe import _
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, get_url

from kanzleibote import messages
from kanzleibote.api import content_of

ACCESS = "Tax Adviser Access"
HANDOVER = "Handover"
WEBSITE_USER = "Website User"
PAGE = "/tax-office"
ROW_FIELDS = ["name", "company", "may_set_batch_lock", "may_set_notification", "notify_on_new_handover"]
# The purposes of the hand-overs the tax office sees.
SHOWN = ("Regular", "Correction")
REFUSED_METHOD = "Download refused"
NOT_A_NAME = "not a valid name"
HANDOVER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,79}")
ROW_NAME = re.compile(r"[a-z0-9]{1,40}")
# Downloads a minute per person.
LIMIT = 120
# The role a website user of the tax office carries while an access row of theirs is enabled; it opens no desk, and
# two-factor sign-in is enforced on it.
ROLE = "Kanzleibote Portal User"


def refuse() -> None:
	frappe.throw(_(messages.PORTAL_REFUSED), frappe.PermissionError)


def is_website_user(user: str) -> bool:
	if user == "Guest" or frappe.db.get_value("User", user, ["user_type", "enabled"]) != (WEBSITE_USER, 1):
		return False
	return ROLE in frappe.get_roles(user)


def sync_role(user: str) -> None:
	"""The role of the tax office for a user with an enabled access row, taken away with the last one. A Kanzleibote
	Manager keeps the rows without any right on User, so this one change of the user's roles goes past the
	permissions, and nothing else of the user is changed."""
	person = frappe.get_doc("User", user)
	has_rows = frappe.db.exists(ACCESS, {"user": user, "enabled": 1})
	roles = [row.role for row in person.roles]
	if has_rows and ROLE not in roles:
		person.append("roles", {"role": ROLE})
	elif not has_rows and ROLE in roles:
		person.set("roles", [row for row in person.roles if row.role != ROLE])
	else:
		return
	person.save(ignore_permissions=True)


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
			filters={"company": row.company, "docstatus": 1, "purpose": ["in", SHOWN]},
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


def shown_name(value: str, pattern: re.Pattern) -> str:
	"""A name as the caller gave it when it has the shape of one, else a placeholder: the log never keeps a text the
	caller made up."""
	value = str(value or "")
	return value if pattern.fullmatch(value) else NOT_A_NAME


def log_refusal(handover: str, row: str) -> None:
	"""A refused download in the Access Log, the hand-over and row in its plain field reference_document."""
	make_access_log(
		doctype=HANDOVER,
		document=f"{shown_name(handover, HANDOVER_NAME)} / {shown_name(row, ROW_NAME)}",
		method=REFUSED_METHOD,
	)


def refused_attempt(handover: str, row: str) -> None:
	"""A refused download is logged, and the caller learns nothing more."""
	log_refusal(handover, row)
	refuse()


def download_key() -> bytes:
	"""The cache key that counts the downloads of the signed-in person in the current minute."""
	return frappe.cache.make_key(f"kanzleibote:download:{frappe.session.user}")


def per_user_limit(fn):
	"""At most LIMIT calls a minute per signed-in person, counted by an atomic increment in the cache, where Frappe
	offers no limit per user. The minute is set on a count that has none, its first call or a count whose key
	expired between two calls, and is never extended."""

	@functools.wraps(fn)
	def wrapper(*args, **kwargs):
		key = download_key()
		count = frappe.cache.incrby(key, 1)
		if frappe.cache.ttl(key) < 0:
			frappe.cache.expire(key, 60)
		if count > LIMIT:
			frappe.throw(_(messages.PORTAL_TOO_MANY), frappe.TooManyRequestsError)
		return fn(*args, **kwargs)

	return wrapper


if "user_based" in inspect.signature(rate_limit).parameters:
	limited = rate_limit(limit=LIMIT, seconds=60, ip_based=False, user_based=True)
else:
	limited = per_user_limit


@frappe.whitelist(methods=["GET"])
@limited
def download(handover: str, row: str) -> None:
	"""One file of a submitted hand-over of a company the person's enabled row names; anything else is refused
	alike, so that a guess learns nothing."""
	parent = frappe.db.get_value(HANDOVER, handover, ["company", "docstatus", "purpose"], as_dict=True)
	if not parent or parent.docstatus != 1 or parent.purpose not in SHOWN:
		return refused_attempt(handover, row)
	if not any(entry.company == parent.company for entry in access_rows()):
		return refused_attempt(handover, row)
	doc = frappe.get_doc(HANDOVER, handover)
	file = next((entry for entry in doc.files if entry.name == row and entry.file), None)
	if file is None:
		return refused_attempt(handover, row)
	try:
		content = content_of(doc, file)
	except frappe.ValidationError:
		log_refusal(handover, row)
		raise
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
	frappe.local.response_headers["Cache-Control"] = "no-store"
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
		settings = frappe.get_doc("Tax Adviser Settings", company)
		if cint(settings.batch_lock) != cint(batch_lock):
			settings.batch_lock = cint(batch_lock)
			# The version entry names the person; Frappe leaves versions out while it runs tests unless asked.
			settings.save(ignore_permissions=True, ignore_version=False)
			settings.add_comment("Comment", _(messages.PORTAL_SET_BY).format(frappe.session.user))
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
	if not frappe.db.exists("Handover File", {"parent": name, "parenttype": HANDOVER}):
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
