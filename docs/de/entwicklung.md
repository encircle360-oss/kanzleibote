<!-- translated from docs/en/development.md sha256 ef86cf83b8000fc49d6c15807071f711d4e2bcabe99e6dc38215a56b91541818 -->
# Entwicklung

[English](../en/development.md)

## Aufbau

Das Repository enthält drei Teile mit einer Version:

- die Frappe-App im Wurzelverzeichnis als Python-Paket `kanzleibote`; ihre Module ohne Frappe-Import werden ohne Bench getestet und zu 100 % ihrer Zeilen und Zweige abgedeckt, die Module, die eine Site lesen und schreiben, werden in der CI auf einer Site mit ERPNext 16 getestet;
- der Dienst Kanzleibote Connector, ein Gradle-Projekt in `connector/`; Gradle-Befehle laufen dort;
- der Desktop in `desktop/`, ein Container-Build mit seinen Skripten.

## Tests und Linter

Im Wurzelverzeichnis des Repositorys:

```sh
python -m pip install -r requirements-dev.txt
pytest
pre-commit run --all-files
```

Jeder Teil bringt seine eigenen Tests und seinen eigenen CI-Workflow mit, wenn er hinzukommt.

## Dateien anderer Hersteller

Keine Datei eines anderen Herstellers wird eingecheckt: kein Programm, kein Installer, keine Schemadatei, keine Musterdatei eines Developer Portals. Ein Test, der eine solche Datei braucht, holt sie in der CI bei ihrem Herausgeber, prüft einen festgelegten Hash und legt sie in einem lokalen Cache ab; kann sie nicht geholt werden, wird der Test mit einem Grund übersprungen, der das sagt. `.gitignore` weist Schemadateien zur Erinnerung ab.

## Übersetzungen

Die Benutzeroberfläche hat englische Quelltexte und deutsche Übersetzungen. Die Dokumentation ist englisch unter `docs/en/` mit einem deutschen Spiegel unter `docs/de/`; `README.md` und `CHANGELOG.md` haben `README.de.md` und `CHANGELOG.de.md`. Die erste Zeile einer deutschen Seite nennt den SHA-256 der englischen Seite, aus der sie übersetzt wurde, so dass `test_docs.py` fehlschlägt, wenn sich eine englische Seite ändert, bis ihr Spiegel folgt; der fehlschlagende Test zeigt die zu schreibende Zeile.

## Eine Änderung

Jede Änderung kommt über einen Pull Request mit grüner CI nach `main`: zuerst ein Commit mit dem fehlschlagenden Test, dann der Commit, der ihn bestehen lässt, mit der Dokumentation in beiden Sprachen und dem Eintrag in beiden Changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
