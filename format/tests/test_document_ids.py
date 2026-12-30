import json
import re
import zipfile

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format.errors import HandoverRefused

GUID_RE = re.compile(r"[0-9A-F]{8}-[0-9A-F]{4}-4[0-9A-F]{3}-[89AB][0-9A-F]{3}-[0-9A-F]{12}")


def guids_in(result):
	with zipfile.ZipFile(result.packages[0]) as zf:
		return re.findall(r'guid="([^"]+)"', zf.read("document.xml").decode())


def test_second_run_reuses_every_guid(example, tmp_path):
	inp, _, out, _ = example
	state = tmp_path / "fresh-state.json"
	first = guids_in(build(inp, out, state, created_at=CREATED_AT))
	second = guids_in(build(inp, out, state, created_at=CREATED_AT))
	assert first == second
	assert len(set(first)) == 4
	assert all(GUID_RE.fullmatch(g) for g in first)


def test_new_voucher_gets_new_guid_and_old_ones_stay(write_input, tmp_path):
	state = tmp_path / "s.json"
	inp = write_input(lambda d: None)
	before = json.loads(json.dumps(guids_in(build(inp, tmp_path / "o", state, created_at=CREATED_AT))))

	def add(d):
		v = dict(d["vouchers"][3], id="JV-NEW", number="BK-2026-0012")
		d["vouchers"].append(v)
		d["bookings"].append(dict(d["bookings"][5], voucher="JV-NEW", document_number="BK-2026-0012"))

	after = guids_in(build(write_input(add), tmp_path / "o", state, created_at=CREATED_AT))
	assert set(before) <= set(after)
	assert len(set(after)) == 5


def test_changed_file_is_refused_and_can_be_reissued(example):
	inp, state, out, _ = example
	old = json.loads(state.read_text())["documents"]["incoming_invoice|ER-2026-0041"]["guid"]
	pdf = inp.parent / "pdfs" / "er-2026-0041.pdf"
	pdf.write_bytes(pdf.read_bytes() + b"%changed\n")
	with pytest.raises(HandoverRefused, match="files changed"):
		build(inp, out, state, created_at=CREATED_AT)
	assert json.loads(state.read_text())["documents"]["incoming_invoice|ER-2026-0041"]["guid"] == old

	build(inp, out, state, created_at=CREATED_AT, reissue_changed=True)
	entry = json.loads(state.read_text())["documents"]["incoming_invoice|ER-2026-0041"]
	assert entry["guid"] != old and entry["superseded"] == [old]
	assert entry["guid"] in out.joinpath("EXTF_Buchungsstapel_2026-11.csv").read_bytes().decode("cp1252")


def test_refused_run_writes_no_state(write_input, tmp_path):
	state = tmp_path / "s.json"
	inp = write_input(lambda d: d["bookings"][0].update(amount="99.00"))
	with pytest.raises(HandoverRefused):
		build(inp, tmp_path / "o", state, created_at=CREATED_AT)
	assert not state.exists()
	assert not (tmp_path / "o").exists()


def test_state_of_another_client_is_refused(example):
	inp, state, out, _ = example
	data = json.loads(state.read_text())
	data["client"] = "9999/9"
	state.write_text(json.dumps(data))
	with pytest.raises(HandoverRefused, match="belongs to client"):
		build(inp, out, state, created_at=CREATED_AT)
