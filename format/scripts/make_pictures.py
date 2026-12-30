"""Make the pictures of the guide to the format package again, from the invented example periods.

It copies format/examples into a temporary folder, writes their PDFs, runs the command line for check, build, plain
and a refusal with a fixed creation time and the example's state of document ids, and renders what the command line
printed with scripts/render_terminal.py into docs/bilder/format-*.svg. The pictures show the standard output of a
command that succeeds and the error output of a refusal; warnings, which depend on the machine (for example whether the
vendor's schema is in the cache), are left out. format/tests/test_pictures.py checks that the pictures are current.

Usage: python format/scripts/make_pictures.py [--target DIR]
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FORMAT = Path(__file__).resolve().parent.parent
REPOSITORY = FORMAT.parent
EXAMPLES = FORMAT / "examples"
RENDERER = REPOSITORY / "scripts" / "render_terminal.py"
PICTURES = REPOSITORY / "docs" / "bilder"
CREATED_AT = "2026-12-01T09:00:00"
PROMPT = "\x1b[32m$\x1b[0m "


def _run(work: Path, arguments: list[str], stream: str) -> str:
	environment = {
		**os.environ,
		"PYTHONPATH": str(FORMAT),
		"KANZLEIBOTE_XSD_DIR": str(work / "no-schema"),
		"KANZLEIBOTE_STATE_DIR": str(work / "states"),
	}
	completed = subprocess.run(  # noqa: S603 -- this interpreter with fixed arguments
		[sys.executable, "-m", "kanzleibote_format", *arguments],
		cwd=work,
		env=environment,
		capture_output=True,
		text=True,
		check=False,
	)
	shown = completed.stdout if stream == "out" else completed.stderr
	return PROMPT + "kanzleibote-format " + " ".join(arguments) + "\n" + shown


def transcripts(work: Path) -> dict[str, str]:
	"""The text of each picture, by its name, made in the folder work."""
	sys.path.insert(0, str(EXAMPLES))
	sys.path.insert(0, str(EXAMPLES / "test-period"))
	import make_example_pdfs

	period = work / "period-2026-11"
	shutil.copytree(EXAMPLES / "period-2026-11", period)
	make_example_pdfs.write_pdfs(period / "pdfs")
	shutil.copyfile(period / "document-ids.json", work / "document-ids.json")
	check = _run(
		work, ["check", "period-2026-11/input.json", "--out", "out", "--state", "document-ids.json"], "out"
	)
	build = _run(
		work,
		[
			"build",
			"period-2026-11/input.json",
			"--out",
			"out",
			"--state",
			"document-ids.json",
			"--created-at",
			CREATED_AT,
		],
		"out",
	)
	data = json.loads((period / "input.json").read_text(encoding="utf-8"))
	data["company"]["store_version"] = "new"
	(period / "input-new-store.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	new_store = _run(
		work,
		[
			"build",
			"period-2026-11/input-new-store.json",
			"--out",
			"new-store",
			"--state",
			"document-ids-new-store.json",
			"--new-state",
		],
		"out",
	)
	plain = _run(work, ["plain", "period-2026-11/input-new-store.json", "--out", "plain"], "out")
	data = json.loads((period / "input.json").read_text(encoding="utf-8"))
	data["company"]["store_version"] = "previous"
	data["bookings"][0]["date"] = "2026-10-31"
	data["vouchers"][1]["currency"] = "USD"
	(period / "input-refused.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	refused = _run(work, ["build", "period-2026-11/input-refused.json", "--out", "out2"], "err")
	return {
		"format-check": check,
		"format-build": build,
		"format-build-new-store": new_store,
		"format-plain": plain,
		"format-refused": refused,
	}


def make(target: Path = PICTURES) -> list[Path]:
	target.mkdir(parents=True, exist_ok=True)
	written = []
	with tempfile.TemporaryDirectory() as folder:
		for name, text in transcripts(Path(folder)).items():
			source = Path(folder) / f"{name}.txt"
			source.write_text(text, encoding="utf-8")
			picture = target / f"{name}.svg"
			subprocess.run(  # noqa: S603 -- this interpreter with fixed arguments
				[sys.executable, str(RENDERER), "--title", "kanzleibote-format", str(source), str(picture)],
				check=True,
			)
			written.append(picture)
	return written


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(
		description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
	)
	parser.add_argument("--target", type=Path, default=PICTURES)
	for path in make(parser.parse_args(argv).target):
		print(path)
	return 0


if __name__ == "__main__":
	sys.exit(main())
