import pytest
from conftest import CREATED_AT, build

from kanzleibote_format.errors import HandoverRefused


def refused(write_input, tmp_path, mutate, match):
	with pytest.raises(HandoverRefused, match=match):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert not (tmp_path / "o").exists()


CASES = {
	"unbalanced incoming invoice": (lambda d: d["bookings"][1].update(amount="18.00"), "does not balance"),
	"unbalanced other voucher": (lambda d: d["bookings"][5].update(amount="12.00"), "does not balance"),
	"wrong side on partner account": (lambda d: d["bookings"][4].update(side="H"), "does not balance"),
	"tax key on automatic account": (lambda d: d["bookings"][4].update(tax_key="3"), "automatic"),
	"explicit tax next to automatic account": (
		lambda d: d["bookings"][0].update(account="3400"),
		"second time",
	),
	"tax key in voucher with explicit tax": (lambda d: d["bookings"][0].update(tax_key="9"), "second time"),
	"tax key on tax account": (lambda d: d["bookings"][1].update(tax_key="9"), "tax account"),
	"tax key with five digits": (lambda d: d["bookings"][2].update(tax_key="12345"), "1..4 digits"),
	"space in Belegfeld 1": (
		lambda d: d["bookings"][0].update(document_number="ER 2026 0041"),
		"Belegfeld 1",
	),
	"umlaut in Belegfeld 1": (lambda d: d["bookings"][0].update(document_number="ÄR-1"), "Belegfeld 1"),
	"Belegfeld 2 too long": (
		lambda d: d["bookings"][0].update(document_field_2="1234567890123"),
		"12 characters",
	),
	"account equals contra account": (
		lambda d: d["bookings"][5].update(contra_account="4970"),
		"both 4970",
	),
	"cost centre too long for KOST1": (lambda d: d["bookings"][0].update(cost_center="KST-0001-A"), "KOST1"),
	"VAT id without EU country": (lambda d: d["bookings"][0].update(eu_vat_id="US123456789"), "field 40"),
	"date outside period": (lambda d: d["bookings"][0].update(date="2026-10-31"), "outside the period"),
	"zero amount": (lambda d: d["bookings"][0].update(amount="0.00"), "positive"),
	"negative amount": (lambda d: d["bookings"][0].update(amount="-100.00"), "positive"),
	"float amount": (lambda d: d["bookings"][0].update(amount=100.0), "float"),
	"three decimals": (lambda d: d["bookings"][0].update(amount="100.001"), "two decimal"),
	"foreign currency": (lambda d: d["vouchers"][0].update(currency="USD"), "EUR only"),
	"unknown voucher": (lambda d: d["bookings"][0].update(voucher="NOPE"), "unknown voucher"),
	"account too long": (lambda d: d["bookings"][0].update(account="493000"), "longer than 5"),
	"account zero": (lambda d: d["bookings"][0].update(account="0000"), "non-zero"),
	"net plus tax not gross": (lambda d: d["vouchers"][0].update(tax_amount="18.00"), r"net_amount"),
	"duplicate voucher number": (lambda d: d["vouchers"][1].update(number="ER-2026-0041"), "occurs twice"),
	"period outside fiscal year": (
		lambda d: d["company"].update(fiscal_year_start="2025-01-01"),
		"fiscal year",
	),
	"invalid batch description": (
		lambda d: d["batch"].update(description="Stapel für November"),
		"header field 17",
	),
	"invalid dictation code": (lambda d: d["batch"].update(dictation_code="abc"), "header field 18"),
	"bad adviser number": (lambda d: d["company"].update(adviser_number=999), "adviser_number"),
	"invoice without partner account": (lambda d: d["vouchers"][0].pop("partner_account"), "partner_account"),
	"wrong input format": (lambda d: d.update(format="other"), "format"),
}


@pytest.mark.parametrize("name", list(CASES))
def test_refusal(write_input, tmp_path, name):
	mutate, match = CASES[name]
	refused(write_input, tmp_path, mutate, match)


def test_all_problems_are_reported_at_once(write_input, tmp_path):
	def mutate(d):
		d["bookings"][0]["amount"] = "0"
		d["bookings"][1]["side"] = "X"
		d["vouchers"][2]["currency"] = "CHF"

	with pytest.raises(HandoverRefused) as exc:
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert len(exc.value.problems) == 3


def test_personal_account_against_personal_account_is_a_warning(write_input, tmp_path):
	def mutate(d):
		d["vouchers"][3]["partner_account"] = "10001"
		d["bookings"][5].update(account="10001", contra_account="70001")

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert any("personal account 10001 against personal account 70001" in w for w in result.warnings)


def test_tax_key_40_lifts_the_automatic_function(write_input, tmp_path):
	def mutate(d):
		# Revenue booked net on the automatic account 8400 plus explicit output tax.
		d["bookings"][4].update(amount="1000.00", tax_key="40")
		d["bookings"].append(dict(d["bookings"][4], amount="190.00", contra_account="1776", tax_key=None))

	result = build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert '"40"' in result.batch.read_bytes().decode("cp1252")
