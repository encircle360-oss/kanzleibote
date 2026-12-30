"""The test period, built so that nothing of it can be taken for a real voucher, and the document state setting."""

import json
import re
import zipfile

import make_test_pdfs
import pytest
from conftest import CREATED_AT, GOLDEN, TEST_CREATED_AT, TEST_PERIOD, build

from kanzleibote_format import document_package, handover, model
from kanzleibote_format.errors import HandoverRefused

BANNER = "TEST – KEIN ECHTER BELEG – NICHT BUCHEN".encode("cp1252")


def doc_xml(result) -> str:
	with zipfile.ZipFile(result.packages[0]) as archive:
		return archive.read("document.xml").decode()


# --- document state ---------------------------------------------------------------------------


def test_default_state_is_filed_with_repository(example):
	inp, state, out, _ = example
	xml = doc_xml(build(inp, out, state, created_at=CREATED_AT))
	assert xml.count('processID="2"') == 4 and "<repository>" in xml


def test_inbox_state_writes_process_id_1_without_repository(write_input, tmp_path):
	inp = write_input(lambda d: d.update(documents={"state": "inbox"}))
	xml = doc_xml(build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT))
	assert xml.count('processID="1"') == 4 and 'processID="2"' not in xml
	assert "<repository>" not in xml
	document_package.check_characters(xml.encode())


def test_filed_state_explicit(write_input, tmp_path):
	inp = write_input(lambda d: d.update(documents={"state": "filed"}))
	xml = doc_xml(build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT))
	assert xml.count('processID="2"') == 4


@pytest.mark.parametrize("value", ["archive", "1", "", None])
def test_invalid_state_is_refused(write_input, tmp_path, value):
	inp = write_input(lambda d: d.update(documents={"state": value}))
	with pytest.raises(HandoverRefused, match="inbox = processID 1"):
		build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)


# --- the test period --------------------------------------------------------------------------


def test_test_period_matches_its_golden_files(test_period, tmp_path):
	result = build(
		test_period / "input.json",
		tmp_path / "o",
		test_period / "document-ids.test.json",
		created_at=TEST_CREATED_AT,
	)
	assert result.batch.read_bytes() == (GOLDEN / "EXTF_Buchungsstapel_test-2026-12.csv").read_bytes()
	assert doc_xml(result).encode() == (GOLDEN / "document-test-2026-12.xml").read_bytes()
	with zipfile.ZipFile(result.packages[0]) as archive:
		for name in archive.namelist()[1:]:
			source = test_period / "pdfs" / (name.rsplit("_", 2)[0] + ".pdf")
			assert archive.read(name) == source.read_bytes(), name


def test_test_package_is_marked_everywhere(test_period, tmp_path):
	result = build(
		test_period / "input.json",
		tmp_path / "o",
		test_period / "document-ids.test.json",
		created_at=TEST_CREATED_AT,
	)
	xml = doc_xml(result)
	document_package.check_characters(xml.encode())
	assert xml.count('processID="1"') == 3 and "<repository>" not in xml
	descriptions = re.findall(r"<description>(.*?)</description>", xml)
	assert descriptions == ["Test Lieferant (Beispiel)", "Testbeleg (Beispiel)", "Test Kunde (Beispiel)"]
	assert all(k.startswith("TEST - nicht buchen") for k in re.findall(r"<keywords>(.*?)</keywords>", xml))
	names = zipfile.ZipFile(result.packages[0]).namelist()
	assert all(n.startswith("TEST_") for n in names if n != "document.xml")
	batch = result.batch.read_bytes().decode("cp1252").split("\r\n")
	assert batch[0].split(";")[16] == '"TEST NICHT BUCHEN"'
	for row in batch[2:-1]:
		fields = row.split(";")
		assert fields[10].startswith('"TEST-') and fields[13].startswith('"TEST – nicht buchen')


