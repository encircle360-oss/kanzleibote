"""The description as the partner's name, and the refusal of the document package for the new store version."""

import re
import zipfile

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format import handover, model
from kanzleibote_format.document_package import cut_at_word
from kanzleibote_format.errors import HandoverRefused


def descriptions(result):
	with zipfile.ZipFile(result.packages[0]) as archive:
		return re.findall(r"<description>(.*?)</description>", archive.read("document.xml").decode())


def test_description_is_the_partner_name_and_keywords_carry_the_rest(example):
	inp, state, out, _ = example
	result = build(inp, out, state, created_at=CREATED_AT)
	assert descriptions(result) == [
		"Papierwaren Fiktiv GmbH",
		"Fachbuch &amp; Software Erfunden KG",
		"Müller &amp; Söhne Beispiel OHG",
		"Kontoauszug Beispielbank 11/2026",
	]
	xml = zipfile.ZipFile(result.packages[0]).read("document.xml").decode()
	assert (
		"<keywords>Belegnr. ER-2026-0041; Datum 03.11.2026; Betrag 119,00 EUR; Papierwaren Fiktiv GmbH; "
		"Konto 70001; fällig 03.12.2026</keywords>"
	) in xml


def test_voucher_without_partner_or_designation_gets_a_short_designation(write_input, tmp_path):
	inp = write_input(lambda d: d["vouchers"][3].pop("designation"))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert descriptions(result)[3] == "Beleg BK-2026-0011"


def test_long_partner_name_is_cut_at_a_word_boundary(write_input, tmp_path):
	long_name = "Sehr lange Beispielfirma für Testzwecke mit Zusatz GmbH & Co. KG"
	inp = write_input(lambda d: d["vouchers"][0].update(partner_name=long_name))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert descriptions(result)[0] == "Sehr lange Beispielfirma für Testzwecke"


@pytest.mark.parametrize(
	"text,expected",
	[
		("Kurz", "Kurz"),
		("A" * 45, "A" * 40),
		("Wort " * 10, "Wort Wort Wort Wort Wort Wort Wort Wort"),
		("Firma GmbH, Niederlassung Beispielstadt Nord", "Firma GmbH, Niederlassung Beispielstadt"),
	],
)
def test_cut_at_word(text, expected):
	assert cut_at_word(text, 40) == expected
	assert len(cut_at_word(text, 40)) <= 40


def test_typographic_characters_in_the_partner_name_are_mapped(write_input, tmp_path):
	inp = write_input(lambda d: d["vouchers"][0].update(partner_name="Müller – „Beispiel“ GmbH"))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert descriptions(result)[0] == 'Müller - "Beispiel" GmbH'


def test_other_characters_outside_the_xml_character_set_become_underscores(write_input, tmp_path):
	inp = write_input(lambda d: d["vouchers"][0].update(partner_name="Papier ✓ GmbH"))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert descriptions(result)[0] == "Papier _ GmbH"
	assert any("replaced by '_'" in warning for warning in result.warnings)


def new_store(d):
	d["company"]["store_version"] = "new"


PLAIN_NAMES = [
	"AR-2026-0107.pdf",
	"BK-2026-0011.pdf",
	"ER-2026-0041.pdf",
	"ER-2026-0042.pdf",
	"ER-2026-0042_2.pdf",
]


def test_new_store_version_builds_a_batch_without_links_next_to_the_plain_files(write_input, tmp_path):
	"""No document package and no document ids; each file is named by the invoice number of its rows' Belegfeld 1,
	where the document store's search finds it."""
	built = handover.build_package(model.load_file(write_input(new_store)), created_at=CREATED_AT)
	assert built.kind == handover.PLAIN
	assert {entry["guid"] for entry in built.document_ids.vouchers.values()} == {None}
	assert len(built.document_ids.vouchers) == 4
	assert built.names() == [*PLAIN_NAMES, "EXTF_Buchungsstapel_2026-11.csv"]
	assert (built.documents, built.bookings) == (4, 6)
	rows = [line.split(";") for line in built.files[-1].data().decode("cp1252").split("\r\n")[2:-1]]
	assert {row[19] for row in rows} == {'""'}
	numbers = {row[10].strip('"') for row in rows}
	assert {name.removesuffix(".pdf").removesuffix("_2") for name in PLAIN_NAMES} == numbers
	assert any("no document links" in warning for warning in built.warnings)
	assert any("a person can search for it" in warning for warning in built.warnings)
	written = handover.write(built, tmp_path / "o")
	assert sorted(path.name for path in (tmp_path / "o").iterdir()) == sorted(
		[handover.MANIFEST, *(path.name for path in written)]
	)


def test_plain_files_alone_for_either_store_version(write_input, tmp_path):
	for mutate in (new_store, lambda d: None):
		built = handover.build_plain(model.load_file(write_input(mutate)))
		assert built.kind == handover.PLAIN and built.document_ids is None and built.bookings == 0
		assert built.names() == PLAIN_NAMES


def test_previous_store_version_is_the_default_and_explicit_value_works(write_input, tmp_path):
	inp = write_input(lambda d: d["company"].update(store_version="previous"))
	assert build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT).packages


def test_invalid_store_version_is_refused(write_input, tmp_path):
	inp = write_input(lambda d: d["company"].update(store_version="neu"))
	with pytest.raises(HandoverRefused, match="store_version"):
		build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
