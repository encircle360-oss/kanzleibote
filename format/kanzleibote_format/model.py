"""The input of a hand-over: one period of a company with its vouchers and their booking rows.

The input is a mapping in the input format `kanzleibote-handover/1` (docs/en/handover.md, "The input"). Reading it
checks everything that does not depend on the files written and collects every problem, so that one refusal names all
of them.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from kanzleibote_format.errors import HandoverRefused

INPUT_FORMAT = "kanzleibote-handover/1"
# Every version of the input format this release reads (docs/en/input-format.md, "Compatibility").
INPUT_FORMATS = (INPUT_FORMAT,)
VOUCHER_KINDS = ("incoming_invoice", "outgoing_invoice", "other")
INVOICE_KINDS = ("incoming_invoice", "outgoing_invoice")
CHARTS = {"SKR03": "03", "SKR04": "04"}
CENT = Decimal("0.01")
# How a document arrives in the document store: processID 1 puts it into the inbox, 2 files it and locks it.
DOCUMENT_STATES = {"inbox": "1", "filed": "2"}
DEFAULT_DOCUMENT_STATE = "filed"
PURPOSES = ("real", "test")
# The version of the vendor's document store the client's data set runs; the new one takes no document package yet.
STORE_VERSIONS = ("previous", "new")
TEST_PREFIX = "TEST"
GENERATING_SYSTEM = "Kanzleibote"
DEFAULT_CATEGORY = "Buchhaltung Export"
DEFAULT_FOLDERS = {
	"incoming_invoice": "Eingangsrechnungen",
	"outgoing_invoice": "Ausgangsrechnungen",
	"other": "Sonstige Belege",
}


@dataclass(frozen=True)
class Company:
	name: str
	adviser_number: int
	client_number: int
	fiscal_year_start: date
	account_length: int
	chart: str
	automatic_accounts: frozenset[str]
	tax_accounts: frozenset[str]
	store_version: str = "previous"

	@property
	def client(self) -> str:
		"""Adviser and client number, the data set a document id belongs to."""
		return f"{self.adviser_number}/{self.client_number}"


@dataclass(frozen=True)
class Voucher:
	id: str
	kind: str
	number: str
	date: date
	partner_name: str
	partner_account: str
	gross_amount: Decimal
	currency: str
	files: tuple[Path, ...]
	net_amount: Decimal | None = None
	tax_amount: Decimal | None = None
	due_date: date | None = None
	designation: str = ""
	source: str = ""
	document_date: date | None = None
	document_missing_reason: str = ""
	settled: bool = False
	# The voucher's own Belegfeld 1, such as a supplier's bill number; the default of its rows and its file names.
	document_number: str = ""
	# A voucher handed over before and cancelled since: its rows reverse the rows the tax office has, and they link
	# the document id the state holds for it; it carries no file.
	reversal: bool = False
	# A voucher handed over before whose rows go out again as they went out, in a period built anew: they link the
	# document id the state holds for it; it carries no file.
	keeps_document: bool = False

	@property
	def links_held_document(self) -> bool:
		"""Its rows link the document id the state holds for it, and it carries no file of its own."""
		return self.reversal or self.keeps_document


@dataclass(frozen=True)
class Booking:
	index: int
	voucher_id: str
	amount: Decimal
	side: str
	account: str
	contra_account: str
	tax_key: str
	date: date
	document_number: str
	document_field_2: str
	text: str
	cost_center: str = ""
	due_date: date | None = None
	service_date: date | None = None
	eu_vat_id: str = ""
	# Field 118 (Generalumkehr): the row, written with the sides of its counter-booking like any reversal, is posted
	# by the import as a negative amount on the side of the row it reverses.
	general_reversal: bool = False


@dataclass(frozen=True)
class Period:
	label: str
	date_from: date
	date_to: date
	company: Company
	batch_description: str
	dictation_code: str
	lock_batch: bool
	generating_system: str
	repository_category: str
	repository_folders: dict[str, str]
	document_state: str
	purpose: str
	vouchers: tuple[Voucher, ...]
	bookings: tuple[Booking, ...]
	warnings: list[str] = field(default_factory=list)


def month_end(day: date) -> date:
	following = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
	return date.fromordinal(following.toordinal() - 1)


def fiscal_year_end(start: date) -> date:
	"""The last day of the twelve months that begin with start."""
	last_month = date(start.year + (start.month + 10) // 12, (start.month + 10) % 12 + 1, 1)
	return month_end(last_month)


class Reader:
	"""Reads values out of a mapping and collects problems instead of stopping at the first one."""

	def __init__(self) -> None:
		self.problems: list[str] = []

	def fail(self, where: str, message: str) -> None:
		self.problems.append(f"{where}: {message}")

	def required(self, obj: Mapping, key: str, where: str):
		if key not in obj or obj[key] in (None, ""):
			self.fail(where, f"'{key}' is required")
			return None
		return obj[key]

	def text(self, obj: Mapping, key: str, where: str, required: bool = True) -> str:
		value = self.required(obj, key, where) if required else obj.get(key)
		if value is None:
			return ""
		if not isinstance(value, str):
			self.fail(where, f"'{key}' must be a string")
			return ""
		return value

	def amount(self, obj: Mapping, key: str, where: str, required: bool = True) -> Decimal | None:
		value = self.required(obj, key, where) if required else obj.get(key)
		if value is None:
			return None
		if isinstance(value, float):
			self.fail(where, f"'{key}' must be a string or integer, not a float (e.g. \"119.00\")")
			return None
		try:
			number = Decimal(str(value))
		except InvalidOperation:
			self.fail(where, f"'{key}' is not a number: {value!r}")
			return None
		if not number.is_finite() or number != number.quantize(CENT):
			self.fail(where, f"'{key}' has more than two decimal places: {value!r}")
			return None
		return number.quantize(CENT)

	def day(self, obj: Mapping, key: str, where: str, required: bool = True) -> date | None:
		value = self.required(obj, key, where) if required else obj.get(key)
		if value is None:
			return None
		try:
			return date.fromisoformat(value)
		except TypeError, ValueError:
			self.fail(where, f"'{key}' must be an ISO date YYYY-MM-DD, got {value!r}")
			return None

	def account(self, obj: Mapping, key: str, where: str, max_length: int) -> str:
		value = self.required(obj, key, where)
		if value is None:
			return ""
		number = str(value)
		if not re.fullmatch(r"\d{1,9}", number) or int(number) == 0:
			self.fail(where, f"'{key}' must be a non-zero account number of digits, got {value!r}")
		elif len(number) > max_length:
			self.fail(
				where,
				f"'{key}' {number} is longer than {max_length} digits (account length + 1 for personal accounts)",
			)
		return number


def read_company(raw: Mapping, reader: Reader, warnings: list[str]) -> Company:
	"""The company section: the numbers of the batch header and the lists of the adviser's chart."""
	where = "company"
	fiscal_year_start = reader.day(raw, "fiscal_year_start", where)
	account_length = raw.get("account_length")
	if account_length not in (4, 5, 6, 7, 8) or isinstance(account_length, bool):
		reader.fail(where, "'account_length' must be an integer 4..8")
		account_length = 4
	adviser = raw.get("adviser_number")
	if isinstance(adviser, bool) or not isinstance(adviser, int) or not 1001 <= adviser <= 9999999:
		reader.fail(where, "'adviser_number' must be an integer 1001..9999999")
		adviser = 0
	client = raw.get("client_number")
	if isinstance(client, bool) or not isinstance(client, int) or not 1 <= client <= 99999:
		reader.fail(where, "'client_number' must be an integer 1..99999")
		client = 0
	chart = raw.get("chart")
	if chart not in CHARTS:
		reader.fail(where, f"'chart' must be one of {sorted(CHARTS)}")
		chart = "SKR03"
	if fiscal_year_start and fiscal_year_start.day != 1:
		reader.fail(where, "'fiscal_year_start' must be the first day of a month")
	store_version = raw.get("store_version", "previous")
	if store_version not in STORE_VERSIONS:
		reader.fail(
			where,
			f"'store_version' must be one of {STORE_VERSIONS} (the version of the vendor's document store, "
			"DATEV Belege online, the client's data set runs)",
		)
		store_version = "previous"
	if "automatic_accounts" not in raw or "tax_accounts" not in raw:
		warnings.append(
			"company: 'automatic_accounts' or 'tax_accounts' not given; the tax key checks against double tax "
			"are incomplete"
		)
	return Company(
		name=reader.text(raw, "name", where),
		adviser_number=adviser,
		client_number=client,
		fiscal_year_start=fiscal_year_start or date(2000, 1, 1),
		account_length=account_length,
		chart=chart,
		automatic_accounts=frozenset(str(account) for account in raw.get("automatic_accounts") or ()),
		tax_accounts=frozenset(str(account) for account in raw.get("tax_accounts") or ()),
		store_version=store_version,
	)


