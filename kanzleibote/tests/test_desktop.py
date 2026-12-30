"""The desktop in desktop/ and the examples in deploy/: what the status writer publishes for the connector, and the
rules the files of the repository must keep (docs/en/desktop.md, docs/en/deployment.md)."""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

import yaml

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / "desktop"
DEPLOY = ROOT / "deploy"
# Two shapes: the connector with the desktop (folder mode), and the connector alone (mail mode).
COMPOSE = DEPLOY / "compose" / "desktop" / "compose.yaml"
ENV_EXAMPLE = DEPLOY / "compose" / "desktop" / ".env.example"
SECOND_DESKTOP_COMPOSE = DEPLOY / "compose" / "desktop" / "compose.second-desktop.yaml"
MAIL_COMPOSE = DEPLOY / "compose" / "mail" / "compose.yaml"
KUBERNETES = DEPLOY / "kubernetes" / "desktop"
TWO_DESKTOPS = DEPLOY / "kubernetes" / "two-desktops"
MAIL_KUBERNETES = DEPLOY / "kubernetes" / "mail"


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

	def write_logs(self, source, days, kinds=("final", "state", "details")):
		"""The program's three logs per day, written in the order details, state, final, so that by write time a
		details log can be newer than the final log of the same or an earlier day."""
		source.mkdir(exist_ok=True)
		moment = 1_700_000_000
		for day in days:
			for kind in kinds:
				log = source / f"{kind}{day}.log"
				log.write_text(f"{kind} {day}\n", encoding="utf-8")
				moment += 60
				os.utime(log, (moment, moment))

	def test_the_final_and_state_logs_of_the_last_three_days_are_copied(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		self.write_logs(source, ("20261227", "20261228", "20261229", "20261230", "20261231"))
		(source / "notes.txt").write_text("not a log\n", encoding="utf-8")
		target.mkdir(parents=True)
		(target / "final20261201.log").write_text("gone\n", encoding="utf-8")
		self.writer.copy_logs(source, target)
		self.assertEqual(
			sorted(path.name for path in target.iterdir()),
			sorted(
				f"{kind}{day}.log"
				for kind in ("final", "state")
				for day in ("20261229", "20261230", "20261231")
			),
		)
		self.assertEqual((target / "final20261231.log").read_text(encoding="utf-8"), "final 20261231\n")

	def test_many_newer_details_logs_never_push_out_a_final_log(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		self.write_logs(source, ("20261230", "20261231"), kinds=("final", "state"))
		for number in range(10):
			details = source / f"details2026123{number % 2}.log"
			details.write_text("details\n", encoding="utf-8")
			os.utime(details, (1_800_000_000 + number, 1_800_000_000 + number))
		self.writer.copy_logs(source, target)
		names = {path.name for path in target.iterdir()}
		self.assertLessEqual({"final20261230.log", "final20261231.log", "state20261231.log"}, names)
		self.assertFalse([name for name in names if name.startswith("details")])

	def test_a_line_appended_while_copying_is_copied_in_a_later_cycle(self):
		"""A copy can carry the source's write time but not the line appended while it was made; its size tells."""
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		source.mkdir()
		target.mkdir(parents=True)
		log, copy = source / "final20261231.log", target / "final20261231.log"
		log.write_text("first\nsecond\n", encoding="utf-8")
		copy.write_text("first\n", encoding="utf-8")
		moment = log.stat().st_mtime_ns
		os.utime(copy, ns=(moment, moment))
		self.writer.copy_logs(source, target)
		self.assertEqual(copy.read_text(encoding="utf-8"), "first\nsecond\n")

	def test_a_half_written_line_never_reaches_the_connector(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		source.mkdir()
		log, copy = source / "final20261231.log", target / "final20261231.log"
		log.write_text("first\nsec", encoding="utf-8")
		self.writer.copy_logs(source, target)
		self.assertEqual(copy.read_text(encoding="utf-8"), "first\n")
		with open(log, "a", encoding="utf-8") as handle:
			handle.write("ond\n")
		self.writer.copy_logs(source, target)
		self.assertEqual(copy.read_text(encoding="utf-8"), "first\nsecond\n")

	def test_the_copy_takes_the_write_time_of_the_source_as_it_was_read(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		self.write_logs(source, ("20261231",), kinds=("final",))
		self.writer.copy_logs(source, target)
		read = (source / "final20261231.log").stat().st_mtime_ns
		self.assertEqual((target / "final20261231.log").stat().st_mtime_ns, read)

	def test_the_copy_is_readable_for_the_group_whatever_the_umask(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		self.write_logs(source, ("20261231",), kinds=("final",))
		(source / "final20261231.log").chmod(0o600)
		previous = os.umask(0o077)
		try:
			self.writer.copy_logs(source, target)
		finally:
			os.umask(previous)
		self.assertEqual((target / "final20261231.log").stat().st_mode & 0o7777, 0o640)

	def test_a_grown_log_is_copied_again(self):
		source, target = self.folder / "LOG", self.folder / "status" / "log"
		self.write_logs(source, ("20261231",), kinds=("final",))
		self.writer.copy_logs(source, target)
		log = source / "final20261231.log"
		log.write_text("final 20261231\nsecond line\n", encoding="utf-8")
		os.utime(log, (1_900_000_000, 1_900_000_000))
		self.writer.copy_logs(source, target)
		self.assertEqual(
			(target / "final20261231.log").read_text(encoding="utf-8"), "final 20261231\nsecond line\n"
		)

	def test_the_status_is_readable_for_the_group_only(self):
		"""The connector runs under its own user id in the desktop's group: it reads the status through the group,
		and no other user reads it at all."""
		status, source = self.folder / "status", self.folder / "LOG"
		status.mkdir()
		source.mkdir()
		(source / "final20261231.log").write_text("line\n", encoding="utf-8")
		self.writer.write(status / "session.json", self.writer.session(self.folder / "missing.reg"))
		self.writer.copy_logs(source, status / "log")
		self.assertEqual((status / "session.json").stat().st_mode & 0o7777, 0o640)
		self.assertEqual((status / "log").stat().st_mode & 0o7777, 0o2750)
		self.assertEqual((status / "log" / "final20261231.log").stat().st_mode & 0o7777, 0o640)

	def test_a_missing_log_folder_leaves_an_empty_copy(self):
		target = self.folder / "status" / "log"
		self.writer.copy_logs(self.folder / "LOG", target)
		self.assertEqual(list(target.iterdir()), [])


def repository_files():
	for folder in (DESKTOP, DEPLOY):
		yield from (path for path in folder.rglob("*") if path.is_file() and "__pycache__" not in path.parts)


def kubernetes_documents(folder=KUBERNETES):
	documents = []
	for path in sorted(folder.glob("*.yaml")):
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

	def test_the_example_environments_hold_no_value(self):
		examples = sorted((DEPLOY / "compose").rglob(".env.example"))
		self.assertEqual(len(examples), 2)
		for example in examples:
			for line in example.read_text(encoding="utf-8").splitlines():
				if line and not line.startswith("#"):
					with self.subTest(file=example.parent.name, line=line):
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

	def test_no_kubernetes_example_holds_a_secret(self):
		for folder in (KUBERNETES, TWO_DESKTOPS, MAIL_KUBERNETES):
			with self.subTest(folder=folder.name):
				self.assertNotIn("Secret", [document["kind"] for document in kubernetes_documents(folder)])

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
		self.assertIn("KANZLEIBOTE_TIME_ZONE=\n", ENV_EXAMPLE.read_text(encoding="utf-8"))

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
			ENV_EXAMPLE.read_text(encoding="utf-8"),
		)

	def test_kubernetes_passes_the_allowed_companies_and_allows_none_by_default(self):
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		connector = next(
			container
			for container in deployment["spec"]["template"]["spec"]["containers"]
			if container["name"] == "connector"
		)
		self.assertEqual(environment(connector)["KANZLEIBOTE_COMPANIES_ALLOWED"], "")


def named_volumes(service):
	return {volume.split(":", 1)[0] for volume in service.get("volumes", [])}


def claims(pod):
	return {
		volume["persistentVolumeClaim"]["claimName"]
		for volume in pod["volumes"]
		if "persistentVolumeClaim" in volume
	}


class ShapesTest(TestCase):
	"""The connector with the desktop in folder mode, the connector alone in mail mode, and the sketch of a second
	desktop for a second person's sign-in."""

	def test_the_desktop_shape_enables_the_folder_mode(self):
		connector = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["connector"]
		self.assertEqual(connector["environment"]["KANZLEIBOTE_MODES_FOLDER_ENABLED"], "true")
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		container = next(
			c for c in deployment["spec"]["template"]["spec"]["containers"] if c["name"] == "connector"
		)
		self.assertEqual(environment(container)["KANZLEIBOTE_MODES_FOLDER_ENABLED"], "true")

	def test_compose_runs_the_connector_alone_in_mail_mode(self):
		services = yaml.safe_load(MAIL_COMPOSE.read_text(encoding="utf-8"))["services"]
		self.assertEqual(sorted(services), ["connector"])
		connector = services["connector"]
		self.assertNotIn("pid", connector)
		self.assertEqual(connector["environment"]["KANZLEIBOTE_MODES_MAIL_ENABLED"], "true")
		self.assertEqual(connector["environment"]["KANZLEIBOTE_MODES_FOLDER_ENABLED"], "false")
		# A user name that is set, even empty, makes the connector sign in: both are passed only when set in .env.
		self.assertIsNone(connector["environment"]["KANZLEIBOTE_MODES_MAIL_SMTP_USERNAME"])
		self.assertIsNone(connector["environment"]["KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD"])
		self.assertFalse(
			[volume for volume in named_volumes(connector) if "wine" in volume or "status" in volume]
		)
		self.assertIs(connector["read_only"], True)
		self.assertEqual(connector["cap_drop"], ["ALL"])
		for port in connector.get("ports", []):
			self.assertTrue(port.startswith("127.0.0.1:"))

	def test_kubernetes_runs_the_connector_alone_in_mail_mode_on_any_architecture(self):
		documents = kubernetes_documents(MAIL_KUBERNETES)
		deployment = next(document for document in documents if document["kind"] == "Deployment")
		self.assertEqual(deployment["spec"]["replicas"], 1)
		self.assertEqual(deployment["spec"]["strategy"], {"type": "Recreate"})
		pod = deployment["spec"]["template"]["spec"]
		self.assertEqual([container["name"] for container in pod["containers"]], ["connector"])
		self.assertNotIn("shareProcessNamespace", pod)
		self.assertNotIn("nodeSelector", pod)
		connector = pod["containers"][0]
		values = environment(connector)
		self.assertEqual(values["KANZLEIBOTE_MODES_MAIL_ENABLED"], "true")
		self.assertEqual(values["KANZLEIBOTE_MODES_FOLDER_ENABLED"], "false")
		self.assertNotIn("KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD", values)
		password_file = values["KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE"]
		mounts = {mount["mountPath"]: mount["name"] for mount in connector["volumeMounts"]}
		secret_volumes = {volume["name"] for volume in pod["volumes"] if "secret" in volume}
		self.assertIn(mounts[str(Path(password_file).parent)], secret_volumes)
		self.assertEqual(values["SPRING_CONFIG_ADDITIONAL_LOCATION"], "file:/config/")
		self.assertIs(connector["securityContext"]["readOnlyRootFilesystem"], True)
		services = [document for document in documents if document["kind"] == "Service"]
		self.assertEqual([service["spec"]["type"] for service in services], ["ClusterIP"])

	def test_two_desktops_in_compose_share_no_volume_and_not_their_processes(self):
		first = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
		second = yaml.safe_load(SECOND_DESKTOP_COMPOSE.read_text(encoding="utf-8"))["services"]
		self.assertTrue(named_volumes(second["desktop-2"]))
		self.assertFalse(named_volumes(first["desktop"]) & named_volumes(second["desktop-2"]))
		self.assertNotIn("pid", second["desktop-2"])
		connector_volumes = named_volumes(first["connector"]) | named_volumes(second.get("connector", {}))
		wine = {
			v.split(":", 1)[0] for v in second["desktop-2"]["volumes"] if v.split(":", 1)[1] == "/data/wine"
		}
		self.assertEqual(len(wine), 1)
		self.assertFalse(wine & connector_volumes)

	def test_two_desktops_in_kubernetes_share_no_volume(self):
		first = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		second = next(
			document for document in kubernetes_documents(TWO_DESKTOPS) if document["kind"] == "Deployment"
		)
		first_desktop = {
			mount["name"]
			for container in first["spec"]["template"]["spec"]["containers"]
			if container["name"] == "desktop"
			for mount in container["volumeMounts"]
		}
		first_claims = {
			volume["persistentVolumeClaim"]["claimName"]
			for volume in first["spec"]["template"]["spec"]["volumes"]
			if volume["name"] in first_desktop and "persistentVolumeClaim" in volume
		}
		second_claims = claims(second["spec"]["template"]["spec"])
		self.assertTrue(second_claims)
		self.assertFalse(first_claims & second_claims)
		self.assertNotIn("shareProcessNamespace", second["spec"]["template"]["spec"])
		patch = (TWO_DESKTOPS / "kustomization.yaml").read_text(encoding="utf-8")
		self.assertNotIn("kanzleibote-2-wine", patch)


class MailConfigurationTest(TestCase):
	"""The mail shape keeps its records and outbox on a persistent volume and mails only for allowed companies."""

	def test_compose_keeps_the_mail_records_on_a_volume_and_reads_the_addresses_from_a_file(self):
		compose = yaml.safe_load(MAIL_COMPOSE.read_text(encoding="utf-8"))
		connector = compose["services"]["connector"]
		targets = {volume.split(":")[1]: volume.split(":")[0] for volume in connector["volumes"]}
		self.assertIn(targets["/data/records"], compose["volumes"])
		self.assertNotIn("/data/docs", targets)
		self.assertEqual(targets["/config/application.yaml"], "./kanzleibote.yaml")
		self.assertEqual(connector["environment"]["SPRING_CONFIG_ADDITIONAL_LOCATION"], "file:/config/")
		self.assertIn("KANZLEIBOTE_MODES_MAIL_SMTP_FROM", connector["environment"])
		self.assertTrue(connector["environment"]["KANZLEIBOTE_COMPANIES_ALLOWED"].startswith("${"))

	def test_kubernetes_keeps_the_mail_records_on_a_claim_and_mails_only_for_allowed_companies(self):
		documents = kubernetes_documents(MAIL_KUBERNETES)
		deployment = next(document for document in documents if document["kind"] == "Deployment")
		pod = deployment["spec"]["template"]["spec"]
		connector = pod["containers"][0]
		mounts = {mount["mountPath"]: mount for mount in connector["volumeMounts"]}
		self.assertFalse(mounts["/data/records"].get("readOnly", False))
		self.assertIn(
			mounts["/data/records"]["name"],
			{v["name"] for v in pod["volumes"] if "persistentVolumeClaim" in v},
		)
		self.assertNotIn("/data/docs", mounts)
		config = next(document for document in documents if document["kind"] == "ConfigMap")
		companies = yaml.safe_load(config["data"]["application.yaml"])["kanzleibote"]["modes"]["mail"][
			"companies"
		]
		allowed = set(environment(connector)["KANZLEIBOTE_COMPANIES_ALLOWED"].split(","))
		self.assertTrue(companies)
		self.assertLessEqual({key.strip("[]") for key in companies}, allowed)
		for company in companies.values():
			self.assertIn("kinds", company)
			self.assertNotIn("package", company["kinds"])

	def test_the_second_desktop_is_a_folder_site_in_the_configuration_file(self):
		second = yaml.safe_load(SECOND_DESKTOP_COMPOSE.read_text(encoding="utf-8"))["services"]["connector"]
		self.assertFalse([name for name in second.get("environment", {}) if "SITES" in name])
		sites = yaml.safe_load(
			(SECOND_DESKTOP_COMPOSE.parent / "second-site.yaml").read_text(encoding="utf-8")
		)
		site = sites["kanzleibote"]["modes"]["folder"]["sites"][0]
		mounted = {volume.split(":")[1] for volume in second["volumes"]}
		self.assertIn(site["root"], mounted)
		self.assertIn(site["status"], mounted)
		self.assertNotIn("proc", site)


SIGNATURE_CHECK = DESKTOP / "rootfs/opt/desktop/check-signature.py"
CONFIGURE = DESKTOP / "rootfs/usr/local/bin/desktop-configure-app"
SUPERVISORD = (DESKTOP / "rootfs/etc/desktop/supervisord.conf").read_text(encoding="utf-8")


def signature(index, subject, verified="ok", digests=("AB12", "AB12")):
	"""One signature as osslsigncode verify prints it, with invented names."""
	return (
		f"Signature Index: {index}\n"
		f"Current message digest    : {digests[0]}\n"
		f"Calculated message digest : {digests[1]}\n"
		"Signer's certificate:\n"
		f"\tSigner #0:\n\t\tSubject: {subject}\n\t\tIssuer : /C=US/O=Invented CA/CN=Invented Code Signing CA\n"
		f"Signature verification: {verified}\n"
	)


def check_signature(output, mode, status=0, signer="CN=Example eG"):
	return subprocess.run(  # noqa: S603 - the repository's own script
		[sys.executable, "-I", str(SIGNATURE_CHECK), mode, signer, str(status)],
		input=output,
		capture_output=True,
		text=True,
		check=False,
	)


class SignatureCheckTest(TestCase):
	"""What desktop-setup accepts from osslsigncode before it runs an installer."""

	def test_a_verified_chain_by_the_expected_signer_passes(self):
		result = check_signature(signature(0, "/C=DE/O=Example eG/CN=Example eG"), "chain")
		self.assertEqual(result.returncode, 0, result.stderr)

	def test_a_failed_status_fails_the_chain_check(self):
		result = check_signature(signature(0, "/C=DE/O=Example eG/CN=Example eG"), "chain", status=1)
		self.assertNotEqual(result.returncode, 0)

	def test_a_second_signature_that_fails_or_has_another_signer_fails(self):
		good = signature(0, "/C=DE/O=Example eG/CN=Example eG")
		for other in (
			signature(1, "/C=DE/O=Example eG/CN=Example eG", verified="failed"),
			signature(1, "/C=XX/O=Someone Else/CN=Someone Else"),
		):
			with self.subTest(other=other.splitlines()[-1]):
				self.assertNotEqual(check_signature(good + other, "chain").returncode, 0)
				self.assertNotEqual(check_signature(other + good, "chain").returncode, 0)

	def test_two_signatures_by_the_expected_signer_pass(self):
		output = signature(0, "/C=DE/O=Example eG/CN=Example eG") + signature(
			1, "CN=Example eG,O=Example eG,C=DE"
		)
		self.assertEqual(check_signature(output, "chain").returncode, 0)

	def test_a_signer_that_only_contains_the_name_fails(self):
		output = signature(0, "/C=DE/CN=Example eG Imitation")
		self.assertNotEqual(check_signature(output, "chain").returncode, 0)

	def test_the_digest_check_needs_every_signed_digest_to_match(self):
		subject = "/C=US/O=Example Corporation/CN=Example Corporation"
		matching = signature(0, subject, verified="failed")
		self.assertEqual(check_signature(matching, "digest", 1, "O=Example Corporation").returncode, 0)
		differing = matching + signature(1, subject, verified="failed", digests=("AB12", "CD34"))
		self.assertNotEqual(check_signature(differing, "digest", 1, "O=Example Corporation").returncode, 0)

	def test_a_revocation_list_that_could_not_be_fetched_is_named_as_such(self):
		subject = "/C=DE/O=Example eG/CN=Example eG"
		for line in (
			"HTTP failure: Failed to get data from http://crl.example.invalid/ca.crl\n",
			"Error: Faild to get CRL from http://crl.example.invalid/ca.crl\n",
		):
			output = line + signature(0, subject) + "Timestamp Server Signature verification: failed\n"
			result = check_signature(output, "chain", status=1)
			with self.subTest(line=line.split(":")[0]):
				self.assertNotEqual(result.returncode, 0)
				self.assertIn("the revocation list could not be fetched", result.stderr)
				self.assertIn("port 80", result.stderr)

	def test_a_signature_that_does_not_verify_is_not_blamed_on_the_network(self):
		output = signature(0, "/C=DE/O=Example eG/CN=Example eG", verified="failed")
		result = check_signature(output, "chain", status=1)
		self.assertNotEqual(result.returncode, 0)
		self.assertNotIn("revocation list", result.stderr)

	def test_the_digest_check_does_not_need_the_revocation_list(self):
		output = "HTTP failure: Failed to get data from http://crl.example.invalid/ca.crl\n" + signature(
			0, "/C=US/O=Example Corporation/CN=Example Corporation", verified="failed"
		)
		self.assertEqual(check_signature(output, "digest", 1, "O=Example Corporation").returncode, 0)

	def test_no_signature_fails(self):
		self.assertNotEqual(check_signature("Succeeded\n", "chain").returncode, 0)


class ConfigureTest(TestCase):
	"""desktop-configure-app writes the folder settings, never switches the automatic upload on and leaves the
	program's news dialog to the person."""

	def test_the_automatic_upload_stays_off_and_the_news_dialog_is_left_alone(self):
		folder = Path(tempfile.mkdtemp())
		data = folder / "prefix" / "drive_c" / "settings"
		environment = {
			"PATH": os.environ["PATH"],
			"WINEPREFIX": str(folder / "prefix"),
			"APP_DATA_DIRECTORY": "settings",
			"DESKTOP_DOCUMENTS": str(folder / "docs"),
			"APP_AUTO_UPLOAD": "on",
		}
		subprocess.run(  # noqa: S603 - the repository's own script
			[sys.executable, "-I", str(CONFIGURE)], env=environment, check=True, capture_output=True
		)
		props = json.loads((data / "DirListWinProps.json").read_text(encoding="utf-8-sig"))
		self.assertIs(props["turnOnAutomaticUploadOnLogin"], False)
		self.assertNotIn("lastConfirmedMessageId", props)
		self.assertNotIn("APP_AUTO_UPLOAD", CONFIGURE.read_text(encoding="utf-8"))


def program(name):
	match = re.search(rf"^\[program:{name}\]\n(.*?)(?=^\[|\Z)", SUPERVISORD, re.M | re.S)
	return match[1]


class RemoteViewIsolationTest(TestCase):
	"""Nothing in the pod's network namespace reaches the X server or VNC: the X server listens on no TCP and no
	abstract socket and wants a cookie; VNC listens on a unix socket in a closed folder only."""

	def test_the_x_server_listens_on_its_file_socket_only_and_wants_a_cookie(self):
		command = program("xvfb")
		self.assertIn("-nolisten tcp", command)
		self.assertIn("-nolisten local", command)
		self.assertIn("-auth ", command)

	def test_vnc_listens_on_a_unix_socket_only_without_the_clipboard(self):
		command = program("x11vnc")
		self.assertIn("-rfbport 0", command)
		self.assertIn("-unixsock ", command)
		self.assertIn("-noclipboard", command)
		self.assertIn("-nosetclipboard", command)
		self.assertIn("--unix-target=", program("remote-view"))
		self.assertIn("%(ENV_DESKTOP_VIEW_ADDRESS)s:6080", program("remote-view"))

	def test_the_program_gets_time_to_save_its_sign_in_when_stopped(self):
		self.assertIn("stopwaitsecs=30", program("app"))
		run_app = (DESKTOP / "rootfs/usr/local/bin/desktop-run-app").read_text(encoding="utf-8")
		self.assertIn("wineserver -k", run_app)
		self.assertIn("wineserver -w", run_app)
		compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["desktop"]
		self.assertEqual(compose["stop_grace_period"], "60s")
		deployment = next(document for document in kubernetes_documents() if document["kind"] == "Deployment")
		self.assertEqual(deployment["spec"]["template"]["spec"]["terminationGracePeriodSeconds"], 60)

	def test_the_setup_display_listens_on_no_tcp_and_no_abstract_socket(self):
		setup = (DESKTOP / "rootfs/usr/local/bin/desktop-setup").read_text(encoding="utf-8")
		self.assertIn("-nolisten tcp -nolisten local -auth", setup)
		self.assertNotIn("|| true", setup.split("verify_signer()", 1)[1].split("\n}\n", 1)[0])


class ExampleSettingsTest(TestCase):
	def test_no_example_sets_the_automatic_upload(self):
		for path in repository_files():
			with self.subTest(file=path.relative_to(ROOT).as_posix()):
				self.assertNotIn("APP_AUTO_UPLOAD", path.read_text(encoding="utf-8"))

	def test_kubernetes_binds_the_remote_view_to_the_loopback_and_reads_its_password_from_a_file(self):
		for folder in (KUBERNETES, TWO_DESKTOPS):
			for deployment in (d for d in kubernetes_documents(folder) if d["kind"] == "Deployment"):
				pod = deployment["spec"]["template"]["spec"]
				desktop = next(c for c in pod["containers"] if c["name"] == "desktop")
				values = environment(desktop)
				with self.subTest(deployment=deployment["metadata"]["name"]):
					self.assertEqual(values["DESKTOP_VIEW_ADDRESS"], "127.0.0.1")
					self.assertNotIn("DESKTOP_VIEW_PASSWORD", values)
					mounts = {m["mountPath"]: m["name"] for m in desktop["volumeMounts"]}
					secrets = {v["name"] for v in pod["volumes"] if "secret" in v}
					self.assertIn(mounts[str(Path(values["DESKTOP_VIEW_PASSWORD_FILE"]).parent)], secrets)

	def test_the_second_desktop_has_a_network_policy_without_ingress(self):
		policies = [d for d in kubernetes_documents(TWO_DESKTOPS) if d["kind"] == "NetworkPolicy"]
		policy = next(
			p
			for p in policies
			if p["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/name"] == "kanzleibote-desktop-2"
		)
		self.assertEqual(sorted(policy["spec"]["policyTypes"]), ["Egress", "Ingress"])
		self.assertFalse(policy["spec"].get("ingress"))

	def test_every_network_policy_lets_out_ipv6_too(self):
		for folder in (KUBERNETES, TWO_DESKTOPS, MAIL_KUBERNETES):
			for policy in (d for d in kubernetes_documents(folder) if d["kind"] == "NetworkPolicy"):
				blocks = [
					peer["ipBlock"]["cidr"]
					for rule in policy["spec"]["egress"]
					for peer in rule.get("to", [])
					if "ipBlock" in peer
				]
				with self.subTest(policy=policy["metadata"]["name"]):
					self.assertIn("0.0.0.0/0", blocks)
					self.assertIn("::/0", blocks)

	def test_the_wine_signing_key_is_checked_before_use(self):
		containerfile = (DESKTOP / "Containerfile").read_text(encoding="utf-8")
		self.assertIn("WINEHQ_FINGERPRINT", containerfile)

	def test_the_readme_describes_what_exists(self):
		for readme in ("README.md", "README.de.md"):
			text = (ROOT / readme).read_text(encoding="utf-8").lower()
			with self.subTest(readme=readme):
				for phrase in (
					"scaffolding",
					"gerüst",
					"follow in their own pull requests",
					"folgen in eigenen pull requests",
				):
					self.assertNotIn(phrase, text)


class RecordsAndTimeZoneTest(TestCase):
	"""The connector keeps its records on a volume of its own that no desktop mounts; every folder site names the
	time zone of its program's log."""

	def test_compose_gives_the_records_their_own_volume_that_no_desktop_mounts(self):
		for files in ((COMPOSE,), (COMPOSE, SECOND_DESKTOP_COMPOSE)):
			services = {}
			for path in files:
				for name, service in yaml.safe_load(path.read_text(encoding="utf-8"))["services"].items():
					services.setdefault(name, {"volumes": []})["volumes"] += service.get("volumes", [])
			records = {
				v.split(":")[0]
				for v in services["connector"]["volumes"]
				if v.split(":")[1] == "/data/records"
			}
			self.assertEqual(len(records), 1)
			for name, service in services.items():
				if name.startswith("desktop"):
					with self.subTest(files=len(files), service=name):
						self.assertFalse(records & named_volumes(service))

	def test_kubernetes_gives_the_records_their_own_claim_that_no_desktop_mounts(self):
		for folder in (KUBERNETES, TWO_DESKTOPS):
			# The sketch builds on the desktop shape, whose pod holds the connector.
			documents = kubernetes_documents(KUBERNETES) + (
				[] if folder is KUBERNETES else kubernetes_documents(folder)
			)
			deployments = [d for d in documents if d["kind"] == "Deployment"]
			main = next(d for d in deployments if d["metadata"]["name"] == "kanzleibote")
			pod = main["spec"]["template"]["spec"]
			connector = next(c for c in pod["containers"] if c["name"] == "connector")
			records = next(m["name"] for m in connector["volumeMounts"] if m["mountPath"] == "/data/records")
			claim = next(
				v["persistentVolumeClaim"]["claimName"] for v in pod["volumes"] if v["name"] == records
			)
			for deployment in deployments:
				for container in deployment["spec"]["template"]["spec"]["containers"]:
					if container["name"] == "desktop":
						with self.subTest(folder=folder.name, deployment=deployment["metadata"]["name"]):
							self.assertNotIn(records, [m["name"] for m in container["volumeMounts"]])
							if deployment is not main:
								self.assertNotIn(claim, claims(deployment["spec"]["template"]["spec"]))

	def test_every_folder_site_names_its_log_time_zone(self):
		connector = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["connector"]
		self.assertTrue(connector["environment"]["KANZLEIBOTE_WATCHER_LOG_TIME_ZONE"])
		deployment = next(d for d in kubernetes_documents() if d["kind"] == "Deployment")
		container = next(
			c for c in deployment["spec"]["template"]["spec"]["containers"] if c["name"] == "connector"
		)
		self.assertTrue(environment(container)["KANZLEIBOTE_WATCHER_LOG_TIME_ZONE"])
		site_files = [
			yaml.safe_load((SECOND_DESKTOP_COMPOSE.parent / "second-site.yaml").read_text(encoding="utf-8")),
			yaml.safe_load(
				next(d for d in kubernetes_documents(TWO_DESKTOPS) if d["kind"] == "ConfigMap")["data"][
					"application.yaml"
				]
			),
		]
		for sites in site_files:
			for site in sites["kanzleibote"]["modes"]["folder"]["sites"]:
				self.assertTrue(site["log-time-zone"])


class RevocationListTest(TestCase):
	"""The set-up checks the installer's certificates against the authorities' revocation lists, which are fetched
	over plain HTTP; the desktops' network policies let that out."""

	def test_each_desktop_may_fetch_revocation_lists_over_http(self):
		policies = [
			d
			for folder in (KUBERNETES, TWO_DESKTOPS)
			for d in kubernetes_documents(folder)
			if d["kind"] == "NetworkPolicy"
		]
		self.assertEqual(len(policies), 2)
		for policy in policies:
			rules = [
				rule
				for rule in policy["spec"]["egress"]
				if {"protocol": "TCP", "port": 80} in rule.get("ports", [])
			]
			blocks = {
				peer["ipBlock"]["cidr"] for rule in rules for peer in rule.get("to", []) if "ipBlock" in peer
			}
			with self.subTest(policy=policy["metadata"]["name"]):
				self.assertEqual(blocks, {"0.0.0.0/0", "::/0"})
