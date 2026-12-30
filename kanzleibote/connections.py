"""The document ids of a voucher on the tab Connections of its form, through the dashboard of the voucher's type: the
registry is the only place an id is kept, and no field is added to a voucher."""

from frappe import _

from kanzleibote import messages

REGISTRY = "Document Store ID"
FIELD = "voucher_no"
TYPE_FIELD = "voucher_type"


def extend(data, doctype: str):
	data.setdefault("non_standard_fieldnames", {})[REGISTRY] = FIELD
	data.setdefault("dynamic_links", {})[FIELD] = [doctype, TYPE_FIELD]
	data.setdefault("transactions", []).append({"label": _(messages.CONNECTIONS_LABEL), "items": [REGISTRY]})
	return data


def sales_invoice(data):
	return extend(data, "Sales Invoice")


def purchase_invoice(data):
	return extend(data, "Purchase Invoice")


def journal_entry(data):
	return extend(data, "Journal Entry")


def payment_entry(data):
	return extend(data, "Payment Entry")
