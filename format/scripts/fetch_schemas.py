"""Fetch the vendor's schema files of document.xml from its developer portal into a local cache.

The vendor's terms reserve the distribution of the contents of its developer portal, so the schema files are never
committed. Run this once per machine (the CI runs it before the tests); the package and the tests find the files in
$KANZLEIBOTE_XSD_DIR or in ~/.cache/kanzleibote/xsd.

Usage: python scripts/fetch_schemas.py [--target DIR] [--url URL] [--sha256 HEX]

Exit code 0: fetched; 3: the address could not be read (an outage; the tests that need the schema are skipped);
1: the download is not what is pinned (another SHA-256, no ZIP, a file missing), which means the vendor changed it.
"""

import argparse
import sys
from pathlib import Path

from kanzleibote_format import schema

UNREACHABLE = 3


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(
		description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
	)
	parser.add_argument("--target", type=Path, default=None, help="the folder (default: the cache)")
	parser.add_argument("--url", default=schema.URL)
	parser.add_argument(
		"--sha256", default=schema.SHA256, help="the expected SHA-256 of the ZIP; empty to skip"
	)
	arguments = parser.parse_args(argv)
	try:
		written = schema.fetch(arguments.url, arguments.sha256 or None, arguments.target)
	except schema.SchemaUnreachable as exc:
		print(exc, file=sys.stderr)
		return UNREACHABLE
	except schema.SchemaUnavailable as exc:
		print(exc, file=sys.stderr)
		return 1
	for path in written:
		print(path)
	return 0


if __name__ == "__main__":
	sys.exit(main())
