"""Delivery of the files of a submitted hand-over through the Kanzleibote Connector, for the files whose route says
so (connector.py speaks its interface 1).

Before a file is handed in, the connector's description must name interface 1 and allow the company with the kind
of each file; otherwise the files are refused with the sentence. Each file goes in with an idempotency key derived
from the hand-over file and the attempt, so that a repeated call returns the same item and never hands the file in
twice. The states are fetched by the scheduled sweep and the button Check Delivery and written to the Handover File:

- a file the connector never placed goes in again with the same key, which the connector has freed, after the same
  growing pause as a temporary refusal and not after two days;
- a file it refused (failed, not sent, interrupted) goes in again only when a person asks and the connector still
  reports the item as ended without success, with a new key, and the earlier item stays in the file's history; an
  item the connector's own retry took further since keeps its new state;
- a temporary refusal, or a connector that cannot be reached, leaves the file Ready for the sweep, which tries again
  after a pause that grows with each try and stops after two days with a sentence that says so;
- an item that ends without a result (gone, or unknown to the connector) is not asked about after seven days.

The token of the connector stays in its Password field: it is read only to build the client and appears in no
message, row or log."""

import json
import re
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

from kanzleibote import connector, handover_rules, messages, reading
from kanzleibote.api import content_of
from kanzleibote.kanzleibote.doctype.tax_adviser_settings.tax_adviser_settings import for_company

HANDOVER = "Handover"
SETTINGS = "Kanzleibote Settings"
READY = "Ready"
REFUSED = "Refused"
UNREACHABLE = "unreachable"
DESCRIBE = "describe"
NO_RESULT = "no_result"
GAVE_UP = "gave_up"
NOT_PLACED = connector.STATES["not_placed"]
# A person asks for these again; the connector keeps their key bound to the item it refused.
REFUSED_LABELS = tuple(connector.STATES[state] for state in ("failed", "not_sent", "interrupted"))
FIRST_PAUSE = timedelta(minutes=5)
LONGEST_PAUSE = timedelta(hours=6)
LONGEST_RETRY = timedelta(days=2)
LONGEST_WAIT = timedelta(days=7)
HISTORY_LINES = 20
DROPPED = re.compile(r"^(\d+) earlier lines dropped$")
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
	for voucher in reading.all_vouchers(data) if data else ():
		for path in (voucher.get("file"), *(voucher.get("attachments") or [])):
			if path in records:
				kinds[records[path]] = voucher["kind"]
	return kinds


def connector_kind(row, kinds: dict[str, str]) -> str:
	return connector.kind_of(row.kind, kinds.get(row.source_file or "", ""))


def pause(retries: int) -> timedelta:
	return min(FIRST_PAUSE * 2 ** max(retries - 1, 0), LONGEST_PAUSE)


def due(doc, asked: bool, now) -> list:
	"""The files to hand in now: those without an item at the connector, unless a temporary trouble waits out its
	pause; those the connector never placed; and, when a person asks, the refused ones."""
	found = []
	for row in doc.files:
		if row.route != handover_rules.CONNECTOR:
			continue
		waiting = (
			row.retry_count and row.checked_at and get_datetime(row.checked_at) + pause(row.retry_count) > now
		)
		if (row.state == READY and not row.connector_item_id) or row.state == NOT_PLACED:
			if asked or not waiting:
				found.append(row)
		elif asked and row.state in (REFUSED, *REFUSED_LABELS):
			found.append(row)
	return found


def remember(row) -> None:
	"""The earlier item of a file with its outcome, one line in its history, which keeps the last HISTORY_LINES
	lines and counts the ones it dropped."""
	if not row.connector_item_id:
		return
	line = f"{now_datetime():%Y-%m-%d %H:%M} {row.connector_item_id} {row.state} {row.code or ''} {row.reason or ''}"
	lines = (row.history or "").splitlines()
	dropped = int(found[1]) if lines and (found := DROPPED.match(lines[0])) else 0
	lines = lines[1:] if dropped else lines
	lines.append(" ".join(line.split()))
	dropped += max(len(lines) - HISTORY_LINES, 0)
	lines = lines[-HISTORY_LINES:]
	row.history = "\n".join(([f"{dropped} earlier lines dropped"] if dropped else []) + lines)


def note(rows, reason: str, code: str, state: str | None = None) -> None:
	for row in rows:
		row.reason, row.code, row.checked_at = reason, code, now_datetime()
		if state:
			row.state = state
		row.db_update()


