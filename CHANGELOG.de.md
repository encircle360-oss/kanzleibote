<!-- translated from CHANGELOG.md sha256 c37fd63ed7b44f997506185b10df99d05762923a386cdbf6118fee06dda5cebe -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Das Formatpaket kanzleibote-format in `format/`, für sich installierbar: der Buchungsstapel im DATEV-Format, das Belegpaket mit einer Beleg-ID je Beleg, die einfachen Belegdateien und der Stand der Beleg-IDs, aus dem dokumentierten Eingabeformat `kanzleibote-handover/1`, mit der Kommandozeile `check`, `build` und `plain`, dem Holen des Schemas des Herstellers in einen lokalen Cache den Seiten Das Formatpaket (eine Anleitung mit Bildern, die `format/scripts/make_pictures.py` macht), Übergabe und Eingabeformat in beiden Sprachen.
- Für einen Bestand auf der neuen Version des Belegspeichers baut das Formatpaket den Stapel ohne Belegverknüpfungen neben den einfachen Dateien, und einfache Dateien sind nach der Rechnungsnummer benannt.
