"""The menu of the module, read from the files without a bench: the sidebar links the workspace, every list and report
of the app and the lists of ERPNext a hand-over is read from, each with an icon the desk has; the workspace leads to
the same; the rail of ERPNext gets one entry for the sidebar; the block about the app stays at the bottom of the
workspace.

ERPNext shapes the sidebar of a module (erpnext/accounts/sidebar/accounts/accounts.json) as links with an icon of their
own, the workspace first. An icon is a symbol of the sprites the desk loads: those of Frappe and ERPNext, pinned in
desk_symbols.txt, and the app's own (app_include_icons in hooks.py). After its own lists the menu leads to the
documents of ERPNext a hand-over reads (READ)."""

import csv
import json
from collections import Counter
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree

from kanzleibote import about, hooks

APP = Path(__file__).resolve().parents[1]
MODULE = APP / "kanzleibote"
SIDEBAR = MODULE / "sidebar" / "kanzleibote" / "kanzleibote.json"
WORKSPACE = MODULE / "workspace" / "kanzleibote" / "kanzleibote.json"
DOCK = APP / "dock" / "kanzleibote" / "kanzleibote.json"
TRANSLATIONS = APP / "translations" / "de.csv"
DESK_SYMBOLS = Path(__file__).with_name("desk_symbols.txt")
ASSETS = "/assets/kanzleibote/"
SVG = "{http://www.w3.org/2000/svg}"
# The desk cuts a label after about 22 characters, in the sidebar as on a shortcut card.
LONGEST_LABEL = 20
WORKSPACE_ROLES = {
	"Accounts Manager",
	"Accounts User",
	"Auditor",
	"System Manager",
	"Kanzleibote Manager",
	"Kanzleibote User",
}
# The documents of ERPNext a hand-over is read from.
READ = {
	("DocType", "Sales Invoice"),
	("DocType", "Purchase Invoice"),
	("DocType", "Journal Entry"),
	("DocType", "Payment Entry"),
}


def read_json(path: Path) -> dict:
	return json.loads(path.read_text(encoding="utf-8"))


def translations() -> dict[str, str]:
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return {row[0]: row[1] for row in csv.reader(file) if len(row) == 2}


def lists() -> set[str]:
	"""The DocTypes of the module that are not child tables."""
	definitions = (read_json(path) for path in (MODULE / "doctype").glob("*/*.json"))
	return {definition["name"] for definition in definitions if not definition.get("istable")}


def app_reports() -> set[str]:
	return {read_json(path)["name"] for path in (MODULE / "report").glob("*/*.json")}


def offered() -> set[tuple[str, str]]:
	return {("DocType", name) for name in lists()} | {("Report", name) for name in app_reports()}


def desk_symbols() -> set[str]:
	pinned = {
		line
		for line in DESK_SYMBOLS.read_text(encoding="utf-8").splitlines()
		if line and not line.startswith("#")
	}
	own = {
		symbol.get("id")
		for url in hooks.app_include_icons
		for symbol in ElementTree.parse(APP / "public" / url.removeprefix(ASSETS))
		.getroot()
		.iter(f"{SVG}symbol")
	}
	return pinned | own


def symbol(icon: str) -> str:
	"""The symbol the desk draws for an icon (frappe.utils.icon in frappe/public/js/frappe/utils/utils.js)."""
	return icon if icon.startswith("es-") else f"icon-{icon}"


class SidebarMenuTest(TestCase):
	def setUp(self):
		self.sidebar = read_json(SIDEBAR)
		self.items = self.sidebar["items"]

	def links(self) -> set[tuple[str, str]]:
		return {(item["link_type"], item["link_to"]) for item in self.items if item["type"] == "Link"}

	def test_starts_with_the_workspace(self):
		self.assertEqual(
			(self.items[0]["link_type"], self.items[0]["link_to"]),
			("Workspace", read_json(WORKSPACE)["name"]),
		)

	def test_links_every_list_and_report_of_the_module_and_nothing_else(self):
		linked = self.links() - {("Workspace", read_json(WORKSPACE)["name"])}
		self.assertEqual(sorted(offered() - linked), [], "missing from the sidebar")
		self.assertEqual(sorted(linked - offered() - READ), [], "neither of the app nor extended by it")

	def test_the_lists_of_the_app_come_before_what_a_hand_over_reads(self):
		self.assertEqual(
			{
				("DocType", name)
				for name in (
					"Handover",
					"Tax Adviser Settings",
					"Document Store ID",
					"Kanzleibote Settings",
					"Tax Adviser Access",
				)
			},
			offered(),
		)
		order = [(item["link_type"], item["link_to"]) for item in self.items[1:]]
		self.assertEqual(set(order[: len(offered())]), offered())
		self.assertEqual(set(order[len(offered()) :]), READ)

	def test_names_each_entry_once_with_its_own_icon_the_desk_has(self):
		targets = Counter((item["link_type"], item["link_to"]) for item in self.items)
		self.assertEqual([target for target, count in targets.items() if count > 1], [])
		icons = Counter(item.get("icon") for item in self.items)
		self.assertEqual([icon for icon, count in icons.items() if count > 1], [])
		symbols = desk_symbols()
		self.assertEqual(
			[item["label"] for item in self.items if symbol(item.get("icon") or "") not in symbols], []
		)

	def test_belongs_to_the_module_of_the_app(self):
		self.assertEqual(
			{key: self.sidebar[key] for key in ("name", "module", "app", "standard", "header_icon")},
			{
				"name": "Kanzleibote",
				"module": "Kanzleibote",
				"app": "kanzleibote",
				"standard": 1,
				"header_icon": "kanzleibote-soft",
			},
		)

	def test_every_label_reads_short_in_german(self):
		german = translations() | {"Kanzleibote": "Kanzleibote"}
		labels = [item["label"] for item in self.items]
		self.assertEqual(sorted(label for label in labels if label not in german), [])
		self.assertEqual([german[label] for label in labels if len(german[label]) > LONGEST_LABEL], [])