def load_file(path: Path) -> Period:
	"""The input from a JSON file; file names in it are relative to the folder of the file."""
	path = Path(path)
	try:
		raw = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, json.JSONDecodeError) as exc:
		raise HandoverRefused([f"{path}: cannot read input: {exc}"]) from exc
	return load(raw, path.parent)


def load(raw: Mapping, base_dir: Path | None = None) -> Period:
	"""Read and check the input of a hand-over; file names are relative to base_dir when they are not absolute."""
	reader = Reader()
	warnings: list[str] = []
	base_dir = Path(base_dir) if base_dir is not None else Path()
	if not isinstance(raw, Mapping):
		raise HandoverRefused(["input: must be a mapping"])

	if raw.get("format") not in INPUT_FORMATS:
		reader.fail(
			"format",
			f"unknown input format {raw.get('format')!r}; this release reads {', '.join(INPUT_FORMATS)}. A newer "
			"release of kanzleibote-format may read it.",
		)

	label = reader.text(raw, "period", "period")
	if label and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", label):
		reader.fail("period", "only letters, digits, '-' and '_' are allowed (it becomes part of file names)")

	company = read_company(raw.get("company") or {}, reader, warnings)
	fiscal_year_start = company.fiscal_year_start
	fiscal_year_known = not any(
		problem.startswith("company: 'fiscal_year_start'") for problem in reader.problems
	)
	personal_length = company.account_length + 1

	date_from = reader.day(raw, "date_from", "period", required=False)
	date_to = reader.day(raw, "date_to", "period", required=False)
	if date_from is None or date_to is None:
		month = re.fullmatch(r"(\d{4})-(\d{2})", label or "")
		if month and 1 <= int(month.group(2)) <= 12:
			date_from = date(int(month.group(1)), int(month.group(2)), 1)
			date_to = month_end(date_from)
		else:
			reader.fail("period", "give 'date_from' and 'date_to', or use a period label of the form YYYY-MM")
			date_from = date_to = date(2000, 1, 1)
	if date_from > date_to:
		reader.fail("period", "date_from is after date_to")
	if fiscal_year_known:
		fy_end = fiscal_year_end(fiscal_year_start)
		if not (fiscal_year_start <= date_from <= fy_end and fiscal_year_start <= date_to <= fy_end):
			reader.fail(
				"period",
				f"the period must lie inside the fiscal year {fiscal_year_start}..{fy_end}; the batch carries "
				"dates as DDMM and takes the year from the fiscal year start",
			)

	batch = raw.get("batch") or {}
	batch_description = batch.get("description") or f"Buchungsstapel {label}"
	if not isinstance(batch_description, str) or not re.fullmatch(
		r"[A-Za-z0-9_ ./-]{0,30}", batch_description
	):
		reader.fail(
			"batch",
			"'description' allows at most 30 of the characters A-Z a-z 0-9 _ . / - and space "
			"(header field 17 of the batch)",
		)
		batch_description = ""
	dictation_code = batch.get("dictation_code") or ""
	if not isinstance(dictation_code, str) or not re.fullmatch(r"([A-Z]{2}){0,2}", dictation_code):
		reader.fail(
			"batch",
			"'dictation_code' must be empty, 2 or 4 upper-case letters (header field 18 of the batch)",
		)
		dictation_code = ""
	lock_batch = batch.get("lock", False)
	if not isinstance(lock_batch, bool):
		reader.fail("batch", "'lock' must be true or false")
		lock_batch = False

	package = raw.get("package") or {}
	generating_system = package.get("generating_system") or GENERATING_SYSTEM
	if len(generating_system) > 40:
		reader.fail("package", "'generating_system' must be at most 40 characters")
	repository = package.get("repository") or {}
	category = repository.get("category") or DEFAULT_CATEGORY
	folders = {**DEFAULT_FOLDERS, **(repository.get("folders") or {})}
	for name in [category, *folders.values()]:
		if not 1 <= len(name) <= 30:
			reader.fail("package.repository", f"directory name {name!r} must have 1..30 characters")

	documents = raw.get("documents") or {}
	document_state = documents.get("state", DEFAULT_DOCUMENT_STATE)
	if document_state not in DOCUMENT_STATES:
		reader.fail(
			"documents",
			f"'state' must be one of {sorted(DOCUMENT_STATES)} (inbox = processID 1, filed = processID 2)",
		)
	purpose = raw.get("purpose", "real")
	if purpose not in PURPOSES:
		reader.fail("purpose", f"must be one of {PURPOSES}")

	vouchers = _read_vouchers(raw.get("vouchers") or [], reader, warnings, company, personal_length, base_dir)
	bookings = _read_bookings(
		raw.get("bookings") or [], reader, {v.id: v for v in vouchers}, personal_length, date_from, date_to
	)
	if not vouchers:
		reader.fail("vouchers", "at least one voucher is required")
	if not bookings:
		reader.fail("bookings", "at least one booking row is required")
	if purpose == "test":
		_check_test_markings(reader, batch_description, vouchers, bookings)

	if reader.problems:
		raise HandoverRefused(reader.problems)
	return Period(
		label=label,
		date_from=date_from,
		date_to=date_to,
		company=company,
		batch_description=batch_description,
		dictation_code=dictation_code,
		lock_batch=lock_batch,
		generating_system=generating_system,
		repository_category=category,
		repository_folders=folders,
		document_state=document_state,
		purpose=purpose,
		vouchers=tuple(vouchers),
		bookings=tuple(bookings),
		warnings=warnings,
	)


