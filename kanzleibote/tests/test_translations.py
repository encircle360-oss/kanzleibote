"""Every text of the app a user reads has its German row in translations/de.csv, and every row translates a text of
the app: the texts of the block Über Kanzleibote, the labels of the menu, every message of the server the desk shows
(TEXT_SOURCES), the names, labels, descriptions and options of the DocTypes, with each label of a field also in the
context of its DocType, and the texts of the scripts of the desk. The app's own name reads the same in both languages.
The reasons a hand-over is refused are written for the person who checks the hand-over and are English, like the
documentation's examples of them; the desk shows each next to its way out, which is translated."""

import csv
import json
import re
from pathlib import Path
from unittest import TestCase

from kanzleibote import about, messages, requirements

APP = Path(__file__).resolve().parents[1]
TRANSLATIONS = APP / "translations" / "de.csv"
MENU = (*APP.glob("kanzleibote/sidebar/*/*.json"), *APP.glob("kanzleibote/workspace/*/*.json"))
DOCTYPES = APP / "kanzleibote" / "doctype"
TEXT_SOURCES: tuple[tuple[str, ...], ...] = (about.TEXTS, requirements.TEXTS, messages.TEXTS)
NAME = "Kanzleibote"
# A text the scripts of the desk translate: __("...") with a literal in double quotes.
SCRIPT_TEXT = re.compile(r'__\(\s*"((?:[^"\\]|\\.)*)"')


def definitions() -> list[dict]:
	found = (json.loads(path.read_text(encoding="utf-8")) for path in DOCTYPES.glob("*/*.json"))
	return [definition for definition in found if definition.get("doctype") == "DocType"]


def doctype_texts() -> set[str]:
	texts = set()
	for definition in definitions():
		texts |= {definition["name"], definition.get("description") or ""}
		for field in definition["fields"]:
			texts |= {field.get("label") or "", field.get("description") or ""}
			if field["fieldtype"] == "Select":
				texts |= set((field.get("options") or "").split("\n"))
	return texts - {""}


def field_labels() -> set[tuple[str, str]]:
	"""Each label of a field of the app's DocTypes with its DocType, the context the desk translates it in."""
	return {
		(field["label"], definition["name"])
		for definition in definitions()
		for field in definition["fields"]
		if field.get("label")
	}


def script_texts() -> set[str]:
	return {
		match.encode().decode("unicode_escape")
		for path in APP.rglob("*.js")
		for match in SCRIPT_TEXT.findall(path.read_text(encoding="utf-8"))
	}


def rows() -> list[list[str]]:
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return list(csv.reader(file))


def german() -> dict[str, str]:
	return {row[0]: row[1] for row in rows() if len(row) == 2}


def in_context() -> dict[tuple[str, str], str]:
	return {(row[0], row[2]): row[1] for row in rows() if len(row) == 3}


def menu_texts() -> set[str]:
	texts = set()
	for path in MENU:
		definition = json.loads(path.read_text(encoding="utf-8"))
		texts |= {item["label"] for item in definition.get("items", ())}
		texts |= {link["label"] for link in definition.get("links", ())}
		texts |= {shortcut["label"] for shortcut in definition.get("shortcuts", ())}
	return texts - {NAME}


def texts() -> set[str]:
	return (
		menu_texts() | {text for source in TEXT_SOURCES for text in source} | doctype_texts() | script_texts()
	)


class TranslationsTest(TestCase):
	def test_every_text_has_its_german_row(self):
		self.assertEqual(sorted(texts() - german().keys()), [])

	def test_every_row_translates_a_text_of_the_app(self):
		self.assertEqual(sorted(german().keys() - texts()), [])

	def test_every_row_has_a_source_and_a_translation_and_appears_once(self):
		found = rows()
		self.assertEqual([row for row in found if len(row) not in (2, 3) or not row[0] or not row[1]], [])
		sources = [tuple(row[:1] + row[2:3]) for row in found]
		self.assertEqual(len(sources), len(set(sources)))

	def test_the_name_of_the_app_is_not_translated(self):
		self.assertNotIn(NAME, german())

	def test_every_label_of_a_field_has_a_row_in_the_context_of_its_doctype(self):
		"""The desk translates the label of a field in the context of its DocType; a row there wins over a row without
		context of any other app installed beside this one."""
		self.assertEqual(sorted(field_labels() - in_context().keys()), [])
		self.assertEqual(sorted(in_context().keys() - field_labels()), [])

	def test_the_names_of_the_doctypes_in_german(self):
		self.assertEqual(
			[german()[name] for name in ("Tax Adviser Settings", "Handover", "Document Store ID")],
			["Einstellungen Steuerkanzlei", "Übergabe", "Belegkennung"],
		)

	def test_a_placeholder_survives_the_translation(self):
		for english, translated in german().items():
			with self.subTest(text=english):
				for placeholder in ("{0}", "{1}", "{2}", "{3}"):
					self.assertEqual(english.count(placeholder), translated.count(placeholder))
