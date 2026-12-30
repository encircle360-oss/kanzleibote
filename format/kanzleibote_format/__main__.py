"""The command line of kanzleibote-format.

    kanzleibote-format check INPUT.json --out DIR    check everything and name what would be written; writes nothing
    kanzleibote-format build INPUT.json --out DIR    write the package(s), the batch and the state of the document ids;
                                                      for the new store version the batch without links and the plain files
    kanzleibote-format plain INPUT.json --out DIR    write the document files alone, without XML

The state of the document ids is kept outside the output folder, by default in $KANZLEIBOTE_STATE_DIR or the user's
data folder (~/.local/share/kanzleibote), one file per data set; --state names another file.

Exit codes: 0 written (or, for check, everything holds); 2 refused, every problem is listed and nothing is written;
3 wrong use of the command line; 4 another build of the same data set holds the state; 5 a file could not be read or
written, and no file of the hand-over was written.
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from kanzleibote_format import __version__, document_ids, document_package, handover, model
from kanzleibote_format.errors import HandoverRefused

REFUSED = 2
USAGE = 3
BUSY = 4
FILE_ERROR = 5


class Parser(argparse.ArgumentParser):
	"""Wrong use of the command line exits with its own code, apart from a refusal of the input."""

	def error(self, message: str):
		self.print_usage(sys.stderr)
		self.exit(USAGE, f"{self.prog}: error: {message}\n")


def parser() -> argparse.ArgumentParser:
	main_parser = Parser(
		prog="kanzleibote-format", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
	)
	main_parser.add_argument("--version", action="version", version=f"kanzleibote-format {__version__}")
	commands = main_parser.add_subparsers(dest="command", required=True, parser_class=Parser)
	for name, text in (
		("build", "write the package(s), the batch and the state of the document ids"),
		("check", "check everything and name what would be written; writes nothing"),
	):
		command = commands.add_parser(name, help=text)
		command.add_argument("input", type=Path, help="the hand-over input (JSON, kanzleibote-handover/1)")
		command.add_argument("--out", type=Path, required=True, help="the folder the files are written into")
		command.add_argument(
			"--state",
			type=Path,
			help="the state of the document ids (default: one file per data set in $KANZLEIBOTE_STATE_DIR or "
			"~/.local/share/kanzleibote); never inside --out; keep it safe",
		)
		command.add_argument(
			"--created-at", help="a fixed creation time, ISO format (for reproducible output)"
		)
		command.add_argument(
			"--max-package-mb",
			type=int,
			default=document_package.DEFAULT_PACKAGE_BYTES // 1_000_000,
			help="split packages above this size in MB (default 100, the recommendation; at most 465)",
		)
		command.add_argument(
			"--extended-file-types",
			action="store_true",
			help="also allow BMP, CSV, DOC(X), ODT, ODS, PKCS7, RTF, TXT, XLS(X) (previous store version only)",
		)
		command.add_argument(
			"--reissue-changed",
			action="store_true",
			help="issue a new document id for a document whose files changed since its id was issued",
		)
		command.add_argument(
			"--require-schema",
			action="store_true",
			help="refuse when document.xml cannot be checked against the vendor's schema instead of warning",
		)
		command.add_argument(
			"--wait",
			type=float,
			default=document_ids.DEFAULT_LOCK_SECONDS,
			help="seconds to wait for another build of the same data set (default 30)",
		)
	command = commands.add_parser("plain", help="write the document files alone (no XML), after the checks")
	command.add_argument("input", type=Path, help="the hand-over input (JSON, kanzleibote-handover/1)")
	command.add_argument("--out", type=Path, required=True, help="the folder the files are written into")
	command.add_argument("--extended-file-types", action="store_true")
	return main_parser


def _refused(problems: list[str]) -> int:
	print("Refused. Nothing was written.", file=sys.stderr)
	for problem in problems:
		print(f"  - {problem}", file=sys.stderr)
	return REFUSED


def _inside(path: Path, folder: Path) -> bool:
	return path.resolve().is_relative_to(folder.resolve())


def _states_in(out: Path, state: Path | None) -> list[str]:
	"""A state of document ids inside the output folder would be delivered, cleaned or deleted with the files."""
	found = []
	if state is not None and _inside(state, out):
		found.append(f"--state {state} lies inside the output folder {out}")
	if out.is_dir():
		found += [
			f"{path} is a state of document ids inside the output folder"
			for path in sorted(out.glob("*.json"))
			if document_ids.is_state(path)
		]
	if found:
		found.append(
			"a state of document ids is kept outside the folder a hand-over is written into; move it to "
			f"{document_ids.state_dir()} (or name it with --state) and write the hand-over into a folder without it"
		)
	return found


def _print(result: handover.Handover, paths: list[Path], state: Path | None, done: bool) -> None:
	for warning in result.warnings:
		print(f"warning: {warning}", file=sys.stderr)
	verb = "Wrote" if done else "Would write"
	print(f"{verb} {result.documents} documents and {result.bookings} booking rows:")
	for path in [*paths, *([state] if state is not None else [])]:
		print(f"  {path}")


def _plain(arguments) -> int:
	period = model.load_file(arguments.input)
	result = handover.build_plain(period, arguments.extended_file_types)
	paths = handover.write(result, arguments.out)
	_print(result, paths, None, True)
	return 0


def _build(arguments) -> int:
	period = model.load_file(arguments.input)
	state = arguments.state or document_ids.default_state_path(period.company.client, period.purpose)
	options = {
		"created_at": datetime.fromisoformat(arguments.created_at) if arguments.created_at else None,
		"max_package_bytes": arguments.max_package_mb * 1_000_000,
		"extended_types": arguments.extended_file_types,
		"reissue_changed": arguments.reissue_changed,
		"require_schema": arguments.require_schema,
	}
	if arguments.command == "check":
		ids = document_ids.load_file(state, period.company.client, period.purpose)
		result = handover.build_package(period, ids, **options)
		_print(result, [arguments.out / name for name in result.names()], state, False)
		return 0
	with document_ids.locked(state, arguments.wait):
		ids = document_ids.load_file(state, period.company.client, period.purpose)
		result = handover.build_package(period, ids, **options)
		document_ids.save_file(result.document_ids, state)
		paths = handover.write(result, arguments.out)
		document_ids.save_file(result.document_ids.confirmed(), state)
	_print(result, paths, state, True)
	return 0


def main(argv: list[str] | None = None) -> int:
	arguments = parser().parse_args(argv)
	if arguments.command != "check":
		found = _states_in(arguments.out, getattr(arguments, "state", None))
		if found:
			return _refused(found)
	try:
		return _plain(arguments) if arguments.command == "plain" else _build(arguments)
	except HandoverRefused as exc:
		return _refused(exc.problems)
	except document_ids.StateBusy as exc:
		print(f"Busy. Nothing was written: {exc}", file=sys.stderr)
		return BUSY
	except OSError as exc:
		print(
			f"A file could not be read or written: {exc}. The files of a hand-over are written all or none; "
			"ids issued by this run stay in the state as pending.",
			file=sys.stderr,
		)
		return FILE_ERROR


if __name__ == "__main__":
	sys.exit(main())
