<!-- translated from docs/en/development.md sha256 c0e5d9035ea6c5019c9790f60e81bff5c07882d4010e76169baea061581cc179 -->
# Entwicklung

[English](../en/development.md)

## Aufbau

Das Repository enthält vier Teile; das Formatpaket hat eine eigene Version, die anderen drei teilen eine:

- die Frappe-App im Wurzelverzeichnis als Python-Paket `kanzleibote`; ihre Module ohne Frappe-Import werden ohne Bench getestet und zu 100 % ihrer Zeilen und Zweige abgedeckt, die Module, die eine Site lesen und schreiben, werden in der CI auf einer Site mit ERPNext 16 getestet;
- das Formatpaket kanzleibote-format in `format/`, eine eigene Distribution mit eigener `pyproject.toml`, eigenen Tests und einer Abdeckungsgrenze von 100 %; seine Tests laufen mit `python -m pytest --cov` in `format/`, nach `python scripts/fetch_schemas.py` für die Tests gegen das Schema des Herstellers;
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

## Das Formatpaket als Abhängigkeit

Die App nennt das Formatpaket in `pyproject.toml` als `kanzleibote-format @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format`, einen Commit dieses Repositorys, dessen Ordner `format/` sie braucht, bis das Formatpaket ein Release hat. Auf eine Änderung an `format/`, die die App nutzt, folgt ein Commit, der diese Festlegung auf ihn verschiebt. Die Tests ohne Bench installieren `./format` aus dem Checkout, und der Job mit der Frappe-Site installiert es aus dem Checkout über den festgelegten Commit, so dass die Tests der Site immer gegen das Formatpaket desselben Commits laufen. Ein festgelegter Commit eines Branches bleibt erreichbar, wenn der Branch mit einem Merge-Commit gemergt wird; die Festlegung wandert dann auf den Merge-Commit auf `main`. Solange das Repository privat ist, lässt der Job mit der Frappe-Site git dieses Repository mit dem Token des Laufs holen, nur für dieses Repository; ist es öffentlich, entfallen diese zwei Zeilen des Jobs, und jeder kann die App so, wie sie ist, mit bench installieren.

## Dateien anderer Hersteller

Keine Datei eines anderen Herstellers wird eingecheckt: kein Programm, kein Installer, keine Schemadatei, keine Musterdatei eines Developer Portals. Ein Test, der eine solche Datei braucht, holt sie in der CI bei ihrem Herausgeber, prüft einen festgelegten Hash und legt sie in einem lokalen Cache ab; kann sie nicht geholt werden, wird der Test mit einem Grund übersprungen, der das sagt. `.gitignore` weist Schemadateien zur Erinnerung ab.

## Bilder des Desks

Die Bilder der [Anleitung](anleitung.md) unter `docs/bilder/en` und `docs/bilder/de` nehmen die Browsertests des Frappe-Site-Jobs auf (`kanzleibote/tests/e2e`), von den eigenen Formularen der App auf der Site der CI mit den erfundenen Übergaben aus `kanzleibote/tests/e2e_data.py`, einmal mit dem Desk auf Englisch und einmal auf Deutsch. Der Job bewahrt sie in seinem Artefakt `browser-tests-<frappe>` unter `pictures/` auf; auf eine Änderung an einem Formular folgt ein Commit, der die Bilder des aktuellen Laufs nach `docs/bilder` kopiert. Kein Bild zeigt ein Programm oder eine Seite des Herstellers.

## Übersetzungen

Die Benutzeroberfläche hat englische Quelltexte und deutsche Übersetzungen. Die Dokumentation ist englisch unter `docs/en/` mit einem deutschen Spiegel unter `docs/de/`; `README.md` und `CHANGELOG.md` haben `README.de.md` und `CHANGELOG.de.md`. Die erste Zeile einer deutschen Seite nennt den SHA-256 der englischen Seite, aus der sie übersetzt wurde, so dass `test_docs.py` fehlschlägt, wenn sich eine englische Seite ändert, bis ihr Spiegel folgt; der fehlschlagende Test zeigt die zu schreibende Zeile.

## Eine Änderung

Jede Änderung kommt über einen Pull Request mit grüner CI nach `main`: zuerst ein Commit mit dem fehlschlagenden Test, dann der Commit, der ihn bestehen lässt, mit der Dokumentation in beiden Sprachen und dem Eintrag in beiden Changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
