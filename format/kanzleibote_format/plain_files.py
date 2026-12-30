"""The plain files of a hand-over: the document images alone, without document.xml and without document ids.

Both versions of the vendor's document store accept plain files; a data set on the new version accepts nothing else
from the upload program yet (docs/en/handover.md, "Observed with the vendor's document store"). Each file keeps its
own name, which must be ASCII and unique within the hand-over.
"""

from pathlib import Path

from kanzleibote_format.errors import HandoverRefused
from kanzleibote_format.model import Period


def collect(period: Period) -> list[tuple[str, Path]]:
	"""Each document image of the period by its name, in the order of the names."""
	names: dict[str, Path] = {}
	problems: list[str] = []
	for voucher in period.vouchers:
		for path in voucher.files:
			if not path.name.isascii():
				problems.append(f"voucher {voucher.id}: file name {path.name!r} is not ASCII")
			if path.name in names and names[path.name] != path:
				problems.append(f"voucher {voucher.id}: two different files are named {path.name!r}")
			names[path.name] = path
	if problems:
		raise HandoverRefused(problems)
	return sorted(names.items())
