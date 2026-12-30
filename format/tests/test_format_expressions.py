"""Check the golden batch against the regular expressions of DATEV's format description.

Header: https://developer.datev.de/de/file-formats/details/datev-format/format-description/header
Rows:   https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch
Expressions are copied as published; DATEV's notation defines \\w as [a-zA-Z0-9_].
"""

import re

from conftest import GOLDEN

W = "[a-zA-Z0-9_]"
HEADER = {
	1: r'^["](EXTF|DTVF)["]$',
	2: r"^(700)$",
	3: r"^(16|20|21|46|48|65)$",
	4: r'^["](Buchungsstapel)["]$',
	5: r"^(2|4|5|13)$",
	6: r"^([2])([0])([0-9]{2})(0[1-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])(2[0-3]|[01][0-9])([0-5][0-9])([0-5][0-9][0-9][0-9][0-9])$",
	7: r"^$",
	8: rf'^["]{W}{{0,2}}["]$',
	9: rf'^["]{W}{{0,25}}["]$',
	10: rf'^["]{W}{{0,25}}["]$',
	11: r"^(\d{4,6}|\d{7})$",
	12: r"^\d{1,5}$",
	13: r"^([2])([0])([0-9]{2})(0[1-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])$",
	14: r"^[4-8]$",
	15: r"^([2])([0])([0-9]{2})(0[1-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])$",
	16: r"^([2])([0])([0-9]{2})(0[1-9]|1[0-2])(0[1-9]|[1-2][0-9]|3[0-1])$",
	17: r'^["][a-zA-Z0-9_.\-/ ]{0,30}["]$',
	18: r'^["]([A-Z]{2}){0,2}["]$',
	19: r"^[1-2]$",
	20: r"^(0|30|40|50|64)$",
	21: r"^(0|1)$",
	22: r'^["]([A-Z]{3})["]$',
	23: r"^$",
	24: r'^["]["]$',
	25: r"^$",
	26: r"^$",
	27: r'^["](\d{2}){0,2}["]$',
	28: r"^\d{0,4}$",
	29: r"^$",
	30: r'^["]["]$',
	31: r'^["].{0,16}["]$',
}
ROW = {
	1: r"^(?!0{1,10}\,00)\d{1,10}\,\d{2}$",
	2: r'^["](S|H)["]$',
	7: r"^(?!0{1,9}$)(\d{1,9})$",
	8: r"^(?!0{1,9}$)(\d{1,9})$",
	# Published as ^(["]\d{4}["])$; DATEV help 1003221 gives the field as text of up to 4 characters
	# and DATEV's own example leaves it empty, so 0..4 digits are accepted here.
	9: r'^(["]\d{0,4}["])$',
	10: r"^(\d{4})$",
	11: r'^(["][a-zA-Z0-9_$&%*+\-\/]{0,36}["])$',
	14: r'^(["].{0,60}["])$',
	20: r'^["]BEDI ""[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}""["]$',
}


def split(line: str) -> list[str]:
	"""Split on semicolons outside quotes, keeping the quotes (the expressions include them)."""
	fields, cur, quoted = [], "", False
	for ch in line:
		if ch == '"':
			quoted = not quoted
		if ch == ";" and not quoted:
			fields.append(cur)
			cur = ""
		else:
			cur += ch
	return [*fields, cur]


def test_golden_batch_matches_published_expressions():
	lines = (GOLDEN / "EXTF_Buchungsstapel_2026-11.csv").read_bytes().decode("cp1252").split("\r\n")
	header = split(lines[0])
	for n, rx in HEADER.items():
		assert re.match(rx, header[n - 1]), (n, header[n - 1])
	for line in lines[2:-1]:
		fields = split(line)
		assert len(fields) == 125
		for n, rx in ROW.items():
			assert re.match(rx, fields[n - 1]), (n, fields[n - 1])
