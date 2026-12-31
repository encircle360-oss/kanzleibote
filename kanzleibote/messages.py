"""Every message of the server and every way out the desk shows, in English; translations/de.csv has the German.

The reasons the read side and the format package give for a refusal or a warning stay English: they are written for
the person who checks a hand-over, like the examples in the documentation. The desk shows each of them next to the
way out from this module, in the language of the desk."""

NO_SETTINGS = "Company {0} has no Tax Adviser Settings yet; create them first."
SETTINGS_ACCOUNT_OTHER_COMPANY = "Account {0} belongs to another company than {1}."
SETTINGS_ACCOUNT_WITHOUT_NUMBER = "Account {0} has no account number; give it one in the chart of accounts."
SETTINGS_ACCOUNT_IS_GROUP = "Account {0} is a group; choose an account that is booked on."
SETTINGS_COST_CENTRE_OTHER_COMPANY = "Cost centre {0} belongs to another company than {1}."
SETTINGS_COST_CENTRE_TWICE = "Cost centre {0} is mapped twice."
SETTINGS_ELSEWHERE_UNCONFIRMED = "{0}: confirm that another system delivers these documents to the document store, or choose another route."
SETTINGS_INVALID = "The Tax Adviser Settings of {0} are incomplete: {1}"

PERIOD_REVERSED = "The period ends before it starts."
PERIOD_OVERLAPS = "The period overlaps with hand-over {0} of the same company."
CORRECTS_MISSING = "A correction names the submitted regular hand-over it corrects."
CORRECTS_INVALID = "Hand-over {0} is no submitted regular hand-over of company {1}."
SUBMIT_WITH_BUTTON = (
	"Submit the hand-over with its button Submit, which stores the document ids and the files."
)
NOT_DRAFT = "Hand-over {0} is no draft."
NOT_BUILT = "Build hand-over {0} first; it can be submitted once the build went through."
NOT_SUBMITTED = "Hand-over {0} is not submitted; its files can be downloaded once it is."
ALREADY_QUEUED = "Hand-over {0} is being built already."
DELETE_REFUSED = "A cancelled hand-over stays as the record of what went out; it is not deleted."
NO_ROLE = "Only a Kanzleibote Manager or a Kanzleibote User can do this."
NO_MANAGER = "Only a Kanzleibote Manager can do this."
FILE_NOT_OF_HANDOVER = "This file does not belong to hand-over {0}."
FILE_NOT_FOR_DOWNLOAD = "This file is not delivered by download."
NO_ACCOUNTING_PERIOD_FOR = "An Accounting Period is offered for a submitted regular hand-over only."
ACCOUNTING_PERIOD_EXISTS = "Hand-over {0} has Accounting Period {1} already."
ACCOUNTING_PERIOD_CREATED = "Accounting Period {0} closes {1} to {2} for {3}."

UNINSTALL_REFUSED = (
	"This site holds {0} hand-overs. Removing Kanzleibote deletes them and their document ids; set "
	"kanzleibote_remove_handovers in the site configuration to remove it anyway."
)
CONNECTOR_NOT_SET = "the address or the token of the connector is not set in Kanzleibote Settings"
CONNECTOR_REFUSES = "connector: {0}"
CONNECTOR_UNREACHABLE = "connector: {0}; the files go to the connector once it answers"
CONNECTOR_URL_USERINFO = (
	"The address of the connector carries no user name or password; enter the token in its own field."
)
DELIVERY_GAVE_UP = "the sweep tried for two days and stopped; Deliver to the Connector tries again"
DELIVERY_NOT_AGAIN = "the connector reports the item as {0} now, so the file was not handed in again"
DELIVERY_NOT_ASKED = "the connector was not asked for the item's state ({0}), so the file was not handed in again; try again later"
DELIVERY_NO_RESULT = (
	"the connector names no result for this file after seven days and is not asked any more; check at the tax office "
	"whether the document arrived"
)
DELIVERY_FAILED = "Kanzleibote: the delivery of hand-over {0} stopped"
DELIVERY_QUEUED = "The files of hand-over {0} go to the connector in the background."
ID_CHANGE_REFUSED = (
	"Document id {0} keeps what it was issued for; only its state moves from Issued to Handed Over."
)
FILE_CHANGED = (
	"File {0} of hand-over {1} is missing or no longer the file that went out, so it is not downloaded. Ask the "
	"site's administrator to restore it from a backup."
)
VOUCHER_IN_HANDOVER = "{0} {1} is in the submitted hand-over {2}, which keeps it as part of what went out."
ACCESS_NOT_WEBSITE_USER = "{0} is no website user; the tax office gets access through website users only."
ACCESS_TWICE = "{0} has an access row for {1} already."
PORTAL_REFUSED = "This is not available to you."
PORTAL_SAVED = "Your settings are saved."
PORTAL_TITLE = "Hand-overs to the Tax Office"
PORTAL_MAIL_SUBJECT = "New hand-over of {0} for {1}"
PORTAL_MAIL_TEXT = (
	'<p>{0} has submitted its hand-over for {1}.</p><p><a href="{2}">Open the hand-overs</a></p>'
)
PORTAL_SET_BY = "Lock on import set by {0} through the tax office page."
PORTAL_TOO_MANY = "Too many downloads in a short time; try again in a minute."
PORTAL_MAIL_FAILED = "Kanzleibote: the mail about hand-over {0} could not be sent"
PORTAL_TEXTS = {
	"nothing": "No company has given you access to its hand-overs yet.",
	"no_handover": "No submitted hand-over yet.",
	"period": "Period",
	"download": "Download",
	"no_file": "Nothing to hand over in this period.",
	"batch_lock": "Lock the batch on import",
	"notify": "E-mail me when a new hand-over is submitted",
	"save": "Save",
}
ID_DELETE_REFUSED = "A document id is never deleted: the document store keeps it for good."
ID_RENAME_REFUSED = "A document id is never renamed: the document store knows it by its name."

