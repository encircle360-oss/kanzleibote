"""Issue each document's id once and keep it across hand-overs.

The vendor's document store accepts a document id only once: a document whose id it already knows is skipped on
import, the rest of the package is processed (schema of document.xml, attribute document/@guid). Issuing a new id for
the same document would therefore upload a duplicate, and reusing an id for changed content would never arrive. The
state of the document ids prevents both: one state per data set (adviser and client number), and a test period keeps
its ids in a state of its own.
"""

import copy
import json
import os
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kanzleibote_format.document_files import digest
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period, Voucher

STATE_FORMAT = "kanzleibote-document-ids/1"


def state_file_name(purpose: str) -> str:
	"""The usual file name of a state; a test period's state never shares a file with real ids."""
	return "document-ids.test.json" if purpose == "test" else "document-ids.json"


@dataclass
class DocumentIds:
	client: str
	purpose: str
	documents: dict[str, dict] = field(default_factory=dict)

	@classmethod
	def from_state(cls, data: Mapping | None, client: str, purpose: str, where: str = "state") -> DocumentIds:
		"""The ids of a state as a mapping (None for a data set without ids yet), refused when it is of another
		format, another data set or another purpose."""
		if data is None:
			return cls(client, purpose)
		if not isinstance(data, Mapping) or data.get("format") != STATE_FORMAT:
			raise HandoverRefused([f"{where}: not a state of document ids of format {STATE_FORMAT!r}"])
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
		return cls(client, purpose, copy.deepcopy(dict(data.get("documents", {}))))

	def to_state(self) -> dict:
		return {
			"format": STATE_FORMAT,
			"client": self.client,
			"purpose": self.purpose,
			"documents": dict(sorted(self.documents.items())),
		}

	@staticmethod
	def key(voucher: Voucher) -> str:
		return f"{voucher.kind}|{voucher.number}"

	def assign(
		self, period: Period, now: datetime, reissue_changed: bool
	) -> tuple[dict[str, str], DocumentIds]:
		"""Voucher id -> document id for every voucher with a document image, and the state with the ids issued; this
		state stays as it is."""
		issued = DocumentIds(self.client, self.purpose, copy.deepcopy(self.documents))
		problems: list[str] = []
		known = {entry["guid"] for entry in issued.documents.values()}
		known |= {old for entry in issued.documents.values() for old in entry.get("superseded", [])}
		result: dict[str, str] = {}
		for voucher in period.vouchers:
			if not voucher.files:
				continue
			digests = [digest(path) for path in voucher.files]
			key = self.key(voucher)
			entry = issued.documents.get(key)
			if entry is None:
				document_id = _new_id(known)
				issued.documents[key] = {
					"guid": document_id,
					"sha256": digests,
					"issued": now.isoformat(timespec="seconds"),
				}
			elif entry["sha256"] != digests:
				if not reissue_changed:
					problems.append(
						f"voucher {voucher.id} ({voucher.number}): its files changed since document id {entry['guid']} "
						"was issued. The document store skips a document whose id it already knows, so the new content "
						"would never arrive. Reissue the changed documents to issue a new id (the old document stays in "
						"the document store and must be dealt with there), or restore the original files."
					)
					continue
				document_id = _new_id(known)
				entry["superseded"] = [*entry.get("superseded", []), entry["guid"]]
				entry.update(guid=document_id, sha256=digests, issued=now.isoformat(timespec="seconds"))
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
	"""Write the state atomically: a reader sees the old state or the new one, never a part."""
	path = Path(path)
	path.parent.mkdir(parents=True, exist_ok=True)
	temporary = path.with_suffix(path.suffix + ".tmp")
	temporary.write_text(json.dumps(ids.to_state(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
	os.replace(temporary, path)


def _new_id(known: set[str]) -> str:
	while True:
		document_id = str(uuid.uuid4()).upper()
		if document_id not in known:
			return document_id
