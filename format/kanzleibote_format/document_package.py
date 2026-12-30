"""The document package of a hand-over: ZIP files with the document images and one `document.xml` each, in the
format of the XML interface of the vendor's document store, schema version 6.0.

Each voucher becomes one <document> that carries only "File" extensions, its document id, its type and how it is
filed. The package carries no ledger data on purpose: ledger data makes the document store propose a booking, which
would book each voucher a second time next to the batch, and the store cannot link a document with ledger data to a
document id (docs/en/handover.md, "What the package carries"). The XML is written by this module and checked against
the rules written from the public documentation; the check against the vendor's own schema is extra (schema.py).
"""

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from kanzleibote_format.document_files import extension
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import DOCUMENT_STATES, Period, Voucher

NAMESPACE = "http://xml.datev.de/bedi/tps/document/v06.0"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
SCHEMA_LOCATION = f"{NAMESPACE} Document_v060.xsd"

MAX_DOCUMENTS_PER_PACKAGE = 4999  # schema: content/document maxOccurs
MAX_ZIP_ENTRIES = 5000  # help document 1020025: 5000 files per ZIP including the XML files
HARD_PACKAGE_BYTES = 465 * 1000 * 1000
DEFAULT_PACKAGE_BYTES = 100 * 1000 * 1000

# The characters the XML interface allows inside the XML file (developer portal, page "Zeichensatz").
XML_ALLOWED = re.compile(
	"^[a-zA-Z0-9§@€\t\r\n#|`´'^°%&\"*~:;.\\-/+=_ ?$!{}\\[\\],()<>\\\\\u0080-ÿ一-鿿가-힯]*$"
)
TYPOGRAPHIC = str.maketrans(
	{
		"–": "-",
		"—": "-",
		"„": '"',
		"“": '"',
		"”": '"',
		"‚": "'",
		"‘": "'",
		"’": "'",
		"…": "...",
		" ": " ",
	}
)
DOCUMENT_TYPE = {"incoming_invoice": "1", "outgoing_invoice": "2"}
KIND_DESIGNATION = {
	"incoming_invoice": "Eingangsrechnung",
	"outgoing_invoice": "Ausgangsrechnung",
	"other": "Beleg",
}
DESCRIPTION_MAX = 40
KEYWORDS_MAX = 255
# The en dash of "TEST – nicht buchen" is outside the character set of the XML, hence a hyphen.
TEST_LABEL = "TEST - nicht buchen"


@dataclass
class PackagedDocument:
	voucher: Voucher
	document_id: str
	entries: list[tuple[str, Path]]
	size: int


@dataclass
class PackagePart:
	documents: list[PackagedDocument] = field(default_factory=list)
	size: int = 0

	@property
	def entry_count(self) -> int:
		return 1 + sum(len(document.entries) for document in self.documents)


def xml_safe(text: str, where: str, warnings: list[str]) -> str:
	"""Typographic characters become ASCII; any other character outside the character set becomes "_"."""
	cleaned = text.translate(TYPOGRAPHIC)
	if not XML_ALLOWED.match(cleaned):
		cleaned = "".join(char if XML_ALLOWED.match(char) else "_" for char in cleaned)
		warnings.append(f"{where}: characters outside the character set of the XML replaced by '_'")
	return cleaned


def ascii_name(text: str) -> str:
	return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:60] or "doc"


def collect(period: Period, document_ids: dict[str, str]) -> list[PackagedDocument]:
	"""The documents of the vouchers that have a document image, in order of date, kind and number."""
	documents: list[PackagedDocument] = []
	for voucher in sorted(period.vouchers, key=lambda v: (v.date, v.kind, v.number)):
		if not voucher.files:
			continue
		document_id = document_ids[voucher.id]
		entries = [
			(f"{ascii_name(voucher.number)}_{document_id[:8]}_{n}.{extension(path)}", path)
			for n, path in enumerate(voucher.files, start=1)
		]
		documents.append(
			PackagedDocument(
				voucher, document_id, entries, sum(path.stat().st_size for path in voucher.files)
			)
		)
	return documents


def split(documents: list[PackagedDocument], max_bytes: int) -> list[PackagePart]:
	"""A new part when the next document would exceed the documents, ZIP entries or bytes of a package."""
	if not 0 < max_bytes <= HARD_PACKAGE_BYTES:
		raise HandoverRefused([f"package size limit must be between 1 byte and {HARD_PACKAGE_BYTES} bytes"])
	parts = [PackagePart()]
	for document in documents:
		if document.size > max_bytes:
			raise HandoverRefused(
				[
					f"voucher {document.voucher.id}: its files ({document.size} bytes) exceed the package size limit "
					f"of {max_bytes} bytes on their own"
				]
			)
		current = parts[-1]
		if current.documents and (
			len(current.documents) + 1 > MAX_DOCUMENTS_PER_PACKAGE
			or current.entry_count + len(document.entries) > MAX_ZIP_ENTRIES
			or current.size + document.size > max_bytes
		):
			current = PackagePart()
			parts.append(current)
		current.documents.append(document)
		current.size += document.size
	return parts


