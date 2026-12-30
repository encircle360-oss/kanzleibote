"""The input format beyond the refusals of the example: every value it checks, the versions it reads, and the
vouchers without a document image."""

import json
from decimal import Decimal

import pytest
from conftest import CREATED_AT, EXAMPLE, build

from kanzleibote_format import model
from kanzleibote_format.errors import HandoverRefused


def example_input() -> dict:
	return json.loads((EXAMPLE / "input.json").read_text(encoding="utf-8"))


def refused_with(mutate, match: str) -> list[str]:
	data = example_input()
	mutate(data)
	with pytest.raises(HandoverRefused, match=match) as exc:
		model.load(data)
	return exc.value.problems


CASES = {
	"text that is no string": (lambda d: d["vouchers"][0].update(partner_name=7), "must be a string"),
	"amount that is no number": (lambda d: d["vouchers"][0].update(gross_amount="zwölf"), "is not a number"),
	"amount that is infinite": (lambda d: d["vouchers"][0].update(gross_amount="Infinity"), "decimal places"),
	"date that is no date": (lambda d: d["vouchers"][0].update(date="03.11.2026"), "ISO date"),
	"account length": (lambda d: d["company"].update(account_length=9), "account_length"),
	"account length as boolean": (lambda d: d["company"].update(account_length=True), "account_length"),
	"client number": (lambda d: d["company"].update(client_number=0), "client_number"),
	"chart": (lambda d: d["company"].update(chart="SKR49"), "chart"),
	"fiscal year start in mid-month": (
		lambda d: d["company"].update(fiscal_year_start="2026-01-15"),
		"first day of a month",
	),
	"fiscal year start missing": (lambda d: d["company"].pop("fiscal_year_start"), "fiscal_year_start"),
	"period label": (lambda d: d.update(period="2026/11"), "only letters"),
	"period without dates": (lambda d: d.update(period="november"), "date_from"),
	"period label with month 13": (lambda d: d.update(period="2026-13"), "date_from"),
	"dates in the wrong order": (
		lambda d: d.update(date_from="2026-11-30", date_to="2026-11-01"),
		"after date_to",
	),
	"lock that is no boolean": (lambda d: d["batch"].update(lock="yes"), "'lock'"),
	"generating system too long": (
		lambda d: d["package"].update(generating_system="x" * 41),
		"generating_system",
	),
	"repository name too long": (
		lambda d: d["package"]["repository"].update(category="x" * 31),
		"1..30 characters",
	),
	"purpose": (lambda d: d.update(purpose="demo"), "purpose"),
	"no vouchers": (lambda d: d.update(vouchers=[], bookings=[]), "at least one voucher"),
	"duplicate voucher id": (lambda d: d["vouchers"][1].update(id="PINV-0041"), "duplicate voucher id"),
	"voucher kind": (lambda d: d["vouchers"][0].update(kind="receipt"), "'kind'"),
	"attachments without file": (lambda d: d["vouchers"][1].pop("file"), "without 'file'"),
	"input of a later version": (lambda d: d.update(format="kanzleibote-handover/2"), "unknown input format"),
}


@pytest.mark.parametrize("name", list(CASES))
def test_refusal(name):
	mutate, match = CASES[name]
	refused_with(mutate, match)


def test_the_refusal_of_an_unknown_format_names_the_versions_read():
	(problem,) = refused_with(lambda d: d.update(format="kanzleibote-handover/2"), "unknown")
	assert "this release reads kanzleibote-handover/1" in problem


def test_an_input_that_is_no_mapping_is_refused():
	with pytest.raises(HandoverRefused, match="must be a mapping"):
		model.load(["no", "mapping"])


def test_explicit_dates_and_a_free_label():
	data = example_input()
	data.update(period="november-2026", date_from="2026-11-01", date_to="2026-11-30")
	period = model.load(data)
	assert (period.label, period.date_from.day, period.date_to.day) == ("november-2026", 1, 30)


