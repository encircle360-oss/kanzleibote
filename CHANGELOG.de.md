<!-- translated from CHANGELOG.md sha256 b7cd25035c5ace2af601defd689ab93ce4843009611f5769cb93c57c5595f57d -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Der Desktop: ein Container, der das Upload-Programm des Herstellers unter Wine ausführt, mit einer Fernansicht hinter einem Passwort und einem Status-Schreiber für den Connector; er enthält keine Dateien des Herstellers und lädt das Programm und die Laufzeiten von Microsoft, mit Signatur- und Hash-Prüfung, erst nach dem ausdrücklichen Annahmeschalter herunter. Beispiele zur Bereitstellung mit Compose und Kubernetes für die Desktop-Form (amd64) und die Mail-Form (nur der Connector), mit einer Skizze eines zweiten Desktops, die Anleitungen Desktop, Anmeldung und Bereitstellung mit Bildern aus `scripts/desktop_pictures.py` und ein CI-Workflow, der das Image baut und die Beispiele prüft.
