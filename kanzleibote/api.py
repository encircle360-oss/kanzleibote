"""The methods behind the buttons of a hand-over. Each checks the role, that the person may act for the hand-over's
company (User Permission on Company) and the permission on the hand-over itself before it does anything."""

import hashlib
import io
import zipfile
from datetime import date

import frappe
from frappe import _
from frappe.utils import now_datetime

from kanzleibote import handover_rules, messages, registry
from kanzleibote.kanzleibote.doctype.handover.handover import BUILT, QUEUED

MANAGER = "Kanzleibote Manager"
USER = "Kanzleibote User"
SYSTEM_MANAGER = "System Manager"
HANDOVER = "Handover"
READY = "Ready"
DOWNLOADED = "Downloaded"
# A day after every period, so that every period submitted hand-overs covered counts as earlier.
FAR_FUTURE = date(9999, 12, 31)


def guard(handover: str, ptype: str, manager: bool = False):
	"""The hand-over, once the person has the role, may act for its company and has the permission ptype on it."""
	roles = set(frappe.get_roles())
	allowed = {MANAGER, SYSTEM_MANAGER} if manager else {MANAGER, USER, SYSTEM_MANAGER}
	if not roles & allowed:
		frappe.throw(_(messages.NO_MANAGER if manager else messages.NO_ROLE), frappe.PermissionError)
	doc = frappe.get_doc(HANDOVER, handover)
	# Select is the right every desk user has on Company; with a User Permission on Company it holds only for the
	# companies the permission names.
	frappe.has_permission("Company", "select", doc=doc.company, throw=True)
	doc.check_permission(ptype)
	return doc


def job_id(kind: str, handover: str) -> str:
	return f"kanzleibote-{kind}-{handover}"


@frappe.whitelist(methods=["POST"])
def build(handover: str) -> None:
	doc = guard(handover, "write")
	if doc.docstatus != 0:
		frappe.throw(_(messages.NOT_DRAFT).format(doc.name))
	from frappe.utils.background_jobs import is_job_enqueued

	if is_job_enqueued(job_id("build", doc.name)):
		frappe.throw(_(messages.ALREADY_QUEUED).format(doc.name))
	doc.db_set("build_status", QUEUED, update_modified=False)
	frappe.enqueue(
		"kanzleibote.building.run_build",
		queue="long",
		job_id=job_id("build", doc.name),
		deduplicate=True,
		enqueue_after_commit=True,
		name=doc.name,
		company=doc.company,
	)


@frappe.whitelist(methods=["POST"])
def submit(handover: str) -> None:
	doc = guard(handover, "submit")
	if doc.docstatus != 0:
		frappe.throw(_(messages.NOT_DRAFT).format(doc.name))
	if doc.build_status != BUILT:
		frappe.throw(_(messages.NOT_BUILT).format(doc.name))
	frappe.enqueue(
		"kanzleibote.building.run_submit",
		queue="long",
		job_id=job_id("submit", doc.name),
		deduplicate=True,
		enqueue_after_commit=True,
		name=doc.name,
		company=doc.company,
	)


@frappe.whitelist(methods=["POST"])
def deliver(handover: str, check_only: bool = False) -> str:
	"""Hand the files of a submitted hand-over to the connector again, refused ones too, or only check their
	states."""
	doc = guard(handover, "submit")
	if doc.docstatus != 1:
		frappe.throw(_(messages.NOT_SUBMITTED).format(doc.name))
	frappe.enqueue(
		"kanzleibote.delivery.run",
		queue="long",
		job_id=job_id("delivery", doc.name),
		deduplicate=True,
		enqueue_after_commit=True,
		name=doc.name,
		retry_refused=not frappe.utils.cint(check_only),
	)
	return _(messages.DELIVERY_QUEUED).format(doc.name)


def downloadable(doc, row: str | None) -> list:
	if doc.docstatus != 1:
		frappe.throw(_(messages.NOT_SUBMITTED).format(doc.name))
	if row is None:
		files = [file for file in doc.files if file.route == handover_rules.DOWNLOAD]
		if not doc.files:
			frappe.throw(_(messages.NOTHING_TO_DOWNLOAD).format(doc.name))
		return files
	found = [file for file in doc.files if file.name == row]
	if not found:
		frappe.throw(_(messages.FILE_NOT_OF_HANDOVER).format(doc.name), frappe.PermissionError)
	if found[0].route != handover_rules.DOWNLOAD:
		frappe.throw(_(messages.FILE_NOT_FOR_DOWNLOAD))
	return found


