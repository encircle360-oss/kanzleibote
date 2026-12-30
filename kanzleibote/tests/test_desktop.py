"""The desktop in desktop/ and the examples in deploy/: what the status writer publishes for the connector, and the
rules the files of the repository must keep (docs/en/desktop.md, docs/en/deployment.md)."""

import importlib.util
import json
import os
import re
import tempfile
from pathlib import Path
from unittest import TestCase

import yaml

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"
DEPLOY = ROOT / "deploy"
COMPOSE = DEPLOY / "compose" / "compose.yaml"
KUBERNETES = DEPLOY / "kubernetes"


def load_status_writer():
	spec = importlib.util.spec_from_file_location(
		"write_status", DESKTOP / "rootfs/opt/desktop/write-status.py"
	)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


# Two entries of Wine's credential store as user.reg keeps them, with invented values. 0x01dd8c76db0bdc00 is a
# Windows file time in 100 ns steps since 1601.
USER_REG = """WINE REGISTRY Version 2
;; All keys relative to \\\\User\\\\S-1-5-21-0-0-0-1000

[Software\\\\Wine\\\\Credential Manager\\\\Generic: example-access] 1767225600
#time=1dd8c76db0bdc00
"Password"=hex:73,65,63,72,65,74,2d,76,61,6c,75,65
"UserName"="invented-user"

[Software\\\\Wine\\\\Credential Manager\\\\Generic: example-refresh] 1767225600
"Password"=hex:73,65,63,72,65,74,2d,76,61,6c,75,65

[Software\\\\Wine\\\\Fonts] 1767225600
#time=1dd5a2f3c4b9000
"LogPixels"=dword:00000060
"""


