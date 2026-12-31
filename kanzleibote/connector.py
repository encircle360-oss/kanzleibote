"""The Kanzleibote Connector as the app calls it, without Frappe: its description, the hand-in of one file and the
state of an item, over its HTTP interface 1 (connector/openapi.yaml, docs/en/connector.md).

The connector delivers each file in the mode its own configuration sets for the company and kind, to a watched
folder or by e-mail; the call names only the company as `<adviser>-<client>`, the kind and the file. A hand-in
carries an idempotency key derived from the hand-over file, so that a repeated call returns the same item and never
hands the file in twice. The bearer token goes into the Authorization header and nowhere else: no message, refusal
or exception of this module names it, no redirect is followed, since the connector never redirects and a client
that follows one would hand the header to another host, and no proxy of the environment is used, since a proxy
would see the header of a plain http address."""

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

NAME = "Kanzleibote Connector"
INTERFACE = 1
COMPANY = re.compile(r"^[0-9]{1,7}-[0-9]{1,5}$")
KEY = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
TIMEOUT_SECONDS = 60
# The largest answer read into memory; an answer of interface 1 is a few kilobytes.
MAX_ANSWER_BYTES = 4 * 1024 * 1024
# Refusals that a later attempt may overcome: a folder, a file name or the connector itself not ready, or a token
# not taken yet; any 5xx counts too.
TEMPORARY_ERRORS = ("folder_not_usable", "name_in_use", "write_failed", "internal_error", "unauthorized")
# The connector's kind of each file of a hand-over: the package as one, a plain document by the kind of its voucher.
PACKAGE = "package"
KINDS = {"outgoing_invoice": "invoice-out", "incoming_invoice": "invoice-in", "other": "other"}
# The states of interface 1 as a Handover File shows them; the ones a later check may still change; the failures.
STATES = {
	"not_placed": "Not Placed",
	"not_sent": "Not Sent",
	"failed": "Failed",
	"interrupted": "Interrupted",
	"placing": "Placing",
	"waiting": "Waiting",
	"sending": "Sending",
	"gone": "Gone",
	"uploaded": "Uploaded",
	"accepted": "Accepted",
}
OPEN_STATES = ("placing", "waiting", "sending", "gone")
FAILED_STATES = ("failed", "not_placed", "not_sent", "interrupted")
MODES = ("folder", "mail")
# The connector reports a site's staging folder that cannot be made under this name; no kind of the site can then
# take a file in folder mode.
STAGING = "staging of "
USERINFO = "the address of the connector must carry no user name or password; the token goes in its own field"


class ConnectorError(Exception):
	"""The connector could not be reached or answered something that is no answer of interface 1."""


@dataclass(frozen=True)
class Refusal(Exception):
	"""The connector refused the request, with its stable code and its sentence."""

	status: int
	error: str
	message: str

	def __str__(self) -> str:
		return f"{self.error}: {self.message}"


@dataclass(frozen=True)
class FileState:
	name: str
	sha256: str
	state: str
	reason: str = ""
	code: str = ""
	removed_from_folder: bool = False
	last_problem: str = ""


def file_reason(file: FileState) -> str:
	"""What the connector says about a file besides its state, in one line."""
	parts = [file.reason] if file.reason else []
	if file.removed_from_folder:
		parts.append("taken out of the watched folder")
	if file.last_problem:
		parts.append(f"also logged: {file.last_problem}")
	return "; ".join(parts)


def is_temporary(refusal: Refusal) -> bool:
	return refusal.error in TEMPORARY_ERRORS or refusal.status >= 500


@dataclass(frozen=True)
class Item:
	id: str
	mode: str
	state: str
	files: tuple[FileState, ...] = field(default_factory=tuple)
	error: str = ""
	again: bool = False

	def file(self, sha256: str) -> FileState | None:
		return next((file for file in self.files if file.sha256 == sha256), None)


def state_label(state: str) -> str:
	"""The state of a file as the hand-over shows it; a state interface 1 does not name is refused."""
	if state not in STATES:
		raise ConnectorError(
			f"the connector answered with the state {state!r}, which interface 1 does not name"
		)
	return STATES[state]


