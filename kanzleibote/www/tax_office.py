"""The page of the tax office: the submitted hand-overs of the companies its enabled access rows name, per company
and period, with every file to download and the preferences the rows allow (portal.py)."""

import frappe
from frappe import _

from kanzleibote import messages, portal

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + portal.PAGE
		raise frappe.Redirect
	context.no_cache = 1
	context.show_sidebar = False
	context.title = _(messages.PORTAL_TITLE)
	context.companies = portal.companies()
	context.texts = {key: _(text) for key, text in messages.PORTAL_TEXTS.items()}
	return context
