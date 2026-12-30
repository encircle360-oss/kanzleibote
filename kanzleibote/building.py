"""Building and submitting a hand-over, in background jobs.

Both jobs start a fresh transaction and lock the company's Tax Adviser Settings row (SELECT ... FOR UPDATE) before
they read anything, so that the builds of one company run one after the other and each sees the ids the one before
committed. The build reads the period, checks it and builds the files in memory: it stores the exact input, the
vouchers with their releases, the findings and a fingerprint of what it read, and issues no id. The submit checks the
fingerprint, builds the files again from the stored input, commits the new document ids to the registry, and only then
stores the files on the hand-over and submits it. A document id is a row of `Document Store ID`; the column live_key
with its unique index keeps one live id per company, voucher and purpose whatever runs at once. The state file of the
format package is never read or written here.
"""

import hashlib
import json
import os

import frappe
from frappe import _
from frappe.utils import now_datetime
from kanzleibote_format import batch, schema
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import delivery, findings, handover_rules, ledger_rows, messages, reading, registry
from kanzleibote.commands import SCHEMA_FOLDER
from kanzleibote.kanzleibote.doctype.handover.handover import BUILT, NOT_BUILT, REFUSED
from kanzleibote.kanzleibote.doctype.tax_adviser_settings.tax_adviser_settings import for_company

HANDOVER = "Handover"
DONE_EVENT = "kanzleibote_handover_done"


def schema_folder() -> str:
	return os.environ.get(schema.DIRECTORY_ENV) or os.path.abspath(
		os.path.join(frappe.local.sites_path or ".", SCHEMA_FOLDER)
	)


def use_schema_folder() -> None:
	os.environ.setdefault(schema.DIRECTORY_ENV, schema_folder())


def schema_required() -> bool:
	return True


def commit_ids() -> None:
	"""The ids of a submit are durable before any of its files is stored."""
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the document ids must outlive a failed submit


def fresh_transaction() -> None:
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a job starts its transaction before taking the lock


def lock_company(company: str) -> None:
	frappe.db.sql("select name from `tabTax Adviser Settings` where name = %s for update", company)


def progress(name: str, percent: int, title: str, step: str) -> None:
	frappe.publish_progress(percent, title=_(title), doctype=HANDOVER, docname=name, description=_(step))


def done(name: str) -> None:
	frappe.publish_realtime(DONE_EVENT, {"name": name}, doctype=HANDOVER, docname=name, after_commit=True)


def handed_over_lookup(company: str, purpose: str, exclude: str = "", purposes=None):
	"""What the submitted hand-overs of the company handed over of the vouchers asked for: a correction counts with
	the regular ones, a test only with tests."""
	if purposes is None:
		purposes = [
			p for p, of in registry.FORMAT_PURPOSES.items() if of == registry.FORMAT_PURPOSES[purpose]
		]

	def lookup(vouchers) -> dict:
		wanted = {tuple(voucher) for voucher in vouchers}
		if not wanted:
			return {}
		handover = frappe.qb.DocType(HANDOVER)
		row = frappe.qb.DocType("Handover Voucher")
		found = (
			frappe.qb.from_(row)
			.join(handover)
			.on(row.parent == handover.name)
			.select(
				handover.name,
				handover.period,
				row.voucher_type,
				row.voucher_no,
				row.content_hash,
				row.document_id,
			)
			.where(
				(handover.docstatus == 1)
				& (handover.company == company)
				& (handover.purpose.isin(purposes))
				& (handover.name != exclude)
				& (row.parenttype == HANDOVER)
				& (row.change_kind.notin([registry.LEFT_OUT, registry.REVERSAL]))
				& (row.voucher_no.isin(sorted({name for _, name in wanted})))
			)
			.orderby(handover.creation)
			.run(as_dict=True)
		)
		found = [r for r in found if (r.voucher_type, r.voucher_no) in wanted]
		inputs = stored_inputs({r.name for r in found})
		return registry.handed_over(
			registry.HandedOver(
				r.voucher_type,
				r.voucher_no,
				r.name,
				r.period,
				r.content_hash or "",
				r.document_id or "",
				*inputs.get((r.name, registry.ref(r.voucher_type, r.voucher_no)), (None, ())),
			)
			for r in found
		)

	return lookup


