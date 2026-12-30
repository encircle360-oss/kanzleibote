#!/usr/bin/env python3
"""Make the pictures of the guides Desktop, Sign-in and Deployment in docs/bilder.

Terminal pictures are rendered with scripts/render_terminal.py: the desktop's waiting message is taken from
desktop-entrypoint and the defaults of desktop/Containerfile, exactly as the container prints it; the outputs of
docker compose and kubectl are example outputs made from the files in deploy/, with invented ages and addresses.
The remote view and every step inside the vendor's program are drawn diagrams with numbered marks: plain boxes
with the labels the user reads, one picture per language. No picture is a capture of the vendor's program or
pages.

	python3 scripts/desktop_pictures.py          # writes docs/bilder/*.svg
"""

import html
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_terminal import render

LANGUAGES = ("en", "de")
INK = "#1f2937"
MUTED = "#6b7280"
LINE = "#9ca3af"
PANEL = "#f3f4f6"
MARK = "#b45309"


# Terminal pictures


def containerfile_defaults(root: Path) -> dict[str, str]:
	text = (root / "desktop" / "Containerfile").read_text(encoding="utf-8")
	return {
		name: value.strip('"') for name, value in re.findall(r"^(?:ENV\s+|\s+)([A-Z_]+)=(\S+)", text, re.M)
	}


def waiting_message(root: Path) -> list[str]:
	"""The lines desktop-entrypoint prints without the acceptance switch, with the image's defaults filled in."""
	entrypoint = (root / "desktop" / "rootfs" / "usr" / "local" / "bin" / "desktop-entrypoint").read_text(
		encoding="utf-8"
	)
	body = entrypoint.split("cat >&2 <<EOF\n", 1)[1].split("\nEOF\n", 1)[0]
	defaults = containerfile_defaults(root)
	return [re.sub(r"\$\{(\w+)\}", lambda match: defaults[match[1]], line) for line in body.splitlines()]


def desktop_waiting(root: Path) -> str:
	lines = ["$ docker compose logs desktop", *(f"desktop-1  | {line}" for line in waiting_message(root))]
	return render("\n".join(lines) + "\n", "docker compose logs desktop")


def compose_ps(root: Path) -> str:
	compose = yaml.safe_load(
		(root / "deploy" / "compose" / "desktop" / "compose.yaml").read_text(encoding="utf-8")
	)
	rows = [("NAME", "SERVICE", "STATUS", "PORTS")]
	for service in sorted(compose["services"]):
		ports = ", ".join(
			f"{port.rsplit(':', 1)[0]}->{port.rsplit(':', 1)[1]}/tcp"
			for port in compose["services"][service].get("ports", [])
		)
		rows.append((f"{compose['name']}-{service}-1", service, "Up 2 minutes", ports))
	widths = [max(len(row[column]) for row in rows) for column in range(4)]
	table = [
		"   ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
		for row in rows
	]
	command = '$ docker compose ps --format "table {{.Name}}\\t{{.Service}}\\t{{.Status}}\\t{{.Ports}}"'
	return render("\n".join([command, *table]) + "\n", "docker compose ps")


def kubernetes_get(root: Path) -> str:
	folder = root / "deploy" / "kubernetes" / "desktop"
	documents = [
		document
		for path in sorted(folder.glob("*.yaml"))
		for document in yaml.safe_load_all(path.read_text(encoding="utf-8"))
		if document
	]
	deployment = next(document for document in documents if document["kind"] == "Deployment")
	claims = [document for document in documents if document["kind"] == "PersistentVolumeClaim"]
	service = next(document for document in documents if document["kind"] == "Service")
	containers = len(deployment["spec"]["template"]["spec"]["containers"])
	pod = f"pod/{deployment['metadata']['name']}-7d9c6b5f4-x2k8q"
	lines = [
		"$ kubectl -n kanzleibote get pods,pvc,svc",
		f"{'NAME':<36}READY   STATUS    RESTARTS   AGE",
		f"{pod:<36}{containers}/{containers}     Running   0          3m",
		"",
		f"{'NAME':<50}STATUS   CAPACITY   STORAGECLASS   AGE",
	]
	for claim in claims:
		name = f"persistentvolumeclaim/{claim['metadata']['name']}"
		size = claim["spec"]["resources"]["requests"]["storage"]
		lines.append(f"{name:<50}Bound    {size:<11}encrypted      3m")
	port = service["spec"]["ports"][0]["port"]
	lines += [
		"",
		f"{'NAME':<36}TYPE        CLUSTER-IP     PORT(S)    AGE",
		f"{'service/' + service['metadata']['name']:<36}{service['spec']['type']:<12}10.43.18.204   {port}/TCP   3m",
	]
	return render("\n".join(lines) + "\n", "kubectl get")