def company_key(adviser_number: int, client_number: int) -> str:
	return f"{adviser_number}-{client_number}"


def kind_of(file_kind: str, voucher_kind: str) -> str:
	"""The connector's kind for a file of a hand-over; "" for a file the connector takes no kind for (the batch)."""
	if file_kind == "Package":
		return PACKAGE
	if file_kind == "Plain Document":
		return KINDS.get(voucher_kind, "other")
	return ""


def idempotency_key(handover: str, row: str, sha256: str, attempt: int = 0) -> str:
	"""One key per file of a hand-over and attempt: the same file of the same hand-over always has it, and a further
	attempt that a person asks for after a refusal has a key of its own."""
	text = f"{handover}\x1f{row}\x1f{sha256}" + (f"\x1f{attempt}" if attempt else "")
	digest = hashlib.sha256(text.encode()).hexdigest()
	return f"kanzleibote:{digest[:48]}"


def unusable_kinds(company: Mapping) -> set[str]:
	"""The kinds of a company (GET /v1/companies/{company}) whose folder no file can be linked into."""
	unusable = set((company.get("unusable_folders") or {}).keys())
	kinds = company.get("kinds") or []
	if any(folder.startswith(STAGING) for folder in unusable):
		return {entry.get("kind") for entry in kinds if entry.get("mode") == "folder"}
	return {entry.get("kind") for entry in kinds if entry.get("folder") in unusable}


def describe_problems(
	description: Mapping, company: str, kinds: Mapping[str, str], unusable: set[str] = frozenset()
) -> list[str]:
	"""What stops the app from handing in files of the given kinds (kind -> file name) for the company, by the
	connector's description and the kinds whose folder is unusable; an empty list when nothing does."""
	if description.get("name") != NAME or description.get("interface") != INTERFACE:
		answer = f"the address answers as {description.get('name')!r} with interface {description.get('interface')!r}"
		return [f"{answer}; the app speaks interface {INTERFACE} of the {NAME}"]
	allowed = {entry.get("company"): entry for entry in description.get("companies") or []}
	if company not in allowed:
		return [f"the connector does not allow company {company}"]
	entry = allowed[company]
	problems = []
	modes = {kind.get("kind"): kind.get("mode") for kind in entry.get("kinds") or []}
	for kind, name in sorted(kinds.items()):
		if kind not in modes:
			problems.append(f"{name}: company {company} offers no kind {kind!r} at the connector")
		elif kind == PACKAGE and modes[kind] == "mail":
			problems.append(f"{name}: the connector mails kind {kind!r}, and a package is never mailed")
		elif kind in unusable:
			problems.append(f"{name}: the folder of kind {kind!r} at the connector cannot take a file")
	return problems


def _problem(raw) -> str:
	if not isinstance(raw, Mapping):
		return ""
	details, code = str(raw.get("details") or ""), str(raw.get("code") or "")
	return f"{details} ({code})" if code else details


def _file(raw: Mapping) -> FileState:
	return FileState(
		name=str(raw.get("name", "")),
		sha256=str(raw.get("sha256", "")),
		state=str(raw.get("state", "")),
		reason=str(raw.get("reason") or raw.get("reply") or ""),
		code=str(raw.get("code") or raw.get("reply_code") or ""),
		removed_from_folder=raw.get("removed_from_folder") is True,
		last_problem=_problem(raw.get("last_problem")),
	)


def item_of(raw: Mapping, again: bool = False) -> Item:
	if not isinstance(raw, Mapping) or not re.fullmatch(r"[0-9a-f]{32}", str(raw.get("id", ""))):
		raise ConnectorError("the connector answered with no item")
	return Item(
		id=raw["id"],
		mode=str(raw.get("mode", "")),
		state=str(raw.get("state", "")),
		files=tuple(_file(file) for file in raw.get("files") or []),
		error=str(raw.get("error") or ""),
		again=again,
	)


Opener = Callable[[urllib.request.Request, float], tuple[int, bytes]]


