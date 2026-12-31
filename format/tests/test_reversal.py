"""A voucher handed over before and cancelled since goes out in the period of its cancellation as a reversal: its rows
turned around, dated in that period, linked to the document id the state holds for it; no file, no new id."""

import copy
import csv
import io
import json
import zipfile

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format import document_ids, handover, model
from kanzleibote_format.errors import HandoverRefused

VOUCHER = "PINV-0041"


def december(data: dict, voucher: str = VOUCHER, **extra) -> dict:
	"""The input of December with the reversal of one November voucher alone."""
	original = next(v for v in data["vouchers"] if v["id"] == voucher)
	rows = [b for b in data["bookings"] if b["voucher"] == voucher]
	reversal = {
		key: value for key, value in original.items() if key not in ("file", "attachments", "due_date")
	}
	reversal.update(
		date="2026-12-07",
		gross_amount=f"-{original['gross_amount']}",
		net_amount=f"-{original['net_amount']}",
		tax_amount=f"-{original['tax_amount']}",
		reversal=True,
		**extra,
	)
	return {
		**copy.deepcopy(data),
		"period": "2026-12",
		"date_from": "2026-12-01",
		"date_to": "2026-12-31",
		"vouchers": [reversal],
		"bookings": [
			dict(
				row,
				side="H" if row["side"] == "S" else "S",
				date="2026-12-07",
				text=f"Storno {row['text']}"[:60],
			)
			for row in rows
		],
	}


def batch_rows(content: bytes) -> list[list[str]]:
	return list(csv.reader(io.StringIO(content.decode("cp1252"), newline=""), delimiter=";"))[2:]


def test_a_reversal_links_the_document_of_the_voucher_it_reverses(example, tmp_path):
	inp, state, out, data = example
	first = build(inp, out, state, created_at=CREATED_AT)
	with zipfile.ZipFile(first.packages[0]) as package:
		assert "ER-2026-0041" in package.read("document.xml").decode()
	known = document_ids.load_file(state, model.load(data, base_dir=inp.parent).company.client, "real")
	guid = known.vouchers["incoming_invoice|ER-2026-0041"]["guid"]

	period = model.load(december(data), base_dir=inp.parent)
	built = handover.build_package(period, known, created_at=CREATED_AT)
	assert built.names() == ["EXTF_Buchungsstapel_2026-12.csv"]
	assert built.documents == 0
	rows = batch_rows(built.files[0].data())
	assert {(row[1], row[19]) for row in rows} == {("H", f'BEDI "{guid}"')}
	assert all(row[13].startswith("Storno ") for row in rows)
	assert built.document_ids.vouchers == known.vouchers
	assert any("reverses" in warning for warning in built.warnings)


def test_a_reversal_carries_no_file(example):
	inp, _, _, data = example
	reversal = december(data, file="pdfs/er-2026-0041.pdf")
	with pytest.raises(HandoverRefused) as refused:
		model.load(reversal, base_dir=inp.parent)
	assert "a reversal carries no file" in str(refused.value)


def test_a_reversal_of_a_voucher_the_state_does_not_hold_is_refused(example):
	inp, _, _, data = example
	period = model.load(december(data), base_dir=inp.parent)
	with pytest.raises(HandoverRefused) as refused:
		handover.build_package(period, None, created_at=CREATED_AT)
	assert "reverses a voucher the state of document ids does not hold" in str(refused.value)


def test_a_reversal_of_a_voucher_handed_over_without_an_id_has_no_link(example):
	inp, _, _, data = example
	period = model.load(december(data), base_dir=inp.parent)
	ids = document_ids.DocumentIds(
		period.company.client,
		"real",
		{"incoming_invoice|ER-2026-0041": {"guid": None, "sha256": [], "issued": "x", "period": "2026-11"}},
	)
	built = handover.build_package(period, ids, created_at=CREATED_AT)
	assert {row[19] for row in batch_rows(built.files[0].data())} == {""}


def test_a_reversal_on_the_new_store_version_has_no_link(example, tmp_path):
	inp, state, out, data = example
	build(inp, out, state, created_at=CREATED_AT)
	known = document_ids.load_file(state, model.load(data, base_dir=inp.parent).company.client, "real")
	reversal = december(data)
	reversal["company"] = dict(reversal["company"], store_version="new")
	built = handover.build_package(model.load(reversal, base_dir=inp.parent), known, created_at=CREATED_AT)
	assert {row[19] for row in batch_rows(built.files[-1].data())} == {""}
	assert json.dumps(built.document_ids.vouchers, sort_keys=True) == json.dumps(
		known.vouchers, sort_keys=True
	)


def _built(example, reversal_input: dict):
	inp, state, out, data = example
	build(inp, out, state, created_at=CREATED_AT)
	known = document_ids.load_file(state, model.load(data, base_dir=inp.parent).company.client, "real")
	return known, handover.build_package(
		model.load(reversal_input, base_dir=inp.parent), known, created_at=CREATED_AT
	)


