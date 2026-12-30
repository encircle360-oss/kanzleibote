"""A fake Kanzleibote Connector for the tests, built from its interface 1 (connector/openapi.yaml): `GET /v1`,
`POST /v1/companies/{company}/items/{kind}` with the idempotency key, and `GET /v1/companies/{company}/items/{id}`,
with the bearer token, the refusals and their codes as the description names them. It listens on loopback in a thread
of the test and keeps its items in memory; a test sets the state of an item as the connector would derive it, marks
a folder of a company as unusable, or lets every answer redirect to another address, which the real connector never
does.

	with FakeConnector(token, companies={"1001-1": {"package": "folder", "invoice-in": "mail"}}) as fake:
		Connector(fake.url, token).describe()
"""

import hashlib
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

KINDS = (
	"invoice-in",
	"invoice-out",
	"cash",
	"other",
	"bank-statement",
	"credit-note-in",
	"no-type",
	"package",
)
STATES = (
	"not_placed",
	"not_sent",
	"failed",
	"interrupted",
	"placing",
	"waiting",
	"sending",
	"gone",
	"uploaded",
	"accepted",
)
MAX_FILE_BYTES = 20 * 1024 * 1024


class FakeConnector:
	def __init__(self, token: str, companies: dict[str, dict[str, str]], interface: int = 1):
		self.token = token
		self.companies = companies
		self.interface = interface
		self.items: dict[str, dict] = {}
		self.keys: dict[tuple[str, str], tuple[str, str]] = {}
		self.requests: list[dict] = []
		self.refuse_next: tuple[int, str, str] | None = None
		self.redirect_to: str = ""
		self.unusable: dict[str, dict[str, str]] = {}
		self.lock = threading.Lock()
		fake = self

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *args):
				pass

			def answer(self, status: int, data: dict) -> None:
				body = json.dumps(data).encode()
				self.send_response(status)
				self.send_header("Content-Type", "application/json")
				self.send_header("Content-Length", str(len(body)))
				self.end_headers()
				self.wfile.write(body)

			def refuse(self, status: int, error: str, message: str) -> None:
				self.answer(status, {"error": error, "message": message})

			def authorized(self) -> bool:
				fake.requests.append(
					{"method": self.command, "path": self.path, "headers": dict(self.headers)}
				)
				if fake.redirect_to:
					self.send_response(302)
					self.send_header("Location", fake.redirect_to + self.path)
					self.send_header("Content-Length", "0")
					self.end_headers()
					return False
				if self.headers.get("Authorization") != f"Bearer {fake.token}":
					self.refuse(401, "unauthorized", "the bearer token is missing or wrong")
					return False
				return True

			def do_GET(self):
				if not self.authorized():
					return
				parts = urlsplit(self.path).path.strip("/").split("/")
				if parts == ["v1"]:
					return self.answer(200, fake.description())
				if len(parts) == 3 and parts[:2] == ["v1", "companies"]:
					if parts[2] not in fake.companies:
						return self.refuse(404, "unknown_company", "no such company")
					return self.answer(200, fake.company(parts[2]))
				if len(parts) == 5 and parts[:2] == ["v1", "companies"] and parts[3] == "items":
					item = fake.items.get(parts[4])
					if item is None or item["company"] != parts[2]:
						return self.refuse(404, "not_found", "no such item")
					return self.answer(200, item)
				return self.refuse(404, "not_found", "no such path")

			def do_POST(self):
				if not self.authorized():
					return
				url = urlsplit(self.path)
				parts = url.path.strip("/").split("/")
				if not (len(parts) == 5 and parts[:2] == ["v1", "companies"] and parts[3] == "items"):
					return self.refuse(404, "not_found", "no such path")
				company, kind = parts[2], unquote(parts[4])
				if "Content-Length" not in self.headers:
					return self.refuse(411, "length_required", "a body needs its length")
				body = self.rfile.read(int(self.headers["Content-Length"]))
				with fake.lock:
					if fake.refuse_next:
						status, error, message = fake.refuse_next
						fake.refuse_next = None
						return self.refuse(status, error, message)
					return self.place(company, kind, parse_qs(url.query).get("filename", [""])[0], body)

			def place(self, company: str, kind: str, filename: str, body: bytes):
				key = self.headers.get("Idempotency-Key") or ""
				if not key:
					return self.refuse(
						400, "idempotency_key_required", "the header Idempotency-Key is required"
					)
				if company not in fake.companies:
					return self.refuse(404, "unknown_company", f"company {company} is unknown")
				modes = fake.companies[company]
				if kind not in modes:
					return self.refuse(404, "kind_not_offered", f"company {company} offers no kind {kind}")
				if not filename or "/" in filename or len(filename) > 180:
					return self.refuse(400, "bad_filename", "the file name is not usable")
				if len(body) > MAX_FILE_BYTES:
					return self.refuse(413, "too_large", "the file is too large")
				sha256 = hashlib.sha256(body).hexdigest()
				request = (kind, filename, sha256)
				known = fake.keys.get((company, key))
				if known and fake.items[known[0]]["state"] == "not_placed":
					# A key whose item was never placed is free again: the same call makes a new item.
					known = None
				if known:
					if known[1] != json.dumps(request):
						return self.refuse(409, "idempotency_conflict", "the key came with another request")
					return self.answer(200, fake.items[known[0]])
				mode = modes[kind]
				item = {
					"id": uuid.uuid4().hex,
					"company": company,
					"kind": kind,
					"mode": mode,
					"created_at": "2026-12-30T12:00:00Z",
					"state": "waiting" if mode == "folder" else "sending",
					"files": [
						{
							"name": filename,
							"size": len(body),
							"sha256": sha256,
							"state": "waiting" if mode == "folder" else "sending",
						}
					],
				}
				fake.items[item["id"]] = item
				fake.keys[(company, key)] = (item["id"], json.dumps(request))
				return self.answer(201, item)

		self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.server.server_port}"
		self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

	def description(self) -> dict:
		return {
			"name": "Kanzleibote Connector",
			"version": "0.1.0",
			"interface": self.interface,
			"modes": sorted({mode for modes in self.companies.values() for mode in modes.values()}),
			"states": list(STATES),
			"limits": {"max_file_bytes": MAX_FILE_BYTES, "max_zip_entries": 1000, "max_filename_length": 180},
			"kinds": [{"kind": kind, "accepts": ["pdf"], "zip": "unpacked"} for kind in KINDS],
			"companies": [
				{
					"company": company,
					"folders_usable": not self.unusable.get(company),
					"kinds": [{"kind": kind, "mode": mode} for kind, mode in sorted(modes.items())],
				}
				for company, modes in sorted(self.companies.items())
			],
		}

	def company(self, company: str) -> dict:
		modes = self.companies[company]
		return {
			"company": company,
			"allowed": True,
			"site": "main",
			"kinds": [{"kind": kind, "mode": mode, "folder": kind} for kind, mode in sorted(modes.items())],
			"unusable_folders": self.unusable.get(company, {}),
			"unknown_folders": [],
		}

	def settle(self, item_id: str, state: str, reason: str = "", code: str = "", **extra) -> None:
		"""The state the connector derives for the item, as a test wants it."""
		item = self.items[item_id]
		item["state"] = state
		for file in item["files"]:
			file["state"] = state
			if reason:
				file["reason"] = reason
			if code:
				file["code"] = code
			file.update(extra)

	def __enter__(self) -> FakeConnector:
		self.thread.start()
		return self

	def __exit__(self, *exc) -> None:
		self.server.shutdown()
		self.server.server_close()
