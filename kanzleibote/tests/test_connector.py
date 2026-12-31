"""The connector as the app calls it, without Frappe, against the fake connector of its interface 1 on loopback: the
description and its guard, a hand-in whose repetition returns the same item, the state of an item, the refusals with
their codes, and that the token appears in no message."""

import io
import os
import re
import secrets
from pathlib import Path
from unittest import TestCase, mock

from kanzleibote import connector
from kanzleibote.tests import fake_connector
from kanzleibote.tests.fake_connector import FakeConnector

OPENAPI = Path(__file__).resolve().parents[2] / "connector" / "openapi.yaml"


def enum_after(marker: str) -> list[str]:
	"""The values of the first enum after a line of connector/openapi.yaml, as its flow list writes them."""
	text = OPENAPI.read_text(encoding="utf-8")
	start = text.index(marker)
	found = re.search(r"enum: \[([^\]]*)\]", text[start:], re.S)
	return [value.strip() for value in found[1].replace("\n", " ").split(",")]


# Made for each run; the fake connector checks it as the real one checks its configured token.
TOKEN = secrets.token_urlsafe(32)
COMPANY = "1001-1"


class FakeTestCase(TestCase):
	def setUp(self):
		self.fake = FakeConnector(
			TOKEN, {COMPANY: {"package": "folder", "invoice-in": "mail", "other": "folder"}}
		)
		self.fake.__enter__()
		self.addCleanup(self.fake.__exit__)
		self.client = connector.Connector(self.fake.url, TOKEN)


class DescribeTest(FakeTestCase):
	def test_the_description_allows_the_company_and_its_kinds(self):
		description = self.client.describe()
		self.assertEqual(description["interface"], 1)
		self.assertEqual(
			connector.describe_problems(description, COMPANY, {"package": "package-2026-11.zip"}), []
		)

	def test_what_the_description_refuses(self):
		description = self.client.describe()
		self.assertEqual(
			connector.describe_problems(description, "1001-2", {"package": "p.zip"}),
			["the connector does not allow company 1001-2"],
		)
		self.assertEqual(
			connector.describe_problems(description, COMPANY, {"invoice-out": "RE-1.pdf"}),
			["RE-1.pdf: company 1001-1 offers no kind 'invoice-out' at the connector"],
		)
		mailed = {
			**description,
			"companies": [{"company": COMPANY, "kinds": [{"kind": "package", "mode": "mail"}]}],
		}
		self.assertIn("never mailed", connector.describe_problems(mailed, COMPANY, {"package": "p.zip"})[0])
		self.assertIn(
			"interface 1", connector.describe_problems({**description, "interface": 2}, COMPANY, {})[0]
		)

	def test_a_wrong_token_is_refused_and_named_nowhere(self):
		with self.assertRaises(connector.Refusal) as refused:
			connector.Connector(self.fake.url, "wrong-token-but-secret").describe()
		self.assertEqual((refused.exception.status, refused.exception.error), (401, "unauthorized"))
		self.assertNotIn("wrong-token-but-secret", str(refused.exception))
		self.assertNotIn(TOKEN, repr(self.client))


