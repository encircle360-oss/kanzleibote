"""The files of the app without a bench: what hooks.py declares, that the app imports no other app of its family, and
that it reaches the format package only by its import name, so that it installs on a site with ERPNext alone."""

import ast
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
			r"^kanzleibote-format @ git\+https://github\.com/encircle360-oss/kanzleibote@[0-9a-f]{40}#subdirectory=format$",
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
