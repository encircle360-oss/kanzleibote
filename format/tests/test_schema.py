"""The optional check against the vendor's schema.

The tests that need the vendor's schema fetch it once from the developer portal into the cache, checked against the
pinned SHA-256, and are skipped with the reason when it cannot be fetched; the CI fetches it before the tests. The
other tests use a small schema of their own under the same file name, so that the code of the check is covered
without any file of the vendor.
"""

import hashlib
import importlib
import os
import zipfile
from pathlib import Path

import pytest
from conftest import CREATED_AT, GOLDEN, TEST_CREATED_AT, build

from kanzleibote_format import document_package, handover, model, schema
from kanzleibote_format.errors import HandoverRefused

# The cache as the machine has it, read before the tests point $KANZLEIBOTE_XSD_DIR elsewhere.
VENDOR_CACHE = schema.cache_dir()
OWN_SCHEMA = f"""<?xml version="1.0" encoding="utf-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="{document_package.NAMESPACE}"
	elementFormDefault="qualified">
	<xs:element name="archive">
		<xs:complexType>
			<xs:sequence><xs:any processContents="skip" minOccurs="0" maxOccurs="unbounded"/></xs:sequence>
			<xs:attribute name="version" type="xs:string" fixed="6.0" use="required"/>
			<xs:anyAttribute processContents="skip"/>
		</xs:complexType>
	</xs:element>
</xs:schema>
"""


@pytest.fixture(scope="session")
def vendor_schema() -> Path:
	reason = schema.unavailable_reason(VENDOR_CACHE)
	if reason and schema._etree() is not None:
		try:
			schema.fetch(target=VENDOR_CACHE)
		except schema.SchemaUnreachable as exc:
			pytest.skip(f"the vendor's schema could not be fetched: {exc}")
		except schema.SchemaUnavailable as exc:
			pytest.fail(f"the vendor's schema was fetched but cannot be used: {exc}")
		reason = schema.unavailable_reason(VENDOR_CACHE)
	if reason:
		pytest.skip(f"the vendor's schema check cannot run: {reason}")
	return VENDOR_CACHE


@pytest.fixture
def with_vendor_schema(vendor_schema, monkeypatch):
	monkeypatch.setenv(schema.DIRECTORY_ENV, str(vendor_schema))
	return vendor_schema


@pytest.fixture
def own_schema(tmp_path, monkeypatch):
	directory = tmp_path / "own-xsd"
	directory.mkdir()
	(directory / schema.DOCUMENT_SCHEMA).write_text(OWN_SCHEMA, encoding="utf-8")
	monkeypatch.setenv(schema.DIRECTORY_ENV, str(directory))
	return directory


# --- with the vendor's schema -----------------------------------------------------------------


def test_golden_document_xml_is_valid_against_the_vendors_schema(with_vendor_schema):
	assert schema.problems((GOLDEN / "document.xml").read_bytes()) == []
	assert schema.problems((GOLDEN / "document-test-2026-12.xml").read_bytes()) == []


def test_built_package_is_checked_against_the_vendors_schema(example, with_vendor_schema):
	inp, state, out, _ = example
	result = build(inp, out, state, created_at=CREATED_AT)
	assert not any("not checked" in warning for warning in result.warnings)
	with zipfile.ZipFile(result.packages[0]) as archive:
		assert schema.problems(archive.read("document.xml")) == []


@pytest.mark.parametrize(
	"old,new",
	[
		(b'processID="2"', b'processID="3"'),
		(b'guid="', b'guid="X'),
		(
			b'<level id="3" name="2026-11"/>',
			b'<level id="3" name="this name is far longer than thirty chars"/>',
		),
		(b'version="6.0"', b'version="5.0"'),
	],
)
def test_the_vendors_schema_rejects_broken_document_xml(with_vendor_schema, old, new):
	data = (GOLDEN / "document.xml").read_bytes().replace(old, new, 1)
	assert schema.problems(data)


def test_every_part_and_the_inbox_state_are_valid(write_input, tmp_path, with_vendor_schema, monkeypatch):
	monkeypatch.setattr(document_package, "MAX_DOCUMENTS_PER_PACKAGE", 2)
	inp = write_input(lambda d: d.update(documents={"state": "inbox"}))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert len(result.packages) == 2
	for package in result.packages:
		assert schema.problems(zipfile.ZipFile(package).read("document.xml")) == []


def test_the_test_period_is_valid(test_period, tmp_path, with_vendor_schema):
	result = build(test_period / "input.json", tmp_path / "o", created_at=TEST_CREATED_AT)
	assert schema.problems(zipfile.ZipFile(result.packages[0]).read("document.xml")) == []


# --- the code of the check, with a schema of its own ------------------------------------------


def test_the_check_runs_with_a_schema_in_the_cache(own_schema):
	assert schema.unavailable_reason() is None
	assert schema.problems((GOLDEN / "document.xml").read_bytes()) == []
	broken = (GOLDEN / "document.xml").read_bytes().replace(b'version="6.0"', b'version="5.0"', 1)
	(problem,) = schema.problems(broken)
	assert problem.startswith("document.xml fails the vendor's schema:") and "(line 2)" in problem


