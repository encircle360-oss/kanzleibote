"""The optional check of document.xml against the vendor's published schema.

The vendor's terms reserve the distribution of the contents of its developer portal, so the schema files are never
part of this package or its repository. `fetch` downloads the vendor's ZIP of schema files from the developer portal,
checks its pinned SHA-256 and extracts only the two files the check needs into a local cache: the folder named by
$KANZLEIBOTE_XSD_DIR, else ~/.cache/kanzleibote/xsd. The check runs only when the schema is in that cache and lxml is
installed; the rules written from the public documentation (document_package.py) are checked always.
"""

import hashlib
import importlib
import io
import os
import urllib.request
import zipfile
from pathlib import Path

# Linked from https://developer.datev.de/de/file-formats/details/datev-xml-interface-online/xsd-files
URL = "https://developer.datev.de/assets/XSD_3c866dbe96.zip"
SHA256 = "0b25a3e512a262c93142d977b88bc04d1169e1495ebf72069cb074d6c4c42cb0"
DOCUMENT_SCHEMA = "Document_v060.xsd"
NEEDED = (DOCUMENT_SCHEMA, "Document_types_v060.xsd")
DIRECTORY_ENV = "KANZLEIBOTE_XSD_DIR"
USER_AGENT = "kanzleibote-format"


class SchemaUnavailable(Exception):
	"""The schema could not be fetched or is not in the cache."""


class SchemaUnreachable(SchemaUnavailable):
	"""The address could not be read at all, an outage rather than a changed schema."""


def cache_dir() -> Path:
	configured = os.environ.get(DIRECTORY_ENV)
	return Path(configured) if configured else Path.home() / ".cache" / "kanzleibote" / "xsd"


def fetch(url: str = URL, expected_sha256: str | None = SHA256, target: Path | None = None) -> list[Path]:
	"""Download the ZIP, check its SHA-256 and extract the needed files into target (default: the cache)."""
	target = Path(target) if target is not None else cache_dir()
	if not url.startswith(("https://", "file://")):
		raise SchemaUnavailable(f"{url}: only https and file addresses are fetched")
	request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- checked above
	try:
		with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 -- checked above
			data = response.read()
	except OSError as exc:
		raise SchemaUnreachable(f"{url}: cannot be fetched: {exc}") from exc
	found = hashlib.sha256(data).hexdigest()
	if expected_sha256 and found != expected_sha256:
		raise SchemaUnavailable(
			f"SHA-256 mismatch: got {found}, expected {expected_sha256}. The vendor may have published a new "
			"version; check the developer portal and pass the new address and SHA-256."
		)
	try:
		archive = zipfile.ZipFile(io.BytesIO(data))
	except zipfile.BadZipFile as exc:
		raise SchemaUnavailable(f"{url}: is no ZIP file") from exc
	with archive:
		members = {Path(name).name: name for name in archive.namelist()}
		missing = [name for name in NEEDED if name not in members]
		if missing:
			raise SchemaUnavailable(f"{', '.join(missing)} missing in {url}")
		target.mkdir(parents=True, exist_ok=True)
		written = []
		for name in NEEDED:
			(target / name).write_bytes(archive.read(members[name]))
			written.append(target / name)
	(target / "SOURCE.txt").write_text(f"Fetched from {url}\nSHA-256 of the ZIP: {found}\n", encoding="utf-8")
	return written


def _etree():
	try:
		return importlib.import_module("lxml.etree")
	except ImportError:
		return None


def unavailable_reason(directory: Path | None = None) -> str | None:
	"""Why the schema check cannot run, or None when it can."""
	directory = Path(directory) if directory is not None else cache_dir()
	if _etree() is None:
		return "lxml is not installed"
	if not (directory / DOCUMENT_SCHEMA).is_file():
		return f"{DOCUMENT_SCHEMA} is not in {directory}; fetch it with scripts/fetch_schemas.py"
	return None


_SCHEMAS: dict[Path, object] = {}


def problems(data: bytes, directory: Path | None = None) -> list[str]:
	"""What the vendor's schema finds wrong with a document.xml; SchemaUnavailable when the check cannot run."""
	directory = Path(directory) if directory is not None else cache_dir()
	reason = unavailable_reason(directory)
	if reason:
		raise SchemaUnavailable(reason)
	etree = _etree()
	path = (directory / DOCUMENT_SCHEMA).resolve()
	if path not in _SCHEMAS:
		_SCHEMAS[path] = etree.XMLSchema(etree.parse(str(path)))
	schema = _SCHEMAS[path]
	parser = etree.XMLParser(resolve_entities=False, no_network=True)
	document = etree.fromstring(data, parser)
	if schema.validate(document):
		return []
	return [
		f"document.xml fails the vendor's schema: {error.message} (line {error.line})"
		for error in schema.error_log
	]