def trouble(row, reason: str, code: str) -> None:
	"""A temporary refusal or an unreachable connector: the file stays Ready for the sweep, until two days have
	passed since the first trouble."""
	now = now_datetime()
	row.retry_since = row.retry_since or now
	row.retry_count = (row.retry_count or 0) + 1
	if now - get_datetime(row.retry_since) > LONGEST_RETRY:
		return note([row], f"{reason}; {messages.DELIVERY_GAVE_UP}", code, REFUSED)
	note([row], reason, code, READY)


def take_item(row, item: connector.Item) -> None:
	"""The item's state on the file. A file never placed counts as a trouble towards the pause and the two days, an
	item still being placed keeps that count, and any other state ends it."""
	found = item.file(row.file_hash) or (item.files[0] if item.files else None)
	now = now_datetime()
	if item.id != row.connector_item_id:
		row.handed_in_at = now
	state = found.state if found else item.state
	row.connector_item_id = item.id
	row.mode = item.mode
	row.state = connector.state_label(state)
	row.reason = (connector.file_reason(found) if found else "") or item.error
	row.code = found.code if found else ""
	row.checked_at = now
	if state == "not_placed":
		row.retry_since = row.retry_since or now
		row.retry_count = (row.retry_count or 0) + 1
	elif state != "placing":
		row.retry_count, row.retry_since = 0, None
	row.db_update()


def describe_problems(api: connector.Connector, company: str, kinds: dict[str, str]) -> list[str]:
	return connector.describe_problems(api.describe(), company, kinds)


def gave_up(row, now) -> bool:
	"""A file whose temporary trouble, or whose not being placed, lasted two days stops, with a sentence that says
	so."""
	if (
		row.state in (READY, NOT_PLACED)
		and row.retry_since
		and now - get_datetime(row.retry_since) > LONGEST_RETRY
	):
		note([row], f"{row.reason}; {messages.DELIVERY_GAVE_UP}", row.code, REFUSED)
		return True
	return False


def still_refused(api: connector.Connector, company: str, row) -> bool:
	"""Whether a file goes in: always, unless its item ended without success; then only when the connector still
	reports it so, since its own retry may have delivered the file meanwhile. A file whose item the connector
	reports further takes that state, and one the connector cannot be asked about waits."""
	if row.state not in REFUSED_LABELS:
		return True
	try:
		item = api.item(company, row.connector_item_id)
	except (connector.Refusal, connector.ConnectorError) as error:
		note([row], messages.DELIVERY_NOT_ASKED.format(error), UNREACHABLE)
		return False
	found = item.file(row.file_hash) or (item.files[0] if item.files else None)
	if (found.state if found else item.state) in ("failed", "not_sent", "interrupted"):
		return True
	take_item(row, item)
	note([row], messages.DELIVERY_NOT_AGAIN.format(row.state), row.code)
	return False


def deliver(name: str, retry_refused: bool = False) -> None:
	doc = frappe.get_doc(HANDOVER, name)
	if doc.docstatus != 1:
		return
	now = now_datetime()
	if retry_refused:
		rows = due(doc, True, now)
		for row in rows:
			row.retry_count, row.retry_since = 0, None
	else:
		rows = [row for row in due(doc, False, now) if not gave_up(row, now)]
	if not rows:
		return
	settings = for_company(doc.company)
	company = connector.company_key(settings.adviser_number, settings.client_number)
	kinds = voucher_kinds(doc)
	try:
		api = client()
	except connector.ConnectorError as error:
		for row in rows:
			if row.state in REFUSED_LABELS:
				note([row], str(error), UNREACHABLE)
			else:
				trouble(row, str(error), UNREACHABLE)
		return
	rows = [row for row in rows if still_refused(api, company, row)]
	if not rows:
		return
	for row in rows:
		if row.state in REFUSED_LABELS:
			remember(row)
			row.attempt = (row.attempt or 0) + 1
			row.connector_item_id = None
		elif row.state in (NOT_PLACED, REFUSED):
			remember(row)
	try:
		problems = describe_problems(
			api, company, {connector_kind(row, kinds): row.file_name for row in rows}
		)
	except connector.Refusal as refusal:
		for row in rows:
			if connector.is_temporary(refusal):
				trouble(row, refusal.message or str(refusal), refusal.error)
			else:
				note([row], refusal.message or str(refusal), refusal.error, REFUSED)
		return
	except connector.ConnectorError as error:
		for row in rows:
			trouble(row, str(error), UNREACHABLE)
		return
	if problems:
		return note(rows, "; ".join(problems), DESCRIBE, REFUSED)
	for row in rows:
		key = connector.idempotency_key(doc.name, row.name, row.file_hash, row.attempt or 0)
		row.idempotency_key = key
		try:
			content = content_of(doc, row)
		except frappe.ValidationError as error:
			note([row], str(error), "file_changed", REFUSED)
			continue
		try:
			item = api.place(company, connector_kind(row, kinds), row.file_name, content, key)
		except connector.Refusal as refusal:
			if connector.is_temporary(refusal):
				trouble(row, refusal.message or str(refusal), refusal.error)
			else:
				note([row], refusal.message or str(refusal), refusal.error, REFUSED)
			continue
		except connector.ConnectorError as error:
			trouble(row, str(error), UNREACHABLE)
			continue
		take_item(row, item)


