"""The files of the app without a bench: what hooks.py declares, that the app imports no other app of its family, and
that it reaches the format package only by its import name, so that it installs on a site with ERPNext alone; the
DocTypes of the data model with their permissions, and that the app keeps its document ids in the database alone."""

import ast
import json
import re
from pathlib import Path
from unittest import TestCase

from kanzleibote import __version__, hooks

APP = Path(__file__).resolve().parents[1]
# The apps of the family and the e-invoice app with its library: reached only through hooks and documented
# functions looked up at call time, never imported.
FOREIGN = {
	"automatisierungsbote",
	"bankbote",
	"briefbote",
	"erp_germany",
	"forderungsbote",
	"steuerbote",
	"versandbote",
	"eu_einvoice",
	"drafthorse",
}


def imported_roots(path: Path) -> set[str]:
	tree = ast.parse(path.read_text(encoding="utf-8"))
	roots = set()
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			roots |= {alias.name.split(".")[0] for alias in node.names}
		elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
			roots.add(node.module.split(".")[0])
	return roots


class HooksTest(TestCase):
	def test_the_app_needs_erpnext_alone(self):
		self.assertEqual(hooks.required_apps, ["frappe/erpnext"])

	def test_the_app_names_itself_and_its_licence(self):
		self.assertEqual(
			(hooks.app_name, hooks.app_title, hooks.app_publisher, hooks.app_license),
			("kanzleibote", "Kanzleibote", "encircle360 GmbH", "AGPL-3.0-or-later"),
		)

	def test_the_module_is_the_only_one(self):
		self.assertEqual((APP / "modules.txt").read_text(encoding="utf-8").split(), ["Kanzleibote"])

	def test_the_app_depends_on_the_format_package_of_this_repository_at_a_commit(self):
		import tomllib

		project = tomllib.loads((APP.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]
		(dependency,) = project["dependencies"]
		self.assertRegex(
			dependency,
			r"^kanzleibote-format\[schema\] @ git\+https://github\.com/encircle360-oss/kanzleibote@[0-9a-f]{40}#subdirectory=format$",
		)

	def test_the_version_is_a_release_or_the_next_development_version(self):
		self.assertRegex(__version__, r"^\d+\.\d+\.\d+(\.dev\d+)?$")


class ImportsTest(TestCase):
	def test_no_module_imports_another_app_of_the_family(self):
		found = {
			path.relative_to(APP).as_posix(): sorted(imported_roots(path) & FOREIGN)
			for path in APP.rglob("*.py")
			if "tests" not in path.relative_to(APP).parts
		}
		self.assertEqual({path: roots for path, roots in found.items() if roots}, {})

	def test_no_script_calls_a_method_of_another_app(self):
		method = re.compile(r"""["']({})\.""".format("|".join(sorted(FOREIGN))))
		found = [
			path.relative_to(APP).as_posix()
			for path in APP.rglob("*.js")
			if method.search(path.read_text(encoding="utf-8"))
		]
		self.assertEqual(found, [])


class TestPathsTest(TestCase):
	def test_every_test_module_without_frappe_runs_without_a_bench_and_none_with_it(self):
		"""pyproject.toml lists the modules pytest runs without a bench; a module that imports Frappe runs on a
		bench only."""
		import tomllib

		listed = set(
			tomllib.loads((APP.parent / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"][
				"ini_options"
			]["testpaths"]
		)
		tests = {
			path.relative_to(APP.parent).as_posix(): "frappe" in imported_roots(path)
			for path in (APP / "tests").glob("test_*.py")
		}
		self.assertEqual(
			sorted(name for name, frappe in tests.items() if not frappe and name not in listed), []
		)
		self.assertEqual(sorted(name for name, frappe in tests.items() if frappe and name in listed), [])
		self.assertEqual(sorted(listed - tests.keys()), [])


MODULE = APP / "kanzleibote"
MANAGER, USER, SYSTEM = "Kanzleibote Manager", "Kanzleibote User", "System Manager"
BREAKS = ("Section Break", "Column Break", "Tab Break", "HTML")


def definitions() -> dict[str, dict]:
	found = (json.loads(path.read_text(encoding="utf-8")) for path in (MODULE / "doctype").glob("*/*.json"))
	return {definition["name"]: definition for definition in found if definition.get("doctype") == "DocType"}


def fields(definition: dict) -> dict[str, dict]:
	return {field["fieldname"]: field for field in definition["fields"]}


def rights(definition: dict) -> dict[str, set[str]]:
	return {
		permission["role"]: {key for key, value in permission.items() if value == 1 and key != "permlevel"}
		for permission in definition["permissions"]
	}


class DataModelTest(TestCase):
	def test_the_doctypes_of_the_data_model_and_no_other(self):
		self.assertEqual(
			sorted(definitions()),
			[
				"Document Store ID",
				"Handover",
				"Handover File",
				"Handover Voucher",
				"Kanzleibote Settings",
				"Tax Adviser Access",
				"Tax Adviser Account",
				"Tax Adviser Account Pair",
				"Tax Adviser Cost Centre",
				"Tax Adviser Settings",
			],
		)
		children = {name for name, definition in definitions().items() if definition.get("istable")}
		self.assertEqual(
			children,
			{
				"Handover File",
				"Handover Voucher",
				"Tax Adviser Account",
				"Tax Adviser Account Pair",
				"Tax Adviser Cost Centre",
			},
		)

	def test_every_doctype_with_records_of_its_own_links_one_company(self):
		for name, definition in definitions().items():
			if definition.get("istable") or definition.get("issingle"):
				continue
			with self.subTest(doctype=name):
				company = fields(definition)["company"]
				self.assertEqual(
					(company["fieldtype"], company["options"], company["reqd"]), ("Link", "Company", 1)
				)
				self.assertFalse(company.get("ignore_user_permissions"))

	def test_the_roles_of_the_app(self):
		settings, handover, registry = (
			rights(definitions()[name]) for name in ("Tax Adviser Settings", "Handover", "Document Store ID")
		)
		self.assertEqual(settings[MANAGER], {"read", "write", "create", "report"})
		self.assertEqual(settings[USER], {"read", "report"})
		self.assertEqual(handover[MANAGER] & {"submit", "cancel", "amend"}, {"submit", "cancel", "amend"})
		self.assertEqual(
			handover[USER] & {"read", "write", "create", "submit", "cancel"},
			{"read", "write", "create", "submit"},
		)
		for role, granted in registry.items():
			with self.subTest(role=role):
				self.assertEqual(granted, {"read", "report"})

	def test_a_document_id_is_named_by_itself_kept_unique_and_never_made_by_hand(self):
		definition = definitions()["Document Store ID"]
		self.assertEqual(
			(definition["autoname"], definition["in_create"], definition["allow_rename"]), ("prompt", 1, 0)
		)
		key = fields(definition)["live_key"]
		self.assertEqual((key["unique"], key["hidden"], key["read_only"], key["no_copy"]), (1, 1, 1, 1))
		self.assertEqual(
			[
				name
				for name, field in fields(definition).items()
				if field["fieldtype"] not in BREAKS and not field.get("read_only")
			],
			[],
		)

	def test_after_submit_only_the_delivery_states_and_the_accounting_period_change(self):
		handover = definitions()["Handover"]
		self.assertEqual(handover["is_submittable"], 1)
		changeable = {
			(name, fieldname)
			for name in ("Handover", "Handover File", "Handover Voucher")
			for fieldname, field in fields(definitions()[name]).items()
			if field.get("allow_on_submit")
		}
		delivery = {"state", "checked_at", "connector_item_id", "mode", "idempotency_key", "reason", "code"}
		delivery |= {"attempt", "handed_in_at", "retry_count", "retry_since", "history"}
		self.assertEqual(
			changeable, {("Handover", "accounting_period")} | {("Handover File", field) for field in delivery}
		)

	def test_the_settings_link_what_erpnext_keeps(self):
		settings = fields(definitions()["Tax Adviser Settings"])
		for name in ("tax_accounts", "automatic_accounts", "intra_community_accounts"):
			self.assertEqual(
				(settings[name]["fieldtype"], settings[name]["options"]),
				("Table MultiSelect", "Tax Adviser Account"),
			)
		self.assertEqual(
			(settings["clearing_account"]["fieldtype"], settings["clearing_account"]["options"]),
			("Link", "Account"),
		)
		self.assertEqual(fields(definitions()["Tax Adviser Account"])["account"]["options"], "Account")
		self.assertEqual(
			fields(definitions()["Tax Adviser Cost Centre"])["cost_center"]["options"], "Cost Center"
		)
		pair = fields(definitions()["Tax Adviser Account Pair"])
		self.assertEqual(
			(pair["input_tax_account"]["options"], pair["output_tax_account"]["options"]),
			("Account", "Account"),
		)
		self.assertEqual(
			(settings["reverse_charge_pairs"]["fieldtype"], settings["reverse_charge_pairs"]["options"]),
			("Table", "Tax Adviser Account Pair"),
		)
		self.assertEqual(definitions()["Tax Adviser Settings"]["autoname"], "field:company")

	def test_the_app_makes_no_custom_field_and_shows_the_ids_on_the_vouchers_through_their_connections(self):
		self.assertNotIn("Custom Field", json.dumps(hooks.fixtures))
		self.assertFalse(list(APP.glob("**/custom_field*.json")))
		self.assertEqual(
			{doctype: events["on_trash"] for doctype, events in hooks.doc_events.items()},
			dict.fromkeys(
				("Journal Entry", "Payment Entry", "Purchase Invoice", "Sales Invoice"),
				"kanzleibote.guards.voucher_on_trash",
			),
		)
		self.assertEqual(
			sorted(hooks.override_doctype_dashboards),
			["Journal Entry", "Payment Entry", "Purchase Invoice", "Sales Invoice"],
		)

	def test_the_app_never_reads_or_writes_the_state_file_of_the_format_package(self):
		"""The registry in the database is the only source of the app's document ids."""
		state_file = re.compile(
			r"\b(load_file|save_file|default_state_path|state_dir|state_file_name|StateBusy)\b|document_ids\.locked"
		)
		found = [
			path.relative_to(APP).as_posix()
			for path in APP.rglob("*.py")
			if "tests" not in path.relative_to(APP).parts
			and state_file.search(path.read_text(encoding="utf-8"))
		]
		self.assertEqual(found, [])

	def test_the_connector_of_the_site_keeps_its_token_encrypted(self):
		settings = definitions()["Kanzleibote Settings"]
		self.assertEqual(settings["issingle"], 1)
		self.assertEqual(fields(settings)["connector_token"]["fieldtype"], "Password")
		self.assertEqual(set(rights(settings)), {SYSTEM})
		self.assertEqual(hooks.scheduler_events, {"cron": {"*/5 * * * *": ["kanzleibote.delivery.sweep"]}})

	def test_the_tax_office_has_no_permission_on_any_doctype_of_the_app(self):
		"""Its people are website users; what they see comes from portal.py alone."""
		for name, definition in definitions().items():
			with self.subTest(doctype=name):
				self.assertLessEqual(set(rights(definition)), {MANAGER, USER, SYSTEM})
		self.assertEqual(set(rights(definitions()["Tax Adviser Access"])), {MANAGER, SYSTEM})

	def test_the_page_of_the_tax_office_is_in_the_menu_of_its_role(self):
		self.assertEqual(
			hooks.portal_menu_items,
			[
				{
					"title": "Hand-overs to the Tax Office",
					"route": "/tax-office",
					"role": "Kanzleibote Portal User",
				}
			],
		)

	def test_install_migrate_and_removal(self):
		self.assertEqual(hooks.after_install, ["kanzleibote.install.after_install"])
		self.assertEqual(hooks.after_migrate, ["kanzleibote.install.after_migrate"])
		self.assertEqual(hooks.before_uninstall, ["kanzleibote.install.before_uninstall"])
		self.assertEqual(hooks.after_uninstall, ["kanzleibote.install.after_uninstall"])
