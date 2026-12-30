<!-- translated from CHANGELOG.md sha256 8ad711b2372183fcbc5af6785735380761f96b8f381cb8732280f07ae6ac4448 -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Der Desktop: ein Container, der das Upload-Programm des Herstellers unter Wine ausführt, mit einer Fernansicht hinter einem Passwort und einem Status-Schreiber für den Connector; er enthält keine Dateien des Herstellers und lädt das Programm und die Laufzeiten von Microsoft, mit Signatur- und Hash-Prüfung, erst nach dem ausdrücklichen Annahmeschalter herunter. Eine Compose-Datei für eine Maschine, ein Kubernetes-Beispiel mit einem Pod, die Seiten Desktop, Anmeldung und Bereitstellung und ein CI-Workflow, der das Image baut und die Beispiele prüft.
