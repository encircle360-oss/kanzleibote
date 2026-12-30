"""The parts of a hand-over on their own: what each refuses or warns about beyond the example period."""

import uuid
from datetime import datetime

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format import batch, document_ids, document_package, handover, model, plain_files
from kanzleibote_format.document_ids import DocumentIds
from kanzleibote_format.errors import HandoverRefused


def test_a_voucher_without_booking_rows_is_a_warning(write_input, tmp_path):
	def mutate(d):
		d["bookings"] = [b for b in d["bookings"] if b["voucher"] != "JV-2026-0011"]

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert any("has no booking row" in warning for warning in result.warnings)


@pytest.mark.parametrize("side,balances", [("S", True), ("H", True)])
def test_an_other_voucher_with_partner_account_balances_in_either_direction(
	write_input, tmp_path, side, balances
):
	def mutate(d):
		d["vouchers"][3]["partner_account"] = "10001"
		d["bookings"][5].update(account="10001", side=side)

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert result.bookings == 6


def test_an_other_voucher_with_partner_account_must_move_its_gross_amount(write_input, tmp_path):
	def mutate(d):
		d["vouchers"][3]["partner_account"] = "10001"

	with pytest.raises(HandoverRefused, match="does not balance"):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)


def test_an_amount_beyond_ten_digits_is_refused(write_input, tmp_path):
	def mutate(d):
		d["vouchers"][3]["gross_amount"] = "12345678901.00"
		d["bookings"][5]["amount"] = "12345678901.00"

	with pytest.raises(HandoverRefused, match="at most 10 integer digits"):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)


def test_control_characters_in_the_booking_text_become_spaces(write_input, tmp_path):
	inp = write_input(lambda d: d["bookings"][5].update(text="Konto\tgebühr"))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert b'"Konto geb\xfchr"' in result.batch.read_bytes()
	assert any("control characters" in warning for warning in result.warnings)


def test_an_empty_file_is_refused(write_input, tmp_path):
	def mutate(d):
		(tmp_path / "variant" / "pdfs" / "empty.pdf").write_bytes(b"")
		d["vouchers"][3]["file"] = "pdfs/empty.pdf"

	with pytest.raises(HandoverRefused, match="is empty"):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)


def test_the_state_of_document_ids():
	assert DocumentIds.from_state(None, "1001/1", "real").vouchers == {}
	with pytest.raises(HandoverRefused, match="not a state of document ids"):
		DocumentIds.from_state({"format": "other"}, "1001/1", "real")
	with pytest.raises(HandoverRefused, match="not a state of document ids"):
		DocumentIds.from_state(["no mapping"], "1001/1", "real")
	assert document_ids.state_file_name("1001/1", "real") == "document-ids-1001-1.json"


def test_an_unreadable_state_file_is_refused(example, tmp_path):
	inp, _, out, _ = example
	(tmp_path / "broken.json").write_text("{", encoding="utf-8")
	with pytest.raises(HandoverRefused, match="cannot read the state"):
		build(inp, out, tmp_path / "broken.json", created_at=CREATED_AT)


def test_a_new_id_never_repeats_a_known_one(example, monkeypatch):
	inp, _, _, _ = example
	known = "0F2C33A4-56B7-4C8D-9E0F-1A2B3C4D5E6F"
	fresh = [uuid.UUID(int=n, version=4) for n in range(1, 5)]
	ids = iter([uuid.UUID(known), *fresh])
	monkeypatch.setattr(uuid, "uuid4", lambda: next(ids))
	state = DocumentIds("1001/1", "real", {"other|OLD-1": {"guid": known, "sha256": [], "issued": "x"}})
	assigned, _ = state.assign(model.load_file(inp), CREATED_AT, False)
	assert known not in assigned.values()
	assert sorted(assigned.values()) == sorted(str(u).upper() for u in fresh)


def test_assigning_leaves_the_given_state_as_it_is(example):
	inp, _, _, _ = example
	ids = DocumentIds("1001/1", "real")
	_, issued = ids.assign(model.load_file(inp), CREATED_AT, False)
	assert ids.vouchers == {} and len(issued.vouchers) == 4


def test_a_state_object_of_another_data_set_is_refused(example):
	inp, _, _, _ = example
	with pytest.raises(HandoverRefused, match="belongs to client"):
		handover.build_package(model.load_file(inp), DocumentIds("9999/9", "real"), created_at=CREATED_AT)


def test_the_package_size_limit(example):
	inp, _, _, _ = example
	period = model.load_file(inp)
	with pytest.raises(HandoverRefused, match="between 1 byte"):
		handover.build_package(period, created_at=CREATED_AT, max_package_bytes=0)
	with pytest.raises(HandoverRefused, match="exceed the package size limit"):
		handover.build_package(period, created_at=CREATED_AT, max_package_bytes=100)


