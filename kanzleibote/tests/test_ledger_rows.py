"""The rule that turns the general ledger entries of a voucher into rows of the booking batch, without Frappe: a star
around the voucher's one party, else its one bank or cash account, else an entry that alone forms one side, else the
clearing account of the settings; entries netted per ledger number; offsetting tax entries paired with each other; a
party's rows split per invoice it settles; automatic accounts refused or keyed with 40. Every expected row is written
by hand."""

from decimal import Decimal
from unittest import TestCase

from kanzleibote import findings, ledger_rows
from kanzleibote.ledger_rows import Entry, Row
from kanzleibote.settings import Settings

SETTINGS = Settings(
	adviser_number=1001,
	client_number=1,
	account_length=4,
	chart="SKR03",
	automatic_accounts=frozenset({"8400"}),
	tax_accounts=frozenset({"1571", "1576", "1577", "1771", "1776", "1787"}),
	reverse_charge_pairs={"1577": "1787"},
)


def changed(**values):
	return Settings(**{**SETTINGS.__dict__, **values})


KEY_40 = changed(automatic_accounts_mode="key_40")
D = Decimal
SINV = ("Sales Invoice", "ACC-SINV-2026-00001")
SINV2 = ("Sales Invoice", "ACC-SINV-2026-00002")
CREDIT = ("Sales Invoice", "ACC-SINV-2026-00003")


def entry(name, number, debit="0", credit="0", account_type="", root_type="", cost_center=""):
	return Entry(
		name,
		f"Account {number or name}",
		number,
		D(debit),
		D(credit),
		account_type=account_type,
		root_type=root_type,
		cost_center=cost_center,
	)


def party(
	name, number, debit="0", credit="0", against=None, party_type=None, account_type=None, root_type=None
):
	customer = (
		party_type or ("Customer" if number.startswith(("1", "2", "3", "4", "5", "6")) else "Supplier")
	) == ("Customer")
	return Entry(
		name,
		"Debitoren" if customer else "Kreditoren",
		"",
		D(debit),
		D(credit),
		party_type or ("Customer" if customer else "Supplier"),
		number,
		account_type or ("Receivable" if customer else "Payable"),
		root_type or ("Asset" if customer else "Liability"),
		against[0] if against else "",
		against[1] if against else "",
	)


def bank(name, debit="0", credit="0"):
	return entry(name, "1200", debit, credit, account_type="Bank", root_type="Asset")


def rows(*entries, settings=SETTINGS):
	return ledger_rows.rows(list(entries), settings)


