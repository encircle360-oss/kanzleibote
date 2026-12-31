"""Issue each document's id once, keep it across hand-overs, and remember every voucher handed over.

The vendor's document store accepts a document id only once: a document whose id it already knows is skipped on
import, the rest of the package is processed (schema of document.xml, attribute document/@guid). Issuing a new id for
the same document would therefore upload a duplicate, and reusing an id for changed content would never arrive. The
state of the document ids prevents both: one state per data set (adviser and client number), and a test period keeps
its ids in a state of its own. It also records the vouchers handed over without a document id, so that a caller can
tell later which vouchers the tax office already has.

A voucher is keyed by its `source` where the input gives one (a stable identity in the producing system, such as the
voucher type and name), else by `<kind>|<number>`. The state is written before any file of a hand-over is written,
with the ids of the run marked as pending, and confirmed after the files are written; `StateFile` holds an exclusive
lock from loading the state to confirming it, so that two builds of one data set never issue two ids for one voucher.
"""

import contextlib
import copy
import json
import os
import time
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kanzleibote_format.document_files import digest
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period, Voucher

STATE_FORMAT = "kanzleibote-document-ids/2"
# A state of this format is read and written back in the current one.
PREVIOUS_FORMAT = "kanzleibote-document-ids/1"
STATE_DIR_ENV = "KANZLEIBOTE_STATE_DIR"
SOURCE_PREFIX = "source:"
DEFAULT_LOCK_SECONDS = 30.0


class StateBusy(Exception):
	"""Another build holds the lock of the same state."""


def state_file_name(client: str, purpose: str) -> str:
	"""The usual file name of a state: one per data set, and a test period's state never shares a file with real
	ids."""
	stem = "document-ids-" + client.replace("/", "-")
	return f"{stem}.test.json" if purpose == "test" else f"{stem}.json"


def state_dir() -> Path:
	"""Where the states are kept by default: $KANZLEIBOTE_STATE_DIR, else the user's data folder
	($XDG_DATA_HOME or ~/.local/share) under kanzleibote. A state is data, not a cache, and it lives outside every
	folder a hand-over is written into, so that writing, cleaning or delivering that folder never touches it."""
	configured = os.environ.get(STATE_DIR_ENV)
	if configured:
		return Path(configured)
	data_home = os.environ.get("XDG_DATA_HOME")
	return (Path(data_home) if data_home else Path.home() / ".local" / "share") / "kanzleibote"


def default_state_path(client: str, purpose: str) -> Path:
	return state_dir() / state_file_name(client, purpose)


def is_state(path: Path) -> bool:
	"""Whether a file is a state of document ids of any format version."""
	try:
		data = json.loads(Path(path).read_text(encoding="utf-8"))
	except OSError, ValueError:
		return False
	return isinstance(data, Mapping) and str(data.get("format", "")).startswith("kanzleibote-document-ids/")


def _migrated(data: Mapping) -> dict:
	"""A state of the previous format in the current one: the same entries under `vouchers`, keyed as before."""
	return {**data, "format": STATE_FORMAT, "vouchers": copy.deepcopy(dict(data.get("documents", {})))}