def stored_inputs(handovers: set[str]) -> dict[tuple[str, str], tuple[dict, tuple[dict, ...]]]:
	"""Each voucher of the stored inputs of the hand-overs with its rows, by hand-over and voucher."""
	found = {}
	for name, text in frappe.get_all(
		HANDOVER,
		filters={"name": ["in", sorted(handovers) or [""]]},
		fields=["name", "input_json"],
		as_list=True,
	):
		data = json.loads(text or "{}")
		for voucher in data.get("vouchers", []):
			rows = tuple(
				booking for booking in data.get("bookings", []) if booking["voucher"] == voucher["id"]
			)
			found[(name, voucher.get("source") or voucher["id"])] = (voucher, rows)
	return found


def regular_vouchers(data: dict) -> list[tuple[str, str]]:
	"""The vouchers of an input that a regular hand-over hands over for the first time; a reversal was handed over
	before, in another one."""
	return [registry.split(voucher["source"]) for voucher in data["vouchers"] if not voucher.get("reversal")]


def in_regular(company: str, vouchers, exclude: str) -> list[str]:
	"""A refusal for each voucher that a submitted regular hand-over of the company has already."""
	records = handed_over_lookup(company, registry.REGULAR, exclude, [registry.REGULAR])(vouchers)
	return [
		messages.IN_REGULAR_HANDOVER.format(voucher, record["handover"])
		for voucher, record in records.items()
	]


def live_ids(company: str, purpose: str, vouchers) -> list[registry.LiveId]:
	"""The live ids of the vouchers asked for, locked for the transaction."""
	names = sorted({name for _, name in vouchers})
	if not names:
		return []
	wanted = {tuple(voucher) for voucher in vouchers}
	row = frappe.qb.DocType("Document Store ID")
	handover = frappe.qb.DocType(HANDOVER)
	found = (
		frappe.qb.from_(row)
		.left_join(handover)
		.on(row.issued_by == handover.name)
		.select(
			row.name,
			row.voucher_type,
			row.voucher_no,
			row.content_hash,
			row.issued_at,
			row.state,
			handover.period,
		)
		.where(
			(row.company == company)
			& (row.purpose == registry.ID_PURPOSES[purpose])
			& (row.live_key.isnotnull())
			& (row.voucher_no.isin(names))
		)
		.for_update()
		.run(as_dict=True)
	)
	return [
		registry.LiveId(
			r.name,
			r.voucher_type,
			r.voucher_no,
			r.content_hash or "",
			str(r.issued_at or ""),
			r.period or "",
			r.state,
		)
		for r in found
		if (r.voucher_type, r.voucher_no) in wanted
	]


def releases_of(doc) -> tuple[dict[str, str], list[str]]:
	return handover_rules.releases(row.as_dict() for row in doc.vouchers)


def fingerprint(doc, settings_doc) -> str:
	entries = frappe.get_all(
		"GL Entry",
		filters={
			"company": doc.company,
			"is_cancelled": 0,
			"posting_date": ["between", [doc.date_from, doc.date_to]],
		},
		fields=["name", "voucher_type", "voucher_no"],
	)
	by_type: dict[str, set[str]] = {}
	for entry in entries:
		by_type.setdefault(entry.voucher_type, set()).add(entry.voucher_no)
	vouchers: list[tuple[str, str, int]] = []
	files: list[str] = []
	for doctype, names in by_type.items():
		if doctype in reading.DOCTYPES:
			vouchers += [
				(doctype, name, status)
				for name, status in frappe.get_all(
					doctype,
					filters={"name": ["in", sorted(names)]},
					fields=["name", "docstatus"],
					as_list=True,
				)
			]
		files += frappe.get_all(
			"File",
			filters={"attached_to_doctype": doctype, "attached_to_name": ["in", sorted(names)]},
			pluck="name",
		)
	release_rows = {
		registry.ref(row.voucher_type, row.voucher_no): (row.release_kind or "", row.release_reason or "")
		for row in doc.vouchers
		if row.release_reason
	}
	return handover_rules.fingerprint(
		[entry.name for entry in entries], vouchers, files, str(settings_doc.modified), release_rows
	)