class StarAroundThePartyTest(TestCase):
	def test_a_sales_invoice_with_two_incomes_and_two_tax_rates(self):
		result = rows(
			party("GL1", "10001", debit="1270.00", against=SINV),
			entry("GL2", "8300", credit="100.00"),
			entry("GL3", "8401", credit="1000.00"),
			entry("GL4", "1771", credit="7.00"),
			entry("GL5", "1776", credit="163.00"),
		)
		self.assertEqual((result.problems, result.warnings), ([], []))
		self.assertEqual(
			result.rows,
			[
				Row(D("100.00"), "H", "8300", "10001", against=SINV),
				Row(D("1000.00"), "H", "8401", "10001", against=SINV),
				Row(D("7.00"), "H", "1771", "10001", against=SINV),
				Row(D("163.00"), "H", "1776", "10001", against=SINV),
			],
		)

	def test_a_sales_invoice_with_a_discount_account_books_the_discount_against_the_debtor(self):
		"""Not discount against output tax: every entry has its row against the debtor, the tax row moves 190."""
		result = rows(
			party("GL1", "10001", debit="1140.00", against=SINV),
			entry("GL2", "8730", debit="50.00"),
			entry("GL3", "8200", credit="1000.00"),
			entry("GL4", "1776", credit="190.00"),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("1000.00"), "H", "8200", "10001", against=SINV),
				Row(D("50.00"), "S", "8730", "10001", against=SINV),
				Row(D("190.00"), "H", "1776", "10001", against=SINV),
			],
		)

	def test_a_purchase_invoice_with_a_discount_books_input_tax_against_the_creditor(self):
		bill = ("Purchase Invoice", "ACC-PINV-2026-00001")
		result = rows(
			entry("GL1", "4930", debit="100.00"),
			entry("GL2", "1576", debit="17.10"),
			entry("GL3", "3736", credit="10.00"),
			party("GL4", "70001", credit="107.10", against=bill),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("10.00"), "H", "3736", "70001", against=bill),
				Row(D("100.00"), "S", "4930", "70001", against=bill),
				Row(D("17.10"), "S", "1576", "70001", against=bill),
			],
		)

	def test_a_credit_note_turns_the_sides(self):
		result = rows(
			party("GL1", "10001", credit="119.00", against=SINV),
			entry("GL2", "8401", debit="100.00"),
			entry("GL3", "1776", debit="19.00"),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("100.00"), "S", "8401", "10001", against=SINV),
				Row(D("19.00"), "S", "1776", "10001", against=SINV),
			],
		)

	def test_a_payment_with_a_discount_and_a_tax_correction(self):
		result = rows(
			bank("GL1", debit="97.00"),
			entry("GL2", "4730", debit="2.52"),
			entry("GL3", "1776", debit="0.48"),
			party("GL4", "10001", credit="100.00", against=SINV),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("97.00"), "S", "1200", "10001", against=SINV),
				Row(D("2.52"), "S", "4730", "10001", against=SINV),
				Row(D("0.48"), "S", "1776", "10001", against=SINV),
			],
		)

	def test_a_reverse_charge_purchase_pairs_input_with_output_tax(self):
		bill = ("Purchase Invoice", "ACC-PINV-2026-00002")
		result = rows(
			entry("GL1", "4930", debit="100.00"),
			entry("GL2", "1577", debit="19.00"),
			party("GL3", "70001", credit="100.00", against=bill),
			entry("GL4", "1787", credit="19.00"),
		)
		self.assertEqual(
			result.rows,
			[Row(D("100.00"), "S", "4930", "70001", against=bill), Row(D("19.00"), "S", "1577", "1787")],
		)

	def test_reverse_charge_tax_is_paired_only_on_the_accounts_the_settings_name(self):
		"""Ordinary input tax of the same amount as the reverse charge tax stays against the creditor."""
		bill = ("Purchase Invoice", "ACC-PINV-2026-00003")
		entries = (
			entry("GL1", "4930", debit="200.00"),
			entry("GL2", "1576", debit="19.00"),
			entry("GL3", "1577", debit="19.00"),
			party("GL4", "70001", credit="219.00", against=bill),
			entry("GL5", "1787", credit="19.00"),
		)
		result = rows(*entries)
		self.assertEqual(
			result.rows,
			[
				Row(D("200.00"), "S", "4930", "70001", against=bill),
				Row(D("19.00"), "S", "1576", "70001", against=bill),
				Row(D("19.00"), "S", "1577", "1787"),
			],
		)
		self.assertEqual(result.warnings, [])
		result = rows(*entries, settings=changed(reverse_charge_pairs={}))
		self.assertEqual(
			result.rows,
			[
				Row(D("200.00"), "S", "4930", "70001", against=bill),
				Row(D("19.00"), "S", "1576", "70001", against=bill),
				Row(D("19.00"), "S", "1577", "70001", against=bill),
				Row(D("19.00"), "H", "1787", "70001", against=bill),
			],
		)
		self.assertIn("reverse_charge_pairs", result.warnings[0])

	def test_tax_entries_of_different_amounts_are_not_paired(self):
		result = rows(
			party("GL1", "10001", debit="100.00", against=SINV),
			entry("GL2", "1576", debit="5.00"),
			entry("GL3", "8401", credit="99.00"),
			entry("GL4", "1776", credit="6.00"),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("99.00"), "H", "8401", "10001", against=SINV),
				Row(D("5.00"), "S", "1576", "10001", against=SINV),
				Row(D("6.00"), "H", "1776", "10001", against=SINV),
			],
		)


