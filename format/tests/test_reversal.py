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