def client_of(data: dict) -> str:
	return f"{data['company']['adviser_number']}/{data['company']['client_number']}"


def refuse(doc, rows: list[dict]) -> None:
	"""A refused build: the findings, and a row under Vouchers for each voucher a person can release with a reason;
	rows with a release stay, the other rows of an earlier build go."""
	kept = [row for row in doc.vouchers if row.release_kind]
	present = {(row.voucher_type, row.voucher_no) for row in kept}
	doc.set("vouchers", [])
	for row in kept:
		doc.append("vouchers", row.as_dict() | {"name": None, "change_kind": None, "document_id": None})
	for voucher_type, voucher_no, kind in findings.release_candidates(rows):
		if (voucher_type, voucher_no) not in present:
			doc.append(
				"vouchers", {"voucher_type": voucher_type, "voucher_no": voucher_no, "release_kind": kind}
			)
	doc.update(
		{
			"build_status": REFUSED,
			"findings": json.dumps(rows, ensure_ascii=False),
			"input_json": None,
			"input_hash": None,
			"file_records": None,
			"fingerprint": None,
			"voucher_count": 0,
			"booking_count": 0,
			"document_count": 0,
			"built_at": now_datetime(),
			"built_by": frappe.session.user,
		}
	)
	doc.flags.from_build_job = True
	doc.save()


def failed(doc, sentence: str) -> None:
	"""A build that stopped: what it wrote goes, the sentence stays on the hand-over."""
	frappe.db.rollback()
	lock_company(doc.company)
	refuse(frappe.get_doc(HANDOVER, doc.name), findings.table([sentence]))


def run_build(name: str, company: str) -> None:
	"""The job behind the button Build."""
	fresh_transaction()
	build(name, company)
	done(name)


def build(name: str, company: str) -> None:
	lock_company(company)
	doc = frappe.get_doc(HANDOVER, name)
	if doc.docstatus != 0:
		return
	use_schema_folder()
	progress(name, 10, messages.BUILD_TITLE, messages.STEP_READING)
	try:
		settings_doc = for_company(company)
		if doc.purpose == registry.CORRECTION:
			raise HandoverRefused([messages.CORRECTION_NOT_BUILT])
		without_image, settled = releases_of(doc)
		lookup = handed_over_lookup(company, doc.purpose)
		result = reading.read(
			company,
			doc.date_from,
			doc.date_to,
			settings_doc.as_mapping(registry.FORMAT_PURPOSES[doc.purpose]),
			lookup,
			without_image,
			settled,
		)
		data = handover_rules.delivered_elsewhere(result.data, settings_doc.routes())
		vouchers = [registry.split(voucher["source"]) for voucher in data["vouchers"]]
		if doc.purpose == registry.REGULAR and (
			problems := in_regular(company, regular_vouchers(data), name)
		):
			raise HandoverRefused(problems)
		progress(name, 50, messages.BUILD_TITLE, messages.STEP_BUILDING)
		live = live_ids(company, doc.purpose, vouchers)
		state = registry.state(client_of(data), doc.purpose, live, lookup(vouchers))
		built = reading.assemble(
			data, result.notes, result.files, state, now_datetime(), require_schema=schema_required()
		)
		problems, warnings = delivery.guard_for_build(settings_doc, built)
		if problems:
			raise HandoverRefused(problems)
		built.findings.extend(findings.table(warnings=warnings))
	except HandoverRefused as refused:
		refuse(doc, findings.table(refused.problems))
		return
	except frappe.ValidationError as error:
		failed(doc, str(error))
		return
	except Exception:
		frappe.log_error(title=f"Kanzleibote: {name}")
		failed(doc, messages.BUILD_FAILED)
		return
	progress(name, 90, messages.BUILD_TITLE, messages.STEP_STORING)
	store(doc, built, live, settings_doc)


