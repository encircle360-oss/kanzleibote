"""The rules of a hand-over record without a site: its name from company and period, the fingerprint of what a build
read, the releases entered on it, the routes of its files and the documents another system delivers."""

from unittest import TestCase

from kanzleibote import handover_rules, messages, registry
from kanzleibote.findings import SETTLED_CANCELLATION, WITHOUT_IMAGE


class NameTest(TestCase):
	def test_the_name_comes_from_company_and_period(self):
		self.assertEqual(handover_rules.name("KBM", "2026-11", registry.REGULAR, []), "KBM-2026-11")
		self.assertEqual(
			handover_rules.name("KBM", "2026-11", registry.REGULAR, ["KBM-2026-11"]), "KBM-2026-11-2"
		)
		self.assertEqual(
			handover_rules.name("KBM", "2026-11", registry.REGULAR, ["KBM-2026-11", "KBM-2026-11-2"]),
			"KBM-2026-11-3",
		)

	def test_corrections_and_tests_are_numbered(self):
		self.assertEqual(
			handover_rules.name("KBM", "2026-11", registry.CORRECTION, ["KBM-2026-11"]), "KBM-2026-11-C1"
		)
		self.assertEqual(
			handover_rules.name("KBM", "2026-11", registry.TEST, ["KBM-2026-11-T1"]), "KBM-2026-11-T2"
		)


class FingerprintTest(TestCase):
	def test_what_a_build_read_in_one_hash_whatever_the_order(self):
		one = handover_rules.fingerprint(
			["GL1", "GL2"], [("Sales Invoice", "S-1", 1)], ["F1"], "2026-12-01", {}
		)
		self.assertEqual(
			one,
			handover_rules.fingerprint(
				["GL2", "GL1"], [("Sales Invoice", "S-1", 1)], ["F1"], "2026-12-01", {}
			),
		)
		for other in (
			handover_rules.fingerprint(
				["GL1", "GL2", "GL3"], [("Sales Invoice", "S-1", 1)], ["F1"], "2026-12-01", {}
			),
			handover_rules.fingerprint(
				["GL1", "GL2"], [("Sales Invoice", "S-1", 2)], ["F1"], "2026-12-01", {}
			),
			handover_rules.fingerprint(
				["GL1", "GL2"], [("Sales Invoice", "S-1", 1)], ["F1", "F2"], "2026-12-01", {}
			),
			handover_rules.fingerprint(
				["GL1", "GL2"], [("Sales Invoice", "S-1", 1)], ["F1"], "2026-12-02", {}
			),
			handover_rules.fingerprint(
				["GL1", "GL2"],
				[("Sales Invoice", "S-1", 1)],
				["F1"],
				"2026-12-01",
				{"Sales Invoice S-1": ("Without Image", "x")},
			),
		):
			self.assertNotEqual(one, other)


class ReleasesTest(TestCase):
	def test_the_releases_with_a_reason_by_their_kind(self):
		without_image, settled = handover_rules.releases(
			[
				{
					"voucher_type": "Sales Invoice",
					"voucher_no": "S-1",
					"release_kind": WITHOUT_IMAGE,
					"release_reason": " nur  auf Papier ",
				},
				{
					"voucher_type": "Sales Invoice",
					"voucher_no": "S-2",
					"release_kind": SETTLED_CANCELLATION,
					"release_reason": "storniert",
				},
				{
					"voucher_type": "Sales Invoice",
					"voucher_no": "S-3",
					"release_kind": WITHOUT_IMAGE,
					"release_reason": "  ",
				},
				{
					"voucher_type": "Journal Entry",
					"voucher_no": "J-1",
					"release_kind": None,
					"release_reason": "x",
				},
			]
		)
		self.assertEqual(
			(without_image, settled), ({"Sales Invoice S-1": "nur auf Papier"}, ["Sales Invoice S-2"])
		)


class RoutesTest(TestCase):
	def test_the_documents_another_system_delivers_leave_the_input(self):
		data = {
			"vouchers": [
				{"kind": "incoming_invoice", "file": "/a.pdf", "attachments": ["/b.pdf"]},
				{"kind": "outgoing_invoice", "file": "/c.pdf", "attachments": []},
			]
		}
		result = handover_rules.delivered_elsewhere(
			data,
			{
				"route_incoming_invoices": handover_rules.ELSEWHERE,
				"route_outgoing_invoices": handover_rules.DOWNLOAD,
			},
		)
		self.assertEqual(
			result["vouchers"][0],
			{"kind": "incoming_invoice", "document_missing_reason": messages.DELIVERED_ELSEWHERE},
		)
		self.assertEqual(result["vouchers"][1], data["vouchers"][1])
		self.assertEqual(data["vouchers"][0]["file"], "/a.pdf")

	def test_the_kind_and_route_of_a_file(self):
		batch = "EXTF_Buchungsstapel_2026-11.csv"
		self.assertEqual(handover_rules.file_kind(batch, batch), handover_rules.BATCH)
		self.assertEqual(
			handover_rules.file_kind("package-2026-11-part01.zip", batch), handover_rules.PACKAGE
		)
		self.assertEqual(handover_rules.file_kind("RE-1.pdf", batch), handover_rules.PLAIN_DOCUMENT)
		self.assertEqual(
			handover_rules.file_kind("EXTF_Buchungsstapel_2026-10-Storno.csv", batch),
			handover_rules.BATCH,
		)
		self.assertEqual(
			handover_rules.file_kind("EXTF_Buchungsstapel_2026-10-Nachtrag.csv", batch),
			handover_rules.BATCH,
		)
		routes = {"route_batch": "Download", "route_incoming_invoices": "Delivered Elsewhere"}
		self.assertEqual(handover_rules.route(handover_rules.BATCH, "", routes), "Download")
		self.assertEqual(handover_rules.route(handover_rules.PACKAGE, "", {}), "Download")
		self.assertEqual(
			handover_rules.route(handover_rules.PLAIN_DOCUMENT, "incoming_invoice", routes),
			"Delivered Elsewhere",
		)
		self.assertEqual(handover_rules.route(handover_rules.PLAIN_DOCUMENT, "", routes), "Download")