def content_of(doc, file_row) -> bytes:
	"""The bytes of a file of the hand-over, refused when they are missing or no longer the ones that went out.
	Without encodings to try, File.get_content leaves a text file undecoded, and the batch is no UTF-8."""
	try:
		content = frappe.get_doc("File", file_row.file).get_content(encodings=[])
	except frappe.DoesNotExistError, OSError:
		content = None
	if content is None or hashlib.sha256(content).hexdigest() != file_row.file_hash:
		frappe.throw(_(messages.FILE_CHANGED).format(file_row.file_name, doc.name))
	return content


@frappe.whitelist(methods=["GET"])
def download(handover: str, row: str | None = None) -> None:
	"""One file of a submitted hand-over, or all files delivered by download as one ZIP file."""
	doc = guard(handover, "read")
	files = downloadable(doc, row)
	if row is None:
		buffer = io.BytesIO()
		with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
			for file in files:
				archive.writestr(file.file_name, content_of(doc, file))
		frappe.local.response.filename = f"{doc.name}.zip"
		frappe.local.response.filecontent = buffer.getvalue()
	else:
		frappe.local.response.filename = files[0].file_name
		frappe.local.response.filecontent = content_of(doc, files[0])
	frappe.local.response.type = "download"
	for file in files:
		if file.state == READY:
			frappe.db.set_value(
				"Handover File", file.name, {"state": DOWNLOADED, "checked_at": now_datetime()}
			)
	frappe.local.flags.commit = True


@frappe.whitelist(methods=["POST"])
def create_accounting_period(handover: str) -> str:
	"""An Accounting Period that closes the period of a submitted regular hand-over, when the person asks for it."""
	doc = guard(handover, "read", manager=True)
	if doc.docstatus != 1 or doc.purpose != registry.REGULAR:
		frappe.throw(_(messages.NO_ACCOUNTING_PERIOD_FOR))
	if doc.accounting_period:
		frappe.throw(_(messages.ACCOUNTING_PERIOD_EXISTS).format(doc.name, doc.accounting_period))
	frappe.has_permission("Accounting Period", "create", throw=True)
	period = frappe.get_doc(
		{
			"doctype": "Accounting Period",
			"period_name": doc.name,
			"company": doc.company,
			"start_date": doc.date_from,
			"end_date": doc.date_to,
			"closed_documents": [
				{"document_type": doctype, "closed": 1}
				for doctype in frappe.get_hooks("period_closing_doctypes")
			],
		}
	).insert()
	doc.db_set("accounting_period", period.name)
	return _(messages.ACCOUNTING_PERIOD_CREATED).format(period.name, doc.date_from, doc.date_to, doc.company)


@frappe.whitelist(methods=["GET"])
def waiting(company: str) -> list[dict]:
	"""The vouchers and cancellations waiting for the next regular hand-over of a company: posted, or cancelled, into
	periods submitted hand-overs covered already. One row per voucher with its period, without building anything."""
	if not set(frappe.get_roles()) & {MANAGER, USER, SYSTEM_MANAGER}:
		frappe.throw(_(messages.NO_ROLE), frappe.PermissionError)
	frappe.has_permission("Company", "select", doc=company, throw=True)
	frappe.has_permission("Tax Adviser Settings", "read", doc=company, throw=True)
	from kanzleibote import building, reading, vouchers

	rows = [
		{
			"voucher": registry.ref(voucher_type, name),
			"kind": registry.LATE_VOUCHER,
			"period": vouchers.period_label(group["date_from"], group["date_to"]),
			"handover": group["handover"],
			"note": "" if voucher_type in reading.DOCTYPES else reading.unsupported(voucher_type),
		}
		for group in building.late_vouchers(company, FAR_FUTURE)
		for voucher_type, name in sorted(group["vouchers"])
	]
	rows += [
		{
			"voucher": entry["ref"],
			"kind": registry.LATE_REVERSAL,
			"period": vouchers.period_label(entry["date_from"], entry["date_to"]),
			"handover": entry["handover"],
			"note": "",
		}
		for entry in building.late_reversals(company, FAR_FUTURE)
	]
	return sorted(rows, key=lambda row: (row["period"], row["voucher"]))
