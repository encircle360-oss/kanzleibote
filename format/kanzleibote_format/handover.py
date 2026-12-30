"""A hand-over built from its parts, and written into a folder.

`build_package` builds the booking batch, the document package and the state of the document ids; `build_plain`
lists the document images alone. Both check everything first and write nothing: the result holds the files, and the
caller keeps the new state of the document ids only after the files were written or carried on. `write` puts the files
of a hand-over into a folder, each atomically.
"""

import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from kanzleibote_format import accounting, batch, document_files, document_package, plain_files, schema
from kanzleibote_format.document_ids import DocumentIds
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period

PACKAGE = "package"
PLAIN = "plain"
NEW_STORE_REFUSAL = (
	"company.store_version is 'new': the new version of the vendor's document store (DATEV Belege online) does not "
	"accept the XML interface through the upload program (help document 1027787 lists it among the restrictions "
	"expected to be lifted from Q4/2027; an upload is refused with #DCO01301), and a batch with document links has "
	"nothing to link to there. No package or batch was built. Build a plain hand-over: the document files alone are "
	"accepted by both versions."
)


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
) -> Handover:
	"""The batch, the package parts and the new state of the document ids; refused for the new store version."""
	if period.company.store_version == "new":
		raise HandoverRefused([NEW_STORE_REFUSAL])
	created_at = created_at or now()
	accounting.check(period)
	document_files.check(period, extended_types)
	ids = document_ids if document_ids is not None else DocumentIds(period.company.client, period.purpose)
	if (ids.client, ids.purpose) != (period.company.client, period.purpose):
		DocumentIds.from_state(ids.to_state(), period.company.client, period.purpose)
	assigned, issued = ids.assign(period, created_at, reissue_changed)

	warnings = list(period.warnings)
	documents = document_package.collect(period, assigned)
	files: list[HandoverFile] = []
	if documents:
		parts = document_package.split(documents, max_package_bytes)
		xmls = [document_package.document_xml(period, part, created_at, warnings) for part in parts]
		_check_schema(xmls, warnings)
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


def _check_schema(xmls: list[bytes], warnings: list[str]) -> None:
	reason = schema.unavailable_reason()
	if reason:
		warnings.append(f"document.xml was not checked against the vendor's schema: {reason}")
		return
	found = [problem for xml in xmls for problem in schema.problems(xml)]
	if found:
		raise HandoverRefused(found)


def build_plain(period: Period, extended_types: bool = False) -> Handover:
	"""The document images alone, after the checks of the files; no batch, no document ids."""
	document_files.check(period, extended_types)
	files = tuple(HandoverFile(name, source=path) for name, path in plain_files.collect(period))
	return Handover(period.label, PLAIN, files, None, list(period.warnings), len(files), 0)


def write(handover: Handover, directory: Path) -> list[Path]:
	"""Write the files into directory, each atomically. A package hand-over removes the package parts of an earlier
	build of the same period that this one no longer has; a plain hand-over owns its folder and removes every other
	file in it."""
	directory = Path(directory)
	directory.mkdir(parents=True, exist_ok=True)
	names = set(handover.names())
	if handover.kind == PACKAGE:
		stale = [path for path in directory.glob(f"package-{handover.label}*.zip") if path.name not in names]
	else:
		stale = [path for path in directory.iterdir() if path.is_file() and path.name not in names]
	for path in stale:
		path.unlink()
	written = []
	for file in handover.files:
		target = directory / file.name
		temporary = target.with_name(target.name + ".tmp")
		if file.source is not None:
			shutil.copyfile(file.source, temporary)
		else:
			temporary.write_bytes(file.data())
		os.replace(temporary, target)
		written.append(target)
	return written