class NettingTest(TestCase):
	def test_an_invoice_paid_in_its_own_voucher_nets_the_debtor_away_and_books_against_the_cash(self):
		result = rows(
			party("GL1", "10001", debit="119.00", against=SINV),
			entry("GL2", "8401", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
			party("GL4", "10001", credit="119.00", against=SINV),
			entry("GL5", "1000", debit="119.00", account_type="Cash", root_type="Asset"),
		)
		self.assertEqual(
			result.rows,
			[Row(D("100.00"), "H", "8401", "1000"), Row(D("19.00"), "H", "1776", "1000")],
		)

	def test_a_payment_of_an_invoice_and_a_credit_note_settles_each_with_its_own_row(self):
		result = rows(
			bank("GL1", debit="200.00"),
			party("GL2", "10001", credit="300.00", against=SINV),
			party("GL3", "10001", debit="100.00", against=CREDIT),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("300.00"), "S", "1200", "10001", against=SINV),
				Row(D("100.00"), "H", "1200", "10001", against=CREDIT),
			],
		)
		self.assertFalse(any(row.account == row.contra_account for row in result.rows))

	def test_a_payment_of_several_invoices_with_a_discount(self):
		result = rows(
			bank("GL1", debit="350.00"),
			entry("GL2", "8730", debit="7.00"),
			party("GL3", "10001", credit="119.00", against=SINV),
			party("GL4", "10001", credit="238.00", against=SINV2),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("7.00"), "S", "8730", "10001", against=SINV),
				Row(D("112.00"), "S", "1200", "10001", against=SINV),
				Row(D("238.00"), "S", "1200", "10001", against=SINV2),
			],
		)

	def test_an_invoice_settled_by_the_discount_alone_gets_no_bank_row(self):
		result = rows(
			bank("GL1", debit="238.00"),
			entry("GL2", "8730", debit="119.00"),
			party("GL3", "10001", credit="119.00", against=SINV),
			party("GL4", "10001", credit="238.00", against=SINV2),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("119.00"), "S", "8730", "10001", against=SINV),
				Row(D("238.00"), "S", "1200", "10001", against=SINV2),
			],
		)

	def test_entries_on_one_party_that_net_to_zero_give_no_row_and_a_warning(self):
		result = rows(
			party("GL1", "10001", credit="100.00", against=SINV),
			party("GL2", "10001", debit="100.00", against=CREDIT),
		)
		self.assertEqual(result.rows, [])
		self.assertIn("net to zero", result.warnings[0])

	def test_entries_of_zero_are_left_out_and_nothing_stays_nothing(self):
		self.assertEqual(rows(entry("GL1", "4000"), entry("GL2", "1200")).rows, [])
		result = rows(entry("GL1", "4000", debit="5.00"), bank("GL2", credit="5.00"), entry("GL3", "1000"))
		self.assertEqual(result.rows, [Row(D("5.00"), "S", "4000", "1200")])


