#!/usr/bin/env python3
"""Render terminal output as an SVG picture of a terminal window, for the pictures of the documentation.

The pictures under docs/bilder are made by this script from captured or generated text, never by hand, so that
anyone can make them again. Plain text and the ANSI colour codes 30-37, 90-97, bold and reset are understood;
every other escape sequence is dropped.

	python3 scripts/render_terminal.py --title "kanzleibote-connector" input.txt docs/bilder/banner.svg
"""

import argparse
import html
import re
import sys
from pathlib import Path

ANSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z])")
BACKGROUND = "#1e2127"
FOREGROUND = "#dcdfe4"
COLOURS = {
	30: "#5c6370",
	31: "#e06c75",
	32: "#98c379",
	33: "#e5c07b",
	34: "#61afef",
	35: "#c678dd",
	36: "#56b6c2",
	37: "#dcdfe4",
}
COLOURS |= {code + 60: colour for code, colour in COLOURS.items()}
CHAR_WIDTH = 8.4
LINE_HEIGHT = 18
PADDING = 16
TITLE_BAR = 30


def spans(line: str) -> list[tuple[str, str, bool]]:
	"""The runs of text of one line with their colour and weight."""
	result, colour, bold, position = [], FOREGROUND, False, 0
	for match in ANSI.finditer(line):
		if match.start() > position:
			result.append((line[position : match.start()], colour, bold))
		position = match.end()
		if match[2] != "m":
			continue
		for part in (match[1] or "0").split(";"):
			code = int(part or 0)
			if code == 0:
				colour, bold = FOREGROUND, False
			elif code == 1:
				bold = True
			elif code in COLOURS:
				colour = COLOURS[code]
	if position < len(line):
		result.append((line[position:], colour, bold))
	return result


def render(text: str, title: str, columns: int | None = None) -> str:
	lines = text.expandtabs(8).rstrip("\n").split("\n")
	visible = [ANSI.sub("", line) for line in lines]
	width_chars = columns or max([len(line) for line in visible] + [40])
	width = round(width_chars * CHAR_WIDTH + 2 * PADDING)
	height = TITLE_BAR + len(lines) * LINE_HEIGHT + 2 * PADDING
	out = [
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
		f'<rect width="{width}" height="{height}" rx="8" fill="{BACKGROUND}"/>',
		f'<rect width="{width}" height="{TITLE_BAR}" rx="8" fill="#2c313a"/>',
		f'<rect y="{TITLE_BAR - 8}" width="{width}" height="8" fill="#2c313a"/>',
	]
	for index, colour in enumerate(("#e06c75", "#e5c07b", "#98c379")):
		out.append(f'<circle cx="{18 + index * 20}" cy="{TITLE_BAR / 2}" r="6" fill="{colour}"/>')
	out.append(
		f'<text x="{width / 2}" y="{TITLE_BAR / 2 + 5}" fill="#9da5b4" font-family="sans-serif" font-size="13" '
		f'text-anchor="middle">{html.escape(title)}</text>'
	)
	out.append(
		'<g font-family="DejaVu Sans Mono, Menlo, Consolas, monospace" font-size="14" xml:space="preserve">'
	)
	for number, line in enumerate(lines):
		y = TITLE_BAR + PADDING + (number + 1) * LINE_HEIGHT - 4
		x = PADDING
		for chunk, colour, bold in spans(line):
			weight = ' font-weight="bold"' if bold else ""
			out.append(f'<text x="{x:.1f}" y="{y}" fill="{colour}"{weight}>{html.escape(chunk)}</text>')
			x += len(chunk) * CHAR_WIDTH
	out.append("</g></svg>")
	return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("input", help="text file, or - for standard input")
	parser.add_argument("output", help="SVG file to write")
	parser.add_argument("--title", default="terminal")
	parser.add_argument("--columns", type=int, help="fixed width in characters")
	args = parser.parse_args(argv)
	text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
	Path(args.output).write_text(render(text, args.title, args.columns), encoding="utf-8")
	return 0


if __name__ == "__main__":
	sys.exit(main())
