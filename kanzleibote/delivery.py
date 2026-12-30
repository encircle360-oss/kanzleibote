"""Delivery of the files of a submitted hand-over through the Kanzleibote Connector, for the files whose route says
so (connector.py speaks its interface 1).

Before a file is handed in, the connector's description must name interface 1 and allow the company with the kind
of each file; otherwise the files are refused with the sentence. Each file goes in with an idempotency key derived
from the hand-over file, so that a repeated call returns the same item and never hands the file in twice. The states
are fetched by the scheduled sweep and the button Check Delivery and written to the Handover File; a refusal keeps
its reason and code. The token of the connector stays in its Password field: it is read only to build the client and
appears in no message, row or log."""

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from kanzleibote import connector, handover_rules, messages
from kanzleibote.api import content_of
from kanzleibote.kanzleibote.doctype.tax_adviser_settings.tax_adviser_settings import for_company

HANDOVER = "Handover"
SETTINGS = "Kanzleibote Settings"
READY = "Ready"
REFUSED = "Refused"
UNREACHABLE = "unreachable"
DESCRIBE = "describe"
DONE_EVENT = "kanzleibote_handover_done"
OPEN_LABELS = tuple(connector.STATES[state] for state in connector.OPEN_STATES)


def commit() -> None:
	"""Each hand-over of a sweep keeps its states when a later one fails."""
	frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a scheduled job of its own


def client() -> connector.Connector:
	settings = frappe.get_single(SETTINGS)
	token = settings.get_password("connector_token", raise_exception=False)
	if not settings.connector_url or not token:
		raise connector.ConnectorError(messages.CONNECTOR_NOT_SET)
	return connector.Connector(settings.connector_url, token)


def voucher_kinds(doc) -> dict[str, str]:
	"""The kind of the voucher of each document file, by its File record."""
	data = json.loads(doc.input_json or "{}")
	records = json.loads(doc.file_records or "{}")
	kinds = {}
	for voucher in data.get("vouchers", []):
		for path in (voucher.get("file"), *(voucher.get("attachments") or [])):
			if path in records:
				kinds[records[path]] = voucher["kind"]
	return kinds


def connector_kind(row, kinds: dict[str, str]) -> str:
	return connector.kind_of(row.kind, kinds.get(row.source_file or "", ""))


def due(doc, retry_refused: bool) -> list:
	"""The files that go to the connector and have no item there yet; a refused one only when a person asks."""
	states = (READY, connector.STATES["not_placed"], *((REFUSED,) if retry_refused else ()))
	return [
		row
		for row in doc.files
		if row.route == handover_rules.CONNECTOR and not row.connector_item_id and row.state in states
	]


def note(rows, reason: str, code: str, state: str | None = None) -> None:
	for row in rows:
		row.reason, row.code, row.checked_at = reason, code, now_datetime()
		if state:
			row.state = state
		row.db_update()


def take_item(row, item: connector.Item) -> None:
	found = item.file(row.file_hash) or (item.files[0] if item.files else None)
	row.connector_item_id = item.id
	row.mode = item.mode
	row.state = connector.state_label(found.state if found else item.state)
	row.reason = (found.reason if found else "") or item.error
	row.code = found.code if found else ""
	row.checked_at = now_datetime()
	row.db_update()


def describe_problems(api: connector.Connector, company: str, kinds: dict[str, str]) -> list[str]:
	return connector.describe_problems(api.describe(), company, kinds)