def _read_vouchers(
	raw: list, reader: Reader, warnings: list[str], company: Company, personal_length: int, base_dir: Path
) -> list[Voucher]:
	vouchers: list[Voucher] = []
	seen_ids: set[str] = set()
	seen_numbers: set[tuple[str, str]] = set()
	seen_sources: set[str] = set()
	fy_end = fiscal_year_end(company.fiscal_year_start)
	for index, entry in enumerate(raw):
		where = f"vouchers[{index}]"
		voucher_id = reader.text(entry, "id", where)
		if voucher_id in seen_ids:
			reader.fail(where, f"duplicate voucher id {voucher_id!r}")
		seen_ids.add(voucher_id)
		kind = reader.text(entry, "kind", where)
		if kind and kind not in VOUCHER_KINDS:
			reader.fail(where, f"'kind' must be one of {VOUCHER_KINDS}")
		number = reader.text(entry, "number", where)
		if (kind, number) in seen_numbers:
			reader.fail(
				where, f"voucher number {number!r} occurs twice for kind {kind!r}; it identifies the document"
			)
		seen_numbers.add((kind, number))
		partner_account = ""
		if kind in INVOICE_KINDS or entry.get("partner_account"):
			partner_account = reader.account(entry, "partner_account", where, personal_length)
		currency = entry.get("currency") or "EUR"
		if currency != "EUR":
			reader.fail(where, f"currency {currency!r} is not supported (EUR only)")
		names = [entry.get("file"), *(entry.get("attachments") or [])]
		if not names[0] and len(names) > 1:
			reader.fail(where, "'attachments' are given without 'file' (the document image)")
		files = tuple(base_dir / name for name in names if name)
		source = reader.text(entry, "source", where, required=False)
		if source and source in seen_sources:
			reader.fail(where, f"duplicate source {source!r}; it identifies the voucher across hand-overs")
		seen_sources.add(source)
		missing_reason = reader.text(entry, "document_missing_reason", where, required=False).strip()
		reversal = _flag(entry, "reversal", where, reader)
		keeps_document = _flag(entry, "keeps_document", where, reader)
		if reversal and keeps_document:
			reader.fail(where, "a voucher is either a reversal or keeps its document, not both")
		elif reversal and files:
			reader.fail(
				where, "a reversal carries no file; its rows link the document of the voucher it reverses"
			)
		elif keeps_document and files:
			reader.fail(
				where, "a voucher that keeps its document carries no file; its rows link that document"
			)
		elif reversal:
			warnings.append(
				f"{where}: reverses the voucher handed over before; its rows link that voucher's document"
			)
		elif keeps_document:
			warnings.append(
				f"{where}: goes out again with the rows handed over before; its rows link that voucher's document"
			)
		elif files and missing_reason:
			reader.fail(where, "'document_missing_reason' is given, but the voucher has a document image")
		elif not files and kind in INVOICE_KINDS and not missing_reason:
			reader.fail(
				where,
				"an invoice without a document image is refused: a booking without its document cannot be checked, "
				"and an image added after the rows were imported cannot be linked without importing them again. "
				"Attach the image, or give 'document_missing_reason' for this voucher",
			)
		elif not files and missing_reason:
			warnings.append(
				f"{where}: has no document image, released with the reason {missing_reason!r}; its booking rows "
				"carry no document link"
			)
		elif not files:
			warnings.append(f"{where}: has no document image; its booking rows carry no document link")
		net = reader.amount(entry, "net_amount", where, required=False)
		tax = reader.amount(entry, "tax_amount", where, required=False)
		gross = reader.amount(entry, "gross_amount", where)
		if net is not None and tax is not None and gross is not None and net + tax != gross:
			reader.fail(where, f"net_amount {net} + tax_amount {tax} != gross_amount {gross}")
		voucher_date = reader.day(entry, "date", where)
		if voucher_date and not company.fiscal_year_start <= voucher_date <= fy_end:
			warnings.append(f"{where}: voucher date {voucher_date} lies outside the fiscal year")
		vouchers.append(
			Voucher(
				id=voucher_id,
				kind=kind,
				number=number,
				date=voucher_date or date(2000, 1, 1),
				partner_name=reader.text(entry, "partner_name", where, required=kind in INVOICE_KINDS),
				partner_account=partner_account,
				gross_amount=gross if gross is not None else Decimal(0),
				currency=currency,
				files=files,
				net_amount=net,
				tax_amount=tax,
				due_date=reader.day(entry, "due_date", where, required=False),
				designation=reader.text(entry, "designation", where, required=False),
				source=source,
				document_date=reader.day(entry, "document_date", where, required=False),
				document_missing_reason=missing_reason,
				settled=_flag(entry, "settled_in_voucher", where, reader),
				document_number=reader.text(entry, "document_number", where, required=False) or number,
				reversal=reversal,
				keeps_document=keeps_document,
			)
		)
	return vouchers


