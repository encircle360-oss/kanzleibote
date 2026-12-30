"""The plain files of a hand-over: the document images alone, without document.xml and without document ids.

Both versions of the vendor's document store accept plain files; a data set on the new version accepts nothing else
from the upload program yet (docs/en/handover.md, "Observed with the vendor's document store"). A plain file carries no
id and is not linked to its booking; a person can search for it by its name. Each file is therefore named after its
voucher's own number, its `document_number` (a supplier's bill number, say) or else its `number`, and never after the
rows, whose Belegfeld 1 may name another voucher, as a payment's rows name the invoice they settle: `<number>.<ext>`,
a second file of the same voucher `<number>_2.<ext>`. Characters other than letters, digits, "-" and "_" become "_".
A name that is taken already, by another voucher's file, gets the next free counter.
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
	names: dict[str, Path] = {}
	taken: set[str] = set()
	for voucher in period.vouchers:
		base = stem(voucher.document_number, voucher.number)
		counter = 1
		for path in voucher.files:
			while True:
				name = f"{base}{'' if counter == 1 else f'_{counter}'}.{extension(path)}"
				counter += 1
				if name.lower() not in taken:
					break
			taken.add(name.lower())
			names[name] = path
	return sorted(names.items())
