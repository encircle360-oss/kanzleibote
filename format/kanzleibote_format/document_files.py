"""The document images of a hand-over, checked against the limits of the upload: file types, sizes, count per
document (docs/en/handover.md, "Limits")."""

import hashlib
from pathlib import Path

from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period

MAX_FILES_PER_DOCUMENT = 50  # schema of document.xml: document/extension maxOccurs
MAX_FILE_BYTES = 20 * 1000 * 1000  # 20 MB per file, in decimal megabytes to stay on the safe side
# Valid for every version of the document store (help document 1071558).
STRICT_TYPES = frozenset({"pdf", "gif", "jpg", "jpeg", "tif", "tiff", "png", "xml"})
# Accepted by the previous version of the document store only.
EXTENDED_TYPES = STRICT_TYPES | {
	"bmp",
	"csv",
	"doc",
	"docx",
	"odt",
	"ods",
	"pkcs7",
	"rtf",
	"txt",
	"xls",
	"xlsx",
}


def extension(path: Path) -> str:
	return path.suffix.lower().lstrip(".")


def digest(path: Path) -> str:
	sha = hashlib.sha256()
	with open(path, "rb") as file:
		for chunk in iter(lambda: file.read(1 << 20), b""):
			sha.update(chunk)
	return sha.hexdigest()


def check(period: Period, extended_types: bool = False) -> None:
	"""Refuse missing, empty, too large or mistyped files and documents with too many files."""
	allowed = EXTENDED_TYPES if extended_types else STRICT_TYPES
	problems: list[str] = []
	for voucher in period.vouchers:
		where = f"voucher {voucher.id} ({voucher.number})"
		if len(voucher.files) > MAX_FILES_PER_DOCUMENT:
			problems.append(
				f"{where}: {len(voucher.files)} files, at most {MAX_FILES_PER_DOCUMENT} per document"
			)
		for path in voucher.files:
			kind = extension(path)
			if not path.is_file():
				problems.append(f"{where}: file not found: {path}")
				continue
			if kind not in allowed:
				problems.append(
					f"{where}: file type '.{kind}' of {path.name} is not allowed (allowed: {', '.join(sorted(allowed))})"
				)
				continue
			size = path.stat().st_size
			if size == 0:
				problems.append(f"{where}: file {path.name} is empty")
			if size > MAX_FILE_BYTES:
				problems.append(f"{where}: file {path.name} has {size} bytes, the limit is 20 MB per file")
			if kind == "pdf":
				with open(path, "rb") as file:
					if file.read(5) != b"%PDF-":
						problems.append(f"{where}: file {path.name} has the extension .pdf but is not a PDF")
	if problems:
		raise HandoverRefused(problems)
