import csv
import io

from conftest import CREATED_AT, build

from kanzleibote_format.columns import COLUMNS

EXPECTED_HEADER = (
	b'"EXTF";700;21;"Buchungsstapel";13;20261201090000000;;"";"";"";1001;1;20260101;4;20261101;20261130;'
	b'"Buchungsstapel 2026-11";"";1;0;0;"EUR";;"";;;"03";;;"";""\r\n'
)


def batch_bytes(example):
	inp, state, out, _ = example
	return build(inp, out, state, created_at=CREATED_AT).batch.read_bytes()


def test_header_line_is_byte_exact(example):
	assert batch_bytes(example).startswith(EXPECTED_HEADER)


def test_header_has_31_fields_and_column_line_125(example):
	lines = batch_bytes(example).split(b"\r\n")
	assert len(lines[0].split(b";")) == 31
	assert len(lines[1].split(b";")) == 125
	assert lines[1].startswith(b"Umsatz (ohne Soll/Haben-Kz);Soll/Haben-Kennzeichen;")
	assert b"Gegenkonto (ohne BU-Schl\xfcssel)" in lines[1]


def test_umlauts_and_quotes_are_windows_1252(example):
	data = batch_bytes(example)
	assert b'"B\xfcrobedarf Papierwaren Fiktiv"' in data
	assert b'"M\xfcller & S\xf6hne Beispiel OHG Beratung"' in data
	assert b'"Fachbuch ""Steuern kompakt"""' in data
	assert b'"Kontof\xfchrungsentgelt November"' in data
	assert not data.startswith(b"\xef\xbb\xbf")
	assert "Bürobedarf".encode() not in data


def test_euro_sign_is_0x80(write_input, tmp_path):
	inp = write_input(lambda d: d["bookings"][0].update(text="Bürobedarf 100 €"))
	data = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT).batch.read_bytes()
	assert b'"B\xfcrobedarf 100 \x80"' in data


def test_a_booking_text_outside_windows_1252_is_transliterated_with_a_warning(write_input, tmp_path):
	inp = write_input(lambda d: d["bookings"][0].update(text="Łódź Papier ✓ Đuro"))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert '"Lódz Papier _ Duro"'.encode("cp1252") in result.batch.read_bytes()
	assert any("'Łódź Papier ✓ Đuro' becomes 'Lódz Papier _ Duro'" in w for w in result.warnings)


def test_cost_centre_vat_id_service_date_and_due_date(write_input, tmp_path):
	def mutate(d):
		d["bookings"][0].update(
			cost_center="100", eu_vat_id="ATU12345678", service_date="2026-10-31", due_date="2026-12-03"
		)

	rows = list(
		csv.reader(
			io.StringIO(
				build(write_input(mutate), tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
				.batch.read_bytes()
				.decode("cp1252"),
				newline="",
			),
			delimiter=";",
		)
	)
	assert (rows[2][36], rows[2][39], rows[2][114], rows[2][116]) == (
		"100",
		"ATU12345678",
		"31102026",
		"03122026",
	)
	assert (rows[3][36], rows[3][39], rows[3][114], rows[3][116]) == ("", "", "", "")


def test_every_line_ends_with_crlf_and_rows_have_125_fields(example):
	data = batch_bytes(example)
	assert data.endswith(b"\r\n")
	assert data.count(b"\n") == data.count(b"\r\n")
	rows = list(csv.reader(io.StringIO(data.decode("cp1252"), newline=""), delimiter=";"))
	assert all(len(r) == 125 for r in rows[2:])
	assert len(rows) == 2 + 6


def test_data_row_fields(example):
	rows = list(csv.reader(io.StringIO(batch_bytes(example).decode("cp1252"), newline=""), delimiter=";"))
	first, keyed = rows[2], rows[4]
	assert first[0] == "100,00" and first[1] == "S"
	assert first[6] == "4930" and first[7] == "70001" and first[8] == ""
	assert first[9] == "0311"
	assert first[10] == "ER-2026-0041"
	assert first[19].startswith('BEDI "') and first[19].endswith('"')
	assert keyed[8] == "8"
	assert rows[6][0] == "1190,00"


def test_empty_text_columns_are_quoted_and_numeric_ones_bare(example):
	line = batch_bytes(example).split(b"\r\n")[2].decode("cp1252")
	parts = line.split(";")
	for (name, is_text), value in zip(COLUMNS[20:], parts[20:], strict=False):
		assert value == ('""' if is_text else ""), name


def test_long_booking_text_is_cut_with_warning(write_input, tmp_path):
	inp = write_input(lambda d: d["bookings"][0].update(text="x" * 75))
	result = build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
	assert b'"' + b"x" * 60 + b'"' in result.batch.read_bytes()
	assert any("cut to 60" in w for w in result.warnings)


def test_lock_flag_sets_header_field_21(write_input, tmp_path):
	inp = write_input(lambda d: d["batch"].update(lock=True))
	header = (
		build(inp, tmp_path / "o", tmp_path / "s.json", created_at=CREATED_AT)
		.batch.read_bytes()
		.split(b"\r\n")[0]
	)
	assert header.split(b";")[20] == b"1"
