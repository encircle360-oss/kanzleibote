"""The block Über Kanzleibote without a bench: what it names, in which language its links lead, and that it ends
with the version and the copyright."""

from unittest import TestCase

from kanzleibote import __version__, about


def identity(text: str) -> str:
	return text


class AboutTest(TestCase):
	def test_the_block_ends_with_the_version_and_the_copyright(self):
		markup = about.render(identity, version="1.2.3")
		self.assertTrue(markup.endswith("Kanzleibote 1.2.3 · © encircle360 GmbH</p></div></section>"))

	def test_the_block_shows_the_installed_version_by_default(self):
		self.assertIn(f"Kanzleibote {__version__} · ", about.render(identity))

	def test_the_block_links_source_documentation_issues_community_and_disclaimer(self):
		markup = about.render(identity)
		for label, url in about.links("en"):
			with self.subTest(label=label):
				self.assertIn(f'href="{url}"', markup)
				self.assertIn(f">{label}</a>", markup)
		self.assertIn('href="https://encircle360.com/?ref=kanzleibote"', markup)
		self.assertEqual(markup.count('target="_blank" rel="noopener noreferrer"'), len(about.LABELS) + 1)

	def test_the_documentation_follows_the_language_of_the_desk(self):
		self.assertEqual(about.documentation_language("de-AT"), "de")
		self.assertEqual(about.documentation_language("DE"), "de")
		self.assertEqual(about.documentation_language("fr"), "en")
		self.assertIn(("Documentation", f"{about.REPOSITORY}/blob/main/docs/de/index.md"), about.links("de"))
		self.assertIn(
			("Disclaimer", f"{about.REPOSITORY}/blob/main/README.de.md#haftungsausschluss"), about.links("de")
		)

	def test_every_text_is_translated_through_the_function_given(self):
		markup = about.render(lambda text: text.upper())
		for text in (about.LICENCE, about.DISCLAIMER, *about.LABELS):
			with self.subTest(text=text):
				self.assertIn(text.upper().replace("'", "&#x27;"), markup)

	def test_the_texts_are_escaped(self):
		markup = about.render(lambda text: "<b>" + text, version="<1>")
		self.assertNotIn("<b>", markup)
		self.assertIn("Kanzleibote &lt;1&gt;", markup)
