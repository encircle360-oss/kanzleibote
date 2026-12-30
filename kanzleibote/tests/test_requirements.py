"""The ERPNext version Kanzleibote needs, without Frappe: the minimum the app checks at install and migrate is the
one pyproject.toml declares for bench and the README names."""

from pathlib import Path
from unittest import TestCase

from kanzleibote import requirements

ROOT = Path(__file__).resolve().parents[2]


class MinimumTest(TestCase):
	def test_an_older_erpnext_is_refused_and_the_minimum_or_newer_is_not(self):
		for version, found in (
			("16.51.0", requirements.OLD),
			("16.51.9", requirements.OLD),
			("16.52.0", None),
			("16.53.0", None),
			("16.52.0-dev", None),
			("17.0.0", None),
			("16.x.x-develop", None),
			("17.x.x-develop", None),
			("15.x.x-develop", requirements.OLD),
			("16.51.0.dev0", requirements.OLD),
			("16.51.0rc1", requirements.OLD),
			("v16.51.0", requirements.OLD),
			("v16.52.0", None),
			("16.52.0rc1", None),
			("develop", requirements.UNREADABLE),
			("", requirements.UNREADABLE),
		):
			with self.subTest(version=version):
				self.assertEqual(requirements.problem(version), found)

	def test_an_older_frappe_is_refused(self):
		self.assertEqual(requirements.problem("16.51.0", requirements.MINIMUM_FRAPPE), requirements.OLD)
		self.assertIsNone(requirements.problem("16.52.0", requirements.MINIMUM_FRAPPE))
		self.assertIn("develop", requirements.UNREADABLE_TEXT.format("Frappe", "develop", "16.52.0"))

	def test_the_refusal_names_the_minimum_and_the_version_found(self):
		text = requirements.TOO_OLD.format(requirements.MINIMUM_ERPNEXT, "16.51.0")
		self.assertIn("16.52.0", text)
		self.assertIn("16.51.0", text)

	def test_pyproject_and_the_readmes_declare_the_same_minimum(self):
		pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
		self.assertIn(f'erpnext = ">={requirements.MINIMUM_ERPNEXT},<17.0.0"', pyproject)
		self.assertIn(f'frappe = ">={requirements.MINIMUM_FRAPPE},<17.0.0"', pyproject)
		for readme in ("README.md", "README.de.md"):
			with self.subTest(readme=readme):
				self.assertIn("16.52.0", (ROOT / readme).read_text(encoding="utf-8"))

	def test_ci_runs_against_the_minimum_and_the_current_version(self):
		workflow = (ROOT / ".github" / "workflows" / "app.yml").read_text(encoding="utf-8")
		self.assertIn(f"v{requirements.MINIMUM_ERPNEXT}", workflow)
		self.assertIn(f"v{requirements.MINIMUM_FRAPPE}", workflow)
		self.assertIn("version-16", workflow)
