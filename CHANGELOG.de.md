<!-- translated from CHANGELOG.md sha256 244ab4986ae79f83c78d9d8c7de656dabada16da258384c9d0296a272a01b4ad -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Kanzleibote Connector in `connector/`: legt per HTTP übergebene Dateien atomar in den Ordner, den das Upload-Programm überwacht, erkennt die Unternehmen und ihre Belegart-Ordner im Ordnerbaum des Programms und nutzt nur erlaubte, liest das Ergebnisprotokoll des Programms je Unternehmen und zeigt eine Ablehnung als `failed` mit Grund und Code; `GET /v1` beschreibt den Connector, `connector/openapi.yaml` seine Schnittstelle; Image und natives Programm für amd64 und arm64 und das Jar werden in der CI gebaut und per Smoke-Test geprüft.