def kubernetes_port_forward(root: Path) -> str:
	lines = [
		"$ kubectl -n kanzleibote port-forward deployment/kanzleibote 6080:6080",
		"Forwarding from 127.0.0.1:6080 -> 6080",
		"Forwarding from [::1]:6080 -> 6080",
	]
	return render("\n".join(lines) + "\n", "kubectl port-forward")


# Drawn diagrams


class Drawing:
	def __init__(self, width: int, height: int, kind: str):
		self.width, self.height = width, height
		self.parts = [
			f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
			f'viewBox="0 0 {width} {height}" data-kind="{kind}" font-family="sans-serif">',
			f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
		]

	def box(self, x, y, w, h, fill="#ffffff", stroke=LINE, radius=4, dashed=False):
		dash = ' stroke-dasharray="6 4"' if dashed else ""
		self.parts.append(
			f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}"{dash}/>'
		)

	def text(self, x, y, label, size=14, colour=INK, anchor="start", bold=False):
		weight = ' font-weight="bold"' if bold else ""
		self.parts.append(
			f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" text-anchor="{anchor}"{weight}>'
			f"{html.escape(label)}</text>"
		)

	def button(self, x, y, w, label, gloss=None):
		self.box(x, y, w, 30, fill=PANEL, stroke=MUTED)
		self.text(x + w / 2, y + 20, label, anchor="middle")
		if gloss:
			self.text(x + w / 2, y + 46, gloss, size=12, colour=MUTED, anchor="middle")

	def mark(self, number, x, y):
		self.parts.append(f'<circle cx="{x}" cy="{y}" r="13" fill="{MARK}"/>')
		self.text(x, y + 5, str(number), size=14, colour="#ffffff", anchor="middle", bold=True)

	def window(self, x, y, w, h, title):
		self.box(x, y, w, h)
		self.box(x, y, w, 30, fill=PANEL, radius=4)
		self.text(x + 12, y + 20, title, size=13, colour=MUTED)

	def browser(self, x, y, w, h, address):
		self.window(x, y, w, h, "")
		self.box(x + 12, y + 6, w - 24, 18, fill="#ffffff", radius=9)
		self.text(x + 22, y + 19, address, size=12, colour=MUTED)

	def caption(self, label):
		self.text(self.width / 2, self.height - 12, label, size=12, colour=MUTED, anchor="middle")

	def svg(self) -> str:
		return "\n".join([*self.parts, "</svg>"]) + "\n"


TEXTS = {
	"en": {
		"diagram": "Diagram with numbered marks; the labels are those the program shows",
		"view": "Drawn picture of the remote view in the browser",
		"program": "Upload program in the remote view",
		"sign_in_title": "Sign in",
		"site": "http://127.0.0.1:6080 asks for a user name and a password",
		"user": "User name",
		"password": "Password",
		"cancel": "Cancel",
		"connect": "Connect",
		"login_page": "Firefox in the remote view: the vendor's login page",
		"qr": "QR code: scan with the SmartLogin app",
		"adviser": "Adviser",
		"client": "Client",
		"folder_name": "Folder name: adviser number - client number",
		"base": "Base folder",
		"settings_section": "Umgang mit hochgeladenen Belegen",
		"archive": "Folder",
	},
	"de": {
		"diagram": "Schema mit nummerierten Markierungen; die Beschriftungen sind die des Programms",
		"view": "Gezeichnetes Bild der Fernansicht im Browser",
		"program": "Upload-Programm in der Fernansicht",
		"sign_in_title": "Anmelden",
		"site": "http://127.0.0.1:6080 fragt nach Benutzername und Passwort",
		"user": "Benutzername",
		"password": "Passwort",
		"cancel": "Abbrechen",
		"connect": "Verbinden",
		"login_page": "Firefox in der Fernansicht: die Anmeldeseite des Herstellers",
		"qr": "QR-Code: mit der App SmartLogin scannen",
		"adviser": "Berater",
		"client": "Mandant",
		"folder_name": "Ordnername: Beraternummer - Mandantennummer",
		"base": "Basisordner",
		"settings_section": "Umgang mit hochgeladenen Belegen",
		"archive": "Ordner",
	},
}
# The program's own labels, with what they mean for the English guide.
GLOSS = {
	"Anmelden": "sign in",
	"Ignorieren": "ignore",
	"Weiter": "continue",
	"Einstellungen": "settings",
	"Ablegen": "file away",
	"Speichern": "save",
	"Automatisch hochladen": "upload automatically",
	"Betriebssystem nicht unterstützt": "operating system not supported",
	"Umgang mit hochgeladenen Belegen": "handling of uploaded documents",
}


