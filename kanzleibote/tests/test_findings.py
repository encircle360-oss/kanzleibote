"""The refusals and warnings of a build as rows of a table, without Frappe: the voucher each sentence names, its code
and the way out the desk shows in place of the arguments the sentence was written for."""

from unittest import TestCase

from kanzleibote import findings, messages


class ParseTest(TestCase):
	def test_a_sentence_of_the_read_side_names_its_voucher(self):
		row = findings.parse(
			"Sales Invoice ACC-SINV-2026-00007: has no document image; attach it, or release the invoice with a "
			"reason under releases['Sales Invoice ACC-SINV-2026-00007']",
			findings.REFUSAL,
		)
		self.assertEqual(
			(row.voucher, row.level, row.code, row.way_out),
			("Sales Invoice ACC-SINV-2026-00007", "refusal", "no_image", messages.WAY_OUT_NO_IMAGE),
		)
		self.assertTrue(row.text.startswith("has no document image"))

	def test_a_sentence_of_the_format_package_names_its_voucher_by_its_id(self):
		row = findings.parse(
			"voucher Purchase Invoice ACC-PINV-2026-00003 (ACC-PINV-2026-00003): an invoice without a document image "
			"is refused",
			findings.REFUSAL,
		)
		self.assertEqual((row.voucher, row.code), ("Purchase Invoice ACC-PINV-2026-00003", "no_image"))

	def test_a_sentence_about_the_whole_period_names_no_voucher(self):
		row = findings.parse(
			"the immutable ledger is off (Accounts Settings, enable_immutable_ledger): turn it on",
			findings.REFUSAL,
		)
		self.assertEqual(
			(row.voucher, row.code, row.way_out), ("", "immutable_ledger", messages.WAY_OUT_IMMUTABLE_LEDGER)
		)
		self.assertEqual(findings.parse("bookings[3]: something else", findings.WARNING).code, "note")

	def test_warnings_get_codes_without_a_way_out(self):
		for sentence, code in (
			("Sales Invoice X-1: no stored PDF in the field invoice_pdf", "no_stored_pdf"),
			(
				"Journal Entry X-2: no document image found; its rows carry no document link",
				"no_document_link",
			),
			(
				"voucher Journal Entry X-3 (X-3): has no document image, released with the reason 'Papier'; its booking "
				"rows carry no document link",
				"released",
			),
			(
				"Purchase Invoice X-4: attached file 'a.txt' is of a type the document store does not take; left out",
				"file_left_out",
			),
			(
				"Purchase Invoice X-5: 1 file(s) attached after its first hand-over are left out",
				"later_files",
			),
			("Journal Entry X-6: its ledger entries net to zero; nothing to hand over", "nets_to_zero"),
			("Purchase Invoice X-7: bill number 'R 1' does not fit Belegfeld 1", "bill_number"),
			(
				"Sales Invoice X-8: cancelled within the period; it and its reversal are left out",
				"cancelled_left_out",
			),
			(
				"document.xml was not checked against the vendor's schema: lxml is not installed",
				"schema_skipped",
			),
		):
			with self.subTest(code=code):
				row = findings.parse(sentence, findings.WARNING)
				self.assertEqual((row.code, row.way_out), (code, ""))

	def test_the_refusals_with_a_way_out_on_the_desk(self):
		for sentence, code in (
			(
				"Sales Invoice X-1: was handed over in period 2026-09 and is cancelled since",
				"cancelled_after_handover",
			),
			(
				"Sales Invoice X-2: is cancelled and only part of it, the original or its reversal, falls",
				"cancelled_across_periods",
			),
			(
				"document.xml cannot be checked against the vendor's schema, which this build requires: x",
				"schema_missing",
			),
			(messages.IN_REGULAR_HANDOVER.format("Sales Invoice X-3", "KBM-2026-11"), "in_regular_handover"),
			(messages.CHANGED_SINCE_BUILD, "changed"),
			(messages.FILES_CHANGED.format("Sales Invoice X-4"), "changed"),
			(
				"voucher Sales Invoice X-5 (X-5): its entry was written by a build that did not confirm its files",
				"id_again",
			),
			("settings: 'account_length' must be an integer 4..8", "settings"),
			(messages.BUILD_FAILED, "failed"),
		):
			with self.subTest(code=code):
				row = findings.parse(sentence, findings.REFUSAL)
				self.assertEqual(row.code, code)
				self.assertIn(row.way_out, messages.TEXTS)
		self.assertEqual(findings.parse(messages.CORRECTION_NOT_BUILT, findings.REFUSAL).code, "correction")


