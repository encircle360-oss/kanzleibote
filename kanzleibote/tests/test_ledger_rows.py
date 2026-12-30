"""The rule that turns the general ledger entries of a voucher into rows of the booking batch, without Frappe: one
side with one entry is the contra account of every row, otherwise both sides are paired in order; party entries carry
the party's number, the others their account's number; automatic accounts are refused or keyed with 40."""

from decimal import Decimal
from unittest import TestCase

from kanzleibote import ledger_rows
from kanzleibote.ledger_rows import Entry, Row
from kanzleibote.settings import Settings

SETTINGS = Settings(
	adviser_number=1001,
	client_number=1,
	account_length=4,
	chart="SKR03",
	automatic_accounts=frozenset({"8400"}),
	tax_accounts=frozenset({"1571", "1576", "1577", "1771", "1776", "1787"}),
)
KEY_40 = Settings(**{**SETTINGS.__dict__, "automatic_accounts_mode": "key_40"})


def entry(name, number, debit="0", credit="0", party_type="", party=""):
	return Entry(
		name, f"Account {number or name}", number, Decimal(debit), Decimal(credit), party_type, party
	)


def rows(*entries, settings=SETTINGS):
	found, problems = ledger_rows.rows(list(entries), settings)
	return found, problems


class OneEntryOnOneSideTest(TestCase):
	def test_a_sales_invoice_with_two_incomes_and_two_tax_rates(self):
		found, problems = rows(
			entry("GL1", "", debit="1270.00", party_type="Customer", party="10001"),
			entry("GL2", "8300", credit="100.00"),
			entry("GL3", "8401", credit="1000.00"),
			entry("GL4", "1771", credit="7.00"),
			entry("GL5", "1776", credit="163.00"),
		)
		self.assertEqual(problems, [])
		self.assertEqual(
			found,
			[
				Row(Decimal("100.00"), "H", "8300", "10001"),
				Row(Decimal("1000.00"), "H", "8401", "10001"),
				Row(Decimal("7.00"), "H", "1771", "10001"),
				Row(Decimal("163.00"), "H", "1776", "10001"),
			],
		)

	def test_a_purchase_invoice_has_the_creditor_as_contra_account(self):
		found, problems = rows(
			entry("GL1", "4930", debit="100.00"),
			entry("GL2", "1576", debit="19.00"),
			entry("GL3", "", credit="119.00", party_type="Supplier", party="70001"),
		)
		self.assertEqual(problems, [])
		self.assertEqual(
			found,
			[Row(Decimal("100.00"), "S", "4930", "70001"), Row(Decimal("19.00"), "S", "1576", "70001")],
		)

	def test_a_payment_with_a_discount_and_a_tax_correction(self):
		found, _ = rows(
			entry("GL1", "1200", debit="97.00"),
			entry("GL2", "4730", debit="2.52"),
			entry("GL3", "1776", debit="0.48"),
			entry("GL4", "", credit="100.00", party_type="Customer", party="10001"),
		)
		self.assertEqual(
			found,
			[
				Row(Decimal("97.00"), "S", "1200", "10001"),
				Row(Decimal("2.52"), "S", "4730", "10001"),
				Row(Decimal("0.48"), "S", "1776", "10001"),
			],
		)

	def test_one_entry_on_each_side_takes_the_credit_entry_as_contra_account(self):
		found, _ = rows(entry("GL1", "4970", debit="12.50"), entry("GL2", "1200", credit="12.50"))
		self.assertEqual(found, [Row(Decimal("12.50"), "S", "4970", "1200")])

	def test_one_entry_on_each_side_takes_the_party_as_contra_account(self):
		found, _ = rows(
			entry("GL1", "", debit="119.00", party_type="Customer", party="10001"),
			entry("GL2", "1200", credit="119.00"),
		)
		self.assertEqual(found, [Row(Decimal("119.00"), "H", "1200", "10001")])
		found, _ = rows(
			entry("GL1", "1200", debit="50.00"),
			entry("GL2", "", credit="50.00", party_type="Supplier", party="70001"),
		)
		self.assertEqual(found, [Row(Decimal("50.00"), "S", "1200", "70001")])

	def test_a_credit_note_turns_the_sides(self):
		found, _ = rows(
			entry("GL1", "", credit="119.00", party_type="Customer", party="10001"),
			entry("GL2", "8401", debit="100.00"),
			entry("GL3", "1776", debit="19.00"),
		)
		self.assertEqual(
			found,
			[Row(Decimal("100.00"), "S", "8401", "10001"), Row(Decimal("19.00"), "S", "1776", "10001")],
		)


