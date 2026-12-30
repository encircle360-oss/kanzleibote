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
		self.assertTrue(connector["environment"]["KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD"].startswith("${"))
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
		self.assertIn(targets["/data/docs"], compose["volumes"])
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
		self.assertFalse(mounts["/data/docs"].get("readOnly", False))
		self.assertIn(
			mounts["/data/docs"]["name"], {v["name"] for v in pod["volumes"] if "persistentVolumeClaim" in v}
		)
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