class VoucherIndexTest(TestCase):
	def test_a_warning_about_a_voucher_by_its_index_names_the_voucher(self):
		rows = findings.table(
			warnings=[
				"vouchers[1]: has no document image; its booking rows carry no document link",
				"vouchers[7]: x",
			],
			vouchers=["Sales Invoice A-1", "Journal Entry B-1"],
		)
		self.assertEqual([row["voucher"] for row in rows], ["Journal Entry B-1", ""])
		self.assertEqual(rows[0]["text"], "has no document image; its booking rows carry no document link")


class ShortTextTest(TestCase):
	def test_a_sentence_with_a_way_out_on_the_desk_says_only_what_happened(self):
		row = findings.parse(
			"Sales Invoice A-1: has no document image; attach it, or release the invoice with a reason under "
			"releases['Sales Invoice A-1']",
			findings.REFUSAL,
		)
		self.assertEqual(row.text, "has no document image")
		self.assertIn("releases[", row.detail)
		row = findings.parse(
			"Sales Invoice A-2: is cancelled and only part of it, the original or its reversal, falls into this "
			"period. Pass it in settled_cancellations to leave out both",
			findings.REFUSAL,
		)
		self.assertEqual(
			row.text, "is cancelled and only part of it, the original or its reversal, falls into this period"
		)

	def test_a_sentence_without_a_way_out_on_the_desk_stays_whole(self):
		row = findings.parse(
			"Journal Entry B-1: its ledger entries net to zero; nothing to hand over", findings.WARNING
		)
		self.assertEqual(row.text, row.detail)
		self.assertEqual(row.text, "its ledger entries net to zero; nothing to hand over")


class TableTest(TestCase):
	def test_refusals_come_first_each_in_its_order(self):
		rows = findings.table(
			["Sales Invoice A-1: has no document image"], ["Journal Entry B-1: net to zero"]
		)
		self.assertEqual(
			[(row["voucher"], row["level"]) for row in rows],
			[("Sales Invoice A-1", "refusal"), ("Journal Entry B-1", "warning")],
		)
		self.assertEqual(set(rows[0]), {"voucher", "level", "code", "text", "detail", "way_out"})
		self.assertEqual(findings.table(), [])

	def test_the_vouchers_a_person_can_release_once_each(self):
		rows = findings.table(
			[
				"Sales Invoice A-1: has no document image; attach it",
				"voucher Sales Invoice A-1 (A-1): an invoice without a document image is refused",
				"Sales Invoice A-2: was handed over in period 2026-09 and is cancelled since",
				"Sales Invoice A-3: is cancelled and only part of it, the original or its reversal, falls",
				"Journal Entry A-4: entry GL1: account 9 has no account number",
				"the immutable ledger is off",
			],
			["Journal Entry A-5: has no document image; its booking rows carry no document link"],
		)
		self.assertEqual(
			findings.release_candidates(rows),
			[
				("Sales Invoice", "A-1", findings.WITHOUT_IMAGE),
				("Sales Invoice", "A-2", findings.SETTLED_CANCELLATION),
				("Sales Invoice", "A-3", findings.SETTLED_CANCELLATION),
			],
		)


