"""The command line: check writes nothing, build writes the files and the state outside the output folder, plain the
documents alone; a refusal exits with 2, wrong use with 3, a held state with 4 and a file error with 5, and none of
them leaves a part of a hand-over behind."""

import json
import os
import subprocess
import sys
import threading

import pytest

from kanzleibote_format import __version__, document_ids, handover
from kanzleibote_format.__main__ import BUSY, FILE_ERROR, USAGE, main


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


def test_build_keeps_the_state_outside_the_output_folder_by_default(example, state_dir, capsys):
	inp, _, out, _ = example
	assert main(["build", str(inp), "--out", str(out), "--max-package-mb", "1", "--new-state"]) == 0
	state = state_dir / "document-ids-1001-1.json"
	assert json.loads(state.read_text(encoding="utf-8"))["client"] == "1001/1"
	assert not any(path.suffix == ".json" for path in out.iterdir())
	assert "warning: document.xml was not checked against the vendor's schema" in capsys.readouterr().err


def test_the_default_place_of_the_state(monkeypatch, tmp_path):
	monkeypatch.delenv("KANZLEIBOTE_STATE_DIR")
	monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
	assert document_ids.default_state_path("1001/1", "test") == (
		tmp_path / "data" / "kanzleibote" / "document-ids-1001-1.test.json"
	)
	monkeypatch.delenv("XDG_DATA_HOME")
	monkeypatch.setenv("HOME", str(tmp_path))
	assert document_ids.state_dir() == tmp_path / ".local" / "share" / "kanzleibote"


def test_build_and_then_plain_into_one_folder_keeps_the_state_and_the_ids(write_input, tmp_path, state_dir):
	"""A plain hand-over removes only the files of its own earlier write; the state never lies in the folder."""
	inp = write_input(lambda d: None)
	out = tmp_path / "o"
	(tmp_path / "o").mkdir()
	(out / "notes.txt").write_text("kept", encoding="utf-8")
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 0
	state = state_dir / "document-ids-1001-1.json"
	first = json.loads(state.read_text(encoding="utf-8"))
	assert main(["plain", str(inp), "--out", str(out)]) == 0
	assert (out / "notes.txt").read_text(encoding="utf-8") == "kept"
	assert not (out / "package-2026-11.zip").exists()
	assert main(["build", str(inp), "--out", str(out)]) == 0
	assert json.loads(state.read_text(encoding="utf-8"))["vouchers"] == first["vouchers"]


@pytest.mark.parametrize("inside", ["--state", "file"])
def test_a_state_inside_the_output_folder_is_refused(example, tmp_path, capsys, inside):
	inp, state, out, _ = example
	out.mkdir()
	argv = ["build", str(inp), "--out", str(out)]
	if inside == "--state":
		argv += ["--state", str(out / "ids.json")]
	else:
		(out / "document-ids.json").write_bytes(state.read_bytes())
	assert main(argv) == 2
	err = capsys.readouterr().err
	assert "inside the output folder" in err and "kept outside the folder" in err
	assert sorted(path.name for path in out.iterdir()) == (
		[] if inside == "--state" else ["document-ids.json"]
	)
	assert main(["plain", str(inp), "--out", str(out)]) == (0 if inside == "--state" else 2)


def test_the_state_is_saved_before_the_files_and_confirmed_after(example, monkeypatch, tmp_path):
	"""An id issued and never used does no harm; an id used and forgotten uploads a duplicate."""
	inp, _, out, _ = example
	state = tmp_path / "fresh.json"
	state.write_text(
		json.dumps(
			{"format": "kanzleibote-document-ids/2", "client": "1001/1", "purpose": "real", "vouchers": {}}
		),
		encoding="utf-8",
	)

	def crash(*_):
		raise OSError("disk full")

	monkeypatch.setattr(handover.shutil, "copyfile", crash)
	monkeypatch.setattr(handover.Path, "write_bytes", crash)
	assert main(["build", str(inp), "--out", str(out), "--state", str(state)]) == FILE_ERROR
	saved = json.loads(state.read_text(encoding="utf-8"))
	assert len(saved["vouchers"]) == 4 and all(entry["pending"] for entry in saved["vouchers"].values())
	assert [path.name for path in out.iterdir()] == []
	monkeypatch.undo()
	os.environ["KANZLEIBOTE_XSD_DIR"] = str(tmp_path / "no-schema")
	assert main(["build", str(inp), "--out", str(out), "--state", str(state)]) == 0
	again = json.loads(state.read_text(encoding="utf-8"))["vouchers"]
	assert {key: entry["guid"] for key, entry in again.items()} == {
		key: entry["guid"] for key, entry in saved["vouchers"].items()
	}
	assert not any("pending" in entry for entry in again.values())


def test_a_second_build_of_the_same_data_set_waits_for_the_first(example, tmp_path, capsys):
	inp, state, out, _ = example
	holding = threading.Event()
	release = threading.Event()

	def hold():
		with document_ids.locked(state):
			holding.set()
			release.wait(5)

	thread = threading.Thread(target=hold)
	thread.start()
	holding.wait(5)
	try:
		assert main(["build", str(inp), "--out", str(out), "--state", str(state), "--wait", "0.2"]) == BUSY
		assert "another build of the same data set" in capsys.readouterr().err
		assert not out.exists()
	finally:
		release.set()
		thread.join()
	assert main(["build", str(inp), "--out", str(out), "--state", str(state), "--wait", "0.2"]) == 0