def gloss(language, label):
	return f"({GLOSS[label]})" if language == "en" else None


def remote_view_password(language):
	words = TEXTS[language]
	drawing = Drawing(640, 360, "drawing")
	drawing.browser(20, 20, 600, 300, "http://127.0.0.1:6080/vnc.html")
	drawing.box(150, 80, 340, 210, fill="#ffffff", stroke=MUTED, radius=8)
	drawing.text(170, 110, words["sign_in_title"], size=16, bold=True)
	drawing.text(170, 132, words["site"], size=11, colour=MUTED)
	drawing.text(170, 160, words["user"], size=12, colour=MUTED)
	drawing.box(170, 166, 300, 26)
	drawing.text(178, 184, "desktop", size=13)
	drawing.mark(1, 500, 179)
	drawing.text(170, 212, words["password"], size=12, colour=MUTED)
	drawing.box(170, 218, 300, 26)
	drawing.text(178, 236, "\u2022" * 16, size=13)
	drawing.mark(2, 500, 231)
	drawing.button(270, 252, 90, words["cancel"])
	drawing.button(370, 252, 100, words["sign_in_title"])
	drawing.mark(3, 500, 267)
	drawing.caption(words["view"])
	return drawing.svg()


def remote_view_connect(language):
	words = TEXTS[language]
	drawing = Drawing(640, 300, "drawing")
	drawing.browser(20, 20, 600, 240, "http://127.0.0.1:6080/vnc.html")
	drawing.box(21, 51, 598, 208, fill="#2b2f36", stroke="#2b2f36", radius=0)
	drawing.text(320, 120, "noVNC", size=22, colour="#d1d5db", anchor="middle", bold=True)
	drawing.box(260, 150, 120, 36, fill="#4b5563", stroke="#9ca3af", radius=6)
	drawing.text(320, 174, words["connect"], size=15, colour="#ffffff", anchor="middle")
	drawing.mark(1, 400, 168)
	drawing.caption(words["view"])
	return drawing.svg()


def program_sign_in(language):
	words = TEXTS[language]
	drawing = Drawing(640, 380, "diagram")
	drawing.window(20, 20, 600, 320, words["program"])
	drawing.button(40, 64, 120, "Anmelden", gloss(language, "Anmelden"))
	drawing.mark(2, 176, 79)
	drawing.box(260, 200, 340, 120, fill=PANEL, stroke=MUTED, radius=6)
	drawing.text(280, 230, "Betriebssystem nicht unterstützt", size=14, bold=True)
	if language == "en":
		drawing.text(280, 250, "(operating system not supported)", size=12, colour=MUTED)
	drawing.button(480, 262, 100, "Ignorieren", gloss(language, "Ignorieren"))
	drawing.mark(1, 462, 277)
	drawing.caption(words["diagram"])
	return drawing.svg()


def program_login(language):
	words = TEXTS[language]
	drawing = Drawing(640, 380, "diagram")
	drawing.browser(20, 20, 600, 320, words["login_page"])
	drawing.box(60, 80, 230, 44, fill=PANEL, stroke=MUTED)
	drawing.text(76, 107, "DATEV SmartLogin", size=14)
	drawing.mark(1, 306, 102)
	drawing.button(60, 150, 120, "Weiter", gloss(language, "Weiter"))
	drawing.mark(2, 196, 165)
	drawing.box(400, 90, 150, 150, stroke=MUTED, dashed=True)
	drawing.text(475, 170, "QR", size=28, colour=LINE, anchor="middle", bold=True)
	drawing.mark(3, 566, 105)
	drawing.text(475, 270, words["qr"], size=12, colour=MUTED, anchor="middle")
	drawing.caption(words["diagram"])
	return drawing.svg()


