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
