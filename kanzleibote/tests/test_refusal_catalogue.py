"""Every refusal sentence the app and the format package define has its code and a way out on the hand-over: the
sentences are collected from the source (refusal_sources.py), so a new refusal without an entry here fails this test.
Sentences of the format package that the app's input never produces keep the general way out ("refused")."""

from unittest import TestCase

from kanzleibote import findings, messages
from kanzleibote.tests import refusal_sources

CATALOGUE = {
	"{0}: is marked as opening but is dated {1}, not on the first day of the fiscal year ({2}); an opening voucher "
	"belongs on that day, so confirm that this one is one": "opening_not_first_day",
	"document.xml fails the vendor's schema: … (line …)": "schema_invalid",
	"'account_length' must be an integer 4..8": "refused",
	"'adviser_number' must be an integer 1001..9999999": "refused",
	"'amount' must be positive and not zero; express the direction with 'side'": "refused",
	"'attachments' are given without 'file' (the document image)": "refused",
	"'chart' must be one of …": "refused",
	"'client_number' must be an integer 1..99999": "refused",
	"'description' allows at most 30 of the characters A-Z a-z 0-9 _ . / - and space (header field 17 of the batch)": "refused",
	"'dictation_code' must be empty, 2 or 4 upper-case letters (header field 18 of the batch)": "refused",
	"'document_missing_reason' is given, but the voucher has a document image": "refused",
	"'fiscal_year_start' must be the first day of a month": "refused",
	"'general_reversal' marks a row of a reversal only": "refused",
	"'generating_system' must be at most 40 characters": "refused",
	"'kind' must be one of …": "refused",
	"'lock' must be true or false": "refused",
	"'side' must be 'S' (debit on 'account') or 'H' (credit on 'account')": "refused",
	"'state' must be one of … (inbox = processID 1, filed = processID 2)": "refused",
	"'store_version' must be one of … (the version of the vendor's document store, DATEV Belege online, the client's data set runs)": "refused",
	"'tax_key' must be 1..4 digits or empty, got …": "refused",
	"'…' has more than two decimal places: …": "refused",
	"'…' is not a number: …": "refused",
	"'…' is required": "refused",
	"'…' must be a non-zero account number of digits, got …": "refused",
	"'…' must be a string": "refused",
	"'…' must be a string or integer, not a float (e.g. \"119.00\")": "refused",
	"'…' must be an ISO date YYYY-MM-DD, got …": "refused",
	"'…' must be true or false": "refused",
	"'…' … is longer than … digits (account length + 1 for personal accounts)": "refused",
	"a reversal carries no file; its rows link the document of the voucher it reverses": "refused",
	"a voucher is either a reversal or keeps its document, not both": "refused",
	"a voucher that keeps its document carries no file; its rows link that document": "refused",
	"accounts … are automatic accounts in the adviser's chart; ERPNext books the tax explicitly, so the import would compute it a second time. Make them accounts without automatic function at the tax office, or allow tax key 40 in the settings": "automatic_account",
	"an invoice without a document image is refused: a booking without its document cannot be checked, and an image added after the rows were imported cannot be linked without importing them again. Attach the image, or give 'document_missing_reason' for this voucher": "no_image",
	"at least one booking row is required": "refused",
	"at least one voucher is required": "refused",
	"bookings[…]: tax key … in a voucher that also books its tax explicitly; the import would compute the tax a second time": "refused",
	"bookings[…]: the voucher books its tax explicitly on a tax account, but this row uses automatic account … without tax key 40; the import would compute the tax a second time": "refused",
	"company …: its currency is …; only EUR is handed over": "currency",
	"currency … is not supported (EUR only)": "refused",
	"date … lies outside the period …..…": "date_outside_period",
	"date_from is after date_to": "refused",
	"debit … and credit … of the entries are not equal": "unbalanced",
	"directory name … must have 1..30 characters": "refused",
	"document.xml cannot be checked against the vendor's schema, which this build requires: …": "schema_missing",
	"document.xml contains characters outside the character set of the XML interface": "refused",
	"duplicate file name in package: …": "refused",
	"duplicate source …; it identifies the voucher across hand-overs": "duplicate_source",
	"duplicate voucher id …": "refused",
	"entry …: account … has no account number of at most … digits (it has …); set its account number in the chart of accounts": "account_number",
	"entry …: cost centre … has no KOST1 code in the settings' cost_centers": "cost_centre",
	"entry …: … … is booked on …, the receivable or payable account of the customers or suppliers (…), which the tax office feeds only through their personal accounts": "collective_account",
	"entry …: … … is no debtor or creditor number; the name of the party must be its number of … digits (account length + 1)": "party_number",
	"entry …: … … is outside the … numbers of …, … to …; rename it to a … number": "party_number",
	"give 'date_from' and 'date_to', or use a period label of the form YYYY-MM": "refused",
	"input: must be a mapping": "refused",
	"its entries are on two parties; neither may be the centre, since the other's invoice reference would be lost. Give a clearing_account in the settings, through which each party keeps its own reference": "no_centre",
	"its entries have no centre: no single party, no single bank or cash account and no entry that alone forms one side. Give a clearing_account in the settings, or allow the pairing in order with pairing_fallback: greedy": "no_centre",
	"messages.BUILD_FAILED": "failed",
	"messages.CHANGED_SINCE_BUILD": "changed",
	"messages.CONNECTOR_REFUSES": "connector",
	"messages.CORRECTION_NOT_BUILT": "correction",
	"messages.FILES_CHANGED": "changed",
	"messages.IN_REGULAR_HANDOVER": "in_regular_handover",
	"messages.REVERSAL_IN_HANDOVER": "reversal_in_handover",
	"must be one of …": "refused",
	"net_amount … + tax_amount … != gross_amount …": "refused",
	"only letters, digits, '-' and '_' are allowed (it becomes part of file names)": "refused",
	"package size limit must be between 1 byte and … bytes": "refused",
	"purpose 'test': 'description' must start with …": "refused",
	"purpose 'test': 'partner_name' (or 'designation' for a voucher without partner) must start with 'Test'; it becomes the document's description": "refused",
	"purpose 'test': file name … must start with '…_'": "refused",
	"purpose 'test': the booking text must start with …": "refused",
	"purpose 'test': the number must start with '…-'": "refused",
	"refers to unknown voucher …": "refused",
	"settings: 'batch_lock' must be true or false": "settings",
	"settings: 'clearing_account' must be an account number of at most … digits as a string": "settings",
	"settings: 'cost_centers' must map ERPNext cost centres to KOST1 codes of 1 to 8 letters and digits": "settings",
	"settings: 'reverse_charge_pairs' must map input tax accounts to output tax accounts, as strings of digits": "settings",
	"settings: '…' must be a list of account numbers as strings of digits": "settings",
	"settings: '…' must be an integer …..…": "settings",
	"settings: '…' must be one of …": "settings",
	"settings: must be a mapping": "settings",
	"the files in … were written with the state of document ids …, this build uses …. Build with --state …; if that state is lost, restore it from a backup first, since a new state issues new document ids and every document would arrive twice": "refused",
	"the immutable ledger is off (Accounts Settings, enable_immutable_ledger): without it a cancellation removes the entries of a voucher the tax office may already have, so no hand-over is built. Turn it on before the first hand-over": "immutable_ledger",
	"the period must lie inside the fiscal year …..…; the batch carries dates as DDMM and takes the year from the fiscal year start": "refused",
	"unknown input format …; this release reads …. A newer release of kanzleibote-format may read it.": "refused",
	"voucher number … occurs twice for kind …; it identifies the document": "refused",
	"voucher … (…): the state holds an entry … from before vouchers carried a source, and its files differ from the entry's, so it is not taken over and no id is issued. Compare the entry with the voucher and move it by hand to the key … of the voucher it belongs to; --reissue-changed does not apply here.": "legacy_entry",
	"voucher …: its files (… bytes) exceed the package size limit of … bytes on their own": "refused",
	"… holds the files of data set … (…); write the hand-over of … (…) into a folder of its own": "refused",
	"… …: has ledger entries in the period …; …": "unsupported_type",
	"…: account and contra account are both …; a row must move two different accounts": "refused",
	"…: belongs to client …, not …": "refused",
	"…: books on an account the settings list for intra-community supplies, but the invoice's tax id … is no VAT id of another EU member state": "intra_community",
	"…: cannot read input: …": "refused",
	"…: cannot read the state of document ids: …": "refused",
	"…: cost_center … is not allowed in field 37 KOST1 (1 to 8 letters and digits)": "refused",
	"…: document_field_2 … exceeds 12 characters or uses characters outside A-Z a-z 0-9 _ $ & % * + - /": "refused",
	"…: document_number … is not allowed in Belegfeld 1 (at most 36 of A-Z a-z 0-9 _ $ & % * + - /; no spaces, umlauts, dots or commas). It is the open-item key, so it is refused, not altered.": "refused",
	"…: eu_vat_id … is not the country code of an EU member state followed by 2 to 13 capital letters or digits (field 40, at most 15 characters)": "refused",
	"…: file not found: …": "file_not_found",
	"…: file type '.…' of … is not allowed (allowed: …)": "file_type",
	"…: file … has the extension .pdf but is not a PDF": "not_a_pdf",
	"…: file … has … bytes, the limit is 20 MB per file": "file_too_large",
	"…: file … is empty": "file_empty",
	"…: has no document image; attach it, or release the invoice with a reason under releases[…]": "no_image",
	"…: holds document ids of … periods; this period is …. Test and real document ids are kept in separate state files.": "refused",
	"…: is cancelled and only part of it, the original or its reversal, falls into this period. Pass it in settled_cancellations to leave out both, the voucher and its reversal, in every period": "cancelled_across_periods",
	"…: its files changed since document id … was issued. The document store skips a document whose id it already knows, so the new content would never arrive. Reissue the changed documents to issue a new id (the old document stays in the document store and must be dealt with there), or restore the original files.": "files_changed_since_id",
	"…: not a state of document ids of format … or …": "refused",
	"…: rows add up to …, the voucher's gross amount is …; the voucher does not balance": "refused",
	"…: rows move … … on partner account …, but the voucher's gross amount requires … …; the voucher does not balance": "refused",
	"…: tax key … on automatic account …; tax keys work only on accounts without an automatic function": "refused",
	"…: tax key … on tax account …": "refused",
	"…: the stored input of hand-over … does not hold the voucher; its reversal is refused, since the rows the tax office has are unknown": "reversal_refused",
	"…: was handed over in period … and is cancelled since; …. A cancellation after a hand-over goes out as a correction, which is not built yet. Book the reversal at the tax office by hand and pass the voucher in settled_cancellations to leave its entries out": "cancelled_after_handover",
	"…: went out in hand-over … with account length …, and the batch its reversal would go into has account length …; its reversal is refused, since its rows cannot be turned around as the tax office has them": "reversal_refused",
	"…: …": "refused",
	"…: … files, at most … per document": "too_many_files",
	"…: … the state of document ids does not hold, so the document of its rows is unknown. Give the state of the data set the voucher was handed over in.": "state_missing",
}


def sample(template: str) -> str:
	if template.startswith("messages."):
		return getattr(messages, template.split(".", 1)[1]).format("X", "Y")
	return template.replace("…", "X").format("X", "Y", "Z")


class CatalogueTest(TestCase):
	def test_every_refusal_of_the_source_is_in_the_catalogue(self):
		self.assertEqual(sorted(refusal_sources.collect() - CATALOGUE.keys()), [])
		self.assertEqual(sorted(CATALOGUE.keys() - refusal_sources.collect()), [])

	def test_every_refusal_has_its_code_and_a_way_out(self):
		for template, code in CATALOGUE.items():
			with self.subTest(template=template):
				row = findings.parse(sample(template), findings.REFUSAL)
				self.assertEqual(row.code, code)
				self.assertNotEqual(row.code, findings.NOTE)
				self.assertTrue(row.way_out)
