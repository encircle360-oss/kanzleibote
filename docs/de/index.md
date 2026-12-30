<!-- translated from docs/en/index.md sha256 e5bfc48aaae2b18ef8603cfad609abfe67b131f3740c58837f9e5d8d71760f2f -->
# Dokumentation von Kanzleibote

[English](../en/index.md)

Kanzleibote übergibt die Buchhaltung eines Unternehmens aus ERPNext 16 an seine Steuerkanzlei. Es steht vor 1.0, und es ist noch nicht im regelmäßigen Einsatz ([README](../../README.de.md)).

## Die Übergabe

Eine Übergabe ist, was ein Unternehmen seiner Kanzlei für einen Zeitraum gibt:

- **den Buchungsstapel**, eine Datei im DATEV-Format mit einer Zeile je Buchung, die die Kanzlei in ihr Rechnungswesen-Programm importiert;
- **die Belegbilder**, die Rechnungs-PDFs und Quittungen hinter den Buchungen;
- **eine Beleg-ID je Beleg**, die der Stapel in der Zeile jeder Buchung trägt und der Belegspeicher auf der Seite der Kanzlei am Bild, so dass jede Buchung ihr Bild öffnet.

Eine Beleg-ID gilt nur einmal: Hat der Belegspeicher sie gesehen, nimmt er unter ihr nie wieder einen anderen Beleg an. Kanzleibote vergibt jede ID deshalb einmal, merkt sie sich und übergibt eine Korrektur nach einer Übergabe als späteren Eintrag, nie als Ersatz.

## Übergabewege

Eine Übergabe wird einmal gebaut und kann die Kanzlei auf einem Übergabeweg erreichen. Der erste Weg ist das Hochladen der Belegbilder mit dem kostenlosen Windows-Upload-Programm des Herstellers, das das Unternehmen selbst in einem Container betreibt: Der Connector legt die Dateien in den Ordner, den das Programm überwacht, und meldet, was das Programm mit jeder davon getan hat. Weitere Wege, etwa ein Herunterladen durch eine Person, sollen nach demselben Muster folgen.

## Die Teile

| Teil | Wo | Was er tut |
|---|---|---|
| Frappe-App `kanzleibote` | Wurzel des Repositorys | liest die Belege und Hauptbucheinträge eines Unternehmens für einen Zeitraum und baut die Übergabe |
| Kanzleibote Connector | `connector/` | nimmt die Dateien einer Übergabe an, prüft sie, legt sie in den überwachten Ordner und meldet das Ergebnis je Datei |
| Desktop | `desktop/` | führt das Upload-Programm unter Wine für die eigene Anmeldung des Unternehmens aus, mit einer Fernansicht im Browser |

## Was das ist und was nicht

Kanzleibote ist unabhängig von der DATEV eG und enthält keine Datei von DATEV: kein Programm, keine Schemadatei, keine anderen Inhalte des DATEV Developer Portals. Jedes Unternehmen betreibt das Upload-Programm selbst, mit seinem eigenen Vertrag und der persönlichen Anmeldung einer seiner Personen, und nimmt die Bedingungen des Herstellers über einen ausdrücklichen Schalter an, bevor etwas vom Hersteller geholt wird. Nichts in Kanzleibote bedient das Fenster des Upload-Programms oder seine Anmeldung. Die Einzelheiten stehen im [README](../../README.de.md#was-das-ist-und-was-nicht) und auf der Seite [Haftungsausschluss](haftungsausschluss.md).

## Seiten

- [Das Formatpaket](formatpaket.md): eine Anleitung zu kanzleibote-format und seiner Kommandozeile, mit Beispielen
- [Übergabe](uebergabe.md): was die Dateien enthalten, was die Formate verlangen, die getroffenen Entscheidungen und was nicht geprüft ist
- [Eingabeformat](eingabeformat.md): die neutrale Eingabe des Formatpakets, Feld für Feld, und ihre Kompatibilitätsregel
- [Anleitung](anleitung.md): die Einstellungen eines Unternehmens, eine Übergabe vom Entwurf bis zum Download, Freigaben, Belegkennungen und der Buchungszeitraum
- [ERPNext](erpnext.md): was die App liest, die Regel von Hauptbucheinträgen zu Zeilen, was sie abweist und wo die Unternehmensnummern ihren Platz haben
- [Kanzleibote Connector](connector.md): Dateien für ein Unternehmen per HTTP an den überwachten Ordner übergeben, Unternehmen und Arten, Zustände, Fehlersuche
- [Den Connector ohne Container betreiben](ohne-container.md): das Jar und das native Programm, glibc, eine systemd-Unit
- [Entwicklung](entwicklung.md): Tests, Linter, Übersetzungen und wie eine Änderung nach `main` kommt
- [Desktop](desktop.md): der Container für das Upload-Programm, sein Annahmeschalter und die Sicherheit seines Wine-Volumes
- [Anmeldung](anmeldung.md): die Anmeldung am Upload-Programm, Schritt für Schritt
- [Bereitstellung](bereitstellung.md): die Desktop-Form und die Mail-Form, mit Compose und mit Kubernetes
- [Haftungsausschluss](haftungsausschluss.md): keine Gewährleistung, keine Steuerberatung, die Bedingungen des Herstellers und die Verantwortung für jede Übergabe
