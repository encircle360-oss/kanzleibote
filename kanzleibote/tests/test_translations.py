"""Every text of the app a user reads has its German row in translations/de.csv, and every row translates a text of
the app: the texts of the block Über Kanzleibote, the labels of the menu and every message of the server the desk shows
(TEXT_SOURCES). The app's own name reads the same in both languages. The reasons a hand-over is refused are written
for the person who checks the hand-over and are English, like the documentation's examples of them."""

import csv
import json
from pathlib import Path
from unittest import TestCase

from kanzleibote import about, requirements

APP = Path(__file__).resolve().parents[1]
TRANSLATIONS = APP / "translations" / "de.csv"
MENU = (*APP.glob("kanzleibote/sidebar/*/*.json"), *APP.glob("kanzleibote/workspace/*/*.json"))
TEXT_SOURCES: tuple[tuple[str, ...], ...] = (about.TEXTS, requirements.TEXTS)
NAME = "Kanzleibote"


def rows() -> list[list[str]]:
	with TRANSLATIONS.open(encoding="utf-8", newline="") as file:
		return list(csv.reader(file))


def german() -> dict[str, str]:
	return {row[0]: row[1] for row in rows() if len(row) == 2}


def menu_texts() -> set[str]:
	texts = set()
	for path in MENU:
		definition = json.loads(path.read_text(encoding="utf-8"))
		texts |= {item["label"] for item in definition.get("items", ())}
		texts |= {link["label"] for link in definition.get("links", ())}
		texts |= {shortcut["label"] for shortcut in definition.get("shortcuts", ())}
	return texts - {NAME}


def texts() -> set[str]:
	return menu_texts() | {text for source in TEXT_SOURCES for text in source}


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
