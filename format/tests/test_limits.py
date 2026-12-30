import zipfile

import pytest
from conftest import CREATED_AT, build
from make_example_pdfs import minimal_pdf

from kanzleibote_format import document_files, document_package, handover, model
from kanzleibote_format.errors import HandoverRefused


def many_vouchers(n):
	def mutate(d):
		template_v, template_b = d["vouchers"][3], d["bookings"][5]
		d["vouchers"], d["bookings"] = [], []
		for i in range(n):
			vid, no = f"JV-{i:05d}", f"BK-{i:05d}"
			d["vouchers"].append(dict(template_v, id=vid, number=no))
			d["bookings"].append(dict(template_b, voucher=vid, document_number=no))

	return mutate


def test_split_by_zip_entry_limit(write_input, tmp_path, monkeypatch):
	monkeypatch.setattr(document_package, "MAX_ZIP_ENTRIES", 4)  # document.xml + 3 files
	result = build(write_input(many_vouchers(7)), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert [p.name for p in result.packages] == [
		"package-2026-11-part01.zip",
		"package-2026-11-part02.zip",
		"package-2026-11-part03.zip",
	]
	counts = [len(zipfile.ZipFile(p).namelist()) for p in result.packages]
	assert counts == [4, 4, 2]
	for p in result.packages:
		document_package.check_characters(zipfile.ZipFile(p).read("document.xml"))


def test_split_by_document_limit(write_input, tmp_path, monkeypatch):
	monkeypatch.setattr(document_package, "MAX_DOCUMENTS_PER_PACKAGE", 2)
	result = build(write_input(many_vouchers(5)), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert len(result.packages) == 3


def test_split_by_size(write_input, tmp_path):
	result = build(
		write_input(many_vouchers(4)),
		tmp_path / "o",
		tmp_path / "s.json",
		created_at=CREATED_AT,
		max_package_bytes=1000,
	)
	assert len(result.packages) == 4


def test_the_limits_match_the_published_sources():
	assert document_package.MAX_DOCUMENTS_PER_PACKAGE == 4999
	assert document_package.MAX_ZIP_ENTRIES == 5000
	assert document_files.MAX_FILE_BYTES == 20_000_000
	assert document_package.HARD_PACKAGE_BYTES == 465_000_000


def test_stale_parts_of_an_earlier_run_are_removed(write_input, tmp_path, monkeypatch):
	out = tmp_path / "o"
	monkeypatch.setattr(document_package, "MAX_DOCUMENTS_PER_PACKAGE", 2)
	build(write_input(many_vouchers(5)), out, tmp_path / "s.json", created_at=CREATED_AT)
	monkeypatch.setattr(document_package, "MAX_DOCUMENTS_PER_PACKAGE", 4999)
	build(write_input(many_vouchers(5)), out, tmp_path / "s.json", created_at=CREATED_AT)
	assert sorted(p.name for p in out.glob("package-*.zip")) == ["package-2026-11.zip"]


def test_only_the_exact_package_parts_of_the_period_are_removed(write_input, tmp_path):
	"""Without the list of an earlier write, a package of another period whose label starts the same stays."""
	out = tmp_path / "o"
	out.mkdir()
	for name in ("package-2026-11-part01.zip", "package-2026-11-test.zip", "package-2026-11x.zip"):
		(out / name).write_bytes(b"older")
	build(write_input(lambda d: None), out, tmp_path / "s.json", created_at=CREATED_AT)
	assert sorted(p.name for p in out.glob("package-*.zip")) == [
		"package-2026-11-test.zip",
		"package-2026-11.zip",
		"package-2026-11x.zip",
	]


def test_a_failed_write_leaves_no_file_behind(write_input, tmp_path, monkeypatch):
	out = tmp_path / "o"
	out.mkdir()
	(out / "keep.pdf").write_bytes(b"%PDF-1.4 kept")
	period = model.load_file(write_input(lambda d: None))
	built = handover.build_package(period, created_at=CREATED_AT)

	def full(*_):
		raise OSError("no space left on device")

	monkeypatch.setattr(handover.shutil, "copyfile", full)
	monkeypatch.setattr(handover.os, "replace", full)
	with pytest.raises(OSError, match="no space"):
		handover.write(built, out)
	assert sorted(p.name for p in out.iterdir()) == ["keep.pdf"]


def test_a_broken_list_of_written_files_is_ignored(write_input, tmp_path):
	out = tmp_path / "o"
	out.mkdir()
	handover.manifest_path(out).write_text("[1, 2]", encoding="utf-8")
	(out / "other.pdf").write_bytes(b"%PDF-1.4")
	build(write_input(lambda d: None), out, tmp_path / "s.json", created_at=CREATED_AT)
	assert (out / "other.pdf").exists()
	handover.manifest_path(out).write_text("{", encoding="utf-8")
	build(write_input(lambda d: None), out, tmp_path / "s.json", created_at=CREATED_AT)
	assert (out / "other.pdf").exists()


def test_file_over_20_mb_is_refused(write_input, tmp_path):
	def mutate(d):
		big = tmp_path / "variant" / "pdfs" / "big.pdf"
		big.write_bytes(minimal_pdf(["x"]) + b"\0" * 20_000_001)
		d["vouchers"][3]["file"] = "pdfs/big.pdf"

	with pytest.raises(HandoverRefused, match="20 MB"):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)


def test_disallowed_file_type_is_refused_unless_extended(write_input, tmp_path):
	def mutate(d):
		(tmp_path / "variant" / "pdfs" / "note.docx").write_bytes(b"PK\3\4 invented")
		d["vouchers"][3]["attachments"] = ["pdfs/note.docx"]

	inp = write_input(mutate)
	with pytest.raises(HandoverRefused, match="not allowed"):
		build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT, extended_types=True)
	assert any(n.endswith(".docx") for n in zipfile.ZipFile(result.packages[0]).namelist())


def test_fake_pdf_and_missing_file_are_refused(write_input, tmp_path):
	def mutate(d):
		(tmp_path / "variant" / "pdfs" / "fake.pdf").write_bytes(b"not a pdf")
		d["vouchers"][0]["file"] = "pdfs/fake.pdf"
		d["vouchers"][1]["file"] = "pdfs/missing.pdf"

	with pytest.raises(HandoverRefused) as exc:
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	text = str(exc.value)
	assert "is not a PDF" in text and "file not found" in text


def test_more_than_50_files_per_document_is_refused(write_input, tmp_path):
	def mutate(d):
		d["vouchers"][3]["attachments"] = ["pdfs/bank-2026-11.pdf"] * 50

	with pytest.raises(HandoverRefused, match="at most 50"):
		build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