def test_without_the_lists_of_the_chart_a_warning_is_given():
	data = example_input()
	data["company"].pop("automatic_accounts")
	assert any("tax key checks" in warning for warning in model.load(data).warnings)


def test_a_voucher_date_outside_the_fiscal_year_is_a_warning():
	data = example_input()
	data["vouchers"][0]["date"] = "2025-12-31"
	assert any("outside the fiscal year" in warning for warning in model.load(data).warnings)


def test_fiscal_year_end():
	assert model.fiscal_year_end(model.date(2026, 7, 1)) == model.date(2027, 6, 30)
	assert model.fiscal_year_end(model.date(2026, 1, 1)) == model.date(2026, 12, 31)


def test_a_voucher_without_document_image_is_booked_without_a_link(write_input, tmp_path):
	def mutate(d):
		d["vouchers"][3].pop("file")

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert result.documents == 3
	assert any("has no document image" in warning for warning in result.warnings)
	last = result.batch.read_bytes().decode("cp1252").split("\r\n")[-2].split(";")
	assert last[10] == '"BK-2026-0011"' and last[19] == '""'
	state = json.loads(result.state.read_text(encoding="utf-8"))
	entry = state["vouchers"]["other|BK-2026-0011"]
	assert entry["guid"] is None and entry["period"] == "2026-11" and "pending" not in entry
	build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert json.loads(result.state.read_text(encoding="utf-8"))["vouchers"]["other|BK-2026-0011"] == entry


def test_an_invoice_without_document_image_is_refused_unless_released_with_a_reason(write_input, tmp_path):
	def without_image(d):
		d["vouchers"][0].pop("file")

	with pytest.raises(HandoverRefused, match="invoice without a document image is refused"):
		build(write_input(without_image), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)

	def released(d):
		without_image(d)
		d["vouchers"][0]["document_missing_reason"] = "Beleg beim Lieferanten angefordert"

	result = build(write_input(released), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert result.documents == 3
	assert any("'Beleg beim Lieferanten angefordert'" in warning for warning in result.warnings)


def test_a_release_next_to_an_image_is_refused():
	refused_with(
		lambda d: d["vouchers"][0].update(document_missing_reason="kein Beleg"), "has a document image"
	)


def test_a_period_whose_vouchers_have_no_image_has_only_a_batch(write_input, tmp_path):
	def mutate(d):
		for voucher in d["vouchers"]:
			voucher.pop("file")
			voucher.pop("attachments", None)
			voucher["document_missing_reason"] = "Belege folgen auf Papier"

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert result.packages == [] and result.documents == 0


def test_a_source_identifies_a_voucher_once():
	def twice(d):
		d["vouchers"][0]["source"] = "Purchase Invoice ACC-PINV-2026-00041"
		d["vouchers"][1]["source"] = "Purchase Invoice ACC-PINV-2026-00041"

	refused_with(twice, "duplicate source")


def test_the_optional_fields_of_a_row_and_a_voucher_are_read():
	data = example_input()
	data["vouchers"][0].update(source="Purchase Invoice X-1", document_date="2026-11-01")
	data["bookings"][0].update(
		cost_center="100", due_date="2026-12-03", service_date="2026-10-31", eu_vat_id="ATU12345678"
	)
	period = model.load(data)
	assert (period.vouchers[0].source, period.vouchers[0].document_date) == (
		"Purchase Invoice X-1",
		model.date(2026, 11, 1),
	)
	row = period.bookings[0]
	assert (row.cost_center, row.due_date, row.service_date, row.eu_vat_id) == (
		"100",
		model.date(2026, 12, 3),
		model.date(2026, 10, 31),
		"ATU12345678",
	)


def test_amounts_are_decimals_with_two_places():
	period = model.load(example_input())
	assert period.vouchers[0].gross_amount == Decimal("119.00")
	assert period.company.client == "1001/1"