class WithoutPartyTest(TestCase):
	def test_the_bank_account_alone_on_its_side_is_the_centre(self):
		result = rows(
			entry("GL1", "4930", debit="50.00"),
			entry("GL2", "4970", debit="70.00"),
			bank("GL3", credit="120.00"),
		)
		self.assertEqual(
			result.rows, [Row(D("50.00"), "S", "4930", "1200"), Row(D("70.00"), "S", "4970", "1200")]
		)

	def test_a_payroll_entry_books_no_wage_tax_against_the_bank(self):
		"""The bank is not alone on its side, so it is no centre: refused, or booked through the clearing account."""
		entries = (
			entry("GL1", "4120", debit="2000.00"),
			entry("GL2", "4130", debit="400.00"),
			bank("GL3", credit="1500.00"),
			entry("GL4", "1741", credit="500.00"),
			entry("GL5", "1742", credit="400.00"),
		)
		self.assertIn("have no centre", rows(*entries).problems[0])
		self.assertEqual(
			rows(*entries, settings=changed(clearing_account="1360")).rows,
			[
				Row(D("1500.00"), "H", "1200", "1360"),
				Row(D("500.00"), "H", "1741", "1360"),
				Row(D("400.00"), "H", "1742", "1360"),
				Row(D("2000.00"), "S", "4120", "1360"),
				Row(D("400.00"), "S", "4130", "1360"),
			],
		)

	def test_a_journal_entry_paying_invoices_of_two_customers_keeps_each_reference(self):
		result = rows(
			bank("GL1", debit="357.00"),
			party("GL2", "10001", credit="119.00", against=SINV),
			party("GL3", "10002", credit="200.00", against=SINV2),
			party("GL4", "10002", credit="38.00", against=CREDIT),
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("119.00"), "H", "10001", "1200", against=SINV),
				Row(D("200.00"), "H", "10002", "1200", against=SINV2),
				Row(D("38.00"), "H", "10002", "1200", against=CREDIT),
			],
		)

	def test_an_entry_that_alone_forms_one_side_is_the_centre(self):
		result = rows(
			entry("GL1", "4930", debit="60.00"),
			entry("GL2", "4970", debit="40.00"),
			entry("GL3", "1590", credit="100.00"),
		)
		self.assertEqual(
			result.rows, [Row(D("60.00"), "S", "4930", "1590"), Row(D("40.00"), "S", "4970", "1590")]
		)
		result = rows(
			entry("GL1", "1590", debit="100.00"),
			entry("GL2", "4930", credit="60.00"),
			entry("GL3", "4970", credit="40.00"),
		)
		self.assertEqual(
			result.rows, [Row(D("60.00"), "H", "4930", "1590"), Row(D("40.00"), "H", "4970", "1590")]
		)

	def test_one_entry_on_each_side_takes_the_credit_entry_as_contra_account(self):
		result = rows(entry("GL1", "4970", debit="12.50"), entry("GL2", "1590", credit="12.50"))
		self.assertEqual(result.rows, [Row(D("12.50"), "S", "4970", "1590")])

	def test_without_a_centre_the_voucher_is_refused(self):
		entries = (
			entry("GL1", "4930", debit="50.00"),
			entry("GL2", "4970", debit="70.00"),
			bank("GL3", credit="100.00"),
			entry("GL4", "1000", credit="20.00", account_type="Cash", root_type="Asset"),
		)
		result = rows(*entries)
		self.assertEqual(result.rows, [])
		self.assertIn("have no centre", result.problems[0])
		self.assertIn("clearing_account", result.problems[0])

	def test_the_clearing_account_of_the_settings_is_the_centre(self):
		entries = (
			entry("GL1", "4930", debit="50.00"),
			entry("GL2", "4970", debit="70.00"),
			bank("GL3", credit="100.00"),
			entry("GL4", "1000", credit="20.00", account_type="Cash", root_type="Asset"),
		)
		result = rows(*entries, settings=changed(clearing_account="1360"))
		self.assertEqual(
			result.rows,
			[
				Row(D("20.00"), "H", "1000", "1360"),
				Row(D("100.00"), "H", "1200", "1360"),
				Row(D("50.00"), "S", "4930", "1360"),
				Row(D("70.00"), "S", "4970", "1360"),
			],
		)

	def test_the_pairing_in_order_only_when_the_settings_allow_it_with_a_warning(self):
		entries = (
			entry("GL1", "4100", debit="70.00"),
			entry("GL2", "4000", debit="50.00"),
			bank("GL3", credit="100.00"),
			entry("GL4", "1000", credit="20.00", account_type="Cash", root_type="Asset"),
		)
		result = rows(*entries, settings=changed(pairing_fallback="greedy"))
		self.assertEqual(
			result.rows,
			[
				Row(D("20.00"), "S", "4000", "1000"),
				Row(D("30.00"), "S", "4000", "1200"),
				Row(D("70.00"), "S", "4100", "1200"),
			],
		)
		self.assertIn("pair them in order", result.warnings[0])

	def test_two_parties_without_clearing_account_are_refused(self):
		"""Neither may be the centre: the other's own invoice reference would be lost."""
		entries = (party("GL1", "10001", credit="100.00"), party("GL2", "70001", debit="100.00"))
		for settings in (SETTINGS, changed(pairing_fallback="greedy")):
			result = rows(*entries, settings=settings)
			self.assertEqual(result.rows, [])
			self.assertIn("two parties", result.problems[0])
			self.assertIn("clearing_account", result.problems[0])

	def test_two_parties_go_through_the_clearing_account_with_both_references(self):
		bill = ("Purchase Invoice", "ACC-PINV-2026-00001")
		entries = (
			party("GL1", "10001", credit="100.00", against=SINV),
			party("GL2", "70001", debit="100.00", against=bill),
		)
		self.assertEqual(
			rows(*entries, settings=changed(clearing_account="1360")).rows,
			[
				Row(D("100.00"), "H", "10001", "1360", against=SINV),
				Row(D("100.00"), "S", "70001", "1360", against=bill),
			],
		)


