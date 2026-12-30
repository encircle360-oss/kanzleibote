"""A document id of the vendor's document store. Its name is the id; the database keeps one live id per company,
voucher and purpose through the unique column live_key, which is NULL once the id is superseded. Nobody deletes or
renames an id: the document store keeps it for good, and a second document under it would never arrive."""

import frappe
from frappe import _
from frappe.model.document import Document

from kanzleibote import messages, registry

# What may change on an id once it exists: its state from Issued to Handed Over, and, only on the path that says so,
# to Superseded with the id that replaces it.
FIXED = ("company", "purpose", "voucher_type", "voucher_no", "content_hash", "issued_at", "issued_by")


class DocumentStoreID(Document):
	def validate(self):
		self.refuse_changes()
		expected = None
		if self.state != registry.SUPERSEDED:
			expected = registry.live_key(self.company, self.voucher_type, self.voucher_no, self.purpose)
		self.live_key = expected

	def refuse_changes(self) -> None:
		before = self.get_doc_before_save()
		if before is None:
			return
		if any(str(self.get(field) or "") != str(before.get(field) or "") for field in FIXED):
			frappe.throw(_(messages.ID_CHANGE_REFUSED).format(self.name))
		moves = {(before.state, self.state)}
		allowed = {(before.state, before.state), (registry.ISSUED, registry.HANDED_OVER)}
		if self.flags.supersede:
			allowed |= {(registry.ISSUED, registry.SUPERSEDED), (registry.HANDED_OVER, registry.SUPERSEDED)}
		elif self.superseded_by != before.superseded_by:
			frappe.throw(_(messages.ID_CHANGE_REFUSED).format(self.name))
		if not moves <= allowed:
			frappe.throw(_(messages.ID_CHANGE_REFUSED).format(self.name))

	def on_trash(self):
		frappe.throw(_(messages.ID_DELETE_REFUSED), frappe.PermissionError)

	def before_rename(self, old, new, merge=False):
		frappe.throw(_(messages.ID_RENAME_REFUSED), frappe.PermissionError)