class PlaceTest(FakeTestCase):
	def test_a_repeated_hand_in_returns_the_same_item_and_places_nothing_again(self):
		key = connector.idempotency_key("KBM-2026-11", "row1", "a" * 64)
		first = self.client.place(COMPANY, "package", "package-2026-11.zip", b"PK-zip", key)
		self.assertEqual((first.mode, first.state, first.again), ("folder", "waiting", False))
		again = self.client.place(COMPANY, "package", "package-2026-11.zip", b"PK-zip", key)
		self.assertEqual((again.id, again.again), (first.id, True))
		self.assertEqual(len(self.fake.items), 1)
		request = self.fake.requests[-1]
		self.assertEqual(request["headers"]["Idempotency-Key"], key)
		self.assertEqual(request["headers"]["Content-Length"], "6")
		self.assertIn("filename=package-2026-11.zip", request["path"])
		with self.assertRaises(connector.Refusal) as refused:
			self.client.place(COMPANY, "package", "package-2026-11.zip", b"other", key)
		self.assertEqual((refused.exception.status, refused.exception.error), (409, "idempotency_conflict"))

	def test_the_state_of_an_item_with_the_reason_and_code_of_a_refusal(self):
		item = self.client.place(
			COMPANY, "invoice-in", "RE-1.pdf", b"%PDF", connector.idempotency_key("H", "r", "b")
		)
		self.assertEqual((item.mode, item.state), ("mail", "sending"))
		self.fake.settle(item.id, "failed", reason="der Beleg ist doppelt", code="DCO01301")
		found = self.client.item(COMPANY, item.id)
		file = found.file(item.files[0].sha256)
		self.assertEqual(
			(found.state, file.state, file.reason, file.code),
			("failed", "failed", "der Beleg ist doppelt", "DCO01301"),
		)
		self.assertIsNone(found.file("0" * 64))
		with self.assertRaises(connector.Refusal) as refused:
			self.client.item(COMPANY, "0" * 32)
		self.assertEqual(refused.exception.status, 404)

	def test_refusals_of_the_connector_carry_their_code(self):
		key = connector.idempotency_key("H", "r", "c")
		with self.assertRaises(connector.Refusal) as refused:
			self.client.place(COMPANY, "cash", "a.pdf", b"x", key)
		self.assertEqual(refused.exception.error, "kind_not_offered")
		self.fake.refuse_next = (403, "company_not_allowed", "not allowed")
		with self.assertRaises(connector.Refusal) as refused:
			self.client.place(COMPANY, "other", "a.pdf", b"x", key)
		self.assertEqual(str(refused.exception), "company_not_allowed: not allowed")

	def test_what_the_client_refuses_before_it_calls(self):
		for url in (
			"ftp://example.invalid",
			"http://",
			"https://example.invalid/?a=1",
			"",
			"https://someone@example.invalid/",
			"https://someone:secret@example.invalid/",
		):
			with self.subTest(url=url), self.assertRaises(connector.ConnectorError):
				connector.Connector(url, TOKEN)
		with self.assertRaises(connector.ConnectorError):
			connector.Connector(self.fake.url, "")
		with self.assertRaises(connector.ConnectorError):
			self.client.place("1001_1", "package", "a.zip", b"x", "key")
		with self.assertRaises(connector.ConnectorError):
			self.client.place(COMPANY, "package", "a.zip", b"x", "key with spaces")
		with self.assertRaises(connector.ConnectorError):
			self.client.item(COMPANY, "not-an-id")


class AnswersTest(TestCase):
	def client(self, status: int, body: bytes) -> connector.Connector:
		return connector.Connector(
			"http://127.0.0.1:9", TOKEN, opener=lambda request, timeout: (status, body)
		)

	def test_an_answer_that_is_no_answer_of_interface_1(self):
		with self.assertRaises(connector.ConnectorError):
			self.client(200, b"<html>").describe()
		with self.assertRaises(connector.ConnectorError):
			self.client(200, b"[]").describe()
		with self.assertRaises(connector.ConnectorError):
			self.client(201, b'{"id": "x"}').place(COMPANY, "package", "a.zip", b"x", "k")
		with self.assertRaises(connector.Refusal) as refused:
			self.client(502, b"").describe()
		self.assertEqual(refused.exception.error, "http_502")
		with self.assertRaises(connector.Refusal):
			self.client(500, b"[1]").describe()

	def test_an_address_that_cannot_be_reached_names_no_token(self):
		def unreachable(request, timeout):
			raise ConnectionRefusedError(TOKEN)

		with self.assertRaises(connector.ConnectorError) as failed:
			connector.Connector("http://127.0.0.1:9", TOKEN, opener=unreachable).describe()
		self.assertNotIn(TOKEN, str(failed.exception))
		self.assertIn("ConnectionRefusedError", str(failed.exception))

	def test_the_kinds_and_keys_of_the_files_of_a_hand_over(self):
		self.assertEqual(connector.kind_of("Package", ""), "package")
		self.assertEqual(connector.kind_of("Plain Document", "incoming_invoice"), "invoice-in")
		self.assertEqual(connector.kind_of("Plain Document", ""), "other")
		self.assertEqual(connector.kind_of("Batch", ""), "")
		self.assertEqual(connector.company_key(1001, 1), "1001-1")
		key = connector.idempotency_key("KBM-2026-11", "row1", "a" * 64)
		self.assertEqual(key, connector.idempotency_key("KBM-2026-11", "row1", "a" * 64))
		self.assertNotEqual(key, connector.idempotency_key("KBM-2026-11", "row2", "a" * 64))
		self.assertRegex(key, connector.KEY.pattern)