class LedgerNumberTest(TestCase):
	def test_an_advance_in_a_separate_party_account_stays_on_its_account(self):
		"""A receivable account among the liabilities holds advances received; the debtor is not touched."""
		result = rows(
			bank("GL1", debit="119.00"),
			Entry(
				"GL2",
				"Erhaltene Anzahlungen",
				"1710",
				D(0),
				D("119.00"),
				"Customer",
				"10001",
				"Receivable",
				"Liability",
			),
		)
		self.assertEqual(result.rows, [Row(D("119.00"), "H", "1710", "1200")])

	def test_a_party_on_an_account_that_is_no_receivable_or_payable_keeps_the_account(self):
		result = rows(
			Entry("GL1", "Reisekosten", "4660", D("80.00"), D(0), "Employee", "HR-EMP-0001", "", "Expense"),
			bank("GL2", credit="80.00"),
		)
		self.assertEqual(result.rows, [Row(D("80.00"), "S", "4660", "1200")])

	def test_a_party_whose_number_is_in_the_range_of_the_other_party_type_is_refused(self):
		result = rows(
			party(
				"GL1",
				"10001",
				credit="119.00",
				party_type="Supplier",
				account_type="Payable",
				root_type="Liability",
			),
			entry("GL2", "4930", debit="119.00"),
		)
		self.assertIn(
			"Supplier 10001 is outside the creditor numbers of SKR03, 70000 to 99999", result.problems[0]
		)
		result = rows(party("GL1", "70001", debit="1.00", party_type="Customer"), bank("GL2", credit="1.00"))
		self.assertIn("outside the debtor numbers of SKR03, 10000 to 69999", result.problems[0])

	def test_a_party_whose_name_is_no_number_of_the_right_length_is_refused(self):
		for name in ("Muster Kunde AG", "1001", "100011", "01001"):
			with self.subTest(party=name):
				result = rows(
					party("GL1", name, debit="1.00", party_type="Customer"), bank("GL2", credit="1.00")
				)
				self.assertIn("no debtor or creditor number", result.problems[0])
				self.assertIn("5 digits (account length + 1)", result.problems[0])

	def test_a_missing_or_too_long_account_number_is_refused(self):
		result = rows(entry("GL1", "", debit="1.00"), entry("GL2", "12000", credit="1.00"))
		self.assertEqual(result.rows, [])
		self.assertEqual(len(result.problems), 2)
		self.assertIn("has no account number of at most 4 digits", result.problems[0])
		self.assertIn("'12000'", result.problems[1])


class CostCentreTest(TestCase):
	def test_cost_centres_of_profit_and_loss_entries_become_kost1(self):
		settings = changed(cost_centers={"Vertrieb - KBM": "100", "Verwaltung - KBM": "200"})
		result = rows(
			entry("GL1", "4930", debit="60.00", root_type="Expense", cost_center="Vertrieb - KBM"),
			entry("GL2", "4930", debit="40.00", root_type="Expense", cost_center="Verwaltung - KBM"),
			Entry(
				"GL3",
				"Bank",
				"1200",
				D(0),
				D("100.00"),
				account_type="Bank",
				root_type="Asset",
				cost_center="Vertrieb - KBM",
			),
			settings=settings,
		)
		self.assertEqual(
			result.rows,
			[
				Row(D("60.00"), "S", "4930", "1200", cost_center="100"),
				Row(D("40.00"), "S", "4930", "1200", cost_center="200"),
			],
		)

	def test_a_cost_centre_without_code_is_refused(self):
		settings = changed(cost_centers={"Vertrieb - KBM": "100"})
		result = rows(
			entry("GL1", "4930", debit="60.00", root_type="Expense", cost_center="Lager - KBM"),
			bank("GL2", credit="60.00"),
			settings=settings,
		)
		self.assertIn("'Lager - KBM' has no KOST1 code", result.problems[0])

	def test_without_a_mapping_no_cost_centre_is_written(self):
		result = rows(
			entry("GL1", "4930", debit="60.00", root_type="Expense", cost_center="Vertrieb - KBM"),
			bank("GL2", credit="60.00"),
		)
		self.assertEqual(result.rows, [Row(D("60.00"), "S", "4930", "1200")])