@dataclass
class DocumentIds:
	client: str
	purpose: str
	vouchers: dict[str, dict] = field(default_factory=dict)
	warnings: list[str] = field(default_factory=list)
	# The keys whose files this run writes; only they are confirmed.
	written: set[str] = field(default_factory=set)

	@classmethod
	def from_state(cls, data: Mapping | None, client: str, purpose: str, where: str = "state") -> DocumentIds:
		"""The ids of a state as a mapping (None for a data set without ids yet), refused when it is of another
		format, another data set or another purpose. A state of the previous format is read as the current one."""
		if data is None:
			return cls(client, purpose)
		if isinstance(data, Mapping) and data.get("format") == PREVIOUS_FORMAT:
			data = _migrated(data)
		if not isinstance(data, Mapping) or data.get("format") != STATE_FORMAT:
			raise HandoverRefused(
				[f"{where}: not a state of document ids of format {STATE_FORMAT!r} or {PREVIOUS_FORMAT!r}"]
			)
		if data.get("client") != client:
			raise HandoverRefused([f"{where}: belongs to client {data.get('client')!r}, not {client!r}"])
		found = data.get("purpose", "real")
		if found != purpose:
			raise HandoverRefused(
				[
					f"{where}: holds document ids of {found!r} periods; this period is {purpose!r}. Test and real "
					"document ids are kept in separate state files."
				]
			)
		return cls(client, purpose, copy.deepcopy(dict(data.get("vouchers", {}))))

	def to_state(self) -> dict:
		return {
			"format": STATE_FORMAT,
			"client": self.client,
			"purpose": self.purpose,
			"vouchers": dict(sorted(self.vouchers.items())),
		}

	@staticmethod
	def key(voucher: Voucher) -> str:
		if voucher.source:
			return SOURCE_PREFIX + voucher.source
		return f"{voucher.kind}|{voucher.number}"

	def confirmed(self) -> DocumentIds:
		"""The same state with the ids of this run confirmed: their files were written. A pending id of an earlier
		run that did not finish, for another period, stays pending."""
		vouchers = copy.deepcopy(self.vouchers)
		for key in self.written:
			vouchers[key].pop("pending", None)
		return DocumentIds(self.client, self.purpose, vouchers)

	def _entry(self, voucher: Voucher, digests: list[str], problems: list[str]) -> tuple[str, dict | None]:
		"""The key of a voucher and its entry. An entry kept under `<kind>|<number>` before the voucher carried a
		source moves to the source's key only when its files are the voucher's; otherwise the voucher is refused,
		whatever the kind, and --reissue-changed does not change that. No other voucher of the period can map to the
		same `<kind>|<number>`, since the input refuses a kind and number twice."""
		key = self.key(voucher)
		if key in self.vouchers or not voucher.source:
			return key, self.vouchers.get(key)
		legacy = f"{voucher.kind}|{voucher.number}"
		entry = self.vouchers.get(legacy)
		if entry is None:
			return key, None
		if entry.get("sha256") != digests and not voucher.links_held_document:
			problems.append(
				f"voucher {voucher.id} ({voucher.number}): the state holds an entry {legacy!r} from before vouchers "
				"carried a source, and its files differ from the entry's, so it is not taken over and no id is issued. Compare the entry "
				f"with the voucher and move it by hand to the key {key!r} of the voucher it belongs to; "
				"--reissue-changed does not apply here."
			)
			return key, None
		self.vouchers[key] = self.vouchers.pop(legacy)
		return key, self.vouchers[key]

	def assign(
		self, period: Period, now: datetime, reissue_changed: bool, issue_ids: bool = True
	) -> tuple[dict[str, str], DocumentIds]:
		"""Voucher id -> document id for every voucher with a document image, and the state with the ids issued and
		every voucher of the period recorded; this state stays as it is. Without issue_ids (the new store version) no
		id is issued and the vouchers are recorded without one."""
		issued = DocumentIds(self.client, self.purpose, copy.deepcopy(self.vouchers))
		problems: list[str] = []
		known = {entry["guid"] for entry in issued.vouchers.values() if entry.get("guid")}
		known |= {old for entry in issued.vouchers.values() for old in entry.get("superseded", [])}
		stamp = now.isoformat(timespec="seconds")
		result: dict[str, str] = {}
		for voucher in period.vouchers:
			where = f"voucher {voucher.id} ({voucher.number})"
			digests = [digest(path) for path in voucher.files]
			before = len(problems)
			key, entry = issued._entry(voucher, digests, problems)
			if len(problems) > before:
				continue
			if voucher.links_held_document:
				if entry is None:
					what = "reverses a voucher" if voucher.reversal else "goes out again as a voucher"
					problems.append(
						f"{where}: {what} the state of document ids does not hold, so the document of its "
						"rows is unknown. Give the state of the data set the voucher was handed over in."
					)
				elif entry.get("guid") and issue_ids:
					result[voucher.id] = entry["guid"]
				continue
			issued.written.add(key)
			if entry is not None and entry.get("pending"):
				issued.warnings.append(
					f"{where}: its entry was written by a build that did not confirm its files; the same id is used "
					"again. Check whether that build's files reached the tax office."
				)
			if not voucher.files or not issue_ids:
				if entry is None:
					issued.vouchers[key] = {
						"guid": None,
						"sha256": digests,
						"issued": stamp,
						"period": period.label,
						"pending": True,
					}
				continue
			if entry is None or not entry.get("guid"):
				if entry is not None:
					issued.warnings.append(
						f"{where}: was handed over without a document id in period {entry.get('period')}; its "
						"document gets an id now, but the booking rows the tax office already imported carry no link "
						"to it"
					)
				document_id = _new_id(known)
				issued.vouchers[key] = {
					"guid": document_id,
					"sha256": digests,
					"issued": stamp,
					"period": (entry or {}).get("period", period.label),
					"pending": True,
				}
			elif entry["sha256"] != digests:
				if not reissue_changed:
					problems.append(
						f"{where}: its files changed since document id {entry['guid']} was issued. The document store "
						"skips a document whose id it already knows, so the new content would never arrive. Reissue "
						"the changed documents to issue a new id (the old document stays in the document store and "
						"must be dealt with there), or restore the original files."
					)
					continue
				document_id = _new_id(known)
				entry["superseded"] = [*entry.get("superseded", []), entry["guid"]]
				entry.update(guid=document_id, sha256=digests, issued=stamp, pending=True)
			else:
				document_id = entry["guid"]
			known.add(document_id)
			result[voucher.id] = document_id
		if problems:
			raise HandoverRefused(problems)
		return result, issued


