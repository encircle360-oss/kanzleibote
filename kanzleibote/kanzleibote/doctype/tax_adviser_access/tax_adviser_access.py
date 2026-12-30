"""The access of one website user of the tax office to one company on the pages for the tax office (portal.py).
Only website users take a row: a desk user would see far more than the hand-overs of the company."""

import frappe
from frappe import _
from frappe.model.document import Document

from kanzleibote import messages
from kanzleibote.portal import WEBSITE_USER, sync_role


class TaxAdviserAccess(Document):
	def validate(self):
		if frappe.db.get_value("User", self.user, "user_type") != WEBSITE_USER:
			frappe.throw(_(messages.ACCESS_NOT_WEBSITE_USER).format(self.user))
		other = frappe.db.get_value(
			"Tax Adviser Access",
			{"user": self.user, "company": self.company, "name": ["!=", self.name or ""]},
			"name",
		)
		if other:
			frappe.throw(_(messages.ACCESS_TWICE).format(self.user, self.company))

	def after_insert(self):
		sync_role(self.user)

	def after_delete(self):
		sync_role(self.user)