def cut_at_word(text: str, limit: int) -> str:
	text = " ".join(text.split())
	if len(text) <= limit:
		return text
	head = text[: limit + 1]
	cut = head.rfind(" ")
	return (head[:cut] if cut > 0 else text[:limit]).rstrip(" ,;-")


def description(voucher: Voucher, warnings: list[str]) -> str:
	"""The document store shows the description as the name of the business partner ("Geschäftspartner-Name")."""
	text = voucher.partner_name or voucher.designation or f"{KIND_DESIGNATION[voucher.kind]} {voucher.number}"
	return cut_at_word(xml_safe(text, f"voucher {voucher.id}", warnings), DESCRIPTION_MAX)


def keywords(voucher: Voucher, test: bool) -> str:
	"""The document store shows the keywords as the note ("Notiz") of the document; the date is the date on the
	document where the input gives one (a supplier's invoice date), else the voucher's date."""
	bits = [TEST_LABEL] if test else []
	bits += [
		f"Belegnr. {voucher.number}",
		f"Datum {(voucher.document_date or voucher.date).strftime('%d.%m.%Y')}",
		f"Betrag {voucher.gross_amount:.2f} {voucher.currency}".replace(".", ","),
	]
	if voucher.partner_name:
		bits.append(voucher.partner_name)
	elif voucher.designation:
		bits.append(voucher.designation)
	if voucher.partner_account:
		bits.append(f"Konto {voucher.partner_account}")
	if voucher.due_date:
		bits.append(f"fällig {voucher.due_date.strftime('%d.%m.%Y')}")
	return "; ".join(bits)[:KEYWORDS_MAX]


def _attribute(value: str) -> str:
	return escape(value, {'"': "&quot;"})


def document_xml(period: Period, part: PackagePart, created_at: datetime, warnings: list[str]) -> bytes:
	"""The document.xml of one part, checked against the character set; the schema check is schema.py's."""
	test = period.purpose == "test"
	process_id = DOCUMENT_STATES[period.document_state]
	generating_system = xml_safe(period.generating_system, "generating_system", warnings)
	lines = [
		'<?xml version="1.0" encoding="utf-8"?>',
		f'<archive xmlns="{NAMESPACE}" xmlns:xsi="{XSI}" xsi:schemaLocation="{SCHEMA_LOCATION}" version="6.0" '
		f'generatingSystem="{_attribute(generating_system)}">',
		"  <header>",
		f"    <date>{created_at.strftime('%Y-%m-%dT%H:%M:%S')}</date>",
		"  </header>",
		"  <content>",
	]
	for document in part.documents:
		voucher = document.voucher
		where = f"voucher {voucher.id}"
		kind = f' type="{DOCUMENT_TYPE[voucher.kind]}"' if voucher.kind in DOCUMENT_TYPE else ""
		lines.append(f'    <document guid="{document.document_id}"{kind} processID="{process_id}">')
		lines.append(f"      <description>{escape(description(voucher, warnings))}</description>")
		lines.append(
			f"      <keywords>{escape(xml_safe(keywords(voucher, test), where, warnings))}</keywords>"
		)
		lines += [
			f'      <extension xsi:type="File" name="{_attribute(name)}"/>' for name, _ in document.entries
		]
		if period.document_state == "filed":
			# With processID 1 the document store ignores the repository and puts the document into the inbox.
			levels = (
				period.repository_category,
				period.repository_folders[voucher.kind],
				voucher.date.strftime("%Y-%m"),
			)
			lines.append("      <repository>")
			lines += [
				f'        <level id="{level}" name="{_attribute(xml_safe(name, "package.repository", warnings))}"/>'
				for level, name in enumerate(levels, start=1)
			]
			lines.append("      </repository>")
		lines.append("    </document>")
	lines += ["  </content>", "</archive>", ""]
	data = "\n".join(lines).encode("utf-8")
	check_characters(data)
	return data


def check_characters(data: bytes) -> None:
	"""Refuse a document.xml with a character outside the character set of the XML interface."""
	if not XML_ALLOWED.match(data.decode("utf-8").split("?>", 1)[1]):
		raise HandoverRefused(
			["document.xml contains characters outside the character set of the XML interface"]
		)


def zip_bytes(xml: bytes, part: PackagePart, created_at: datetime) -> bytes:
	"""One package: document.xml first, then the files, flat, with ASCII names and the creation time as their date."""
	stamp = created_at.timetuple()[:6]
	names = {"document.xml"}
	buffer = io.BytesIO()
	with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
		archive.writestr(zipfile.ZipInfo("document.xml", stamp), xml, compress_type=zipfile.ZIP_DEFLATED)
		for document in part.documents:
			for name, source in document.entries:
				if name in names:
					raise HandoverRefused([f"duplicate file name in package: {name}"])
				names.add(name)
				archive.writestr(
					zipfile.ZipInfo(name, stamp), source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED
				)
	return buffer.getvalue()


def package_names(label: str, count: int) -> list[str]:
	if count == 1:
		return [f"package-{label}.zip"]
	return [f"package-{label}-part{n:02d}.zip" for n in range(1, count + 1)]