def load_file(path: Path, client: str, purpose: str) -> DocumentIds:
	"""The state kept in a JSON file; a missing file is a data set without ids yet."""
	path = Path(path)
	if not path.exists():
		return DocumentIds(client, purpose)
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError) as exc:
		raise HandoverRefused([f"{path}: cannot read the state of document ids: {exc}"]) from exc
	return DocumentIds.from_state(data, client, purpose, where=str(path))


def save_file(ids: DocumentIds, path: Path) -> None:
	"""Write the state atomically and durably: a reader sees the old state or the new one, never a part."""
	path = Path(path)
	path.parent.mkdir(parents=True, exist_ok=True)
	temporary = path.with_suffix(path.suffix + ".tmp")
	with open(temporary, "w", encoding="utf-8") as file:
		file.write(json.dumps(ids.to_state(), indent=2, ensure_ascii=False) + "\n")
		file.flush()
		os.fsync(file.fileno())
	os.replace(temporary, path)


def _try_lock(descriptor: int) -> bool:
	"""An exclusive lock on an open file without waiting; the system releases it when the process ends."""
	try:
		import fcntl
	except ImportError:
		import msvcrt

		try:
			msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
		except OSError:
			return False
		return True
	try:
		fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
	except BlockingIOError:
		return False
	return True


@contextlib.contextmanager
def locked(path: Path, wait_seconds: float = DEFAULT_LOCK_SECONDS) -> Iterator[None]:
	"""Hold the lock file next to the state (`<state>.lock`) for the block; StateBusy when another build holds it
	longer than wait_seconds."""
	lock = Path(path).with_name(Path(path).name + ".lock")
	lock.parent.mkdir(parents=True, exist_ok=True)
	descriptor = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
	try:
		deadline = time.monotonic() + wait_seconds
		while not _try_lock(descriptor):
			if time.monotonic() >= deadline:
				raise StateBusy(
					f"{path}: another build of the same data set holds {lock}; try again when it has finished"
				)
			time.sleep(0.1)
		yield
	finally:
		os.close(descriptor)


def _new_id(known: set[str]) -> str:
	while True:
		document_id = str(uuid.uuid4()).upper()
		if document_id not in known:
			return document_id
