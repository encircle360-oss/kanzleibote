"""Payroll on a site with ERPNext: entries with an Employee on a payable account are entries on that account itself,
since an employee has no personal account at the tax office; a salary accrual with several accounts on both sides
goes through the clearing account and is refused without it, with its way out."""

import json

import frappe

from kanzleibote import reading
from kanzleibote.tests import site_data
from kanzleibote.tests.test_handover import HandoverTestCase


def party_of(person) -> dict:
	if isinstance(person, tuple):
		return {"party_type": person[0], "party": person[1]}
	return {"party_type": "Employee", "party": person} if person else {}


def setUpModule():
	site_data.make()


class PayrollTest(HandoverTestCase):
	def payroll(self, day: str, lines: list[tuple[str, float, float, str]]):
		"""A Journal Entry of lines (account number or name, debit, credit, employee or "", or a tuple of party type
		and party)."""
		document = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": site_data.COMPANY,
				"posting_date": day,
				"voucher_type": "Journal Entry",
				"user_remark": "Gehaelter Beispiel",
				"accounts": [
					{
						"account": site_data.account(number) if number.isdigit() else number,
						"debit_in_account_currency": debit,
						"credit_in_account_currency": credit,
						"cost_center": site_data.cost_center(),
						**party_of(person),
					}
					for number, debit, credit, person in lines
				],
			}
		).insert(ignore_permissions=True)
		document.submit()
		return document

	def bookings(self, doc, voucher) -> list[tuple[str, str, str, str]]:
		return sorted(
			(b["amount"], b["side"], b["account"], b["contra_account"])
			for b in json.loads(doc.input_json)["bookings"]
			if b["voucher"].endswith(voucher.name)
		)

	def test_the_salary_payment_of_two_employees_is_one_row_on_the_payable_account(self):
		anna, ben = site_data.employee("Anna"), site_data.employee("Ben")
		payment = self.payroll(
			"2026-05-28", [("1740", 2500, 0, anna), ("1740", 1500, 0, ben), ("1200", 0, 4000, "")]
		)
		doc = self.build(self.handover("2026-05-01", "2026-05-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual(self.bookings(doc, payment), [("4000.00", "S", "1740", "1200")])

	def test_a_salary_accrual_needs_the_clearing_account(self):
		anna, ben = site_data.employee("Anna"), site_data.employee("Ben")
		accrual = self.payroll(
			"2026-06-30",
			[
				("4120", 10000, 0, ""),
				("4130", 2000, 0, ""),
				("1740", 0, 4000, anna),
				("1740", 0, 3000, ben),
				("1741", 0, 2500, ""),
				("1742", 0, 2500, ""),
			],
		)
		doc = self.build(self.handover("2026-06-01", "2026-06-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refusal,) = [row for row in self.findings(doc) if accrual.name in row["voucher"]]
		self.assertEqual(refusal["code"], "no_centre")
		self.assertTrue(refusal["way_out"])
		frappe.db.set_value(
			"Tax Adviser Settings", site_data.COMPANY, "clearing_account", site_data.account("1360")
		)
		doc = self.build(doc)
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual(
			self.bookings(doc, accrual),
			sorted(
				[
					("10000.00", "S", "4120", "1360"),
					("2000.00", "S", "4130", "1360"),
					("7000.00", "H", "1740", "1360"),
					("2500.00", "H", "1741", "1360"),
					("2500.00", "H", "1742", "1360"),
				]
			),
		)

	def test_a_payment_to_an_employee_goes_through_like_a_journal_entry(self):
		anna = site_data.employee("Anna")
		payment = frappe.get_doc(
			{
				"doctype": "Payment Entry",
				"payment_type": "Pay",
				"company": site_data.COMPANY,
				"posting_date": "2026-07-15",
				"party_type": "Employee",
				"party": anna,
				"paid_from": site_data.account("1200"),
				"paid_to": site_data.account("1740"),
				"paid_amount": 300,
				"received_amount": 300,
				"reference_no": "KB-VORSCHUSS-1",
				"reference_date": "2026-07-15",
			}
		).insert(ignore_permissions=True)
		payment.submit()
		doc = self.build(self.handover("2026-07-01", "2026-07-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual(self.bookings(doc, payment), [("300.00", "S", "1740", "1200")])

	def test_an_employee_on_the_payables_account_of_the_suppliers_is_refused(self):
		payables = frappe.db.get_value("Company", site_data.COMPANY, "default_payable_account")
		anna = site_data.employee("Anna")
		alone = self.payroll("2026-08-28", [(payables, 0, 500, anna), ("4120", 500, 0, "")])
		doc = self.build(self.handover("2026-08-01", "2026-08-31"))
		self.assertEqual(doc.build_status, "Refused")
		(refusal,) = [row for row in self.findings(doc) if alone.name in row["voucher"]]
		self.assertEqual(refusal["code"], "collective_account")
		self.assertTrue(refusal["way_out"])

	def test_an_employee_beside_a_supplier_on_one_payable_account_is_refused(self):
		ben = site_data.employee("Ben")
		mixed = self.payroll(
			"2026-09-28",
			[
				("1740", 0, 100, ("Supplier", site_data.SUPPLIER)),
				("1740", 0, 50, ben),
				("4930", 150, 0, ""),
			],
		)
		doc = self.build(self.handover("2026-09-01", "2026-09-30"))
		self.assertEqual(doc.build_status, "Refused")
		self.assertIn(
			"collective_account", [row["code"] for row in self.findings(doc) if mixed.name in row["voucher"]]
		)

	def test_a_cancelled_supplier_entry_on_the_wages_account_does_not_count_it_as_collective(self):
		mistake = self.payroll(
			"2026-09-02", [("1740", 0, 80, ("Supplier", site_data.SUPPLIER)), ("4930", 80, 0, "")]
		)
		mistake.reload()
		mistake.cancel()
		self.assertNotIn(site_data.account("1740"), reading.collective_accounts(site_data.COMPANY))
		anna = site_data.employee("Anna")
		payment = self.payroll("2026-10-28", [("1740", 900, 0, anna), ("1200", 0, 900, "")])
		doc = self.build(self.handover("2026-10-01", "2026-10-31"))
		self.assertEqual(doc.build_status, "Built", self.findings(doc))
		self.assertEqual(self.bookings(doc, payment), [("900.00", "S", "1740", "1200")])

	def test_an_open_supplier_balance_on_the_wages_account_counts_it_and_says_why(self):
		self.payroll("2026-11-02", [("1740", 0, 80, ("Supplier", site_data.SUPPLIER)), ("4930", 80, 0, "")])
		anna = site_data.employee("Anna")
		payment = self.payroll("2026-11-28", [("1740", 900, 0, anna), ("1200", 0, 900, "")])
		doc = self.build(self.handover("2026-11-01", "2026-11-30"))
		self.assertEqual(doc.build_status, "Refused")
		(refusal,) = [row for row in self.findings(doc) if payment.name in row["voucher"]]
		self.assertEqual(refusal["code"], "collective_account")
		self.assertIn("carries entries of customers or suppliers", refusal["detail"])

	def second_payables(self) -> str:
		name = frappe.db.get_value(
			"Account", {"account_name": "KB Verbindlichkeiten zweites Konto", "company": site_data.COMPANY}
		)
		if name:
			return name
		parent = frappe.db.get_value("Account", site_data.account("1740"), "parent_account")
		return (
			frappe.get_doc(
				{
					"doctype": "Account",
					"account_name": "KB Verbindlichkeiten zweites Konto",
					"account_number": "1610",
					"parent_account": parent,
					"company": site_data.COMPANY,
					"root_type": "Liability",
					"account_type": "Payable",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def test_a_payables_account_whose_invoices_are_all_paid_still_counts(self):
		payables = self.second_payables()
		invoice = site_data.purchase_invoice(
			"2026-03-03", [site_data._tax("1576", rate=19)], credit_to=payables
		)
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		payment = get_payment_entry("Purchase Invoice", invoice.name, bank_account=site_data.account("1200"))
		payment.update(
			{"reference_no": "KB-ZAHLUNG-7", "reference_date": "2026-03-10", "posting_date": "2026-03-10"}
		)
		payment.insert(ignore_permissions=True)
		payment.submit()
		self.assertIn(payables, reading.collective_accounts(site_data.COMPANY))

	def test_two_suppliers_with_offsetting_balances_still_count(self):
		payables = self.second_payables()
		frappe.db.set_value("Supplier", "Muster Ohne Nummer", "disabled", 0)
		self.payroll(
			"2026-03-12",
			[
				(payables, 0, 100, ("Supplier", site_data.SUPPLIER)),
				(payables, 100, 0, ("Supplier", "Muster Ohne Nummer")),
			],
		)
		self.assertIn(payables, reading.collective_accounts(site_data.COMPANY))