def test_every_page_of_every_test_pdf_carries_the_banner(tmp_path):
	pdfs = sorted(make_test_pdfs.write_pdfs(tmp_path / "pdfs"))
	assert [p.name for p in pdfs] == ["TEST_AR_0001.pdf", "TEST_ER_0001.pdf", "TEST_SO_0001.pdf"]
	for pdf in pdfs:
		data = pdf.read_bytes()
		pages = len(re.findall(rb"/Type /Page /Parent", data))
		assert data.count(BANNER) == 2 * pages, pdf.name
		assert len(re.findall(rb"Testnummer TEST-\d{4} \x96 erstellt am 30\.12\.2026", data)) == 2 * pages
	assert (
		len(re.findall(rb"/Type /Page /Parent", (tmp_path / "pdfs" / "TEST_AR_0001.pdf").read_bytes())) == 2
	)


def test_test_amounts_and_partners_are_obviously_invented():
	data = json.loads((TEST_PERIOD / "input.json").read_text(encoding="utf-8"))
	assert data["purpose"] == "test" and data["documents"]["state"] == "inbox"
	assert [v["gross_amount"] for v in data["vouchers"]] == ["1.23", "2.34", "3.45"]
	assert all("(Beispiel)" in v["partner_name"] for v in data["vouchers"])
	assert all(v["number"].startswith("TEST-") for v in data["vouchers"])


def test_plain_export_copies_only_the_documents(test_period, tmp_path):
	built = handover.build_plain(model.load_file(test_period / "input.json"))
	written = handover.write(built, tmp_path / "plain")
	assert sorted(p.name for p in written) == ["TEST-AR-0001.pdf", "TEST-ER-0001.pdf", "TEST-SO-0001.pdf"]
	assert sorted(p.name for p in (tmp_path / "plain").iterdir()) == sorted(
		[handover.MANIFEST, *(p.name for p in written)]
	)
	for path in written:
		source = test_period / "pdfs" / path.name.replace("-", "_")
		assert path.read_bytes() == source.read_bytes()


@pytest.mark.parametrize(
	"mutate,match",
	[
		(lambda d: d["vouchers"][0].update(number="ER-0001"), "must start with 'TEST-'"),
		(lambda d: d["bookings"][0].update(text="Bürobedarf"), "booking text must start"),
		(lambda d: d["batch"].update(description="Stapel 12"), "'description' must start"),
		(lambda d: d["vouchers"][0].update(partner_name="Lieferant (Beispiel)"), "must start with 'Test'"),
	],
)
def test_test_markings_are_enforced(test_period, tmp_path, mutate, match):
	data = json.loads((test_period / "input.json").read_text(encoding="utf-8"))
	mutate(data)
	(test_period / "input.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	with pytest.raises(HandoverRefused, match=match):
		build(test_period / "input.json", tmp_path / "o", tmp_path / "s.json", created_at=TEST_CREATED_AT)


def test_test_file_names_must_start_with_test(test_period, tmp_path):
	(test_period / "pdfs" / "TEST_SO_0001.pdf").rename(test_period / "pdfs" / "SO_0001.pdf")
	data = json.loads((test_period / "input.json").read_text(encoding="utf-8"))
	data["vouchers"][2]["file"] = "pdfs/SO_0001.pdf"
	(test_period / "input.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	with pytest.raises(HandoverRefused, match="must start with 'TEST_'"):
		build(test_period / "input.json", tmp_path / "o", tmp_path / "s.json", created_at=TEST_CREATED_AT)


# --- separate state of the document ids -------------------------------------------------------


def test_test_and_real_ids_never_share_a_state_file(test_period, example, tmp_path):
	real_inp, real_state, real_out, _ = example
	with pytest.raises(HandoverRefused, match="separate state files"):
		build(test_period / "input.json", tmp_path / "o", real_state, created_at=TEST_CREATED_AT)
	with pytest.raises(HandoverRefused, match="separate state files"):
		build(real_inp, real_out, test_period / "document-ids.test.json", created_at=CREATED_AT)


def test_test_period_default_state_file_name(test_period, tmp_path):
	result = build(test_period / "input.json", tmp_path / "o", created_at=TEST_CREATED_AT)
	assert result.state.name == "document-ids-1001-1.test.json"
	assert json.loads(result.state.read_text(encoding="utf-8"))["purpose"] == "test"
