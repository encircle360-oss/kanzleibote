<!-- translated from CHANGELOG.md sha256 d01ff681056820295c9c65e2fb33926cc3dcf52a30866203d77794b3c4557981 -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Kanzleibote Connector in `connector/`: legt per HTTP übergebene Dateien atomar in den Ordner, den das Upload-Programm überwacht, liest das Ergebnisprotokoll des Programms je Mandant und zeigt eine Ablehnung als `failed` mit Grund und Code; `GET /v1` beschreibt den Connector und seine Ziele, `connector/openapi.yaml` seine Schnittstelle; Native Image und Jar werden in der CI gebaut und per Smoke-Test geprüft.
