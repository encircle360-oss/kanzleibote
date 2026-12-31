"""The settings of one company for its hand-overs: every account and cost centre is a link to ERPNext's record, and
the numbers the read side takes are derived from those records (settings.from_record), so that nobody types an
account number a second time."""

import frappe
from frappe import _
from frappe.model.document import Document
from kanzleibote_format.errors import HandoverRefused

from kanzleibote import handover_rules, messages
from kanzleibote import settings as company_settings

ACCOUNT_TABLES = ("tax_accounts", "automatic_accounts", "intra_community_accounts")
ROUTED_KINDS = {
	"outgoing_invoices": "Outgoing Invoices",
	"incoming_invoices": "Incoming Invoices",
	"other_documents": "Other Documents",
}


class TaxAdviserSettings(Document):
	def validate(self):
		self.connector_company = f"{self.adviser_number}-{self.client_number}"
		self.check_accounts()
		self.check_cost_centres()
		for kind, label in ROUTED_KINDS.items():
			if self.get(f"route_{kind}") == handover_rules.ELSEWHERE and not self.get(
				f"{kind}_elsewhere_confirmed"
			):
				frappe.throw(_(messages.SETTINGS_ELSEWHERE_UNCONFIRMED).format(_(label)))
		try:
			company_settings.read(self.as_mapping("real"))
		except HandoverRefused as refused:
			frappe.throw(_(messages.SETTINGS_INVALID).format(self.company, "; ".join(refused.problems)))

	def linked_accounts(self) -> list[str]:
		names = [row.account for table in ACCOUNT_TABLES for row in self.get(table) or [] if row.account]
		for pair in self.reverse_charge_pairs or []:
			names += [account for account in (pair.input_tax_account, pair.output_tax_account) if account]
		return [*names, self.clearing_account] if self.clearing_account else names

	def check_accounts(self) -> None:
		names = self.linked_accounts()
		found = {
			row.name: row
			for row in frappe.get_all(
				"Account",
				filters={"name": ["in", names or [""]]},
				fields=["name", "company", "account_number", "is_group"],
			)
		}
		for name in names:
			account = found.get(name)
			if account is None:
				continue
			if account.company != self.company:
				frappe.throw(_(messages.SETTINGS_ACCOUNT_OTHER_COMPANY).format(name, self.company))
			if account.is_group:
				frappe.throw(_(messages.SETTINGS_ACCOUNT_IS_GROUP).format(name))
			if not account.account_number:
				frappe.throw(_(messages.SETTINGS_ACCOUNT_WITHOUT_NUMBER).format(name))

	def check_cost_centres(self) -> None:
		seen = set()
		names = [row.cost_center for row in self.cost_centres or []]
		companies = dict(
			frappe.get_all(
				"Cost Center",
				filters={"name": ["in", names or [""]]},
				fields=["name", "company"],
				as_list=True,
			)
		)
		for name in names:
			if name in seen:
				frappe.throw(_(messages.SETTINGS_COST_CENTRE_TWICE).format(name))
			seen.add(name)
			if companies.get(name, self.company) != self.company:
				frappe.throw(_(messages.SETTINGS_COST_CENTRE_OTHER_COMPANY).format(name, self.company))

	def as_mapping(self, purpose: str) -> dict:
		"""The settings as the read side takes them, the accounts by their numbers."""
		names = self.linked_accounts()
		numbers = dict(
			frappe.get_all(
				"Account",
				filters={"name": ["in", names or [""]]},
				fields=["name", "account_number"],
				as_list=True,
			)
		)

		def listed(table: str) -> list[str]:
			return [numbers.get(row.account) or "" for row in self.get(table) or []]

		return company_settings.from_record(
			{
				"adviser_number": self.adviser_number,
				"client_number": self.client_number,
				"account_length": self.account_length,
				"chart": self.chart,
				"store_version": self.store_version,
				"batch_lock": self.batch_lock,
				"document_state": self.document_state,
				"tax_accounts": listed("tax_accounts"),
				"automatic_accounts": listed("automatic_accounts"),
				"automatic_accounts_mode": self.automatic_accounts_mode,
				"clearing_account": numbers.get(self.clearing_account) or "" if self.clearing_account else "",
				"pairing_fallback": self.pairing_fallback,
				"reversals": self.reversals,
				"intra_community_accounts": listed("intra_community_accounts"),
				"cost_centers": {row.cost_center: row.code for row in self.cost_centres or []},
				"reverse_charge_pairs": {
					numbers.get(pair.input_tax_account) or "": numbers.get(pair.output_tax_account) or ""
					for pair in self.reverse_charge_pairs or []
				},
			},
			purpose,
		)

	def routes(self) -> dict[str, str]:
		return {field: self.get(field) for field in handover_rules.ROUTE_FIELDS.values()} | {
			field: self.get(field) for field in handover_rules.KIND_ROUTE_FIELDS.values()
		}


def for_company(company: str) -> TaxAdviserSettings:
	"""The settings of a company; a company without them is refused, never given another company's."""
	if not frappe.db.exists("Tax Adviser Settings", company):
		frappe.throw(_(messages.NO_SETTINGS).format(company))
	return frappe.get_doc("Tax Adviser Settings", company)