BUILD_TITLE = "Building the hand-over"
SUBMIT_TITLE = "Submitting the hand-over"
STEP_READING = "Reading the vouchers of the period"
STEP_BUILDING = "Building and checking the files"
STEP_STORING = "Storing the result"
STEP_IDS = "Storing the document ids"
STEP_FILES = "Storing the files"

# The ways out the desk shows next to a refusal or a warning, by its code (findings.py).
WAY_OUT_NO_IMAGE = (
	"Attach the image to the voucher, or enter a reason in its row under Vouchers to release it without one; "
	"then build again."
)
WAY_OUT_REVERSAL_BY_HAND = (
	"Book the reversal at the tax office by hand, then enter a reason in the voucher's row under Vouchers to leave "
	"its entries out, and build again."
)
WAY_OUT_CANCELLED_AFTER_HANDOVER = (
	"Correction hand-overs are not built yet: book the reversal at the tax office by hand, then enter a reason in "
	"the voucher's row under Vouchers to leave its entries out, and build again."
)
WAY_OUT_CANCELLED_ACROSS_PERIODS = "Enter a reason in the voucher's row under Vouchers to leave out the voucher and its reversal, and build again."
WAY_OUT_IMMUTABLE_LEDGER = "Turn on Enable Immutable Ledger in Accounts Settings, then build again."
WAY_OUT_SCHEMA = "The server has not fetched the vendor's schema yet: run bench kanzleibote-fetch-schema on it, then build again."
WAY_OUT_IN_REGULAR = (
	"A later change goes out as a correction hand-over; leave the voucher to the hand-over it is in."
)
WAY_OUT_CHANGED = "Build again; the result of the last build is no longer current."
WAY_OUT_ID_AGAIN = "No file of the earlier attempt left the system; nothing needs to be checked."
WAY_OUT_SETTINGS = "Correct the Tax Adviser Settings of the company, then build again."
WAY_OUT_CONNECTOR = (
	"Check the address and token in Kanzleibote Settings and the companies and kinds the connector allows, or choose "
	"another route in the Tax Adviser Settings; then build again."
)
WAY_OUT_FAILED = "The Error Log of the site holds the details; build again once the cause is removed."
WAY_OUT_PARTY_NUMBER = "Rename the customer or supplier in ERPNext to its debtor or creditor number at the tax office, then build again."
WAY_OUT_ACCOUNT_NUMBER = (
	"Give the account its number of the tax office's chart in ERPNext's chart of accounts, then build again."
)
WAY_OUT_COST_CENTRE = (
	"Give the cost centre its KOST1 code under Cost Centres in the Tax Adviser Settings, then build again."
)
WAY_OUT_AUTOMATIC = "Have the tax office make these accounts accounts without automatic function, or set Rows on Automatic Accounts to Tax Key 40 in the Tax Adviser Settings, then build again."
WAY_OUT_UNBALANCED = "Correct the voucher in ERPNext (cancel and amend it) so that its ledger entries balance, then build again."
WAY_OUT_NO_CENTRE = "Choose a Clearing Account in the Tax Adviser Settings, or set Voucher Without Centre to In Order, then build again."
WAY_OUT_CURRENCY = "Only a company whose default currency is EUR is handed over."
WAY_OUT_UNSUPPORTED = "Cancel the voucher, or book it as a voucher type the app hands over (sales or purchase invoice, payment entry, journal entry), then build again."
WAY_OUT_VAT_ID = "Enter the customer's VAT id of another EU member state on the invoice, or book it on an account the settings do not list for intra-community supplies, then build again."
WAY_OUT_CORRECTION = "Book the change at the tax office by hand."
WAY_OUT_BUILD_AGAIN = "Build this hand-over again; the build leaves out what went out elsewhere."
WAY_OUT_FILE_NOT_FOUND = "The file of the voucher is missing on the server: attach it to the voucher again in ERPNext, then build again."
WAY_OUT_FILE_TYPE = (
	"Attach the document in a type the document store takes (PDF, for example) instead, then build again."
)
WAY_OUT_FILE_EMPTY = "The attached file is empty: attach the document again in ERPNext, then build again."
WAY_OUT_FILE_TOO_LARGE = "Attach the document as a smaller file of at most 20 MB (a scan at a lower resolution, for example), then build again."
WAY_OUT_NOT_A_PDF = (
	"The file is named .pdf but holds something else: attach the real PDF of the document, then build again."
)
WAY_OUT_TOO_MANY_FILES = "Attach fewer files to the voucher: join the pages into one PDF, then build again."
WAY_OUT_DATE_OUTSIDE = "A row of the voucher is dated outside the hand-over's period: check the voucher's posting date in ERPNext, then build again."
WAY_OUT_DUPLICATE_SOURCE = "Two vouchers of the hand-over name the same voucher of ERPNext: build again; if it stays, look at the two vouchers named."
WAY_OUT_STATE_MISSING = "The registry holds no document id of the voucher this one reverses or keeps: book it at the tax office by hand."
WAY_OUT_LEGACY_ENTRY = "The registry holds an older entry of the voucher with other files: compare them with the document the tax office has; the app offers no way to correct that entry."
WAY_OUT_FILES_SINCE_ID = "Restore the files the voucher went out with in ERPNext, then build again; a changed document reaches the tax office only as a correction, which is not built yet."
WAY_OUT_SCHEMA_INVALID = "Correct the field of the voucher the sentence names in ERPNext (its party name, number or text), then build again; when it names no voucher, put the sentence and the vouchers of the period into an issue at github.com/encircle360-oss/kanzleibote/issues."
WAY_OUT_OPENING_RELEASE = "An opening voucher belongs on the first day of the fiscal year. If this one is an opening voucher, enter a reason in its row under Vouchers to leave it out; otherwise remove its opening mark in ERPNext (cancel and amend it). Then build again."
NOTHING_TO_DOWNLOAD = "Hand-over {0} carries no file: there was nothing to hand over in its period."
WAY_OUT_COLLECTIVE = "Book wages, advances and other balances of parties that are no customers or suppliers on an account of their own, not on the receivables or payables account of customers and suppliers; then build again."
WAY_OUT_REFUSED = "Read the sentence: it names the voucher and the cause. Change the voucher or the chart of accounts in ERPNext, or the Tax Adviser Settings, then build again."

