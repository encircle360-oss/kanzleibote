"""The command line: check writes nothing, build writes the files and the state, plain the documents alone; a refusal
exits with 2, lists every problem and writes nothing."""

import json
import subprocess
import sys

import pytest

from kanzleibote_format import __version__
from kanzleibote_format.__main__ import main


def test_check_writes_nothing(example, capsys):
	inp, state, out, _ = example
	before = state.read_bytes()
	assert main(["check", str(inp), "--out", str(out), "--state", str(state)]) == 0
	assert not out.exists()
	assert state.read_bytes() == before
	printed = capsys.readouterr().out
	assert "Would write 4 documents and 6 booking rows" in printed
	assert str(out / "EXTF_Buchungsstapel_2026-11.csv") in printed


def test_build_and_refusal_exit_codes(example, capsys):
	inp, state, out, data = example
	argv = [
		"build",
		str(inp),
		"--out",
		str(out),
		"--state",
		str(state),
		"--created-at",
		"2026-12-01T09:00:00",
	]
	assert main(argv) == 0
	assert (out / "EXTF_Buchungsstapel_2026-11.csv").exists()
	assert (out / "package-2026-11.zip").exists()
	assert "Wrote 4 documents" in capsys.readouterr().out
	data["bookings"][0]["amount"] = "1.00"
	inp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	assert main(["build", str(inp), "--out", str(out / "second"), "--state", str(state)]) == 2
	err = capsys.readouterr().err
	assert "Refused. Nothing was written." in err and "does not balance" in err
	assert not (out / "second").exists()


def test_build_keeps_the_state_beside_the_files_by_default(example, capsys):
	inp, _, out, _ = example
	assert main(["build", str(inp), "--out", str(out), "--max-package-mb", "1"]) == 0
	assert json.loads((out / "document-ids.json").read_text(encoding="utf-8"))["client"] == "1001/1"
	assert "warning: document.xml was not checked against the vendor's schema" in capsys.readouterr().err


def test_build_with_options(write_input, tmp_path):
	def mutate(d):
		(tmp_path / "variant" / "pdfs" / "note.txt").write_bytes(b"invented note")
		d["vouchers"][3]["attachments"] = ["pdfs/note.txt"]

	inp = write_input(mutate)
	out = tmp_path / "o"
	assert main(["build", str(inp), "--out", str(out)]) == 2
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types"]) == 0
	(tmp_path / "variant" / "pdfs" / "note.txt").write_bytes(b"changed note")
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types"]) == 2
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types", "--reissue-changed"]) == 0
	state = json.loads((out / "document-ids.json").read_text(encoding="utf-8"))
	assert len(state["documents"]["other|BK-2026-0011"]["superseded"]) == 1


def test_new_store_version_builds_a_batch_without_links_and_the_plain_files(write_input, tmp_path, capsys):
	inp = write_input(lambda d: d["company"].update(store_version="new"))
	assert main(["check", str(inp), "--out", str(tmp_path / "o")]) == 0
	assert not (tmp_path / "o").exists()
	assert "Would write 4 documents and 6 booking rows" in capsys.readouterr().out
	assert main(["build", str(inp), "--out", str(tmp_path / "o")]) == 0
	names = sorted(path.name for path in (tmp_path / "o").iterdir())
	assert "EXTF_Buchungsstapel_2026-11.csv" in names and len(names) == 6
	assert "document-ids.json" not in names and not any(name.startswith("package-") for name in names)
	captured = capsys.readouterr()
	assert "document-ids.json" not in captured.out and "no document links" in captured.err
	assert main(["plain", str(inp), "--out", str(tmp_path / "p"), "--extended-file-types"]) == 0
	assert len(list((tmp_path / "p").iterdir())) == 5
	assert "Wrote 4 documents and 0 booking rows" in capsys.readouterr().out


def test_unreadable_input_is_refused(tmp_path, capsys):
	(tmp_path / "input.json").write_text("{", encoding="utf-8")
	assert main(["plain", str(tmp_path / "input.json"), "--out", str(tmp_path / "p")]) == 2
	assert "cannot read input" in capsys.readouterr().err


def test_version_and_help(capsys):
	with pytest.raises(SystemExit) as exit_:
		main(["--version"])
	assert exit_.value.code == 0
	assert f"kanzleibote-format {__version__}" in capsys.readouterr().out


def test_runs_as_a_module(example):
	inp, state, out, _ = example
	completed = subprocess.run(  # noqa: S603 -- the interpreter of the tests with fixed arguments
		[
			sys.executable,
			"-m",
			"kanzleibote_format",
			"check",
			str(inp),
			"--out",
			str(out),
			"--state",
			str(state),
		],
		capture_output=True,
		text=True,
		check=False,
	)
	assert completed.returncode == 0, completed.stderr
	assert "Would write 4 documents" in completed.stdout