def november_rows(data: dict) -> list[tuple[str, str, str, str, str]]:
	"""Amount, side, account, contra account and tax key of the voucher's rows as November handed them over."""
	return [
		(
			row["amount"].replace(".", ","),
			row["side"],
			row["account"],
			row["contra_account"],
			row.get("tax_key") or "",
		)
		for row in data["bookings"]
		if row["voucher"] == VOUCHER
	]


def columns(row: list[str]) -> tuple[str, str, str, str, str]:
	return row[0], row[1], row[6], row[7], row[8]


def test_a_reversal_turns_around_the_amounts_and_accounts_handed_over(example):
	_, _, _, data = example
	_, built = _built(example, december(data))
	swapped = [(amount, "H" if side == "S" else "S", *rest) for amount, side, *rest in november_rows(data)]
	rows = batch_rows(built.files[0].data())
	assert [columns(row) for row in rows] == swapped
	assert {row[117] for row in rows} == {""}


def test_a_general_reversal_swaps_the_sides_and_carries_the_marker(example):
	_, _, _, data = example
	general = december(data)
	for row in general["bookings"]:
		row["general_reversal"] = True
	_, built = _built(example, general)
	swapped = [(amount, "H" if side == "S" else "S", *rest) for amount, side, *rest in november_rows(data)]
	rows = batch_rows(built.files[0].data())
	assert [columns(row) for row in rows] == swapped
	assert {row[117] for row in rows} == {"1"}


def test_a_general_reversal_with_the_original_sides_does_not_balance(example):
	_, _, _, data = example
	general = december(data)
	originals = [b for b in data["bookings"] if b["voucher"] == VOUCHER]
	for row, original in zip(general["bookings"], originals, strict=True):
		row.update(side=original["side"], general_reversal=True)
	with pytest.raises(HandoverRefused) as refused:
		_built(example, general)
	assert "does not balance" in str(refused.value)


def test_the_general_reversal_marker_belongs_to_a_reversal_only(example):
	inp, _, _, data = example
	wrong = copy.deepcopy(data)
	wrong["bookings"][0]["general_reversal"] = True
	with pytest.raises(HandoverRefused) as refused:
		model.load(wrong, base_dir=inp.parent)
	assert "'general_reversal' marks a row of a reversal only" in str(refused.value)
	orphan = copy.deepcopy(data)
	orphan["bookings"][0].update(voucher="", general_reversal=True)
	with pytest.raises(HandoverRefused) as refused:
		model.load(orphan, base_dir=inp.parent)
	assert "'general_reversal' marks a row of a reversal only" in str(refused.value)


def test_a_voucher_that_keeps_its_document_goes_out_again_with_its_rows_and_its_link(example):
	_, _, _, data = example
	kept = december(data)
	original = next(v for v in data["vouchers"] if v["id"] == VOUCHER)
	kept["vouchers"] = [
		{key: value for key, value in original.items() if key not in ("file", "due_date")}
		| {"keeps_document": True}
	]
	kept.update(period="2026-11", date_from="2026-11-01", date_to="2026-11-30")
	originals = [b for b in data["bookings"] if b["voucher"] == VOUCHER]
	kept["bookings"] = copy.deepcopy(originals)
	known, built = _built(example, kept)
	guid = known.vouchers["incoming_invoice|ER-2026-0041"]["guid"]
	rows = batch_rows(built.files[-1].data())
	assert [columns(row) for row in rows] == november_rows(data)
	assert {row[19] for row in rows} == {f'BEDI "{guid}"'}
	assert built.documents == 0
	assert any("goes out again with the rows handed over before" in warning for warning in built.warnings)


def test_a_reversal_links_an_entry_kept_under_kind_and_number_before_vouchers_carried_a_source(example):
	_, _, _, data = example
	with_source = december(data, source="Purchase Invoice|PINV-0041")
	known, built = _built(example, with_source)
	guid = known.vouchers["incoming_invoice|ER-2026-0041"]["guid"]
	assert {row[19] for row in batch_rows(built.files[0].data())} == {f'BEDI "{guid}"'}


def test_a_voucher_is_a_reversal_or_keeps_its_document_and_carries_no_file_either_way(example):
	inp, _, _, data = example
	both = december(data, keeps_document=True)
	with pytest.raises(HandoverRefused) as refused:
		model.load(both, base_dir=inp.parent)
	assert "either a reversal or keeps its document" in str(refused.value)
	kept = copy.deepcopy(data)
	next(v for v in kept["vouchers"] if v["id"] == VOUCHER)["keeps_document"] = True
	with pytest.raises(HandoverRefused) as refused:
		model.load(kept, base_dir=inp.parent)
	assert "keeps its document carries no file" in str(refused.value)


def test_a_kept_voucher_the_state_does_not_hold_is_refused(example):
	inp, _, _, data = example
	kept = copy.deepcopy(data)
	voucher = next(v for v in kept["vouchers"] if v["id"] == VOUCHER)
	voucher.pop("file")
	voucher["keeps_document"] = True
	with pytest.raises(HandoverRefused) as refused:
		handover.build_package(model.load(kept, base_dir=inp.parent), None, created_at=CREATED_AT)
	assert "goes out again as a voucher the state of document ids does not hold" in str(refused.value)