# Refusals of the app itself, in English like the reasons of the read side.
IN_REGULAR_HANDOVER = "{0}: is in the submitted regular hand-over {1}"
REVERSAL_IN_HANDOVER = (
	"{0}: its reversal is in the submitted hand-over {1} already; build this hand-over again"
)
LATE_IN_CLOSED_YEAR = (
	"late batch for period {0}: it belongs to fiscal year {1}, which a Period Closing Voucher has closed; check with "
	"the tax office before this hand-over goes out"
)
LATE_VOUCHERS = "late vouchers: {0} voucher(s) posted into periods already handed over go out in batches of their own for {1}"
CORRECTION_NOT_BUILT = (
	"correction hand-overs are not built yet: a change after a submitted regular hand-over is booked at the tax "
	"office by hand until they are"
)
CHANGED_SINCE_BUILD = "the vouchers, their files, the releases or the settings changed since the last build"
FILES_CHANGED = "{0}: its files changed since the last build"
BUILD_FAILED = "the build stopped with an error"
DELIVERED_ELSEWHERE = "delivered to the document store by another system"

# The group of the document ids on the tab Connections of a voucher.
CONNECTIONS_LABEL = "Tax Office"

# The labels of the table of findings on the form of a hand-over.
LEVEL_REFUSAL = "Refusal"
LEVEL_WARNING = "Warning"