def _flag(entry: Mapping, key: str, where: str, reader: Reader) -> bool:
	value = entry.get(key, False)
	if not isinstance(value, bool):
		reader.fail(where, f"'{key}' must be true or false")
		return False
	return value


def _read_bookings(
	raw: list,
	reader: Reader,
	by_id: dict[str, Voucher],
	personal_length: int,
	date_from: date,
	date_to: date,
) -> list[Booking]:
	bookings: list[Booking] = []
	for index, entry in enumerate(raw):
		where = f"bookings[{index}]"
		voucher_id = reader.text(entry, "voucher", where)
		voucher = by_id.get(voucher_id)
		if voucher_id and voucher is None:
			reader.fail(where, f"refers to unknown voucher {voucher_id!r}")
		amount = reader.amount(entry, "amount", where)
		if amount is not None and amount <= 0:
			reader.fail(where, "'amount' must be positive and not zero; express the direction with 'side'")
		side = reader.text(entry, "side", where)
		if side and side not in ("S", "H"):
			reader.fail(where, "'side' must be 'S' (debit on 'account') or 'H' (credit on 'account')")
		tax_key = str(entry.get("tax_key") or "")
		if tax_key and not re.fullmatch(r"\d{1,4}", tax_key):
			reader.fail(where, f"'tax_key' must be 1..4 digits or empty, got {tax_key!r}")
		booking_date = reader.day(entry, "date", where)
		if booking_date and not date_from <= booking_date <= date_to:
			reader.fail(where, f"date {booking_date} lies outside the period {date_from}..{date_to}")
		document_number = entry.get("document_number") or (voucher.document_number if voucher else "")
		general_reversal = _flag(entry, "general_reversal", where, reader)
		if general_reversal and (voucher is None or not voucher.reversal):
			reader.fail(where, "'general_reversal' marks a row of a reversal only")
		bookings.append(
			Booking(
				index=index,
				voucher_id=voucher_id,
				amount=amount if amount is not None else Decimal(0),
				side=side,
				account=reader.account(entry, "account", where, personal_length),
				contra_account=reader.account(entry, "contra_account", where, personal_length),
				tax_key=tax_key,
				date=booking_date or date_from,
				document_number=str(document_number),
				document_field_2=str(entry.get("document_field_2") or ""),
				text=reader.text(entry, "text", where, required=False),
				cost_center=reader.text(entry, "cost_center", where, required=False),
				due_date=reader.day(entry, "due_date", where, required=False),
				service_date=reader.day(entry, "service_date", where, required=False),
				eu_vat_id=reader.text(entry, "eu_vat_id", where, required=False),
				general_reversal=general_reversal,
			)
		)
	return bookings


