"""A hand-over built from its parts, and written into a folder.

`build_package` builds the booking batch, the document package and the new state of the document ids, or for a data
set on the new store version the batch without document links and the plain files; `build_plain` lists the document
images alone. Both check everything first and write nothing: the result holds the files and the warnings. The caller
saves the new state of the document ids before the files leave the build (an id that is issued and never used does no
harm, an id that is used and forgotten does), and confirms it once they are written. `write` puts the files of a
hand-over into a folder, all of them or none.
"""

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kanzleibote_format import accounting, batch, document_files, document_package, plain_files, schema
from kanzleibote_format.document_ids import DocumentIds
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period

PACKAGE = "package"
PLAIN = "plain"
NEW_STORE_NOTE = (
	"company.store_version is 'new': the new version of the vendor's document store does not take the document "
	"package through the upload program yet (help document 1027787 expects it from Q4/2027; an upload is refused "
	"with #DCO01301). The batch carries no document links and no document ids were issued. Each document file is "
	"named by its invoice number, by which a person can search for it in the store; it is not linked to its booking."
)
# The list of the files each write put into a folder, by period, so that the next write of the same period removes
# only what the earlier one wrote.
MANIFEST = ".kanzleibote-files.json"
MANIFEST_FORMAT = "kanzleibote-files/1"


@dataclass(frozen=True)
class HandoverFile:
	"""One file of a hand-over: built content, or a document image named by its path."""

	name: str
	content: bytes | None = None
	source: Path | None = None

	def data(self) -> bytes:
		return self.content if self.content is not None else Path(self.source).read_bytes()


@dataclass
class Handover:
	label: str
	kind: str
	files: tuple[HandoverFile, ...]
	document_ids: DocumentIds | None
	warnings: list[str] = field(default_factory=list)
	documents: int = 0
	bookings: int = 0

	def names(self) -> list[str]:
		return [file.name for file in self.files]


def now() -> datetime:
	moment = datetime.now()
	return moment.replace(microsecond=moment.microsecond // 1000 * 1000)


def build_package(
	period: Period,
	document_ids: DocumentIds | None = None,
	created_at: datetime | None = None,
	max_package_bytes: int = document_package.DEFAULT_PACKAGE_BYTES,
	extended_types: bool = False,
	reissue_changed: bool = False,
	require_schema: bool = False,
) -> Handover:
	"""The batch, the package parts and the new state of the document ids. For a data set on the new store version
	the batch without document links next to the plain files; the state then records the vouchers without ids. With
	require_schema a hand-over whose document.xml cannot be checked against the vendor's schema is refused instead of
	built with a warning."""
	created_at = created_at or now()
	accounting.check(period)
	document_files.check(period, extended_types)
	ids = document_ids if document_ids is not None else DocumentIds(period.company.client, period.purpose)
	if (ids.client, ids.purpose) != (period.company.client, period.purpose):
		DocumentIds.from_state(ids.to_state(), period.company.client, period.purpose)
	linked = period.company.store_version != "new"
	assigned, issued = ids.assign(period, created_at, reissue_changed, issue_ids=linked)
	warnings = [*period.warnings, *issued.warnings]
	issued.warnings = []
	if not linked:
		return _unlinked(period, created_at, issued, warnings)

	documents = document_package.collect(period, assigned)
	files: list[HandoverFile] = []
	if documents:
		parts = document_package.split(documents, max_package_bytes)
		xmls = [document_package.document_xml(period, part, created_at, warnings) for part in parts]
		_check_schema(xmls, warnings, require_schema)
		names = document_package.package_names(period.label, len(parts))
		files += [
			HandoverFile(name, document_package.zip_bytes(xml, part, created_at))
			for name, xml, part in zip(names, xmls, parts, strict=True)
		]
	content, batch_warnings = batch.build(period, assigned, created_at)
	warnings += batch_warnings
	files.append(HandoverFile(batch.file_name(period.label), content))
	return Handover(
		period.label, PACKAGE, tuple(files), issued, warnings, len(documents), len(period.bookings)
	)


def _check_schema(xmls: list[bytes], warnings: list[str], require_schema: bool) -> None:
	reason = schema.unavailable_reason()
	if reason:
		if require_schema:
			raise HandoverRefused(
				[
					f"document.xml cannot be checked against the vendor's schema, which this build requires: {reason}"
				]
			)
		warnings.append(f"document.xml was not checked against the vendor's schema: {reason}")
		return
	found = [problem for xml in xmls for problem in schema.problems(xml)]
	if found:
		raise HandoverRefused(found)


def _unlinked(period: Period, created_at: datetime, issued: DocumentIds, warnings: list[str]) -> Handover:
	content, batch_warnings = batch.build(period, {}, created_at)
	files = [HandoverFile(name, source=path) for name, path in plain_files.collect(period)]
	files.append(HandoverFile(batch.file_name(period.label), content))
	documents = sum(1 for voucher in period.vouchers if voucher.files)
	warnings = [*warnings, NEW_STORE_NOTE, *batch_warnings]
	return Handover(period.label, PLAIN, tuple(files), issued, warnings, documents, len(period.bookings))


def build_plain(period: Period, extended_types: bool = False) -> Handover:
	"""The document images alone, after the checks of the files; no batch, no document ids."""
	document_files.check(period, extended_types)
	files = tuple(HandoverFile(name, source=path) for name, path in plain_files.collect(period))
	documents = sum(1 for voucher in period.vouchers if voucher.files)
	return Handover(period.label, PLAIN, files, None, list(period.warnings), documents, 0)


def _package_part(label: str, name: str) -> bool:
	return re.fullmatch(rf"package-{re.escape(label)}(-part\d{{2}})?\.zip", name) is not None


def _read_manifest(directory: Path) -> dict[str, list[str]]:
	try:
		data = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
	except OSError, ValueError:
		return {}
	if not isinstance(data, dict) or data.get("format") != MANIFEST_FORMAT:
		return {}
	return {label: list(names) for label, names in (data.get("periods") or {}).items()}


def write(handover: Handover, directory: Path) -> list[Path]:
	"""Write the files into directory, all of them or none: they are written into a hidden folder beside them first
	and moved into place once every one is there. A write removes only files that an earlier write of the same period
	put into the folder (listed in .kanzleibote-files.json) and that this one no longer has; without that list, only
	package parts of the same period, by their exact names. Nothing else in the folder is touched."""
	directory = Path(directory)
	directory.mkdir(parents=True, exist_ok=True)
	names = handover.names()
	manifest = _read_manifest(directory)
	if handover.label in manifest:
		earlier = manifest[handover.label]
	else:
		earlier = [path.name for path in directory.iterdir() if _package_part(handover.label, path.name)]
	stale = [directory / name for name in earlier if name not in names and "/" not in name]
	staging = Path(tempfile.mkdtemp(prefix=".kanzleibote-", dir=directory))
	try:
		for file in handover.files:
			if file.source is not None:
				shutil.copyfile(file.source, staging / file.name)
			else:
				(staging / file.name).write_bytes(file.data())
		manifest[handover.label] = names
		(staging / MANIFEST).write_text(
			json.dumps({"format": MANIFEST_FORMAT, "periods": dict(sorted(manifest.items()))}, indent=2)
			+ "\n",
			encoding="utf-8",
		)
		written = []
		for name in names:
			os.replace(staging / name, directory / name)
			written.append(directory / name)
		os.replace(staging / MANIFEST, directory / MANIFEST)
	finally:
		shutil.rmtree(staging, ignore_errors=True)
	for path in stale:
		path.unlink(missing_ok=True)
	return written