class InterfaceTest(TestCase):
	"""The client and the fake follow the description of interface 1 in connector/openapi.yaml."""

	def test_the_kinds_states_and_modes_of_the_description(self):
		kinds = enum_after("    Kind:")
		self.assertEqual(sorted(fake_connector.KINDS), sorted(kinds))
		self.assertTrue({connector.PACKAGE, *connector.KINDS.values()} <= set(kinds))
		states = enum_after("    State:")
		self.assertEqual(sorted(connector.STATES), sorted(states))
		self.assertEqual(sorted(fake_connector.STATES), sorted(states))
		self.assertTrue(set(connector.OPEN_STATES + connector.FAILED_STATES) <= set(states))
		self.assertEqual(sorted(connector.MODES), sorted(enum_after("    Mode:")))
		self.assertIn("idempotency_conflict", enum_after("    Refusal:"))
		self.assertIn("Idempotency-Key", OPENAPI.read_text(encoding="utf-8"))
		self.assertIn(f"const: {connector.INTERFACE}", OPENAPI.read_text(encoding="utf-8"))

	def test_a_state_as_the_hand_over_shows_it(self):
		self.assertEqual(connector.state_label("uploaded"), "Uploaded")
		self.assertEqual(connector.state_label("not_placed"), "Not Placed")
		with self.assertRaises(connector.ConnectorError):
			connector.state_label("lost")


class RedirectTest(TestCase):
	def test_a_redirect_is_never_followed_and_the_token_goes_nowhere_else(self):
		elsewhere = FakeConnector("another-token", {COMPANY: {"package": "folder"}})
		elsewhere.__enter__()
		self.addCleanup(elsewhere.__exit__)
		fake = FakeConnector(TOKEN, {COMPANY: {"package": "folder"}})
		fake.__enter__()
		self.addCleanup(fake.__exit__)
		fake.redirect_to = elsewhere.url
		with self.assertRaises(connector.ConnectorError) as failed:
			connector.Connector(fake.url, TOKEN).describe()
		self.assertIn("redirect", str(failed.exception))
		self.assertNotIn(TOKEN, str(failed.exception))
		self.assertEqual(elsewhere.requests, [])

	def test_a_proxy_of_the_environment_is_never_used(self):
		proxy = FakeConnector("another-token", {COMPANY: {"package": "folder"}})
		proxy.__enter__()
		self.addCleanup(proxy.__exit__)
		fake = FakeConnector(TOKEN, {COMPANY: {"package": "folder"}})
		fake.__enter__()
		self.addCleanup(fake.__exit__)
		environment = dict.fromkeys(("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY"), proxy.url)
		with (
			mock.patch.dict(os.environ, {**environment, "no_proxy": "", "NO_PROXY": ""}),
			mock.patch.object(connector, "OPENER", connector.make_opener()),
		):
			self.assertEqual(connector.Connector(fake.url, TOKEN).describe()["interface"], 1)
		self.assertEqual(proxy.requests, [])
		self.assertEqual(len(fake.requests), 1)

	def test_an_answer_larger_than_the_cap_is_not_read(self):
		def huge(request, timeout):
			return 200, b"x" * (connector.MAX_ANSWER_BYTES + 1)

		with self.assertRaises(connector.ConnectorError) as failed:
			connector.Connector("http://127.0.0.1:9", TOKEN, opener=huge).describe()
		self.assertIn("larger", str(failed.exception))