# One sentence of each kind the app refuses with, as the read side, the ledger rule, the build and the submit write
# them; a new kind of refusal belongs here with its code.
REFUSALS = {
	"Sales Invoice A-1: has no document image; attach it, or release the invoice with a reason under "
	"releases['Sales Invoice A-1']": "no_image",
	"Sales Invoice A-1: books on an account the settings list for intra-community supplies, but the invoice's tax id "
	"'DE123' is no VAT id of another EU member state": "intra_community",
	"Journal Entry J-1: is an opening entry; the opening balances are taken over by the tax office itself and are not "
	"handed over in a period's batch": "opening_entry",
	"Journal Entry J-1: entry GL-1: Customer 'Muster AG' is no debtor or creditor number; the name of the party must "
	"be its number of 5 digits (account length + 1)": "party_number",
	"Journal Entry J-1: entry GL-1: Supplier 10001 is outside the creditor numbers of SKR03, 70000 to 99999; rename "
	"it to a creditor number": "party_number",
	"Journal Entry J-1: entry GL-1: account '1740 - Lohn' has no account number of at most 4 digits (it has "
	"'17400'); set its account number in the chart of accounts": "account_number",
	"Journal Entry J-1: entry GL-1: cost centre 'Main - KB' has no KOST1 code in the settings' cost_centers": (
		"cost_centre"
	),
	"Sales Invoice A-1: accounts 8400 are automatic accounts in the adviser's chart; ERPNext books the tax "
	"explicitly, so the import would compute it a second time. Make them accounts without automatic function at the "
	"tax office, or allow tax key 40 in the settings": "automatic_account",
	"Journal Entry J-1: debit 10.00 and credit 9.00 of the entries are not equal": "unbalanced",
	"Journal Entry J-1: its entries are on two parties; neither may be the centre, since the other's invoice "
	"reference would be lost. Give a clearing_account in the settings, through which each party keeps its own "
	"reference": "no_centre",
	"Journal Entry J-1: its entries have no centre: no single party, no single bank or cash account and no entry "
	"that alone forms one side. Give a clearing_account in the settings, or allow the pairing in order with "
	"pairing_fallback: greedy": "no_centre",
	"Stock Entry S-1: has ledger entries in the period 2026-09; stock vouchers of perpetual inventory are not handed "
	"over; the app supports bookkeeping without it": "unsupported_type",
	"company Muster GmbH: its currency is 'USD'; only EUR is handed over": "currency",
	"Sales Invoice A-1: was handed over in period 2026-10 and is cancelled since; its reversal is in this period. "
	"A cancellation after a hand-over goes out as a correction, which is not built yet. Book the reversal at the "
	"tax office by hand and pass the voucher in settled_cancellations to leave its entries out": (
		"cancelled_after_handover"
	),
	"Sales Invoice A-1: is cancelled and only part of it, the original or its reversal, falls into this period. "
	"Pass it in settled_cancellations to leave out both, the voucher and its reversal, in every period": (
		"cancelled_across_periods"
	),
	"Sales Invoice A-1: went out in hand-over KBM-2026-10 with account length 5, and the batch its reversal would go "
	"into has account length 4; its reversal is refused, since its rows cannot be turned around as the tax office "
	"has them": "reversal_refused",
	"settings: 'client_number' must be an integer 1..99999": "settings",
	messages.CORRECTION_NOT_BUILT: "correction",
	messages.CHANGED_SINCE_BUILD: "changed",
	messages.FILES_CHANGED.format("Sales Invoice A-1"): "changed",
	messages.IN_REGULAR_HANDOVER.format("Sales Invoice A-1", "KBM-2026-10"): "in_regular_handover",
	messages.REVERSAL_IN_HANDOVER.format("Sales Invoice A-1", "KBM-2026-10"): "reversal_in_handover",
	messages.CONNECTOR_REFUSES.format("the connector does not allow company 1001-7"): "connector",
	messages.BUILD_FAILED: "failed",
}


class RefusalCatalogueTest(TestCase):
	def test_every_refusal_has_its_code_and_a_way_out(self):
		for sentence, code in REFUSALS.items():
			with self.subTest(code=code):
				(row,) = findings.table(problems=[sentence])
				self.assertEqual(row["code"], code)
				self.assertNotEqual(row["code"], "note")
				self.assertTrue(row["way_out"], row)

	def test_a_refusal_nobody_named_falls_back_to_the_generic_way_out(self):
		(row,) = findings.table(problems=["Journal Entry J-9: something new went wrong"])
		self.assertEqual((row["code"], row["way_out"]), ("refused", messages.WAY_OUT_REFUSED))
		(row,) = findings.table(warnings=["Journal Entry J-9: something worth knowing"])
		self.assertEqual((row["code"], row["way_out"]), ("note", ""))