class NoRedirect(urllib.request.HTTPRedirectHandler):
	"""Every redirect comes back as the answer it is, never followed."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		return None


def make_opener() -> urllib.request.OpenerDirector:
	"""An opener that goes straight to the address, whatever proxy the environment names, and follows no redirect."""
	return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


OPENER = make_opener()


def _read(stream) -> bytes:
	data = stream.read(MAX_ANSWER_BYTES + 1)
	if len(data) > MAX_ANSWER_BYTES:
		raise ConnectorError(f"the connector answered with more than {MAX_ANSWER_BYTES} bytes")
	return data


def urlopen(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
	"""The status and body of a request; an HTTP error and a redirect are answers too."""
	try:
		with OPENER.open(request, timeout=timeout) as response:
			return response.status, _read(response)
	except urllib.error.HTTPError as error:
		return error.code, _read(error)


class Connector:
	def __init__(self, base_url: str, token: str, opener: Opener = urlopen, timeout: float = TIMEOUT_SECONDS):
		parsed = urllib.parse.urlsplit(base_url or "")
		if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
			raise ConnectorError(
				"the address of the connector must be an http or https address without a query"
			)
		if "@" in parsed.netloc:
			raise ConnectorError(USERINFO)
		if not token:
			raise ConnectorError("the token of the connector is not set")
		self.base_url = base_url.rstrip("/")
		self._token = token
		self.opener = opener
		self.timeout = timeout

	def __repr__(self) -> str:
		return f"Connector({self.base_url!r})"

	def _call(
		self, method: str, path: str, body: bytes | None = None, headers: Mapping[str, str] | None = None
	) -> tuple[int, object]:
		request = urllib.request.Request(  # noqa: S310 -- the scheme is checked in __init__
			self.base_url + path,
			data=body,
			method=method,
			headers={
				"Authorization": f"Bearer {self._token}",
				"Accept": "application/json",
				**(headers or {}),
			},
		)
		try:
			status, raw = self.opener(request, self.timeout)
		except OSError as error:
			raise ConnectorError(
				f"the connector at {self.base_url} cannot be reached: {type(error).__name__}"
			) from None
		if len(raw) > MAX_ANSWER_BYTES:
			raise ConnectorError(
				f"the connector answered with more than {MAX_ANSWER_BYTES} bytes, larger than any answer"
			)
		if 300 <= status < 400:
			raise ConnectorError(
				f"the connector at {self.base_url} answered with a redirect ({status}); the connector never redirects, "
				"so it was not followed and nothing went to another address"
			)
		try:
			data = json.loads(raw.decode("utf-8")) if raw else {}
		except ValueError:
			raise ConnectorError(f"the connector answered {status} with no JSON") from None
		if status >= 400:
			data = data if isinstance(data, Mapping) else {}
			raise Refusal(status, str(data.get("error") or f"http_{status}"), str(data.get("message") or ""))
		return status, data

	def describe(self) -> dict:
		_, data = self._call("GET", "/v1")
		if not isinstance(data, dict):
			raise ConnectorError("the connector described itself with no object")
		return data

	def company(self, company: str) -> dict:
		if not COMPANY.fullmatch(company):
			raise ConnectorError("the company does not fit the connector's interface")
		_, data = self._call("GET", f"/v1/companies/{company}")
		if not isinstance(data, dict):
			raise ConnectorError("the connector described the company with no object")
		return data

	def place(self, company: str, kind: str, filename: str, content: bytes, key: str) -> Item:
		if not COMPANY.fullmatch(company) or not KEY.fullmatch(key):
			raise ConnectorError("the company or the idempotency key does not fit the connector's interface")
		query = urllib.parse.urlencode({"filename": filename})
		status, data = self._call(
			"POST",
			f"/v1/companies/{company}/items/{urllib.parse.quote(kind)}?{query}",
			content,
			{
				"Idempotency-Key": key,
				"Content-Type": "application/octet-stream",
				"Content-Length": str(len(content)),
			},
		)
		return item_of(data, again=status == 200)

	def item(self, company: str, item_id: str) -> Item:
		if not COMPANY.fullmatch(company) or not re.fullmatch(r"[0-9a-f]{32}", item_id):
			raise ConnectorError("the company or the item does not fit the connector's interface")
		_, data = self._call("GET", f"/v1/companies/{company}/items/{item_id}")
		return item_of(data)