def check(name: str) -> None:
	"""The state the connector derives now for each file it has that may still change; an item without a result
	after seven days is not asked about any more."""
	doc = frappe.get_doc(HANDOVER, name)
	now = now_datetime()
	rows = [
		row
		for row in doc.files
		if row.connector_item_id and row.state in OPEN_LABELS and row.code != NO_RESULT
	]
	if not rows:
		return
	settings = for_company(doc.company)
	company = connector.company_key(settings.adviser_number, settings.client_number)
	try:
		api = client()
	except connector.ConnectorError as error:
		return note(rows, str(error), UNREACHABLE)
	for row in rows:
		old = row.handed_in_at and now - get_datetime(row.handed_in_at) > LONGEST_WAIT
		try:
			item = api.item(company, row.connector_item_id)
		except connector.Refusal as refusal:
			if old and refusal.status == 404:
				note([row], messages.DELIVERY_NO_RESULT, NO_RESULT)
			else:
				note([row], refusal.message or str(refusal), refusal.error)
			continue
		except connector.ConnectorError as error:
			note([row], str(error), UNREACHABLE)
			continue
		take_item(row, item)
		if old and row.state == connector.STATES["gone"]:
			note([row], messages.DELIVERY_NO_RESULT, NO_RESULT)


def run(name: str, retry_refused: bool = False) -> None:
	"""The job behind Submit and the buttons Deliver and Check Delivery."""
	deliver(name, retry_refused)
	check(name)
	frappe.publish_realtime(DONE_EVENT, {"name": name}, doctype=HANDOVER, docname=name, after_commit=True)


def sweep() -> None:
	"""The scheduled job: the files not handed in yet, the ones never placed, and the states that may still change,
	of every company."""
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
				((row.state.isin(OPEN_LABELS)) & (row.code.isnull() | (row.code != NO_RESULT)))
				| (row.state == NOT_PLACED)
				| ((row.state == READY) & (row.connector_item_id.isnull()))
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


def guard_for_build(settings_doc, built) -> tuple[list[str], list[str]]:
	"""The refusals and warnings of a build whose files go to the connector: refused when the connector answers and
	does not take a kind, or the folder of a kind is unusable; a warning when it cannot be reached, since the files
	can be delivered later."""
	routes = settings_doc.routes()
	if handover_rules.CONNECTOR not in routes.values():
		return [], []
	data = built.data
	kinds_of_paths = {
		path: voucher["kind"]
		for voucher in reading.all_vouchers(data)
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
		return [], []
	company = connector.company_key(settings_doc.adviser_number, settings_doc.client_number)
	try:
		api = client()
		description = api.describe()
		entry = next((e for e in description.get("companies") or [] if e.get("company") == company), {})
		unusable = (
			connector.unusable_kinds(api.company(company)) if entry.get("folders_usable") is False else set()
		)
		problems = connector.describe_problems(description, company, kinds, unusable)
	except connector.Refusal as refusal:
		if connector.is_temporary(refusal):
			return [], [messages.CONNECTOR_UNREACHABLE.format(refusal)]
		return [messages.CONNECTOR_REFUSES.format(refusal)], []
	except connector.ConnectorError as error:
		return [], [messages.CONNECTOR_UNREACHABLE.format(error)]
	return [messages.CONNECTOR_REFUSES.format(problem) for problem in problems], []
