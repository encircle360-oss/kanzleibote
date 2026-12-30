"""A document id of the vendor's document store. Its name is the id; the database keeps one live id per company,
voucher and purpose through the unique column live_key, which is NULL once the id is superseded. Nobody deletes or
renames an id: the document store keeps it for good, and a second document under it would never arrive."""

import frappe
from frappe import _
from frappe.model.document import Document

from kanzleibote import messages, registry


class DocumentStoreID(Document):
	def validate(self):
		expected = None
		if self.state != registry.SUPERSEDED:
			expected = registry.live_key(self.company, self.voucher_type, self.voucher_no, self.purpose)
		self.live_key = expected

	def on_trash(self):
		frappe.throw(_(messages.ID_DELETE_REFUSED), frappe.PermissionError)

	def before_rename(self, old, new, merge=False):
		frappe.throw(_(messages.ID_RENAME_REFUSED), frappe.PermissionError)