def test_a_package_the_schema_rejects_is_refused(example, own_schema, monkeypatch):
	inp, state, out, _ = example
	original = document_package.document_xml
	monkeypatch.setattr(
		document_package,
		"document_xml",
		lambda *args: original(*args).replace(b'version="6.0"', b'version="5.0"', 1),
	)
	with pytest.raises(HandoverRefused, match="fails the vendor's schema"):
		build(inp, out, state, created_at=CREATED_AT)
	assert not out.exists()


def test_without_the_schema_the_check_is_skipped_with_a_warning(example, tmp_path):
	inp, state, out, _ = example
	assert "is not in" in schema.unavailable_reason()
	with pytest.raises(schema.SchemaUnavailable):
		schema.problems(b"<archive/>")
	result = build(inp, out, state, created_at=CREATED_AT)
	assert any("not checked against the vendor's schema" in warning for warning in result.warnings)


def test_without_lxml_the_check_is_skipped(own_schema, monkeypatch):
	real = importlib.import_module

	def without_lxml(name, *args):
		if name.startswith("lxml"):
			raise ImportError(name)
		return real(name, *args)

	monkeypatch.setattr(importlib, "import_module", without_lxml)
	assert schema.unavailable_reason() == "lxml is not installed"


def test_the_cache_is_in_the_home_folder_unless_configured(monkeypatch, tmp_path):
	monkeypatch.delenv(schema.DIRECTORY_ENV)
	monkeypatch.setenv("HOME", str(tmp_path))
	assert schema.cache_dir() == tmp_path / ".cache" / "kanzleibote" / "xsd"


def test_a_plain_hand_over_needs_no_schema(example):
	inp, _, _, _ = example
	assert not handover.build_plain(model.load_file(inp)).warnings


# --- fetching ---------------------------------------------------------------------------------


def own_zip(tmp_path: Path, names=schema.NEEDED) -> tuple[Path, str]:
	path = tmp_path / "schemas.zip"
	with zipfile.ZipFile(path, "w") as archive:
		for name in names:
			archive.writestr(f"XSD/{name}", OWN_SCHEMA)
	return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_fetch_extracts_the_needed_files_and_checks_the_hash(tmp_path):
	path, digest = own_zip(tmp_path)
	written = schema.fetch(path.as_uri(), digest, tmp_path / "out")
	assert sorted(p.name for p in written) == sorted(schema.NEEDED)
	assert digest in (tmp_path / "out" / "SOURCE.txt").read_text(encoding="utf-8")
	with pytest.raises(schema.SchemaUnavailable, match="SHA-256 mismatch"):
		schema.fetch(path.as_uri(), "0" * 64, tmp_path / "out2")
	assert not (tmp_path / "out2").exists()


def test_fetch_into_the_cache(tmp_path, monkeypatch):
	path, _ = own_zip(tmp_path)
	monkeypatch.setenv(schema.DIRECTORY_ENV, str(tmp_path / "cache"))
	schema.fetch(path.as_uri(), None)
	assert (tmp_path / "cache" / schema.DOCUMENT_SCHEMA).is_file()


def test_fetch_refuses_what_it_cannot_use(tmp_path):
	path, _ = own_zip(tmp_path, names=(schema.DOCUMENT_SCHEMA,))
	with pytest.raises(schema.SchemaUnavailable, match="missing"):
		schema.fetch(path.as_uri(), None, tmp_path / "out")
	(tmp_path / "broken.zip").write_bytes(b"no zip")
	with pytest.raises(schema.SchemaUnavailable, match="no ZIP"):
		schema.fetch((tmp_path / "broken.zip").as_uri(), None, tmp_path / "out")
	with pytest.raises(schema.SchemaUnreachable, match="cannot be fetched"):
		schema.fetch((tmp_path / "absent.zip").as_uri(), None, tmp_path / "out")
	with pytest.raises(schema.SchemaUnavailable, match="only https and file"):
		schema.fetch("ftp://example.com/schemas.zip", None, tmp_path / "out")


def test_the_fetch_script(tmp_path, capsys):
	import sys

	sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
	try:
		import fetch_schemas
	finally:
		sys.path.pop(0)
	path, digest = own_zip(tmp_path)
	assert (
		fetch_schemas.main(["--url", path.as_uri(), "--sha256", digest, "--target", str(tmp_path / "o")]) == 0
	)
	assert str(tmp_path / "o" / schema.DOCUMENT_SCHEMA) in capsys.readouterr().out
	assert (
		fetch_schemas.main(["--url", path.as_uri(), "--sha256", "0" * 64, "--target", str(tmp_path / "x")])
		== 1
	)
	assert "mismatch" in capsys.readouterr().err
	absent = (tmp_path / "absent.zip").as_uri()
	assert (
		fetch_schemas.main(["--url", absent, "--target", str(tmp_path / "y")])
		== fetch_schemas.UNREACHABLE
		== 3
	)
	assert "cannot be fetched" in capsys.readouterr().err
	assert os.environ[schema.DIRECTORY_ENV]
