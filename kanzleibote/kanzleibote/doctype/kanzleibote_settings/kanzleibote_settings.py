"""The connector of the site. One token serves every company the connector allows, so it goes only to the address
it was given for: a new address clears it, an address carries no user name or password, and only a System Manager reads or changes this record."""

from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.model.document import Document

from kanzleibote import messages


class KanzleiboteSettings(Document):
	def validate(self):
		if "@" in urlsplit(self.connector_url or "").netloc:
			frappe.throw(_(messages.CONNECTOR_URL_USERINFO))
		before = self.get_doc_before_save()
		if (
			before
			and (before.connector_url or "") != (self.connector_url or "")
			and (not self.connector_token or self.is_dummy_password(self.connector_token))
		):
			self.connector_token = ""