TEXTS = (
	CONNECTOR_URL_USERINFO,
	NO_SETTINGS,
	SETTINGS_ACCOUNT_OTHER_COMPANY,
	SETTINGS_ACCOUNT_WITHOUT_NUMBER,
	SETTINGS_ACCOUNT_IS_GROUP,
	SETTINGS_COST_CENTRE_OTHER_COMPANY,
	SETTINGS_COST_CENTRE_TWICE,
	SETTINGS_ELSEWHERE_UNCONFIRMED,
	SETTINGS_INVALID,
	PERIOD_REVERSED,
	PERIOD_OVERLAPS,
	CORRECTS_MISSING,
	CORRECTS_INVALID,
	SUBMIT_WITH_BUTTON,
	NOT_DRAFT,
	NOT_BUILT,
	NOT_SUBMITTED,
	ALREADY_QUEUED,
	DELETE_REFUSED,
	NO_ROLE,
	NO_MANAGER,
	FILE_NOT_OF_HANDOVER,
	FILE_NOT_FOR_DOWNLOAD,
	NO_ACCOUNTING_PERIOD_FOR,
	ACCOUNTING_PERIOD_EXISTS,
	ACCOUNTING_PERIOD_CREATED,
	UNINSTALL_REFUSED,
	ACCESS_NOT_WEBSITE_USER,
	ACCESS_TWICE,
	PORTAL_REFUSED,
	PORTAL_SAVED,
	PORTAL_TITLE,
	PORTAL_MAIL_SUBJECT,
	PORTAL_MAIL_TEXT,
	PORTAL_MAIL_FAILED,
	PORTAL_TOO_MANY,
	PORTAL_SET_BY,
	*PORTAL_TEXTS.values(),
	DELIVERY_FAILED,
	DELIVERY_QUEUED,
	ID_CHANGE_REFUSED,
	FILE_CHANGED,
	VOUCHER_IN_HANDOVER,
	ID_DELETE_REFUSED,
	ID_RENAME_REFUSED,
	BUILD_TITLE,
	SUBMIT_TITLE,
	STEP_READING,
	STEP_BUILDING,
	STEP_STORING,
	STEP_IDS,
	STEP_FILES,
	WAY_OUT_NO_IMAGE,
	WAY_OUT_CANCELLED_AFTER_HANDOVER,
	WAY_OUT_REVERSAL_BY_HAND,
	WAY_OUT_CANCELLED_ACROSS_PERIODS,
	WAY_OUT_IMMUTABLE_LEDGER,
	WAY_OUT_SCHEMA,
	WAY_OUT_IN_REGULAR,
	WAY_OUT_CHANGED,
	WAY_OUT_ID_AGAIN,
	WAY_OUT_SETTINGS,
	WAY_OUT_FAILED,
	WAY_OUT_CONNECTOR,
	WAY_OUT_PARTY_NUMBER,
	WAY_OUT_ACCOUNT_NUMBER,
	WAY_OUT_COST_CENTRE,
	WAY_OUT_AUTOMATIC,
	WAY_OUT_UNBALANCED,
	WAY_OUT_NO_CENTRE,
	WAY_OUT_CURRENCY,
	WAY_OUT_UNSUPPORTED,
	WAY_OUT_VAT_ID,
	WAY_OUT_CORRECTION,
	WAY_OUT_BUILD_AGAIN,
	WAY_OUT_FILE_NOT_FOUND,
	WAY_OUT_FILE_TYPE,
	WAY_OUT_FILE_EMPTY,
	WAY_OUT_FILE_TOO_LARGE,
	WAY_OUT_NOT_A_PDF,
	WAY_OUT_TOO_MANY_FILES,
	WAY_OUT_DATE_OUTSIDE,
	WAY_OUT_DUPLICATE_SOURCE,
	WAY_OUT_STATE_MISSING,
	WAY_OUT_LEGACY_ENTRY,
	WAY_OUT_FILES_SINCE_ID,
	WAY_OUT_SCHEMA_INVALID,
	WAY_OUT_OPENING_RELEASE,
	NOTHING_TO_DOWNLOAD,
	WAY_OUT_COLLECTIVE,
	WAY_OUT_REFUSED,
	CONNECTIONS_LABEL,
	LEVEL_REFUSAL,
	LEVEL_WARNING,
)