class AttemptTest(FakeTestCase):
	def test_a_further_attempt_has_a_key_of_its_own(self):
		first = connector.idempotency_key("KBM-2026-11", "row1", "a" * 64)
		self.assertEqual(first, connector.idempotency_key("KBM-2026-11", "row1", "a" * 64, 0))
		second = connector.idempotency_key("KBM-2026-11", "row1", "a" * 64, 1)
		self.assertNotEqual(first, second)
		self.assertRegex(second, connector.KEY.pattern)

	def test_a_key_whose_item_was_never_placed_brings_a_new_item(self):
		key = connector.idempotency_key("H", "r", "d")
		first = self.client.place(COMPANY, "package", "p.zip", b"PK", key)
		self.fake.settle(first.id, "not_placed")
		again = self.client.place(COMPANY, "package", "p.zip", b"PK", key)
		self.assertNotEqual(again.id, first.id)
		self.assertFalse(again.again)

	def test_what_a_file_of_an_item_reports_besides_its_state(self):
		item = self.client.place(COMPANY, "package", "p.zip", b"PK", connector.idempotency_key("H", "r", "e"))
		self.fake.settle(
			item.id,
			"failed",
			reason="refused",
			code="DCO01301",
			removed_from_folder=True,
			last_problem={"at": "2026-12-30T12:00:00Z", "details": "busy", "code": "X1"},
		)
		file = self.client.item(COMPANY, item.id).files[0]
		self.assertTrue(file.removed_from_folder)
		self.assertEqual(file.last_problem, "busy (X1)")
		self.assertEqual(
			connector.file_reason(file), "refused; taken out of the watched folder; also logged: busy (X1)"
		)
		self.assertEqual(connector.file_reason(connector.FileState("a", "b", "waiting")), "")

	def test_temporary_refusals(self):
		for error, status in (
			("folder_not_usable", 503),
			("name_in_use", 409),
			("unauthorized", 401),
			("x", 502),
		):
			with self.subTest(error=error):
				self.assertTrue(connector.is_temporary(connector.Refusal(status, error, "")))
		self.assertFalse(connector.is_temporary(connector.Refusal(404, "kind_not_offered", "")))


class UnusableFolderTest(FakeTestCase):
	def test_only_the_kinds_whose_folder_is_unusable_are_refused(self):
		self.fake.unusable = {COMPANY: {"package": "another device"}}
		description = self.client.describe()
		unusable = connector.unusable_kinds(self.client.company(COMPANY))
		self.assertEqual(unusable, {"package"})
		self.assertEqual(
			connector.describe_problems(
				description, COMPANY, {"package": "p.zip", "other": "a.pdf"}, unusable
			),
			["p.zip: the folder of kind 'package' at the connector cannot take a file"],
		)
		self.assertEqual(connector.describe_problems(description, COMPANY, {"other": "a.pdf"}, unusable), [])

	def test_a_staging_folder_that_cannot_be_made_stops_every_folder_kind_of_the_company(self):
		self.fake.unusable = {COMPANY: {"staging of main": "AccessDeniedException"}}
		self.assertEqual(connector.unusable_kinds(self.client.company(COMPANY)), {"package", "other"})


class LimitsTest(TestCase):
	def test_a_stream_is_read_up_to_the_cap(self):
		self.assertEqual(connector._read(io.BytesIO(b"{}")), b"{}")
		with self.assertRaises(connector.ConnectorError):
			connector._read(io.BytesIO(b"x" * (connector.MAX_ANSWER_BYTES + 1)))

	def test_a_company_the_interface_does_not_name(self):
		client = connector.Connector(
			"http://127.0.0.1:9", TOKEN, opener=lambda request, timeout: (200, b"[]")
		)
		with self.assertRaises(connector.ConnectorError):
			client.company("1001_1")
		with self.assertRaises(connector.ConnectorError):
			client.company(COMPANY)
