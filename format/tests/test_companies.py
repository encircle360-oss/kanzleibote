"""Several companies: each input is one company, each hand-over and state of document ids belongs to exactly one. Two
companies with the same voucher numbers get their own document ids, their own batches and their own packages, and the
state of one company is refused for the other."""

import json
import zipfile

import pytest
from conftest import CREATED_AT, build

from kanzleibote_format.errors import HandoverRefused


@pytest.fixture
def two_companies(write_input):
	"""The example period for the first company and the same vouchers, numbers and files for a second one."""
	first = write_input(lambda d: None)
	data = json.loads(first.read_text(encoding="utf-8"))
	data["company"].update(name="Zweite Beispiel GmbH", client_number=2)
	second = first.with_name("input-second.json")
	second.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
	return first, second


def test_the_same_voucher_numbers_in_two_companies_get_their_own_ids_batches_and_packages(
	two_companies, tmp_path
):
	first, second = two_companies
	one = build(first, tmp_path / "one", tmp_path / "one.json", created_at=CREATED_AT)
	two = build(second, tmp_path / "two", tmp_path / "two.json", created_at=CREATED_AT)
	ids_one = json.loads((tmp_path / "one.json").read_text(encoding="utf-8"))
	ids_two = json.loads((tmp_path / "two.json").read_text(encoding="utf-8"))
	assert (ids_one["client"], ids_two["client"]) == ("1001/1", "1001/2")
	assert ids_one["documents"].keys() == ids_two["documents"].keys()
	guids_one = {entry["guid"] for entry in ids_one["documents"].values()}
	guids_two = {entry["guid"] for entry in ids_two["documents"].values()}
	assert guids_one.isdisjoint(guids_two)
	for result, guids, client in ((one, guids_one, b";1001;1;"), (two, guids_two, b";1001;2;")):
		batch = result.batch.read_bytes()
		assert client in batch.split(b"\r\n")[0]
		linked = {line.split('"BEDI ""')[1][:36] for line in batch.decode("cp1252").split("\r\n")[2:-1]}
		assert linked == guids
		xml = zipfile.ZipFile(result.packages[0]).read("document.xml").decode()
		assert all(f'guid="{guid}"' in xml for guid in guids)
		assert not any(f'guid="{guid}"' in xml for guid in (guids_one | guids_two) - guids)


def test_the_state_of_one_company_is_refused_for_the_other(two_companies, tmp_path):
	first, second = two_companies
	build(first, tmp_path / "one", tmp_path / "one.json", created_at=CREATED_AT)
	with pytest.raises(HandoverRefused, match="belongs to client '1001/1', not '1001/2'"):
		build(second, tmp_path / "two", tmp_path / "one.json", created_at=CREATED_AT)
	assert not (tmp_path / "two").exists()