def deliver(name: str, retry_refused: bool = False) -> None:
	doc = frappe.get_doc(HANDOVER, name)
	if doc.docstatus != 1:
		return
	rows = due(doc, retry_refused)
	if not rows:
		return
	settings = for_company(doc.company)
	company = connector.company_key(settings.adviser_number, settings.client_number)
	kinds = voucher_kinds(doc)
	try:
		api = client()
		problems = describe_problems(
			api, company, {connector_kind(row, kinds): row.file_name for row in rows}
		)
	except connector.Refusal as refusal:
		return note(rows, refusal.message or str(refusal), refusal.error, REFUSED)
	except connector.ConnectorError as error:
		return note(rows, str(error), UNREACHABLE)
	if problems:
		return note(rows, "; ".join(problems), DESCRIBE, REFUSED)
	for row in rows:
		key = connector.idempotency_key(doc.name, row.name, row.file_hash)
		row.idempotency_key = key
		try:
			content = content_of(doc, row)
		except frappe.ValidationError as error:
			note([row], str(error), "file_changed", REFUSED)
			continue
		try:
			item = api.place(company, connector_kind(row, kinds), row.file_name, content, key)
		except connector.Refusal as refusal:
			note([row], refusal.message or str(refusal), refusal.error, REFUSED)
			continue
		except connector.ConnectorError as error:
			note([row], str(error), UNREACHABLE)
			continue
		take_item(row, item)


def check(name: str) -> None:
	"""The state the connector derives now for each file it has that may still change."""
	doc = frappe.get_doc(HANDOVER, name)
	rows = [row for row in doc.files if row.connector_item_id and row.state in OPEN_LABELS]
	if not rows:
		return
	settings = for_company(doc.company)
	company = connector.company_key(settings.adviser_number, settings.client_number)
	try:
		api = client()
	except connector.ConnectorError as error:
		return note(rows, str(error), UNREACHABLE)
	for row in rows:
		try:
			take_item(row, api.item(company, row.connector_item_id))
		except connector.Refusal as refusal:
			note([row], refusal.message or str(refusal), refusal.error)
		except connector.ConnectorError as error:
			note([row], str(error), UNREACHABLE)


def run(name: str, retry_refused: bool = False) -> None:
	"""The job behind Submit and the buttons Deliver and Check Delivery."""
	deliver(name, retry_refused)
	check(name)
	frappe.publish_realtime(DONE_EVENT, {"name": name}, doctype=HANDOVER, docname=name, after_commit=True)


def sweep() -> None:
	"""The scheduled job: the files not handed in yet and the states that may still change, of every company."""
	row = frappe.qb.DocType("Handover File")
	handover = frappe.qb.DocType(HANDOVER)
	names = (
		frappe.qb.from_(row)
		.join(handover)
		.on(row.parent == handover.name)
		.select(handover.name)
		.distinct()
		.where(
			(handover.docstatus == 1)
			& (row.parenttype == HANDOVER)
			& (row.route == handover_rules.CONNECTOR)
			& (
				(row.state.isin(OPEN_LABELS))
				| (
					(row.state.isin([READY, connector.STATES["not_placed"]]))
					& (row.connector_item_id.isnull())
				)
			)
		)
		.run(pluck=True)
	)
	for name in names:
		try:
			deliver(name)
			check(name)
			commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=_(messages.DELIVERY_FAILED).format(name))


def guard_for_build(settings_doc, built) -> list[str]:
	"""The refusals of a build whose files would go to the connector while its description does not allow them."""
	routes = settings_doc.routes()
	if handover_rules.CONNECTOR not in routes.values():
		return []
	data = built.data
	kinds_of_paths = {
		path: voucher["kind"]
		for voucher in data["vouchers"]
		for path in (voucher.get("file"), *(voucher.get("attachments") or []))
		if path
	}
	from kanzleibote_format import batch

	batch_name = batch.file_name(built.handover.label)
	kinds = {}
	for file in built.handover.files:
		kind = handover_rules.file_kind(file.name, batch_name)
		voucher_kind = kinds_of_paths.get(str(file.source), "")
		if handover_rules.route(kind, voucher_kind, routes) == handover_rules.CONNECTOR:
			kinds[connector.kind_of(kind, voucher_kind)] = file.name
	if not kinds:
		return []
	company = connector.company_key(settings_doc.adviser_number, settings_doc.client_number)
	try:
		problems = describe_problems(client(), company, kinds)
	except connector.Refusal as refusal:
		problems = [str(refusal)]
	except connector.ConnectorError as error:
		problems = [str(error)]
	return [messages.CONNECTOR_REFUSES.format(problem) for problem in problems]