def test_a_document_xml_with_a_character_outside_the_set_is_refused():
	data = '<?xml version="1.0" encoding="utf-8"?>\n<archive>Papier ✓</archive>\n'.encode()
	with pytest.raises(HandoverRefused, match="character set"):
		document_package.check_characters(data)


def test_two_files_with_one_name_in_a_package_are_refused(example):
	inp, _, _, _ = example
	period = model.load_file(inp)
	voucher = period.vouchers[0]
	document = document_package.PackagedDocument(voucher, "X", [("a.pdf", voucher.files[0])] * 2, 1)
	part = document_package.PackagePart([document], 1)
	with pytest.raises(HandoverRefused, match="duplicate file name"):
		document_package.zip_bytes(b"<x/>", part, CREATED_AT)


def test_plain_files_are_named_by_the_voucher_s_own_number_and_never_collide(write_input):
	def mutate(d):
		# Two suppliers may use the same invoice number; the later files get the next free counter.
		d["vouchers"][0]["document_number"] = "RE/0815"
		d["vouchers"][1]["document_number"] = "RE/0815"

	names = [name for name, _ in plain_files.collect(model.load_file(write_input(mutate)))]
	assert [n for n in names if n.startswith("RE_")] == ["RE_0815.pdf", "RE_0815_2.pdf", "RE_0815_3.pdf"]
	assert len(names) == len(set(names)) == 5


def test_a_counter_never_takes_the_name_of_another_voucher(write_input):
	def mutate(d):
		d["vouchers"][1]["document_number"] = "RE-1"
		d["vouchers"][0]["document_number"] = "RE-1_2"
		d["vouchers"].insert(0, d["vouchers"].pop(1))

	names = [name for name, _ in plain_files.collect(model.load_file(write_input(mutate)))]
	assert {"RE-1.pdf", "RE-1_2.pdf", "RE-1_2_2.pdf"} <= set(names) and len(names) == 5


def test_a_file_is_named_after_its_own_voucher_not_after_the_invoice_its_rows_settle(write_input):
	def mutate(d):
		d["bookings"][5]["document_number"] = "AR-2026-0107"

	names = [name for name, _ in plain_files.collect(model.load_file(write_input(mutate)))]
	assert "BK-2026-0011.pdf" in names and names.count("AR-2026-0107.pdf") == 1


def test_a_voucher_without_rows_or_usable_number_is_named_by_its_voucher_number(write_input):
	def mutate(d):
		d["bookings"] = [b for b in d["bookings"] if b["voucher"] != "JV-2026-0011"]
		d["vouchers"][0]["number"] = "ER-2026-0041"

	names = [name for name, _ in plain_files.collect(model.load_file(write_input(mutate)))]
	assert "BK-2026-0011.pdf" in names
	assert plain_files.stem("§§§", "X 1") == "X_1"
	assert plain_files.stem("§§§", "§") == "document"


def test_a_handover_file_reads_its_source(tmp_path):
	(tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
	assert handover.HandoverFile("a.pdf", source=tmp_path / "a.pdf").data() == b"%PDF-1.4"
	assert handover.HandoverFile("b.csv", content=b"x").data() == b"x"


def test_the_creation_time_has_milliseconds():
	moment = handover.now()
	assert moment.microsecond % 1000 == 0 and isinstance(moment, datetime)


def test_the_amount_field():
	assert batch.format_amount(model.Decimal("1234567890.12")) == "1234567890,12"
	with pytest.raises(ValueError, match="at most 10"):
		batch.format_amount(model.Decimal("-1.00"))


def test_a_voucher_without_document_image_has_no_plain_file(write_input):
	period = model.load_file(write_input(lambda d: d["vouchers"][3].pop("file")))
	assert "BK-2026-0011.pdf" not in [name for name, _ in plain_files.collect(period)]


def test_an_invoice_settled_in_its_own_voucher_leaves_the_partner_account_balanced(write_input, tmp_path):
	def settled(d):
		d["vouchers"][2]["settled_in_voucher"] = True
		d["bookings"][4].update(account="1000")

	result = build(write_input(settled), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert result.bookings == 6
	with pytest.raises(HandoverRefused, match="does not balance"):
		build(
			write_input(lambda d: d["vouchers"][2].update(settled_in_voucher=True)),
			tmp_path / "p",
			tmp_path / "t.json",
			created_at=CREATED_AT,
		)
	with pytest.raises(HandoverRefused, match="true or false"):
		model.load_file(write_input(lambda d: d["vouchers"][2].update(settled_in_voucher="yes")))


def test_a_build_that_requires_the_schema_is_refused_without_it(example):
	inp, _, _, _ = example
	with pytest.raises(HandoverRefused, match="which this build requires"):
		handover.build_package(model.load_file(inp), created_at=CREATED_AT, require_schema=True)


def test_the_date_on_the_document_goes_into_the_note(write_input):
	period = model.load_file(write_input(lambda d: d["vouchers"][0].update(document_date="2026-10-30")))
	assert "Datum 30.10.2026" in document_package.keywords(period.vouchers[0], False)