def _check_test_markings(
	reader: Reader, batch_description: str, vouchers: list[Voucher], bookings: list[Booking]
) -> None:
	"""A test period must be unmistakable everywhere a person or the vendor's programs could see it."""
	if not batch_description.upper().startswith(TEST_PREFIX):
		reader.fail("batch", f"purpose 'test': 'description' must start with {TEST_PREFIX!r}")
	for voucher in vouchers:
		shown = voucher.partner_name or voucher.designation
		where = f"voucher {voucher.id}"
		if not shown.startswith("Test"):
			reader.fail(
				where,
				"purpose 'test': 'partner_name' (or 'designation' for a voucher without partner) must start with "
				"'Test'; it becomes the document's description",
			)
		if not voucher.number.startswith(TEST_PREFIX + "-"):
			reader.fail(where, f"purpose 'test': the number must start with '{TEST_PREFIX}-'")
		for path in voucher.files:
			if not path.name.startswith(TEST_PREFIX + "_"):
				reader.fail(
					where, f"purpose 'test': file name {path.name!r} must start with '{TEST_PREFIX}_'"
				)
	for booking in bookings:
		if not booking.text.upper().startswith(TEST_PREFIX):
			reader.fail(
				f"bookings[{booking.index}]",
				f"purpose 'test': the booking text must start with {TEST_PREFIX!r}",
			)
