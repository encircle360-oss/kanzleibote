<!-- translated from CHANGELOG.md sha256 95f5cac0603b1a4b4dafa8ad71192e826009a28739541f31dcde4b6a6b41ba7c -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Kanzleibote Connector in `connector/`: legt per HTTP übergebene Dateien atomar in den Ordner, den das Upload-Programm überwacht, erkennt die Unternehmen und ihre Belegart-Ordner im Ordnerbaum des Programms und nutzt nur erlaubte, liest das Ergebnisprotokoll des Programms je Unternehmen und zeigt eine Ablehnung als `failed` mit Grund und Code; `GET /v1` beschreibt den Connector, `connector/openapi.yaml` seine Schnittstelle; Image und natives Programm für amd64 und arm64 und das Jar werden in der CI gebaut und per Smoke-Test geprüft.
- Modi des Connectors: Je erlaubtem Unternehmen und Art entscheidet die Konfiguration zwischen dem Ordner-Modus, mit mehreren Ordner-Standorten für Desktops verschiedener Personen, und dem Mail-Modus, in dem der Connector selbst jeden PDF- oder TIFF-Beleg per E-Mail an die Upload-Adresse der Belegablage sendet, mit gespeichertem Postausgang und begrenzten neuen Versuchen, und nur meldet, was der Mailserver gesagt hat; die Art package nur für Unternehmen auf der vorigen Version der Belegablage.
