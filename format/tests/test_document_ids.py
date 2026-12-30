"""The state of the document ids: an id is issued once, kept across hand-overs and never shared by two vouchers;
earlier states are read in the current format."""

import json
import re
import sys
import zipfile
from pathlib import Path

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format import document_ids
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
	old = json.loads(state.read_text())["vouchers"]["incoming_invoice|ER-2026-0041"]["guid"]
	pdf = inp.parent / "pdfs" / "er-2026-0041.pdf"
	pdf.write_bytes(pdf.read_bytes() + b"%changed\n")
	with pytest.raises(HandoverRefused, match="files changed"):
		build(inp, out, state, created_at=CREATED_AT)
	assert json.loads(state.read_text())["vouchers"]["incoming_invoice|ER-2026-0041"]["guid"] == old

	build(inp, out, state, created_at=CREATED_AT, reissue_changed=True)
	entry = json.loads(state.read_text())["vouchers"]["incoming_invoice|ER-2026-0041"]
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


def test_a_state_of_the_previous_format_is_read_and_written_in_the_current_one(example, tmp_path):
	inp, state, out, _ = example
	current = json.loads(state.read_text())
	previous = {
		"format": "kanzleibote-document-ids/1",
		"client": "1001/1",
		"purpose": "real",
		"documents": {
			key: {k: v for k, v in entry.items() if k != "period"}
			for key, entry in current["vouchers"].items()
		},
	}
	old = tmp_path / "old.json"
	old.write_text(json.dumps(previous))
	build(inp, out, old, created_at=CREATED_AT)
	migrated = json.loads(old.read_text())
	assert migrated["format"] == "kanzleibote-document-ids/2"
	assert {k: e["guid"] for k, e in migrated["vouchers"].items()} == {
		k: e["guid"] for k, e in current["vouchers"].items()
	}


def with_sources(d):
	for voucher in d["vouchers"]:
		voucher["source"] = f"Voucher {voucher['id']}"


def test_a_voucher_with_a_source_is_keyed_by_it_and_takes_over_its_earlier_entry(write_input, tmp_path):
	state = tmp_path / "s.json"
	before = build(write_input(lambda d: None), tmp_path / "o", state, created_at=CREATED_AT)
	guids = {k: e["guid"] for k, e in json.loads(before.state.read_text())["vouchers"].items()}
	build(write_input(with_sources), tmp_path / "o", state, created_at=CREATED_AT)
	after = json.loads(state.read_text())["vouchers"]
	assert sorted(after) == [
		"source:Voucher JV-2026-0011",
		"source:Voucher PINV-0041",
		"source:Voucher PINV-0042",
		"source:Voucher SINV-0107",
	]
	assert sorted(e["guid"] for e in after.values()) == sorted(guids.values())


def test_two_kinds_of_other_voucher_with_one_number_never_share_an_id(write_input, tmp_path):
	"""A journal entry and a payment of the same number are two vouchers once they carry their source."""
	state = tmp_path / "s.json"

	def journal(d):
		d["vouchers"][3]["source"] = "Journal Entry BK-2026-0011"

	def payment(d):
		d["vouchers"][3]["source"] = "Payment Entry BK-2026-0011"
		(tmp_path / "variant" / "pdfs" / "bank-2026-11.pdf").write_bytes(b"%PDF-1.4 another document\n")

	build(write_input(journal), tmp_path / "o", state, created_at=CREATED_AT)
	build(write_input(payment), tmp_path / "o", state, created_at=CREATED_AT)
	vouchers = json.loads(state.read_text())["vouchers"]
	assert (
		vouchers["source:Journal Entry BK-2026-0011"]["guid"]
		!= vouchers["source:Payment Entry BK-2026-0011"]["guid"]
	)