class RefusalTest(TestCase):
	def test_unequal_sides_are_refused(self):
		result = rows(entry("GL1", "4000", debit="1.00"), entry("GL2", "1200", credit="2.00"))
		self.assertEqual(result.problems, ["debit 1.00 and credit 2.00 of the entries are not equal"])

	def test_an_automatic_account_is_refused_by_default(self):
		result = rows(
			party("GL1", "10001", debit="119.00", against=SINV),
			entry("GL2", "8400", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
		)
		self.assertIn("8400 are automatic accounts", result.problems[0])

	def test_an_automatic_account_gets_key_40_when_the_settings_allow_it(self):
		result = rows(
			party("GL1", "10001", debit="119.00", against=SINV),
			entry("GL2", "8400", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
			settings=KEY_40,
		)
		self.assertEqual(result.problems, [])
		self.assertEqual(
			result.rows,
			[
				Row(D("100.00"), "H", "8400", "10001", "40", against=SINV),
				Row(D("19.00"), "H", "1776", "10001", against=SINV),
			],
		)

	def test_no_row_moves_an_account_against_itself(self):
		cases = [
			(
				bank("GL1", debit="200.00"),
				party("GL2", "10001", credit="300.00", against=SINV),
				party("GL3", "10001", debit="100.00", against=CREDIT),
			),
			(
				party("GL1", "10001", debit="119.00", against=SINV),
				entry("GL2", "8401", credit="119.00"),
				party("GL3", "10001", credit="119.00", against=SINV),
				entry("GL4", "1000", debit="119.00", account_type="Cash", root_type="Asset"),
			),
		]
		for entries in cases:
			self.assertFalse(any(row.account == row.contra_account for row in rows(*entries).rows))


def other(name, number, party_name, debit="0", credit="0", party_type="Employee", account_type="Payable"):
	"""An entry with a party of a type that has no personal account at the tax office."""
	return Entry(
		name,
		f"Account {number}",
		number,
		D(debit),
		D(credit),
		party_type,
		party_name,
		account_type,
		"Liability" if account_type == "Payable" else "Asset",
	)


class OtherPartiesTest(TestCase):
	def test_the_rule_version_names_the_rule_with_other_parties_on_their_accounts(self):
		self.assertEqual(ledger_rows.RULE_VERSION, "2")

	def test_an_employee_on_a_payable_account_is_a_row_on_the_account_itself(self):
		result = rows(other("GL1", "1740", "HR-EMP-00001", debit="2500.00"), bank("GL2", credit="2500.00"))
		self.assertEqual(result.problems, [])
		self.assertEqual(result.rows, [Row(D("2500.00"), "S", "1740", "1200")])

	def test_the_salary_payment_of_several_employees_is_one_row(self):
		result = rows(
			other("GL1", "1740", "HR-EMP-00001", debit="2500.00"),
			other("GL2", "1740", "HR-EMP-00002", debit="3000.00"),
			other("GL3", "1740", "HR-EMP-00003", debit="1500.00"),
			bank("GL4", credit="7000.00"),
		)
		self.assertEqual(result.rows, [Row(D("7000.00"), "S", "1740", "1200")])

	def accrual(self, settings=SETTINGS):
		return rows(
			entry("GL1", "4120", debit="10000.00", root_type="Expense"),
			entry("GL2", "4130", debit="2000.00", root_type="Expense"),
			other("GL3", "1740", "HR-EMP-00001", credit="4000.00"),
			other("GL4", "1740", "HR-EMP-00002", credit="3000.00"),
			entry("GL5", "1741", credit="2500.00", root_type="Liability"),
			entry("GL6", "1742", credit="2500.00", root_type="Liability"),
			settings=settings,
		)

	def test_a_salary_accrual_goes_through_the_clearing_account(self):
		result = self.accrual(changed(clearing_account="1360"))
		self.assertEqual(result.problems, [])
		self.assertEqual(
			sorted(result.rows, key=lambda row: row.account),
			[
				Row(D("7000.00"), "H", "1740", "1360"),
				Row(D("2500.00"), "H", "1741", "1360"),
				Row(D("2500.00"), "H", "1742", "1360"),
				Row(D("10000.00"), "S", "4120", "1360"),
				Row(D("2000.00"), "S", "4130", "1360"),
			],
		)

	def test_a_salary_accrual_without_clearing_account_is_refused_with_its_way_out(self):
		result = self.accrual()
		self.assertEqual(result.rows, [])
		(problem,) = result.problems
		row = findings.parse(problem, findings.REFUSAL)
		self.assertEqual(row.code, "no_centre")
		self.assertTrue(row.way_out)

	def test_an_employee_advance_and_a_shareholder_are_rows_on_their_accounts(self):
		result = rows(
			other("GL1", "1530", "HR-EMP-00001", debit="500.00", account_type="Receivable"),
			bank("GL2", credit="500.00"),
		)
		self.assertEqual(result.rows, [Row(D("500.00"), "S", "1530", "1200")])
		result = rows(
			other("GL1", "1755", "Gesellschafter A", credit="1000.00", party_type="Shareholder"),
			bank("GL2", debit="1000.00"),
		)
		self.assertEqual(result.rows, [Row(D("1000.00"), "H", "1755", "1200")])

	def test_an_employee_on_an_account_without_a_general_ledger_number_is_refused(self):
		result = rows(other("GL1", "17400", "HR-EMP-00001", debit="1.00"), bank("GL2", credit="1.00"))
		self.assertIn("has no account number of at most 4 digits", result.problems[0])
		self.assertEqual(findings.parse(result.problems[0], findings.REFUSAL).code, "account_number")

	def test_customers_and_suppliers_keep_their_personal_accounts(self):
		result = rows(party("GL1", "70001", credit="119.00"), entry("GL2", "4930", debit="119.00"))
		self.assertEqual(result.rows, [Row(D("119.00"), "S", "4930", "70001")])


class CollectiveAccountTest(TestCase):
	def test_an_employee_beside_a_supplier_on_one_payable_account_is_refused(self):
		supplier = Entry(
			"GL1", "Account 1600", "", D(0), D("100.00"), "Supplier", "70001", "Payable", "Liability"
		)
		result = rows(
			supplier,
			Entry(
				"GL2",
				"Account 1600",
				"1600",
				D(0),
				D("50.00"),
				"Employee",
				"HR-EMP-00001",
				"Payable",
				"Liability",
			),
			entry("GL3", "4930", debit="150.00"),
		)
		self.assertEqual(result.rows, [])
		(problem,) = result.problems
		row = findings.parse(problem, findings.REFUSAL)
		self.assertEqual(row.code, "collective_account")
		self.assertTrue(row.way_out)

	def test_an_employee_on_an_account_the_company_uses_for_its_suppliers_is_refused(self):
		result = ledger_rows.rows(
			[other("GL1", "1600", "HR-EMP-00001", credit="50.00"), entry("GL2", "4930", debit="50.00")],
			SETTINGS,
			collective={"Account 1600": "the company's default payable account"},
		)
		self.assertIn("customers or suppliers", result.problems[0])
		self.assertIn("(the company's default payable account)", result.problems[0])

	def test_an_employee_on_an_account_of_its_own_is_a_row(self):
		result = ledger_rows.rows(
			[other("GL1", "1740", "HR-EMP-00001", credit="50.00"), entry("GL2", "4930", debit="50.00")],
			SETTINGS,
			collective={"Account 1600": "the company's default payable account"},
		)
		self.assertEqual(result.rows, [Row(D("50.00"), "S", "4930", "1740")])
