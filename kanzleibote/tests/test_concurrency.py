"""Two workers at once on a real ERPNext site, each with a connection of its own: two submits of the same company that
would hand over the same voucher, and two inserts of a live id for the same voucher. Each time one wins and the
database holds one live id for the voucher.

The workers need committed data, so this module books a journal entry with an image of its own, commits it, and
deletes everything the workers wrote when a test ends; the vendor's schema is not required, as in test_handover."""

import threading
from unittest import mock

import frappe
from frappe.tests import IntegrationTestCase

from kanzleibote import building, registry
from kanzleibote.tests import site_data
from kanzleibote.tests.site_data import account

DAY = "2026-12-15"
HANDOVER_TABLES = ("Handover Voucher", "Handover File")


def setUpModule():
	site_data.make()


def in_two_workers(step) -> list:
	"""Runs step(index) in two threads that start together, each with a connection of its own, and returns what each
	returned or raised."""
	site, sites_path = frappe.local.site, frappe.local.sites_path
	barrier = threading.Barrier(2)
	results: list = [None, None]

	def work(index: int) -> None:
		frappe.init(site=site, sites_path=sites_path)
		frappe.connect()
		frappe.set_user("Administrator")
		try:
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- nothing is written yet
			barrier.wait()
			results[index] = step(index)
			frappe.db.commit()  # nosemgrep: frappe-manual-commit -- a worker of its own, as a job is
		except Exception as error:
			frappe.db.rollback()
			results[index] = error
		finally:
			frappe.destroy()

	threads = [threading.Thread(target=work, args=(index,)) for index in range(2)]
	for thread in threads:
		thread.start()
	for thread in threads:
		thread.join()
	return results


class ConcurrencyTest(IntegrationTestCase):
	def setUp(self):
		patcher = mock.patch.object(building, "schema_required", return_value=False)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.ledger = frappe.db.get_single_value("Accounts Settings", "enable_immutable_ledger")
		frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", 1)
		self.entry = site_data.journal_entry(DAY, [(account("4970"), 12.5, 0), (account("1200"), 0, 12.5)])
		site_data.attach(self.entry, "kontoauszug.pdf")
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own
		self.addCleanup(self.remove_everything)

	def remove_everything(self) -> None:
		frappe.db.rollback()
		handovers = frappe.get_all("Handover", filters={"date_from": DAY}, pluck="name")
		for table in HANDOVER_TABLES:
			frappe.db.delete(table, {"parent": ("in", handovers or [""])})
		frappe.db.delete(
			"File", {"attached_to_doctype": "Handover", "attached_to_name": ("in", handovers or [""])}
		)
		frappe.db.delete("Handover", {"name": ("in", handovers or [""])})
		frappe.db.delete("Document Store ID", {"voucher_no": self.entry.name})
		for doctype in ("Handover", "Document Store ID", "Journal Entry"):
			frappe.db.delete(
				"Version", {"ref_doctype": doctype, "docname": ("in", [*handovers, self.entry.name])}
			)
		frappe.db.delete(
			"File", {"attached_to_doctype": "Journal Entry", "attached_to_name": self.entry.name}
		)
		frappe.db.delete("GL Entry", {"voucher_no": self.entry.name})
		frappe.db.delete("Journal Entry Account", {"parent": self.entry.name})
		frappe.db.delete("Journal Entry", self.entry.name)
		frappe.db.set_single_value("Accounts Settings", "enable_immutable_ledger", self.ledger)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- removes what the workers committed

	def built_draft(self, **flags) -> str:
		doc = frappe.get_doc(
			{"doctype": "Handover", "company": site_data.COMPANY, "date_from": DAY, "date_to": DAY}
		)
		doc.flags.update(flags)
		doc.insert(ignore_permissions=True)
		return doc.name

	def test_two_submits_of_one_company_hand_a_voucher_over_once(self):
		"""Two regular drafts of the same period, as two people could make them at the same moment before either
		check of the other's period sees it: both submit at once, one wins, and the voucher has one live id."""
		first = self.built_draft()
		building.build(first, site_data.COMPANY)
		built = frappe.get_doc("Handover", first)
		self.assertEqual(built.build_status, "Built", built.findings)
		second = self.built_draft(ignore_validate=True)
		copy = frappe.get_doc("Handover", second)
		for field in ("build_status", "input_json", "file_records", "fingerprint", "findings", "period"):
			copy.set(field, built.get(field))
		copy.set("vouchers", [row.as_dict() | {"name": None, "parent": None} for row in built.vouchers])
		copy.flags.ignore_validate = True
		copy.save(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: frappe-manual-commit -- the workers read in connections of their own

		results = in_two_workers(lambda index: building.run_submit((first, second)[index], site_data.COMPANY))
		self.assertFalse(
			[result for result in results if result and not isinstance(result, frappe.ValidationError)],
			results,
		)
		submitted = frappe.get_all("Handover", filters={"date_from": DAY, "docstatus": 1}, pluck="name")
		self.assertEqual(len(submitted), 1, results)
		live = frappe.get_all(
			"Document Store ID",
			filters={"voucher_no": self.entry.name, "live_key": ["is", "set"]},
			fields=["name", "state"],
		)
		self.assertEqual(len(live), 1)
		self.assertEqual(live[0].state, registry.HANDED_OVER)

	def test_two_inserts_of_a_live_id_for_one_voucher(self):
		def insert(index: int) -> str:
			name = ("77777777-7777-4777-8777-777777777777", "88888888-8888-4888-8888-888888888888")[index]
			return (
				frappe.get_doc(
					{
						"doctype": "Document Store ID",
						"company": site_data.COMPANY,
						"purpose": registry.REGULAR,
						"state": registry.ISSUED,
						"voucher_type": "Journal Entry",
						"voucher_no": self.entry.name,
						"content_hash": "aa",
					}
				)
				.insert(ignore_permissions=True, set_name=name)
				.name
			)

		results = in_two_workers(insert)
		self.assertEqual(len([result for result in results if isinstance(result, str)]), 1, results)
		self.assertEqual(
			len([result for result in results if isinstance(result, frappe.ValidationError)]), 1, results
		)
		self.assertEqual(
			frappe.db.count("Document Store ID", {"voucher_no": self.entry.name, "live_key": ["is", "set"]}),
			1,
		)