def test_an_ambiguous_earlier_entry_of_an_other_voucher_is_not_taken_over(write_input, tmp_path):
	state = tmp_path / "s.json"
	build(write_input(lambda d: None), tmp_path / "o", state, created_at=CREATED_AT)

	def payment(d):
		d["vouchers"][3]["source"] = "Payment Entry BK-2026-0011"
		(tmp_path / "variant" / "pdfs" / "bank-2026-11.pdf").write_bytes(b"%PDF-1.4 another document\n")

	with pytest.raises(HandoverRefused, match="not taken over"):
		build(write_input(payment), tmp_path / "o", state, created_at=CREATED_AT)


def test_an_unconfirmed_entry_keeps_its_id_with_a_warning(example, tmp_path):
	inp, state, out, _ = example
	data = json.loads(state.read_text())
	data["vouchers"]["incoming_invoice|ER-2026-0041"]["pending"] = True
	state.write_text(json.dumps(data))
	result = build(inp, out, state, created_at=CREATED_AT)
	assert any("did not confirm its files" in w for w in result.warnings)
	entry = json.loads(state.read_text())["vouchers"]["incoming_invoice|ER-2026-0041"]
	assert (
		entry["guid"] == data["vouchers"]["incoming_invoice|ER-2026-0041"]["guid"] and "pending" not in entry
	)


def test_a_voucher_handed_over_without_an_id_gets_one_with_a_warning(write_input, tmp_path):
	state = tmp_path / "s.json"
	build(
		write_input(lambda d: d["company"].update(store_version="new")),
		tmp_path / "o",
		state,
		created_at=CREATED_AT,
	)
	result = build(write_input(lambda d: None), tmp_path / "p", state, created_at=CREATED_AT)
	assert sum("was handed over without a document id in period 2026-11" in w for w in result.warnings) == 4
	assert all(e["guid"] for e in json.loads(state.read_text())["vouchers"].values())


def test_the_lock_works_where_the_system_has_no_flock(monkeypatch, tmp_path):
	calls = []

	class Msvcrt:
		LK_NBLCK = 2

		@staticmethod
		def locking(descriptor, mode, length):
			calls.append(mode)
			if len(calls) == 1:
				raise OSError("locked")

	monkeypatch.setitem(sys.modules, "fcntl", None)
	monkeypatch.setitem(sys.modules, "msvcrt", Msvcrt)
	with document_ids.locked(tmp_path / "s.json", wait_seconds=1):
		pass
	assert calls == [2, 2]


def test_a_state_file_is_recognised():
	assert not document_ids.is_state(Path("/nonexistent/state.json"))


def test_an_earlier_entry_with_other_files_is_never_taken_over_whatever_the_kind(write_input, tmp_path):
	state = tmp_path / "s.json"
	build(write_input(lambda d: None), tmp_path / "o", state, created_at=CREATED_AT)

	def changed_invoice(d):
		d["vouchers"][0]["source"] = "Purchase Invoice ACC-PINV-2026-00041"
		pdf = tmp_path / "variant" / "pdfs" / "er-2026-0041.pdf"
		pdf.write_bytes(pdf.read_bytes() + b"%changed\n")

	for reissue in (False, True):
		with pytest.raises(HandoverRefused, match="not taken over"):
			build(
				write_input(changed_invoice),
				tmp_path / "o",
				state,
				created_at=CREATED_AT,
				reissue_changed=reissue,
			)


def test_only_the_ids_of_this_run_are_confirmed(example, tmp_path):
	inp, state, out, _ = example
	data = json.loads(state.read_text())
	data["vouchers"]["incoming_invoice|ER-2026-0099"] = {
		"guid": "0F2C33A4-56B7-4C8D-9E0F-1A2B3C4D5E6F",
		"sha256": [],
		"issued": "2026-10-01T09:00:00",
		"period": "2026-10",
		"pending": True,
	}
	state.write_text(json.dumps(data))
	build(inp, out, state, created_at=CREATED_AT)
	after = json.loads(state.read_text())["vouchers"]
	assert after["incoming_invoice|ER-2026-0099"]["pending"] is True
	assert not any(
		entry.get("pending") for key, entry in after.items() if key != "incoming_invoice|ER-2026-0099"
	)
