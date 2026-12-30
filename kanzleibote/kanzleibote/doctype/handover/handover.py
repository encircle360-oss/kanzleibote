"""A hand-over of one company for one period. It is built in a background job (building.py) and submitted by its
button, which stores the document ids and then the files; after submit only the delivery states of its files and the
link to an Accounting Period change. A cancelled hand-over stays as the record of what went out."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from kanzleibote import handover_rules, messages, registry
from kanzleibote.kanzleibote.doctype.tax_adviser_settings.tax_adviser_settings import for_company
from kanzleibote.vouchers import period_label

NOT_BUILT = "Not Built"
QUEUED = "Queued"
REFUSED = "Refused"
BUILT = "Built"
# A change to one of these fields makes the last build stale.
BUILD_INPUTS = ("company", "date_from", "date_to", "purpose", "corrects")


class Handover(Document):
	def autoname(self):
		abbr = frappe.get_cached_value("Company", self.company, "abbr")
		period = period_label(getdate(self.date_from), getdate(self.date_to))
		taken = frappe.get_all("Handover", filters={"name": ["like", f"{abbr}-{period}%"]}, pluck="name")
		self.name = handover_rules.name(abbr, period, self.purpose, taken)

	def validate(self):
		if getdate(self.date_from) > getdate(self.date_to):
			frappe.throw(_(messages.PERIOD_REVERSED))
		self.period = period_label(getdate(self.date_from), getdate(self.date_to))
		for_company(self.company)
		self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		if self.purpose == registry.CORRECTION:
			self.check_corrects()
		else:
			self.corrects = None
		if self.purpose == registry.REGULAR and not self.flags.from_build_job:
			self.check_overlap()
		self.stamp_releases()
		if not (self.flags.from_build_job or self.flags.from_submit_job):
			self.outdate_build()

	def check_corrects(self) -> None:
		if not self.corrects:
			frappe.throw(_(messages.CORRECTS_MISSING))
		found = frappe.db.get_value(
			"Handover", self.corrects, ["company", "purpose", "docstatus"], as_dict=True
		)
		if not found or (found.company, found.purpose, found.docstatus) != (
			self.company,
			registry.REGULAR,
			1,
		):
			frappe.throw(_(messages.CORRECTS_INVALID).format(self.corrects, self.company))

	def check_overlap(self) -> None:
		"""One regular hand-over per company and day: a draft may not overlap another, and a submit only a
		submitted one."""
		other = frappe.db.get_value(
			"Handover",
			{
				"company": self.company,
				"purpose": registry.REGULAR,
				"docstatus": 1 if self.flags.from_submit_job else ["<", 2],
				"name": ["!=", self.name or ""],
				"date_from": ["<=", self.date_to],
				"date_to": [">=", self.date_from],
			},
			"name",
		)
		if other:
			frappe.throw(_(messages.PERIOD_OVERLAPS).format(other))

	def stamp_releases(self) -> None:
		"""Who released a voucher and when: set when its reason is entered or changed."""
		before = self.get_doc_before_save()
		reasons = {row.name: row.release_reason for row in (before.vouchers if before else [])}
		for row in self.vouchers:
			if not (row.release_reason or "").strip():
				row.release_reason = row.released_by = row.released_at = None
			elif reasons.get(row.name) != row.release_reason or not row.released_by:
				row.released_by = frappe.session.user
				row.released_at = now_datetime()

	def outdate_build(self) -> None:
		before = self.get_doc_before_save()
		if not before or self.build_status not in (BUILT, REFUSED):
			return

		def releases(document) -> list:
			return sorted(
				(row.voucher_type, row.voucher_no, row.release_reason or "") for row in document.vouchers
			)

		if any(self.has_value_changed(field) for field in BUILD_INPUTS) or releases(before) != releases(self):
			self.build_status = NOT_BUILT

	def before_submit(self):
		if not self.flags.from_submit_job:
			frappe.throw(_(messages.SUBMIT_WITH_BUTTON))

	def on_trash(self):
		if self.docstatus == 2:
			frappe.throw(_(messages.DELETE_REFUSED))
