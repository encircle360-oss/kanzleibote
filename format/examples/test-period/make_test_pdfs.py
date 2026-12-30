"""Write the three invented TEST documents of the test period.

Every page carries the line "TEST – KEIN ECHTER BELEG – NICHT BUCHEN" in large red letters at the
top and at the bottom, with the creation date and a running test number.

Usage: python examples/test-period/make_test_pdfs.py   (writes examples/test-period/pdfs/TEST_*.pdf)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from make_example_pdfs import Line, pdf_pages

BANNER = "TEST – KEIN ECHTER BELEG – NICHT BUCHEN"
CREATED = "30.12.2026"


def test_page(test_no: str, page: int, pages: int, body: list[str]) -> list[Line]:
	stamp = f"Testnummer {test_no} – erstellt am {CREATED} – Seite {page} von {pages}"
	lines = [Line(BANNER, size=22, bold=True, red=True, y=790), Line(stamp, size=12, bold=True, red=True)]
	lines += [Line(text, y=700 if i == 0 else None) for i, text in enumerate(body)]
	lines += [Line(BANNER, size=22, bold=True, red=True, y=80), Line(stamp, size=12, bold=True, red=True)]
	return lines


def document(test_no: str, pages_body: list[list[str]]) -> bytes:
	return pdf_pages([test_page(test_no, i + 1, len(pages_body), body) for i, body in enumerate(pages_body)])


DOCUMENTS = {
	"TEST_ER_0001.pdf": (
		"TEST-0001",
		[
			[
				"Test Lieferant (Beispiel) – erfundene Anschrift",
				"TESTRECHNUNG Nr. TEST-ER-0001 – Datum 30.12.2026",
				"Testposition                         1,03 EUR",
				"zzgl. 19 % USt                       0,20 EUR",
				"Gesamt                               1,23 EUR",
				"Dieses Dokument dient nur der technischen Prüfung eines Uploads.",
			]
		],
	),
	"TEST_AR_0001.pdf": (
		"TEST-0002",
		[
			[
				"Test Kunde (Beispiel) – erfundene Anschrift",
				"TESTRECHNUNG Nr. TEST-AR-0001 – Datum 30.12.2026",
				"Testleistung                         1,97 EUR",
				"zzgl. 19 % USt                       0,37 EUR",
				"Gesamt                               2,34 EUR",
			],
			[
				"Seite 2 der Testrechnung TEST-AR-0001 (ohne Inhalt).",
				"Dieses Dokument dient nur der technischen Prüfung eines Uploads.",
			],
		],
	),
	"TEST_SO_0001.pdf": (
		"TEST-0003",
		[
			[
				"Testbeleg (Beispiel) – sonstiger Beleg",
				"TESTBELEG Nr. TEST-SO-0001 – Datum 30.12.2026",
				"Testbetrag                           3,45 EUR",
				"Dieses Dokument dient nur der technischen Prüfung eines Uploads.",
			]
		],
	),
}


def write_pdfs(target: Path) -> list[Path]:
	target.mkdir(parents=True, exist_ok=True)
	for name, (test_no, body) in DOCUMENTS.items():
		(target / name).write_bytes(document(test_no, body))
	return [target / name for name in DOCUMENTS]


def main() -> None:
	for path in write_pdfs(Path(__file__).parent / "pdfs"):
		print(path)


if __name__ == "__main__":
	main()
