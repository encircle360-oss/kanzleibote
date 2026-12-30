import zipfile

from conftest import CREATED_AT, GOLDEN, build


def test_example_matches_golden_files_byte_for_byte(example):
	inp, state, out, _ = example
	result = build(inp, out, state, created_at=CREATED_AT)
	assert result.batch.read_bytes() == (GOLDEN / "EXTF_Buchungsstapel_2026-11.csv").read_bytes()
	with zipfile.ZipFile(result.packages[0]) as zf:
		assert zf.read("document.xml") == (GOLDEN / "document.xml").read_bytes()
		assert zf.namelist()[0] == "document.xml"
		assert all("/" not in n and n.isascii() for n in zf.namelist())
	assert [p.name for p in result.packages] == ["package-2026-11.zip"]


def test_every_booking_links_a_document_of_the_package(example):
	inp, state, out, _ = example
	result = build(inp, out, state, created_at=CREATED_AT)
	with zipfile.ZipFile(result.packages[0]) as zf:
		xml = zf.read("document.xml").decode()
	lines = result.batch.read_bytes().decode("cp1252").split("\r\n")[2:-1]
	for line in lines:
		guid = line.split('"BEDI ""')[1].split('"""')[0]
		assert f'guid="{guid}"' in xml