def store(doc, built: reading.Built, live: list[registry.LiveId], settings_doc) -> None:
	"""The result of a build that went through, on the draft."""
	data = built.data
	entries = built.handover.document_ids.vouchers
	known = {row.name for row in live}
	previous = {(row.voucher_type, row.voucher_no): row for row in doc.vouchers if row.release_kind}
	rows = []
	for voucher in data["vouchers"]:
		voucher_type, voucher_no = registry.split(voucher["source"])
		entry = entries.get(registry.key(voucher_type, voucher_no)) or {}
		release = previous.pop((voucher_type, voucher_no), None)
		rows.append(
			{
				"voucher_type": voucher_type,
				"voucher_no": voucher_no,
				"document_id": entry.get("guid") if entry.get("guid") in known else None,
				"content_hash": registry.content_hash(entry.get("sha256") or []),
				"row_count": sum(1 for booking in data["bookings"] if booking["voucher"] == voucher["id"]),
				"amount": voucher["gross_amount"],
				"change_kind": registry.REVERSAL
				if voucher.get("reversal")
				else registry.change_kind(registry.ref(voucher_type, voucher_no), live),
				**_release(release),
			}
		)
	for (voucher_type, voucher_no), release in previous.items():
		if release.release_reason and release.release_kind == findings.SETTLED_CANCELLATION:
			rows.append(
				{
					"voucher_type": voucher_type,
					"voucher_no": voucher_no,
					"change_kind": registry.LEFT_OUT,
					**_release(release),
				}
			)
	doc.set("vouchers", rows)
	text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1)
	doc.update(
		{
			"build_status": BUILT,
			"findings": json.dumps(built.findings, ensure_ascii=False),
			"input_json": text,
			"input_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
			"file_records": json.dumps(built.files, ensure_ascii=False, sort_keys=True),
			"format_version": built.format_version,
			"ledger_rule_version": ledger_rows.RULE_VERSION,
			"store_version": data["company"]["store_version"],
			"voucher_count": len(data["vouchers"]),
			"booking_count": len(data["bookings"]),
			"document_count": built.handover.documents,
			"built_at": now_datetime(),
			"built_by": frappe.session.user,
		}
	)
	doc.fingerprint = fingerprint(doc, settings_doc)
	doc.flags.from_build_job = True
	doc.save()


def _release(row) -> dict:
	if row is None:
		return {}
	return {
		"release_kind": row.release_kind,
		"release_reason": row.release_reason,
		"released_by": row.released_by,
		"released_at": row.released_at,
	}


def run_submit(name: str, company: str) -> None:
	"""The job behind the button Submit."""
	fresh_transaction()
	submit(name, company)
	done(name)


