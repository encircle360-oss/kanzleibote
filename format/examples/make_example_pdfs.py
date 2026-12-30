"""Write the small, invented PDFs of the example period without any third-party library.

Usage: python examples/make_example_pdfs.py   (writes examples/period-2026-11/pdfs/*.pdf)
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Line:
	text: str
	size: int = 11
	bold: bool = False
	red: bool = False
	y: int | None = None  # absolute baseline; None = below the previous line


def _esc(s: str) -> bytes:
	return s.encode("cp1252").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def pdf_pages(pages: list[list[Line]]) -> bytes:
	"""An A4 PDF, one list of lines per page, Helvetica in WinAnsi encoding (umlauts, en dash)."""
	streams = []
	for lines in pages:
		parts, y = [], 790
		for ln in lines:
			if ln.y is not None:
				y = ln.y
			font = b"/F2" if ln.bold else b"/F1"
			colour = b"0.8 0 0 rg" if ln.red else b"0 0 0 rg"
			parts.append(
				colour
				+ b" BT "
				+ font
				+ b" "
				+ str(ln.size).encode()
				+ b" Tf 40 "
				+ str(y).encode()
				+ b" Td ("
				+ _esc(ln.text)
				+ b") Tj ET"
			)
			y -= int(ln.size * 1.5)
		streams.append(b"\n".join(parts))

	n_pages = len(pages)
	page_ids = [5 + 2 * i for i in range(n_pages)]
	objects: dict[int, bytes] = {
		1: b"<< /Type /Catalog /Pages 2 0 R >>",
		2: b"<< /Type /Pages /Kids ["
		+ b" ".join(f"{p} 0 R".encode() for p in page_ids)
		+ b"] /Count "
		+ str(n_pages).encode()
		+ b" >>",
		3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
		4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
	}
	for pid, stream in zip(page_ids, streams, strict=False):
		objects[pid] = (
			b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents "
			+ str(pid + 1).encode()
			+ b" 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>"
		)
		objects[pid + 1] = (
			b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
		)
	out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
	offsets = {}
	for n in sorted(objects):
		offsets[n] = len(out)
		out += f"{n} 0 obj\n".encode() + objects[n] + b"\nendobj\n"
	xref = len(out)
	size = max(objects) + 1
	out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
	out += b"".join(f"{offsets[n]:010d} 00000 n \n".encode() for n in range(1, size))
	out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
	return bytes(out)


def minimal_pdf(lines: list[str]) -> bytes:
	"""A one-page PDF with plain lines."""
	return pdf_pages([[Line(text) for text in lines]])


EXAMPLES = {
	"er-2026-0041.pdf": [
		"Papierwaren Fiktiv GmbH - Musterweg 1 - 99999 Beispielstadt",
		"RECHNUNG Nr. PF-77812 (Beispieldaten, erfunden)",
		"Datum: 03.11.2026",
		"Kopierpapier und Bürobedarf          100,00 EUR",
		"zzgl. 19 % USt                        19,00 EUR",
		"Gesamt                               119,00 EUR",
	],
	"er-2026-0042.pdf": [
		"Fachbuch & Software Erfunden KG - Testallee 7 - 99998 Musterhausen",
		"RECHNUNG Nr. 2026-5531 (Beispieldaten, erfunden)",
		"Datum: 10.11.2026",
		"Fachbuch (7 % USt)                    53,50 EUR brutto",
		"Software-Abo (19 % USt)              119,00 EUR brutto",
		"Gesamt                               172,50 EUR",
	],
	"er-2026-0042-lieferschein.pdf": [
		"Fachbuch & Software Erfunden KG",
		"LIEFERSCHEIN zu Rechnung 2026-5531 (Beispieldaten, erfunden)",
		"1 x Fachbuch, 1 x Software-Abo",
	],
	"ar-2026-0107.pdf": [
		"Beispiel Handel GmbH (erfunden) - Kranichweg 3 - 99997 Fiktivdorf",
		"RECHNUNG Nr. AR-2026-0107 an Müller & Söhne Beispiel OHG",
		"Datum: 18.11.2026 - fällig: 02.12.2026",
		"Beratungsleistung November           1.000,00 EUR",
		"zzgl. 19 % USt                       190,00 EUR",
		"Gesamt                             1.190,00 EUR",
	],
	"bank-2026-11.pdf": [
		"Beispielbank (erfunden) - Kontoauszug November 2026",
		"Kontoführungsentgelt                  12,50 EUR",
	],
}


def write_pdfs(target: Path) -> list[Path]:
	target.mkdir(parents=True, exist_ok=True)
	for name, lines in EXAMPLES.items():
		(target / name).write_bytes(minimal_pdf(lines))
	return [target / name for name in EXAMPLES]


def main() -> None:
	for path in write_pdfs(Path(__file__).parent / "period-2026-11" / "pdfs"):
		print(path)


if __name__ == "__main__":
	main()
