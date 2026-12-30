"""The plain files of a hand-over: the document images alone, without document.xml and without document ids.

Both versions of the vendor's document store accept plain files; a data set on the new version accepts nothing else
from the upload program yet (docs/en/handover.md, "Observed with the vendor's document store"). Without a document id
a document is found in the store by its invoice number, so each file is named after the Belegfeld 1 of its voucher's
rows (the voucher number where it has no row): `<number>.<ext>`, a second file of the same voucher `<number>_2.<ext>`.
Characters other than letters, digits, "-" and "_" become "_". When two vouchers share an invoice number, as two
suppliers may, the later one's files also carry its voucher number.
"""

import re
from pathlib import Path

from kanzleibote_format.document_files import extension
from kanzleibote_format.model import Period


def stem(document_number: str, voucher_number: str) -> str:
	"""The part of a file name before its counter and extension."""
	for text in (document_number, voucher_number):
		cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
		if cleaned:
			return cleaned
	return "document"


def collect(period: Period) -> list[tuple[str, Path]]:
	"""Each document image of the period by its name, in the order of the names."""
	document_numbers: dict[str, str] = {}
	for booking in period.bookings:
		document_numbers.setdefault(booking.voucher_id, booking.document_number)
	names: dict[str, Path] = {}
	taken: set[str] = set()
	for voucher in period.vouchers:
		if not voucher.files:
			continue
		base = stem(document_numbers.get(voucher.id, voucher.number), voucher.number)
		if base in taken:
			base = f"{base}_{stem(voucher.number, voucher.id)}"
		taken.add(base)
		for n, path in enumerate(voucher.files, start=1):
			suffix = "" if n == 1 else f"_{n}"
			names[f"{base}{suffix}.{extension(path)}"] = path
	return sorted(names.items())
