"""The command line of kanzleibote-format.

    kanzleibote-format check INPUT.json --out DIR    check everything and name what would be written; writes nothing
    kanzleibote-format build INPUT.json --out DIR    write the package(s), the batch and the state of the document ids;
                                                      for the new store version the batch without links and the plain files
    kanzleibote-format plain INPUT.json --out DIR    write the document files alone, without XML

Exit code 0: written (or, for check, everything holds); 2: refused, every problem is listed and nothing is written.
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from kanzleibote_format import __version__, document_ids, document_package, handover, model
from kanzleibote_format.errors import HandoverRefused

REFUSED = 2


def parser() -> argparse.ArgumentParser:
	main_parser = argparse.ArgumentParser(
		prog="kanzleibote-format", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
	)
	main_parser.add_argument("--version", action="version", version=f"kanzleibote-format {__version__}")
	commands = main_parser.add_subparsers(dest="command", required=True)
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
			help="the state of the document ids (default: OUT/document-ids.json, OUT/document-ids.test.json for a "
			"test period); keep one per data set and keep it safe",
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
	command = commands.add_parser("plain", help="write the document files alone (no XML), after the checks")
	command.add_argument("input", type=Path, help="the hand-over input (JSON, kanzleibote-handover/1)")
	command.add_argument("--out", type=Path, required=True, help="the folder the files are written into")
	command.add_argument("--extended-file-types", action="store_true")
	return main_parser


def _refused(exc: HandoverRefused) -> int:
	print("Refused. Nothing was written.", file=sys.stderr)
	for problem in exc.problems:
		print(f"  - {problem}", file=sys.stderr)
	return REFUSED


def main(argv: list[str] | None = None) -> int:
	arguments = parser().parse_args(argv)
	try:
		period = model.load_file(arguments.input)
		if arguments.command == "plain":
			result = handover.build_plain(period, arguments.extended_file_types)
			state = None
		else:
			state = arguments.state or arguments.out / document_ids.state_file_name(period.purpose)
			result = handover.build_package(
				period,
				document_ids.load_file(state, period.company.client, period.purpose),
				created_at=datetime.fromisoformat(arguments.created_at) if arguments.created_at else None,
				max_package_bytes=arguments.max_package_mb * 1_000_000,
				extended_types=arguments.extended_file_types,
				reissue_changed=arguments.reissue_changed,
			)
	except HandoverRefused as exc:
		return _refused(exc)
	for warning in result.warnings:
		print(f"warning: {warning}", file=sys.stderr)
	if arguments.command == "check":
		print(f"Would write {result.documents} documents and {result.bookings} booking rows:")
		paths = [arguments.out / name for name in result.names()]
	else:
		paths = handover.write(result, arguments.out)
		if result.document_ids is not None:
			document_ids.save_file(result.document_ids, state)
		print(f"Wrote {result.documents} documents and {result.bookings} booking rows:")
	for path in [*paths, *([state] if result.document_ids is not None else [])]:
		print(f"  {path}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