def test_wrong_use_has_its_own_exit_code(capsys):
	with pytest.raises(SystemExit) as exit_:
		main(["build"])
	assert exit_.value.code == USAGE
	assert "error:" in capsys.readouterr().err


def test_build_with_options(write_input, tmp_path):
	def mutate(d):
		(tmp_path / "variant" / "pdfs" / "note.txt").write_bytes(b"invented note")
		d["vouchers"][3]["attachments"] = ["pdfs/note.txt"]

	inp = write_input(mutate)
	out = tmp_path / "o"
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 2
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types", "--new-state"]) == 0
	(tmp_path / "variant" / "pdfs" / "note.txt").write_bytes(b"changed note")
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types"]) == 2
	assert main(["build", str(inp), "--out", str(out), "--extended-file-types", "--reissue-changed"]) == 0
	state = json.loads(document_ids.default_state_path("1001/1", "real").read_text(encoding="utf-8"))
	assert len(state["vouchers"]["other|BK-2026-0011"]["superseded"]) == 1


def test_new_store_version_builds_a_batch_without_links_and_the_plain_files(write_input, tmp_path, capsys):
	inp = write_input(lambda d: d["company"].update(store_version="new"))
	assert main(["check", str(inp), "--out", str(tmp_path / "o")]) == 0
	assert not (tmp_path / "o").exists()
	assert "Would write 4 documents and 6 booking rows" in capsys.readouterr().out
	assert main(["build", str(inp), "--out", str(tmp_path / "o"), "--new-state"]) == 0
	names = sorted(path.name for path in (tmp_path / "o").iterdir())
	assert "EXTF_Buchungsstapel_2026-11.csv" in names and len(names) == 6
	assert not any(name.startswith("package-") for name in names)
	assert "no document links" in capsys.readouterr().err
	state = json.loads(document_ids.default_state_path("1001/1", "real").read_text(encoding="utf-8"))
	assert {entry["guid"] for entry in state["vouchers"].values()} == {None}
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


def test_a_missing_state_is_never_taken_for_a_new_data_set(example, state_dir, monkeypatch, tmp_path, capsys):
	"""The same build with another home folder must not start a fresh state and issue every id again."""
	inp, _, out, _ = example
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 0
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 2
	assert "--new-state is given, but the state" in capsys.readouterr().err
	monkeypatch.setenv("KANZLEIBOTE_STATE_DIR", str(tmp_path / "elsewhere"))
	assert main(["build", str(inp), "--out", str(out)]) == 2
	assert "there is no state of document ids for data set 1001/1" in capsys.readouterr().err
	assert main(["check", str(inp), "--out", str(out)]) == 0
	assert "build would be refused" in capsys.readouterr().err
	before = (out / "package-2026-11.zip").read_bytes()
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 2
	assert "were written with the state of document ids" in capsys.readouterr().err
	assert (out / "package-2026-11.zip").read_bytes() == before


def test_a_folder_of_one_data_set_refuses_the_files_of_another(write_input, tmp_path, capsys):
	out = tmp_path / "o"
	assert main(["build", str(write_input(lambda d: None)), "--out", str(out), "--new-state"]) == 0
	other = write_input(lambda d: d["company"].update(client_number=2))
	assert main(["build", str(other), "--out", str(out), "--new-state"]) == 2
	assert "holds the files of data set 1001/1 (real)" in capsys.readouterr().err
	assert main(["plain", str(other), "--out", str(out)]) == 2
	assert handover.manifest_path(out).parent == out.parent and not (out / ".kanzleibote-files.json").exists()


def test_a_creation_time_that_is_no_date_is_wrong_use(example, capsys):
	inp, state, out, _ = example
	with pytest.raises(SystemExit) as exit_:
		main(["build", str(inp), "--out", str(out), "--state", str(state), "--created-at", "x"])
	assert exit_.value.code == USAGE
	assert "no ISO date and time" in capsys.readouterr().err


def test_a_refused_build_with_a_new_state_leaves_no_state_behind(example, monkeypatch, tmp_path, capsys):
	"""Otherwise a third build with that state would issue every id again."""
	inp, _, out, _ = example
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 0
	elsewhere = tmp_path / "elsewhere"
	monkeypatch.setenv("KANZLEIBOTE_STATE_DIR", str(elsewhere))
	assert main(["build", str(inp), "--out", str(out), "--new-state"]) == 2
	assert not (elsewhere / "document-ids-1001-1.json").exists()
	assert main(["build", str(inp), "--out", str(tmp_path / "fresh")]) == 2
	assert "there is no state of document ids" in capsys.readouterr().err


def test_a_failed_build_with_a_new_state_removes_only_the_state_it_created(example, monkeypatch, tmp_path):
	inp, state, out, _ = example

	def full(*_):
		raise OSError("disk full")

	monkeypatch.setattr(handover.shutil, "copyfile", full)
	monkeypatch.setattr(handover.Path, "write_bytes", full)
	created = tmp_path / "created.json"
	assert main(["build", str(inp), "--out", str(out), "--state", str(created), "--new-state"]) == FILE_ERROR
	assert not created.exists()
	assert main(["build", str(inp), "--out", str(tmp_path / "o2"), "--state", str(state)]) == FILE_ERROR
	assert state.exists()
