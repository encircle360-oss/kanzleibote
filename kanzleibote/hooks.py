app_name = "kanzleibote"
app_title = "Kanzleibote"
app_publisher = "encircle360 GmbH"
app_description = (
	"Hands a company's bookkeeping from ERPNext 16 to its tax office: a booking batch per period and the document "
	"images, each booking linked to its image"
)
app_email = "oss@encircle360.com"
app_license = "AGPL-3.0-or-later"

required_apps = ["frappe/erpnext"]

# The icon of the module on the rail of ERPNext (dock/kanzleibote) and in the header of its sidebar.
app_include_icons = ["/assets/kanzleibote/icons/module-icons.svg"]

# The block Über Kanzleibote at the bottom of the workspace is a Custom HTML Block, which has no module; bench migrate
# imports it anew each time, and removing the app removes it (install.after_uninstall).
fixtures = [{"dt": "Custom HTML Block", "filters": [["name", "=", "Über Kanzleibote"]]}]

# Install and migrate are refused on a Frappe or ERPNext older than the app needs (requirements.py); they make the two
# roles and fetch the vendor's schema; removing the app takes away what it made (install.py). The app makes no custom
# field.
before_install = ["kanzleibote.install.before_install"]
before_migrate = ["kanzleibote.install.before_migrate"]
after_install = ["kanzleibote.install.after_install"]
after_migrate = ["kanzleibote.install.after_migrate"]
before_uninstall = ["kanzleibote.install.before_uninstall"]
after_uninstall = ["kanzleibote.install.after_uninstall"]

# The sweep hands in the files the connector has not got yet and fetches the states that may still change.
scheduler_events = {"cron": {"*/5 * * * *": ["kanzleibote.delivery.sweep"]}}

# The page of the tax office in the portal menu of its website users.
portal_menu_items = [
	{"title": "Hand-overs to the Tax Office", "route": "/tax-office", "role": "Kanzleibote Portal User"}
]

# A voucher that a submitted hand-over names is never deleted (guards.py).
doc_events = {
	doctype: {"on_trash": "kanzleibote.guards.voucher_on_trash"}
	for doctype in ("Sales Invoice", "Purchase Invoice", "Journal Entry", "Payment Entry")
}

# The document ids of a voucher on the tab Connections of its form, without a field on the voucher (connections.py).
override_doctype_dashboards = {
	"Sales Invoice": ["kanzleibote.connections.sales_invoice"],
	"Purchase Invoice": ["kanzleibote.connections.purchase_invoice"],
	"Journal Entry": ["kanzleibote.connections.journal_entry"],
	"Payment Entry": ["kanzleibote.connections.payment_entry"],
}
