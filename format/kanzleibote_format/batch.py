"""The booking batch of a hand-over: a file in the DATEV format, EXTF header version 700, format category 21
"Buchungsstapel", format version 13.

Written from the public format description
(https://developer.datev.de/de/file-formats/details/datev-format/format-description/header and
.../format-description/booking-batch): code page Windows-1252 without byte order mark, fields separated by ";", text
in double quotes with inner quotes doubled, decimal comma, CR/LF after every line including the last. Each row carries
the document id of its voucher in field 20 "Beleglink" as `BEDI "<id>"`; the rules per field are in
docs/en/handover.md, "The booking batch".
"""

import re
from datetime import datetime
from decimal import Decimal

from kanzleibote_format.columns import COLUMNS
from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import CHARTS, Booking, Period

ENCODING = "cp1252"
LINE_END = "\r\n"
BOOKING_TEXT_MAX = 60
DOCUMENT_FIELD_1 = re.compile(r"[A-Za-z0-9_$&%*+\-/]{0,36}")
# Belegfeld 2 has 36 characters on the developer portal but 12 in the vendor's help document 1003221; 12 fits both.
DOCUMENT_FIELD_2 = re.compile(r"[A-Za-z0-9_$&%*+\-/]{0,12}")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def file_name(label: str) -> str:
	"""The format demands the prefix EXTF_ for a file meant for import."""
	return f"EXTF_Buchungsstapel_{label}.csv"


def quote(value: str) -> str:
	return '"' + value.replace('"', '""') + '"'


def format_amount(amount: Decimal) -> str:
	text = f"{amount:.2f}".replace(".", ",")
	if not re.fullmatch(r"\d{1,10},\d{2}", text):
		raise ValueError(
			f"amount {amount} does not fit the amount field of the batch (at most 10 integer digits)"
		)
	return text


def document_link(document_id: str) -> str:
	"""Field 20: the program code BEDI and the document id in the document store."""
	return f'BEDI "{document_id}"'


def header_line(period: Period, created_at: datetime) -> str:
	company = period.company
	fields = [
		quote("EXTF"),  # 1 Kennzeichen
		"700",  # 2 Versionsnummer
		"21",  # 3 Formatkategorie
		quote("Buchungsstapel"),  # 4 Formatname
		"13",  # 5 Formatversion
		created_at.strftime("%Y%m%d%H%M%S") + f"{created_at.microsecond // 1000:03d}",  # 6 Erzeugt am
		"",  # 7 Importiert
		quote(""),  # 8 Herkunft
		quote(""),  # 9 Exportiert von
		quote(""),  # 10 Importiert von
		str(company.adviser_number),  # 11 Beraternummer
		str(company.client_number),  # 12 Mandantennummer
		company.fiscal_year_start.strftime("%Y%m%d"),  # 13 WJ-Beginn
		str(company.account_length),  # 14 Sachkontenlänge
		period.date_from.strftime("%Y%m%d"),  # 15 Datum von
		period.date_to.strftime("%Y%m%d"),  # 16 Datum bis
		quote(period.batch_description),  # 17 Bezeichnung
		quote(period.dictation_code),  # 18 Diktatkürzel
		"1",  # 19 Buchungstyp: Finanzbuchführung
		"0",  # 20 Rechnungslegungszweck: unabhängig
		"1" if period.lock_batch else "0",  # 21 Festschreibung
		quote("EUR"),  # 22 WKZ
		"",  # 23 reserviert
		quote(""),  # 24 Derivatskennzeichen
		"",  # 25 reserviert
		"",  # 26 reserviert
		quote(CHARTS[company.chart]),  # 27 Sachkontenrahmen
		"",  # 28 ID der Branchenlösung
		"",  # 29 reserviert
		quote(""),  # 30 reserviert
		quote(""),  # 31 Anwendungsinformation
	]
	return ";".join(fields)


def column_line() -> str:
	return ";".join(name for name, _ in COLUMNS)


def _row(values: dict[int, str]) -> str:
	out = []
	for number, (_, is_text) in enumerate(COLUMNS, start=1):
		value = values.get(number, "")
		out.append(quote(value) if is_text else value)
	return ";".join(out)


def _encodable(text: str, where: str, problems: list[str]) -> None:
	try:
		text.encode(ENCODING)
	except UnicodeEncodeError as exc:
		problems.append(f"{where}: character {text[exc.start]!r} cannot be written in code page Windows-1252")


def booking_values(
	booking: Booking, document_id: str, problems: list[str], warnings: list[str]
) -> dict[int, str]:
	where = f"bookings[{booking.index}]"
	if not DOCUMENT_FIELD_1.fullmatch(booking.document_number):
		problems.append(
			f"{where}: document_number {booking.document_number!r} is not allowed in Belegfeld 1 (at most 36 of "
			"A-Z a-z 0-9 _ $ & % * + - /; no spaces, umlauts, dots or commas). It is the open-item key, so it is "
			"refused, not altered."
		)
	if not DOCUMENT_FIELD_2.fullmatch(booking.document_field_2):
		problems.append(
			f"{where}: document_field_2 {booking.document_field_2!r} exceeds 12 characters or uses characters "
			"outside A-Z a-z 0-9 _ $ & % * + - /"
		)
	text = booking.text
	if CONTROL.search(text):
		text = CONTROL.sub(" ", text)
		warnings.append(f"{where}: control characters in the booking text replaced by spaces")
	if len(text) > BOOKING_TEXT_MAX:
		warnings.append(
			f"{where}: booking text cut to {BOOKING_TEXT_MAX} characters: {text[:BOOKING_TEXT_MAX]!r}"
		)
		text = text[:BOOKING_TEXT_MAX]
	_encodable(text, where + " text", problems)
	try:
		amount = format_amount(booking.amount)
	except ValueError as exc:
		problems.append(f"{where}: {exc}")
		amount = ""
	return {
		1: amount,
		2: booking.side,
		7: booking.account,
		8: booking.contra_account,
		9: booking.tax_key,
		10: booking.date.strftime("%d%m"),
		11: booking.document_number,
		12: booking.document_field_2,
		14: text,
		20: document_link(document_id) if document_id else "",
	}


def build(period: Period, document_ids: dict[str, str], created_at: datetime) -> tuple[bytes, list[str]]:
	"""The batch of the period and its warnings; document_ids maps a voucher id to its document id, and a voucher
	without one (no document image) gets an empty Beleglink."""
	problems: list[str] = []
	warnings: list[str] = []
	lines = [header_line(period, created_at), column_line()]
	for booking in period.bookings:
		values = booking_values(booking, document_ids.get(booking.voucher_id, ""), problems, warnings)
		lines.append(_row(values))
	if problems:
		raise HandoverRefused(problems)
	return (LINE_END.join(lines) + LINE_END).encode(ENCODING), warnings
