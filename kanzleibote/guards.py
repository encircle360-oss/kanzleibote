"""A voucher that a submitted hand-over names stays: the hand-over keeps it by its name, also a cancelled voucher whose
cancellation was settled at the tax office, and its record would otherwise point at nothing."""

import frappe
from frappe import _

from kanzleibote import messages


def voucher_on_trash(doc, method=None):
	row = frappe.qb.DocType("Handover Voucher")
	handover = frappe.qb.DocType("Handover")
	found = (
		frappe.qb.from_(row)
		.join(handover)
		.on(row.parent == handover.name)
		.select(handover.name)
		.where(
			(row.parenttype == "Handover")
			& (row.voucher_type == doc.doctype)
			& (row.voucher_no == doc.name)
			& (handover.docstatus == 1)
		)
		.limit(1)
		.run(pluck=True)
	)
	if found:
		frappe.throw(_(messages.VOUCHER_IN_HANDOVER).format(_(doc.doctype), doc.name, found[0]))