class StatusWriterTest(TestCase):
	def setUp(self):
		self.writer = load_status_writer()
		self.folder = Path(tempfile.mkdtemp())

	def test_the_session_names_count_and_time_of_the_credential_entries_and_never_a_value(self):
		user_reg = self.folder / "user.reg"
		user_reg.write_text(USER_REG, encoding="latin-1")
		session = self.writer.session(user_reg)
		self.assertEqual(session["credentialEntries"], 2)
		self.assertEqual(session["credentialWrittenAt"], "2026-12-15T09:30:00Z")
		published = json.dumps(session)
		for value in ("invented-user", "73,65", "secret", "example-access", "example-refresh"):
			self.assertNotIn(value, published)

	def test_without_a_registry_file_there_is_no_credential_entry(self):
		session = self.writer.session(self.folder / "missing.reg")
		self.assertEqual(session["credentialEntries"], 0)
		self.assertIsNone(session["credentialWrittenAt"])
		self.assertTrue(session["updatedAt"].endswith("Z"))

	def test_the_newest_log_files_of_the_program_are_copied_and_older_copies_removed(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		source.mkdir()
		for number in range(7):
			log = source / f"program-{number}.log"
			log.write_text(f"line {number}\n", encoding="utf-8")
			os.utime(log, (1_700_000_000 + number, 1_700_000_000 + number))
		(source / "notes.txt").write_text("not a log\n", encoding="utf-8")
		target.mkdir(parents=True)
		(target / "program-old.log").write_text("gone\n", encoding="utf-8")
		self.writer.copy_logs(source, target)
		self.assertEqual(
			sorted(path.name for path in target.iterdir()),
			[f"program-{number}.log" for number in range(2, 7)],
		)
		self.assertEqual((target / "program-6.log").read_text(encoding="utf-8"), "line 6\n")

	def test_the_status_is_readable_for_the_group_only(self):
		"""The connector runs under its own user id in the desktop's group: it reads the status through the group,
		and no other user reads it at all."""
		status, source = self.folder / "status", self.folder / "LOG"
		status.mkdir()
		source.mkdir()
		(source / "program.log").write_text("line\n", encoding="utf-8")
		self.writer.write(status / "session.json", self.writer.session(self.folder / "missing.reg"))
		self.writer.copy_logs(source, status / "log")
		self.assertEqual((status / "session.json").stat().st_mode & 0o7777, 0o640)
		self.assertEqual((status / "log").stat().st_mode & 0o7777, 0o2750)
		self.assertEqual((status / "log" / "program.log").stat().st_mode & 0o7777, 0o640)

	def test_a_missing_log_folder_leaves_an_empty_copy(self):
		target = self.folder / "status" / "log"
		self.writer.copy_logs(self.folder / "LOG", target)
		self.assertEqual(list(target.iterdir()), [])


def repository_files():
	for folder in (DESKTOP, DEPLOY):
		yield from (path for path in folder.rglob("*") if path.is_file() and "__pycache__" not in path.parts)


def kubernetes_documents():
	documents = []
	for path in sorted(KUBERNETES.glob("*.yaml")):
		documents.extend(
			document for document in yaml.safe_load_all(path.read_text(encoding="utf-8")) if document
		)
	return documents


class RepositoryRulesTest(TestCase):
	def test_no_file_of_a_vendor_is_committed(self):
		names = [path.name for path in repository_files()]
		self.assertTrue(names)
		for name in names:
			with self.subTest(file=name):
				self.assertNotRegex(name.lower(), r"\.(exe|msi|dll|xsd|zip|cab)$")

	def test_nothing_drives_a_window(self):
		for path in repository_files():
			text = path.read_text(encoding="utf-8").lower()
			for tool in ("xdotool", "wmctrl", "autoit", "pyautogui", "ydotool", "xte "):
				with self.subTest(file=path.relative_to(ROOT).as_posix(), tool=tool):
					self.assertNotIn(tool, text)

	def test_the_terms_are_accepted_only_by_an_explicit_switch(self):
		entrypoint = (DESKTOP / "rootfs/usr/local/bin/desktop-entrypoint").read_text(encoding="utf-8")
		self.assertIn('"${DESKTOP_ACCEPT_VENDOR_TERMS:-}" != "yes"', entrypoint)
		self.assertIn("https://go.datev.de/agb", entrypoint)
		compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
		self.assertEqual(
			compose["services"]["desktop"]["environment"]["DESKTOP_ACCEPT_VENDOR_TERMS"],
			"${DESKTOP_ACCEPT_VENDOR_TERMS:-no}",
		)

	def test_the_desktop_shares_the_documents_with_its_group_and_keeps_the_prefix_to_itself(self):
		entrypoint = (DESKTOP / "rootfs/usr/local/bin/desktop-entrypoint").read_text(encoding="utf-8")
		self.assertIn('chmod 700 "$WINEPREFIX"', entrypoint)
		self.assertIn("-exec chmod 2770 {} +", entrypoint)
		self.assertIn("umask 007\nexec supervisord", entrypoint)

	def test_the_example_environment_holds_no_value(self):
		for line in (DEPLOY / "compose" / ".env.example").read_text(encoding="utf-8").splitlines():
			if line and not line.startswith("#"):
				with self.subTest(line=line):
					self.assertRegex(line, r"^[A-Z_]+=$")

	def test_the_connector_in_compose_never_sees_the_wine_volume_and_runs_hardened(self):
		services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
		connector, desktop = services["connector"], services["desktop"]
		self.assertIn("kanzleibote-wine:/data/wine", desktop["volumes"])
		self.assertFalse([volume for volume in connector["volumes"] if volume.startswith("kanzleibote-wine")])
		self.assertEqual(connector["pid"], "service:desktop")
		self.assertEqual(connector["user"], "1001:1000")
		self.assertIs(connector["read_only"], True)
		self.assertEqual(connector["cap_drop"], ["ALL"])
		self.assertEqual(connector["security_opt"], ["no-new-privileges:true"])
		self.assertEqual(desktop["cap_drop"], ["ALL"])
		self.assertEqual(desktop["security_opt"], ["no-new-privileges:true"])
		for service in (connector, desktop):
			for port in service.get("ports", []):
				with self.subTest(port=port):
					self.assertTrue(port.startswith("127.0.0.1:"))

	def test_the_kubernetes_example_runs_exactly_one_pod_and_keeps_the_wine_volume_from_the_connector(self):
		documents = kubernetes_documents()
		deployments = [document for document in documents if document["kind"] == "Deployment"]
		self.assertEqual(len(deployments), 1)
		spec = deployments[0]["spec"]
		self.assertEqual(spec["replicas"], 1)
		self.assertEqual(spec["strategy"], {"type": "Recreate"})
		pod = spec["template"]["spec"]
		self.assertIs(pod["shareProcessNamespace"], True)
		containers = {container["name"]: container for container in pod["containers"]}
		self.assertEqual(sorted(containers), ["connector", "desktop"])
		self.assertIn("wine", [mount["name"] for mount in containers["desktop"]["volumeMounts"]])
		self.assertNotIn("wine", [mount["name"] for mount in containers["connector"]["volumeMounts"]])
		security = containers["connector"]["securityContext"]
		self.assertIs(security["readOnlyRootFilesystem"], True)
		self.assertIs(security["allowPrivilegeEscalation"], False)
		self.assertEqual(security["capabilities"], {"drop": ["ALL"]})
		self.assertEqual(security["runAsUser"], 1001)
		self.assertEqual(security["runAsGroup"], 1000)
		self.assertEqual(
			(pod["securityContext"]["runAsUser"], pod["securityContext"]["fsGroup"]), (1000, 1000)
		)
		self.assertNotIn("runAsUser", containers["desktop"].get("securityContext", {}))

	def test_the_kubernetes_example_holds_no_secret_and_exposes_no_remote_view(self):
		documents = kubernetes_documents()
		self.assertNotIn("Secret", [document["kind"] for document in documents])
		self.assertNotIn("Ingress", [document["kind"] for document in documents])
		services = [document for document in documents if document["kind"] == "Service"]
		self.assertEqual(len(services), 1)
		self.assertEqual(services[0]["spec"]["type"], "ClusterIP")
		self.assertEqual([port["port"] for port in services[0]["spec"]["ports"]], [8090])


def environment(container):
	return {variable["name"]: variable.get("value") for variable in container.get("env", [])}


class PlatformAndTimeTest(TestCase):
	def test_the_kubernetes_example_runs_on_amd64_nodes_only(self):
		"""The upload program is a Windows x64 program, so the pod with the desktop needs an amd64 node."""
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		self.assertEqual(
			deployment["spec"]["template"]["spec"]["nodeSelector"], {"kubernetes.io/arch": "amd64"}
		)

	def test_compose_gives_both_containers_and_the_log_reader_one_time_zone(self):
		services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
		zone = "${KANZLEIBOTE_TIME_ZONE:-Europe/Berlin}"
		self.assertEqual(services["desktop"]["environment"]["TZ"], zone)
		self.assertEqual(services["connector"]["environment"]["TZ"], zone)
		self.assertEqual(services["connector"]["environment"]["KANZLEIBOTE_WATCHER_LOG_TIME_ZONE"], zone)
		self.assertIn(
			"KANZLEIBOTE_TIME_ZONE=\n", (DEPLOY / "compose" / ".env.example").read_text(encoding="utf-8")
		)

	def test_kubernetes_gives_both_containers_and_the_log_reader_one_time_zone(self):
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		containers = {
			container["name"]: container for container in deployment["spec"]["template"]["spec"]["containers"]
		}
		desktop, connector = environment(containers["desktop"]), environment(containers["connector"])
		self.assertEqual(desktop["TZ"], "Europe/Berlin")
		self.assertEqual(connector["TZ"], "Europe/Berlin")
		self.assertEqual(connector["KANZLEIBOTE_WATCHER_LOG_TIME_ZONE"], "Europe/Berlin")


PICTURES = ROOT / "docs" / "bilder"
PICTURE_SCRIPT = ROOT / "scripts" / "desktop_pictures.py"


def load_picture_script():
	spec = importlib.util.spec_from_file_location("desktop_pictures", PICTURE_SCRIPT)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


class PicturesTest(TestCase):
	"""The pictures of the desktop's guides are made by scripts/desktop_pictures.py and stay what it makes."""

	def test_each_picture_is_what_the_script_makes(self):
		pictures = load_picture_script().pictures(ROOT)
		self.assertTrue(pictures)
		for name, content in pictures.items():
			with self.subTest(picture=name):
				self.assertEqual((PICTURES / name).read_text(encoding="utf-8"), content)

	def test_each_guide_shows_only_pictures_that_exist_and_each_language_its_own(self):
		names = set(load_picture_script().pictures(ROOT))
		for language, page_names in (
			("en", ("desktop.md", "sign-in.md", "deployment.md")),
			("de", ("desktop.md", "anmeldung.md", "bereitstellung.md")),
		):
			shown = set()
			for page in page_names:
				text = (ROOT / "docs" / language / page).read_text(encoding="utf-8")
				shown |= set(re.findall(r"\]\(\.\./bilder/([\w.-]+\.svg)\)", text))
			with self.subTest(language=language):
				self.assertTrue(shown)
				self.assertLessEqual(shown, names)
				other = "de" if language == "en" else "en"
				self.assertFalse([name for name in shown if name.endswith(f".{other}.svg")])

	def test_the_vendor_program_appears_only_as_drawn_diagrams(self):
		"""No capture of the vendor's program: every picture of a step inside it is a drawn diagram, marked as such."""
		for name, content in load_picture_script().pictures(ROOT).items():
			if name.startswith("program-"):
				with self.subTest(picture=name):
					self.assertIn('data-kind="diagram"', content)
					self.assertNotIn("<image", content)


class CompaniesTest(TestCase):
	"""The connector serves only the companies of the upload program that its configuration allows; the examples
	allow none until the user names them."""

	def test_compose_passes_the_allowed_companies_and_allows_none_by_default(self):
		connector = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["connector"]
		self.assertEqual(
			connector["environment"]["KANZLEIBOTE_COMPANIES_ALLOWED"], "${KANZLEIBOTE_COMPANIES_ALLOWED:-}"
		)
		self.assertIn(
			"KANZLEIBOTE_COMPANIES_ALLOWED=\n",
			(DEPLOY / "compose" / ".env.example").read_text(encoding="utf-8"),
		)

	def test_kubernetes_passes_the_allowed_companies_and_allows_none_by_default(self):
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		connector = next(
			container
			for container in deployment["spec"]["template"]["spec"]["containers"]
			if container["name"] == "connector"
		)
		self.assertEqual(environment(connector)["KANZLEIBOTE_COMPANIES_ALLOWED"], "")