def program_company_folder(language):
	words = TEXTS[language]
	drawing = Drawing(640, 380, "diagram")
	drawing.window(20, 20, 600, 320, words["program"])
	for index, label in enumerate((words["adviser"], words["client"])):
		x = 40 + index * 200
		drawing.text(x, 76, label, size=12, colour=MUTED)
		drawing.box(x, 84, 170, 28)
		drawing.text(x + 8, 103, ("29098", "55003")[index], size=13)
	drawing.mark(1, 426, 98)
	drawing.box(40, 150, 540, 160, fill=PANEL, stroke=MUTED, radius=6)
	drawing.text(60, 178, words["folder_name"], size=14)
	drawing.mark(2, 560, 173)
	drawing.text(60, 222, words["base"], size=12, colour=MUTED)
	drawing.box(60, 230, 300, 28)
	drawing.text(68, 249, "D:\\belege", size=13)
	drawing.mark(3, 380, 244)
	drawing.text(60, 290, "D:\\belege\\29098-55003\\\u2026", size=13, colour=MUTED)
	drawing.caption(words["diagram"])
	return drawing.svg()


def program_settings(language):
	words = TEXTS[language]
	drawing = Drawing(640, 400, "diagram")
	drawing.window(20, 20, 600, 340, words["program"])
	drawing.button(40, 64, 140, "Einstellungen", gloss(language, "Einstellungen"))
	drawing.mark(1, 196, 79)
	drawing.box(40, 130, 560, 170, fill=PANEL, stroke=MUTED, radius=6)
	drawing.text(60, 158, words["settings_section"], size=14, bold=True)
	if language == "en":
		drawing.text(60, 176, "(handling of uploaded documents)", size=12, colour=MUTED)
	drawing.parts.append(f'<circle cx="68" cy="200" r="7" fill="#ffffff" stroke="{MUTED}"/>')
	drawing.parts.append(f'<circle cx="68" cy="200" r="3.5" fill="{INK}"/>')
	drawing.text(84, 205, "Ablegen" + (" (file away)" if language == "en" else ""), size=14)
	drawing.mark(2, 250, 200)
	drawing.text(84, 236, words["archive"], size=12, colour=MUTED)
	drawing.box(84, 244, 260, 28)
	drawing.text(92, 263, "D:\\archiv", size=13)
	drawing.mark(3, 364, 258)
	drawing.button(470, 312, 110, "Speichern", gloss(language, "Speichern"))
	drawing.mark(4, 452, 327)
	drawing.caption(words["diagram"])
	return drawing.svg()


def program_auto_upload(language):
	words = TEXTS[language]
	drawing = Drawing(640, 260, "diagram")
	drawing.window(20, 20, 600, 200, words["program"])
	drawing.text(360, 84, "Automatisch hochladen", size=14, anchor="end")
	if language == "en":
		drawing.text(360, 102, "(upload automatically)", size=12, colour=MUTED, anchor="end")
	drawing.box(376, 68, 48, 24, fill=MUTED, stroke=MUTED, radius=12)
	drawing.parts.append('<circle cx="412" cy="80" r="9" fill="#ffffff"/>')
	drawing.mark(1, 446, 80)
	drawing.caption(words["diagram"])
	return drawing.svg()


DRAWINGS = {
	"remote-view-password": remote_view_password,
	"remote-view-connect": remote_view_connect,
	"program-sign-in": program_sign_in,
	"program-login": program_login,
	"program-company-folder": program_company_folder,
	"program-settings": program_settings,
	"program-auto-upload": program_auto_upload,
}


def pictures(root: Path) -> dict[str, str]:
	"""Every picture of the guides by its file name in docs/bilder."""
	result = {
		"desktop-waiting.svg": desktop_waiting(root),
		"compose-ps.svg": compose_ps(root),
		"kubernetes-get.svg": kubernetes_get(root),
		"kubernetes-port-forward.svg": kubernetes_port_forward(root),
	}
	for name, draw in DRAWINGS.items():
		for language in LANGUAGES:
			result[f"{name}.{language}.svg"] = draw(language)
	return result


def main() -> int:
	root = Path(__file__).resolve().parents[1]
	target = root / "docs" / "bilder"
	target.mkdir(exist_ok=True)
	for name, content in pictures(root).items():
		(target / name).write_text(content, encoding="utf-8")
	return 0


if __name__ == "__main__":
	sys.exit(main())
