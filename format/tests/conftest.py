"""The example periods of examples/ as writable copies with their PDFs generated, and `build`, which runs a whole
package hand-over the way the command line does: read the input, lock and load the state, build, save the state with
the new ids pending, write the files and confirm the state."""

import copy
import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import make_example_pdfs
import make_test_pdfs
import pytest

from kanzleibote_format import document_ids, handover, model

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
EXAMPLE = EXAMPLES / "period-2026-11"
TEST_PERIOD = EXAMPLES / "test-period"
GOLDEN = ROOT / "tests" / "golden"
CREATED_AT = datetime(2026, 12, 1, 9, 0, 0)
TEST_CREATED_AT = datetime(2026, 12, 30, 12, 0, 0)


@dataclass
class Result:
	packages: list[Path]
	batch: Path
	state: Path
	warnings: list[str]
	documents: int
	bookings: int


def build(input_path: Path, out: Path, state: Path | None = None, **options) -> Result:
	period = model.load_file(input_path)
	state = Path(state) if state else document_ids.default_state_path(period.company.client, period.purpose)
	with document_ids.locked(state):
		ids = document_ids.load_file(state, period.company.client, period.purpose)
		built = handover.build_package(period, ids, **options)
		document_ids.save_file(built.document_ids, state)
		paths = handover.write(built, out)
		document_ids.save_file(built.document_ids.confirmed(), state)
	packages = [path for path in paths if path.suffix == ".zip"]
	batch = next(path for path in paths if path.suffix == ".csv")
	return Result(packages, batch, state, built.warnings, built.documents, built.bookings)


def copy_period(source: Path, target: Path) -> Path:
	shutil.copytree(source, target, ignore=shutil.ignore_patterns("pdfs", "__pycache__", "*.py"))
	if source == TEST_PERIOD:
		make_test_pdfs.write_pdfs(target / "pdfs")
	else:
		make_example_pdfs.write_pdfs(target / "pdfs")
	return target


@pytest.fixture
def example(tmp_path):
	"""A writable copy of the example period: (input path, state path, out dir, parsed input)."""
	work = copy_period(EXAMPLE, tmp_path / "period")
	return (
		work / "input.json",
		work / "document-ids.json",
		tmp_path / "out",
		json.loads((work / "input.json").read_text(encoding="utf-8")),
	)


@pytest.fixture
def write_input(tmp_path):
	"""Write a modified copy of the example input next to the example PDFs and return its path."""
	work = copy_period(EXAMPLE, tmp_path / "variant")
	base = json.loads((EXAMPLE / "input.json").read_text(encoding="utf-8"))
	(work / "document-ids.json").unlink()

	def _write(mutate):
		data = copy.deepcopy(base)
		mutate(data)
		path = work / "input.json"
		path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
		return path

	return _write


@pytest.fixture
def test_period(tmp_path):
	return copy_period(TEST_PERIOD, tmp_path / "test-period")


@pytest.fixture(autouse=True)
def no_schema_by_default(monkeypatch, tmp_path_factory):
	"""The tests run without the vendor's schema unless they ask for it (test_schema.py), so that a cache on the
	machine does not change what they see."""
	monkeypatch.setenv("KANZLEIBOTE_XSD_DIR", str(tmp_path_factory.mktemp("no-schema")))


@pytest.fixture(autouse=True)
def state_dir(monkeypatch, tmp_path_factory):
	"""The default place of the states, a folder of the test's own instead of the user's data folder."""
	folder = tmp_path_factory.mktemp("states")
	monkeypatch.setenv("KANZLEIBOTE_STATE_DIR", str(folder))
	return folder