class DockTest(TestCase):
	def test_the_rail_of_erpnext_gets_one_entry_for_the_sidebar_with_the_icon_of_the_app(self):
		dock = read_json(DOCK)
		self.assertEqual(
			{key: dock[key] for key in ("name", "app", "mount_on", "standard", "user")},
			{
				"name": "kanzleibote",
				"app": "kanzleibote",
				"mount_on": "erpnext",
				"standard": 1,
				"user": "",
			},
		)
		(entry,) = dock["items"]
		self.assertEqual((entry["link_type"], entry["link_to"]), ("Sidebar", read_json(SIDEBAR)["name"]))
		self.assertEqual(read_json(SIDEBAR)["header_icon"], entry["icon"])
		self.assertIn(symbol(entry["icon"]), desk_symbols())


class WorkspaceMenuTest(TestCase):
	def setUp(self):
		self.workspace = read_json(WORKSPACE)
		self.blocks = json.loads(self.workspace["content"])

	def card_links(self) -> list[dict]:
		return [link for link in self.workspace["links"] if link["type"] == "Link"]

	def test_leads_to_every_list_and_report_of_the_module(self):
		shortcuts = {(shortcut["type"], shortcut["link_to"]) for shortcut in self.workspace["shortcuts"]}
		cards = {(link["link_type"], link["link_to"]) for link in self.card_links()}
		self.assertEqual(sorted(offered() - shortcuts - cards), [])
		self.assertEqual(sorted((shortcuts | cards) - offered() - READ), [])

	def test_every_link_of_a_card_has_the_label_and_icon_of_the_sidebar(self):
		sidebar = {
			(item["link_type"], item["link_to"]): item
			for item in read_json(SIDEBAR)["items"]
			if item["type"] == "Link"
		}
		for link in self.card_links():
			with self.subTest(link=link["link_to"]):
				entry = sidebar[(link["link_type"], link["link_to"])]
				self.assertEqual((link["label"], link["icon"]), (entry["label"], entry["icon"]))

	def test_each_card_counts_its_links_and_is_shown(self):
		shown = {block["data"].get("card_name") for block in self.blocks if block["type"] == "card"}
		links = self.workspace["links"]
		for index, card in enumerate(links):
			if card["type"] != "Card Break":
				continue
			with self.subTest(card=card["label"]):
				self.assertIn(card["label"], shown)
				following = links[index + 1 : index + 1 + card["link_count"]]
				self.assertEqual([link["type"] for link in following], ["Link"] * card["link_count"])

	def test_shows_every_shortcut_it_defines(self):
		shown = [block["data"]["shortcut_name"] for block in self.blocks if block["type"] == "shortcut"]
		self.assertEqual(sorted(shown), sorted(shortcut["label"] for shortcut in self.workspace["shortcuts"]))

	def test_every_row_fills_the_twelve_columns_of_the_desk(self):
		width = 0
		for block in self.blocks:
			width += block["data"]["col"]
			self.assertLessEqual(width, 12)
			width %= 12
		self.assertEqual(width, 0)

	def test_is_a_public_workspace_of_the_module_with_an_icon_the_desk_has(self):
		self.assertEqual(
			{key: self.workspace[key] for key in ("name", "label", "title", "module", "public", "standard")},
			{
				"name": "Kanzleibote",
				"label": "Kanzleibote",
				"title": "Kanzleibote",
				"module": "Kanzleibote",
				"public": 1,
				"standard": 1,
			},
		)
		self.assertIn(symbol(self.workspace["icon"]), desk_symbols())
		self.assertEqual({row["role"] for row in self.workspace["roles"]}, WORKSPACE_ROLES)

	def test_the_block_about_the_app_stays_at_the_bottom(self):
		self.assertEqual(
			(self.blocks[-1]["type"], self.blocks[-1]["data"]["custom_block_name"]),
			("custom_block", about.BLOCK),
		)
		self.assertEqual(
			self.workspace["custom_blocks"], [{"custom_block_name": about.BLOCK, "label": about.BLOCK}]
		)

	def test_every_label_reads_in_german(self):
		labels = [shortcut["label"] for shortcut in self.workspace["shortcuts"]]
		labels += [link["label"] for link in self.workspace["links"]]
		self.assertEqual(sorted(set(labels) - translations().keys()), [])
