"""The registry of document ids and the record of what went out, as the format package reads them, without Frappe:
one live key per company, voucher and purpose, the state of the period's vouchers and the ids a build issued."""

from unittest import TestCase

from kanzleibote import registry


def live(name="A", voucher_no="ACC-SINV-1", state=registry.HANDED_OVER, voucher_type="Sales Invoice"):
	return registry.LiveId(name, voucher_type, voucher_no, "aa\nbb", "2026-12-01 09:00:00", "2026-11", state)


class LiveKeyTest(TestCase):
	def test_one_live_key_per_company_voucher_and_purpose(self):
		key = registry.live_key("Muster GmbH", "Sales Invoice", "ACC-SINV-1", registry.REGULAR)
		self.assertEqual(len(key), 64)
		self.assertEqual(
			key, registry.live_key("Muster GmbH", "Sales Invoice", "ACC-SINV-1", registry.CORRECTION)
		)
		self.assertNotEqual(
			key, registry.live_key("Zweite GmbH", "Sales Invoice", "ACC-SINV-1", registry.REGULAR)
		)
		self.assertNotEqual(
			key, registry.live_key("Muster GmbH", "Purchase Invoice", "ACC-SINV-1", registry.REGULAR)
		)
		self.assertNotEqual(
			key, registry.live_key("Muster GmbH", "Sales Invoice", "ACC-SINV-2", registry.REGULAR)
		)
		self.assertNotEqual(
			key, registry.live_key("Muster GmbH", "Sales Invoice", "ACC-SINV-1", registry.TEST)
		)
		self.assertNotEqual(
			registry.live_key("a b", "Sales Invoice", "c", registry.REGULAR),
			registry.live_key("a", "b Sales Invoice", "c", registry.REGULAR),
		)

	def test_a_voucher_by_its_type_and_name(self):
		self.assertEqual(registry.split("Journal Entry ACC JV 1"), ("Journal Entry", "ACC JV 1"))
		self.assertEqual(registry.key("Payment Entry", "PE-1"), "source:Payment Entry PE-1")
		with self.assertRaises(ValueError):
			registry.split("Stock Entry STE-1")

	def test_the_hashes_one_per_line(self):
		self.assertEqual(registry.hashes(" aa \n\nbb\n"), ["aa", "bb"])
		self.assertEqual(registry.hashes(None), [])
		self.assertEqual(registry.content_hash(["aa", "bb"]), "aa\nbb")


class StateTest(TestCase):
	def test_the_earliest_hand_over_of_a_voucher_counts(self):
		found = registry.handed_over(
			[
				registry.HandedOver(
					"Sales Invoice",
					"S-1",
					"KBM-2026-10",
					"2026-10",
					"aa",
					"ID-1",
					{"id": "Sales Invoice S-1"},
					({"voucher": "Sales Invoice S-1", "amount": "1.00"},),
					5,
					"1",
				),
				registry.HandedOver("Sales Invoice", "S-1", "KBM-2026-11", "2026-11", "bb", "ID-2"),
				registry.HandedOver("Journal Entry", "J-1", "KBM-2026-10", "2026-10", ""),
			]
		)
		self.assertEqual(
			found,
			{
				"Sales Invoice S-1": {
					"period": "2026-10",
					"handover": "KBM-2026-10",
					"sha256": ["aa"],
					"document_id": "ID-1",
					"voucher": {"id": "Sales Invoice S-1"},
					"bookings": [{"voucher": "Sales Invoice S-1", "amount": "1.00"}],
					"account_length": 5,
					"rule_version": "1",
				},
				"Journal Entry J-1": {
					"period": "2026-10",
					"handover": "KBM-2026-10",
					"sha256": [],
					"document_id": None,
					"voucher": None,
					"bookings": [],
					"account_length": None,
					"rule_version": "",
				},
			},
		)

	def test_the_state_of_the_period_holds_live_ids_and_vouchers_handed_over_without_one(self):
		records = {
			"Journal Entry J-1": {"period": "2026-10", "sha256": [], "document_id": None},
			"Sales Invoice ACC-SINV-1": {"period": "2026-11", "sha256": ["aa", "bb"], "document_id": "A"},
			"Sales Invoice S-9": {"period": "2026-11", "sha256": ["cc"], "document_id": "Z"},
		}
		state = registry.state(
			"1001/1", registry.CORRECTION, [live(), live("B", "ACC-SINV-2", registry.ISSUED)], records
		)
		self.assertEqual(
			(state["format"], state["client"], state["purpose"]),
			("kanzleibote-document-ids/2", "1001/1", "real"),
		)
		self.assertEqual(
			state["vouchers"],
			{
				"source:Journal Entry J-1": {"guid": None, "sha256": [], "issued": "", "period": "2026-10"},
				"source:Sales Invoice ACC-SINV-1": {
					"guid": "A",
					"sha256": ["aa", "bb"],
					"issued": "2026-12-01 09:00:00",
					"period": "2026-11",
				},
				"source:Sales Invoice ACC-SINV-2": {
					"guid": "B",
					"sha256": ["aa", "bb"],
					"issued": "2026-12-01 09:00:00",
					"period": "2026-11",
					"pending": True,
				},
			},
		)
		self.assertEqual(registry.state("1001/1", registry.TEST, [], {})["purpose"], "test")

	def test_the_ids_a_build_issued_that_the_registry_does_not_hold(self):
		entries = {
			"source:Sales Invoice ACC-SINV-1": {"guid": "A", "sha256": ["aa"]},
			"source:Purchase Invoice ACC PINV 2": {"guid": "N", "sha256": ["cc"]},
			"source:Journal Entry J-1": {"guid": None, "sha256": []},
			"outgoing_invoice|X-1": {"guid": "L", "sha256": []},
		}
		self.assertEqual(
			registry.issued(entries, [live()]), [("N", "Purchase Invoice", "ACC PINV 2", ["cc"])]
		)

	def test_a_voucher_whose_id_went_out_before_is_repeated(self):
		self.assertEqual(registry.change_kind("Sales Invoice ACC-SINV-1", [live()]), registry.REPEATED)
		self.assertEqual(
			registry.change_kind("Sales Invoice ACC-SINV-1", [live(state=registry.ISSUED)]), registry.NEW
		)
		self.assertEqual(registry.change_kind("Sales Invoice ACC-SINV-2", [live()]), registry.NEW)