class PairingTest(TestCase):
	def test_a_reverse_charge_purchase_pairs_expense_with_creditor_and_input_with_output_tax(self):
		found, problems = rows(
			entry("GL1", "4930", debit="100.00"),
			entry("GL2", "1577", debit="19.00"),
			entry("GL3", "", credit="100.00", party_type="Supplier", party="70001"),
			entry("GL4", "1787", credit="19.00"),
		)
		self.assertEqual(problems, [])
		self.assertEqual(
			found,
			[Row(Decimal("100.00"), "S", "4930", "70001"), Row(Decimal("19.00"), "S", "1577", "1787")],
		)

	def test_several_debit_and_credit_lines_without_party(self):
		found, _ = rows(
			entry("GL1", "4100", debit="70.00"),
			entry("GL2", "4000", debit="50.00"),
			entry("GL3", "1200", credit="100.00"),
			entry("GL4", "1000", credit="20.00"),
		)
		self.assertEqual(
			found,
			[
				Row(Decimal("20.00"), "S", "4000", "1000"),
				Row(Decimal("30.00"), "S", "4000", "1200"),
				Row(Decimal("70.00"), "S", "4100", "1200"),
			],
		)
		self.assertLessEqual(len(found), 2 + 2 - 1)

	def test_equal_names_and_numbers_are_ordered_by_the_entry(self):
		found, _ = rows(
			entry("GL2", "4000", debit="10.00"),
			entry("GL1", "4000", debit="5.00"),
			entry("GL3", "1200", credit="7.00"),
			entry("GL4", "1000", credit="8.00"),
		)
		self.assertEqual(
			found,
			[
				Row(Decimal("5.00"), "S", "4000", "1000"),
				Row(Decimal("3.00"), "S", "4000", "1000"),
				Row(Decimal("7.00"), "S", "4000", "1200"),
			],
		)

	def test_every_pairing_balances(self):
		entries = [
			entry("GL1", "4000", debit="33.33"),
			entry("GL2", "4100", debit="66.67"),
			entry("GL3", "4200", debit="0.01"),
			entry("GL4", "1200", credit="50.00"),
			entry("GL5", "1000", credit="50.01"),
		]
		found, _ = rows(*entries)
		for number in ("4000", "4100", "4200"):
			self.assertEqual(
				sum(row.amount for row in found if row.account == number),
				sum(e.debit for e in entries if e.account_number == number),
			)
		for number in ("1200", "1000"):
			self.assertEqual(
				sum(row.amount for row in found if row.contra_account == number),
				sum(e.credit for e in entries if e.account_number == number),
			)


class RefusalTest(TestCase):
	def test_a_missing_or_too_long_account_number_is_refused(self):
		found, problems = rows(entry("GL1", "", debit="1.00"), entry("GL2", "12000", credit="1.00"))
		self.assertEqual(found, [])
		self.assertEqual(len(problems), 2)
		self.assertIn("has no account number of at most 4 digits", problems[0])
		self.assertIn("'12000'", problems[1])

	def test_a_party_whose_name_is_no_number_of_the_right_length_is_refused(self):
		for party in ("Muster Kunde AG", "1001", "100011", "01001"):
			with self.subTest(party=party):
				_, problems = rows(
					entry("GL1", "", debit="1.00", party_type="Customer", party=party),
					entry("GL2", "1200", credit="1.00"),
				)
				self.assertIn("no debtor or creditor number", problems[0])
				self.assertIn("5 digits (account length + 1)", problems[0])

	def test_a_party_of_another_type_is_refused(self):
		_, problems = rows(
			entry("GL1", "", debit="1.00", party_type="Employee", party="HR-EMP-0001"),
			entry("GL2", "1200", credit="1.00"),
		)
		self.assertIn("party type 'Employee'", problems[0])

	def test_unequal_sides_are_refused(self):
		_, problems = rows(entry("GL1", "4000", debit="1.00"), entry("GL2", "1200", credit="2.00"))
		self.assertEqual(problems, ["debit 1.00 and credit 2.00 of the entries are not equal"])

	def test_an_automatic_account_is_refused_by_default(self):
		_, problems = rows(
			entry("GL1", "", debit="119.00", party_type="Customer", party="10001"),
			entry("GL2", "8400", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
		)
		self.assertIn("8400 are automatic accounts", problems[0])

	def test_an_automatic_account_gets_key_40_when_the_settings_allow_it(self):
		found, problems = rows(
			entry("GL1", "", debit="119.00", party_type="Customer", party="10001"),
			entry("GL2", "8400", credit="100.00"),
			entry("GL3", "1776", credit="19.00"),
			settings=KEY_40,
		)
		self.assertEqual(problems, [])
		self.assertEqual(
			found,
			[Row(Decimal("100.00"), "H", "8400", "10001", "40"), Row(Decimal("19.00"), "H", "1776", "10001")],
		)

	def test_entries_of_zero_are_left_out_and_nothing_stays_nothing(self):
		self.assertEqual(rows(entry("GL1", "4000"), entry("GL2", "1200")), ([], []))
		found, _ = rows(
			entry("GL1", "4000", debit="5.00"), entry("GL2", "1200", credit="5.00"), entry("GL3", "1000")
		)
		self.assertEqual(found, [Row(Decimal("5.00"), "S", "4000", "1200")])