def submit(name: str, company: str) -> None:
	lock_company(company)
	doc = frappe.get_doc(HANDOVER, name)
	if doc.docstatus != 0 or doc.build_status != BUILT:
		return
	use_schema_folder()
	progress(name, 10, messages.SUBMIT_TITLE, messages.STEP_BUILDING)
	settings_doc = for_company(company)
	try:
		if fingerprint(doc, settings_doc) != doc.fingerprint:
			raise HandoverRefused([messages.CHANGED_SINCE_BUILD])
		data = json.loads(doc.input_json)
		vouchers = [registry.split(voucher["source"]) for voucher in data["vouchers"]]
		if doc.purpose == registry.REGULAR and (
			problems := in_regular(company, regular_vouchers(data), name)
		):
			raise HandoverRefused(problems)
		live = live_ids(company, doc.purpose, vouchers)
		records = handed_over_lookup(company, doc.purpose)(vouchers)
		state = registry.state(client_of(data), doc.purpose, live, records)
		created_at = now_datetime()
		built = reading.assemble(
			data,
			[],
			json.loads(doc.file_records or "{}"),
			state,
			created_at,
			require_schema=schema_required(),
		)
		entries = built.handover.document_ids.vouchers
		changed = [
			messages.FILES_CHANGED.format(registry.ref(row.voucher_type, row.voucher_no))
			for row in doc.vouchers
			if row.change_kind != registry.LEFT_OUT
			and registry.hashes(row.content_hash)
			!= list((entries.get(registry.key(row.voucher_type, row.voucher_no)) or {}).get("sha256") or [])
		]
		if changed:
			raise HandoverRefused(changed)
	except HandoverRefused as refused:
		doc.reload()
		doc.update({"build_status": NOT_BUILT, "findings": json.dumps(findings.table(refused.problems))})
		doc.flags.from_build_job = True
		doc.save()
		return
	progress(name, 40, messages.SUBMIT_TITLE, messages.STEP_IDS)
	issued = registry.issued(entries, live)
	for guid, voucher_type, voucher_no, digests in issued:
		frappe.get_doc(
			{
				"doctype": "Document Store ID",
				"name": guid,
				"company": company,
				"purpose": registry.ID_PURPOSES[doc.purpose],
				"state": registry.ISSUED,
				"voucher_type": voucher_type,
				"voucher_no": voucher_no,
				"content_hash": registry.content_hash(digests),
				"issued_at": now_datetime(),
				"issued_by": name,
			}
		).insert(ignore_permissions=True, set_name=guid)
	commit_ids()
	# The commit released the lock; another submit of the company may have finished in between.
	lock_company(company)
	doc = frappe.get_doc(HANDOVER, name)
	if doc.purpose == registry.REGULAR and (problems := in_regular(company, regular_vouchers(data), name)):
		doc.update({"build_status": NOT_BUILT, "findings": json.dumps(findings.table(problems))})
		doc.flags.from_build_job = True
		doc.save()
		return
	progress(name, 70, messages.SUBMIT_TITLE, messages.STEP_FILES)
	store_files(doc, built, data, settings_doc.routes())
	for row in doc.vouchers:
		entry = entries.get(registry.key(row.voucher_type, row.voucher_no)) or {}
		row.document_id = entry.get("guid") if row.change_kind != registry.LEFT_OUT else None
	doc.findings = json.dumps(built.findings, ensure_ascii=False)
	doc.files_created_at = created_at
	doc.flags.from_submit_job = True
	doc.submit()
	for row in doc.vouchers:
		if row.document_id:
			frappe.db.set_value(
				"Document Store ID",
				{"name": row.document_id, "state": registry.ISSUED},
				"state",
				registry.HANDED_OVER,
			)
	frappe.enqueue(
		"kanzleibote.portal.notify",
		queue="short",
		job_id=f"kanzleibote-notify-{name}",
		deduplicate=True,
		enqueue_after_commit=True,
		name=name,
	)
	if any(row.route == handover_rules.CONNECTOR for row in doc.files):
		frappe.enqueue(
			"kanzleibote.delivery.run",
			queue="long",
			job_id=f"kanzleibote-delivery-{name}",
			deduplicate=True,
			enqueue_after_commit=True,
			name=name,
		)


def store_files(doc, built: reading.Built, data: dict, routes: dict) -> None:
	"""Every file as a private file of the hand-over: the batch, the package parts and a copy of each plain document
	under the name the hand-over gives it, so that what went out stays with the hand-over whatever happens to the
	voucher's attachment."""
	kinds = {}
	for voucher in data["vouchers"]:
		for path in (voucher.get("file"), *(voucher.get("attachments") or [])):
			if path:
				kinds[path] = voucher["kind"]
	batch_name = batch.file_name(built.handover.label)
	doc.set("files", [])
	for file in built.handover.files:
		content = file.data()
		kind = handover_rules.file_kind(file.name, batch_name)
		source = built.files[str(file.source)] if file.source is not None else None
		record = (
			frappe.get_doc(
				{
					"doctype": "File",
					"file_name": file.name,
					"content": content,
					"is_private": 1,
					"attached_to_doctype": HANDOVER,
					"attached_to_name": doc.name,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		doc.append(
			"files",
			{
				"file_name": file.name,
				"kind": kind,
				"route": handover_rules.route(kind, kinds.get(str(file.source), ""), routes),
				"state": "Ready",
				"size": len(content),
				"file_hash": hashlib.sha256(content).hexdigest(),
				"file": record,
				"source_file": source,
			},
		)
