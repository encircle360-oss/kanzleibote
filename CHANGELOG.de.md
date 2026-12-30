<!-- translated from CHANGELOG.md sha256 5632c6a72b28f4da9345c3fa08b07942d62f986036a2f93b7b4de6ae52fa2e5a -->
# Änderungen

[English](CHANGELOG.md)

Alle nennenswerten Änderungen an Kanzleibote stehen in dieser Datei. Das Format folgt [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), die Versionen folgen [Semantic Versioning](https://semver.org/lang/de/). Diese Datei ist der deutsche Spiegel von [CHANGELOG.md](CHANGELOG.md); eine Änderung wird im selben Pull Request in beide eingetragen.

## [Unreleased]

### Hinzugefügt

- Das Repository mit seiner Lizenz, den READMEs auf Englisch und Deutsch mit dem, was Kanzleibote ist und was nicht, den Dokumentationsseiten Überblick, Entwicklung und Haftungsausschluss in beiden Sprachen, den Regeln für Beiträge, den Lintern und den Sicherheitsprüfungen.
- Das Formatpaket kanzleibote-format in `format/`, für sich installierbar: der Buchungsstapel im DATEV-Format, das Belegpaket mit einer Beleg-ID je Beleg, die einfachen Belegdateien und der Stand der Beleg-IDs, aus dem dokumentierten Eingabeformat `kanzleibote-handover/1`, mit der Kommandozeile `check`, `build` und `plain`, dem Holen des Schemas des Herstellers in einen lokalen Cache den Seiten Das Formatpaket (eine Anleitung mit Bildern, die `format/scripts/make_pictures.py` macht), Übergabe und Eingabeformat in beiden Sprachen.
- Für einen Bestand auf der neuen Version des Belegspeichers baut das Formatpaket den Stapel ohne Belegverknüpfungen neben den einfachen Dateien, und einfache Dateien sind nach der Rechnungsnummer benannt.
- Der Stand der Beleg-IDs liegt außerhalb des Ausgabeordners, eine Datei je Bestand im Datenordner des Benutzers; er wird mit den neuen IDs als ausstehend vermerkt gespeichert, bevor eine Datei geschrieben wird, und danach bestätigt, ein Bau hält eine Sperre darauf, er verzeichnet jeden übergebenen Beleg, mit oder ohne ID, und er ist nach der optionalen `source` des Belegs geordnet; Stände des Formats `kanzleibote-document-ids/1` werden gelesen und als `/2` zurückgeschrieben.
- Ein Schreibvorgang entfernt nur die Dateien, die ein früherer Schreibvorgang desselben Zeitraums in den Ordner gelegt hat, und schreibt alle Dateien einer Übergabe oder keine; ein Stand im Ausgabeordner wird abgewiesen.
- Eine Rechnung ohne Belegbild wird abgewiesen, außer die Eingabe gibt sie mit einer Begründung frei; eine Zeile, deren Konto ihrem Gegenkonto gleicht, wird abgewiesen, ein Personenkonto gegen ein Personenkonto wird gewarnt; Buchungstexte außerhalb von Windows-1252 werden mit Warnung umgeschrieben; die optionalen Felder Kostenstelle, EU-USt-IdNr., Leistungsdatum und Fälligkeit einer Zeile und das Datum auf dem Beleg; die Option, die Prüfung gegen das Schema des Herstellers zu verlangen; eigene Exit-Codes für falsche Verwendung, einen gehaltenen Stand und Dateifehler.
- Die Frappe-App mit Arbeitsbereich, Eintrag in der Leiste, Infobox, deutschen Übersetzungen und der Prüfung der Mindestversion 16.52.0 von Frappe und ERPNext bei Installation und Migration, und ihre Leseseite: die Eingabe einer Übergabe aus den gebuchten Belegen und Hauptbucheinträgen von ERPNext, die Regel, die die Einträge jedes Belegs zu Zeilen gegen seine Partei, sein Bankkonto oder ein Verrechnungskonto macht, je Konto saldiert, mit der Rechnung, die jede Zahlungszeile ausgleicht, in Belegfeld 1, Kostenstellen, Fälligkeitsdaten und der EU-USt-IdNr. innergemeinschaftlicher Lieferungen, die Freigaben von Rechnungen ohne Bild, die Abweisungen je Beleg mit ihrem Ausweg, die Forderung des unveränderlichen Hauptbuchs und die Seite ERPNext in beiden Sprachen.
