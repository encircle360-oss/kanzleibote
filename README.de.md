<!-- translated from README.md sha256 80ffbcbc25a39f5c16c0dffcbc0846a81653ed241db99289922658131cedc125 -->
<div align="center">

# Kanzleibote

**Übergibt die Buchhaltung eines Unternehmens aus ERPNext 16 an seine Steuerkanzlei: einmal je Zeitraum einen Buchungsstapel und die Belegbilder, jede Buchung mit ihrem Beleg verknüpft.**

Teil von [ERP-Germany](https://github.com/encircle360-oss/erp-germany), dem freien ERP für deutsche Unternehmen, gebaut auf ERPNext.

[![Linters](https://github.com/encircle360-oss/kanzleibote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/kanzleibote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/kanzleibote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/kanzleibote/actions/workflows/security.yml)
[![Last commit](https://img.shields.io/github/last-commit/encircle360-oss/kanzleibote?label=Last%20commit)](https://github.com/encircle360-oss/kanzleibote/commits/main)
[![License](https://img.shields.io/github/license/encircle360-oss/kanzleibote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[Stand](#stand) · [Was das ist und was nicht](#was-das-ist-und-was-nicht) · [Dokumentation](#dokumentation) · [Gemeinschaft](#mitmachen-und-gemeinschaft) · [English](README.md)

</div>

> **Stand: in Entwicklung, noch nicht einsatzbereit.** Kanzleibote steht vor 1.0 und ist noch nicht im regelmäßigen Einsatz. Was es schon gibt, steht unter [Stand](#stand).

**Welcher Teil wofür:**

- **Ich nutze ERPNext:** die Frappe-App `kanzleibote`, die jede Übergabe aus den eigenen Datensätzen von ERPNext baut.
- **Ich habe ein anderes System und will Belege über HTTP übergeben:** Kanzleibote Connector mit dem Desktop. Der Connector legt die Dateien in den Ordner, den Ihre eigene Kopie des Upload-Programms des Herstellers überwacht; er ist keine Schnittstelle des oder zum Dienst des Herstellers, und jedes Unternehmen betreibt ihn für sich selbst mit seiner eigenen persönlichen Anmeldung.
- **Ich brauche nur die Dateien (Paket und Stapel) und lade sie selbst hoch:** das Formatpaket [kanzleibote-format](format/README.md) und seine Kommandozeile, für sich installiert, aus einer neutralen JSON-Eingabe.

Kanzleibote übergibt die Buchhaltung eines Unternehmens an seine Steuerkanzlei. Viele deutsche Kanzleien arbeiten mit den Programmen der DATEV eG; sie übernehmen die Buchungen eines Zeitraums als Buchungsstapel im DATEV-Format, einer Datei, die sie importieren, und lesen die Belegbilder im Belegspeicher des Unternehmens bei DATEV. Kanzleibote baut beides aus den eigenen Datensätzen von ERPNext: je Zeitraum eine Übergabe mit dem Stapel, den Belegbildern und einer Beleg-ID je Beleg, die jede Buchung mit ihrem Bild verknüpft. „Bote“ steht für den Überbringer; der Name folgt der Benennung der Schwesterprojekte.

Eine Übergabe kann die Kanzlei auf mehr als einem Weg erreichen. Der erste Übergabeweg ist das Hochladen der Belegbilder mit dem kostenlosen Windows-Upload-Programm des Herstellers, das jedes Unternehmen selbst betreibt, mit seiner eigenen persönlichen Anmeldung, in einem Container neben seinem ERPNext. Weitere, etwa ein Herunterladen durch eine Person, sollen nach demselben Muster folgen.

## Woraus Kanzleibote besteht

- **Die Frappe-App `kanzleibote`** im Wurzelverzeichnis des Repositorys: Sie liest die gebuchten Belege eines Unternehmens und ihre Hauptbucheinträge für einen Zeitraum und baut die Übergabe. Sie baut die neutrale Eingabe des Formatpakets und überlässt ihm die Dateien.
- **Das Formatpaket kanzleibote-format** in `format/`: ein eigenes Python-Paket mit Kommandozeile, ohne Frappe, das aus einer neutralen JSON-Eingabe den Buchungsstapel, das Belegpaket mit seinen Beleg-IDs und die einfachen Belegdateien schreibt ([Eingabeformat](docs/de/eingabeformat.md)).
- **Kanzleibote Connector** in `connector/`: ein kleiner Dienst (Java 25, Spring Boot, GraalVM Native Image), der die Dateien einer Übergabe annimmt, prüft und jede einzeln atomar in den Ordner legt, den das Upload-Programm überwacht. Er meldet für jede Datei, ob sie wartet, hochgeladen oder abgelehnt wurde, mit dem Grund, den das Upload-Programm protokolliert hat.
- **Der Desktop** in `desktop/`: ein Container, der das Upload-Programm unter Wine ausführt, mit einer Fernansicht im Browser für die Person, die sich anmeldet. Er enthält keine Datei des Herstellers: Das Programm wird beim ersten Start nur geholt, wenn der Nutzer die Bedingungen des Herstellers annimmt.

## Was das ist und was nicht

DATEV, DATEV Unternehmen online, DATEV Belege online und DATEV Belegtransfer sind Marken der DATEV eG. Kanzleibote ist unabhängig und wird von der DATEV eG weder entwickelt noch freigegeben, zertifiziert, unterstützt oder empfohlen. Es enthält keine DATEV-Software, keine DATEV-Schemadateien und keine anderen Inhalte des DATEV Developer Portals. Die Namen dienen nur der Angabe, mit welchen Programmen und Dateiformaten Kanzleibote arbeitet.

- **Es ist** Software, die aus der eigenen Buchhaltung eines Unternehmens Dateien in veröffentlichten Formaten schreibt, und ein Container-Aufbau, in dem ein Unternehmen das Upload-Programm des Herstellers für sich selbst betreibt.
- **Es ist nicht** ein Produkt des Herstellers, nicht vom Hersteller geprüft oder zertifiziert und keine Schnittstelle zu den Online-Diensten des Herstellers. Eine Datei, die die Prüfungen von Kanzleibote besteht, ist dadurch nicht von den Programmen des Herstellers angenommen.
- **Jedes Unternehmen nutzt seine eigene Anmeldung.** Das Upload-Programm betreibt das Unternehmen selbst, unter seinem eigenen Vertrag, mit der persönlichen Anmeldung einer Person dieses Unternehmens, die sich von Hand anmeldet. Kanzleibote gibt diese Anmeldung nie ein, speichert sie nie für sich und gibt sie nie weiter, und nichts darin klickt oder tippt im Fenster des Upload-Programms. Es für andere Unternehmen zu betreiben oder die Anmeldung einer anderen Person zu halten, ist nicht sein Zweck.
- **Es werden keine Dateien des Herstellers mitgeliefert.** Weder dieses Repository noch ein daraus gebautes Image enthält das Upload-Programm, die Laufzeiten, die es braucht, oder die Schemadateien des Herstellers. Der Desktop holt das Programm und die Laufzeiten von Microsoft erst bei ihren Herausgebern, wenn der Nutzer den Annahmeschalter setzt, der die Nutzungsbedingungen des Herstellers und die Lizenz von Microsoft nennt. Die Tests holen die Schemadateien mit festgelegtem Hash vom Portal des Herstellers.
- **Der Hersteller kann seine Programme jederzeit ändern**, so dass Kanzleibote nicht mehr funktioniert. Prüfen Sie bei der Kanzlei, dass jede Übergabe angekommen ist, bevor Sie sich darauf verlassen.

## Stand

**Stand: in Entwicklung, noch nicht einsatzbereit.** Dieses Repository enthält die Lizenz, die Dokumentation, die Regeln zum Mitmachen, die Linter und die Sicherheitsprüfungen sowie die hier aufgeführten Teile.

- **Desktop und Beispiele zur Bereitstellung:** der Desktop-Container für das Upload-Programm (keine Dateien des Herstellers; Download erst nach dem Annahmeschalter), die Beispiele zur Bereitstellung für die Desktop-Form und die Mail-Form, jeweils mit Compose und Kubernetes ([Desktop](docs/de/desktop.md), [Bereitstellung](docs/de/bereitstellung.md)). In der CI ohne das Programm des Herstellers gebaut und geprüft; die Kubernetes-Beispiele sind in keinem Cluster gelaufen.

- **Formatpaket** (`format/`): der Buchungsstapel, das Belegpaket mit Beleg-IDs, die nach der Rechnungsnummer benannten einfachen Belegdateien (mit einem Stapel ohne Verknüpfungen für die neue Version des Belegspeichers) und der Stand der Beleg-IDs, aus dem Eingabeformat `kanzleibote-handover/1`, mit der Kommandozeile `check`, `build` und `plain`; ohne Bench getestet, gegen das Schema des Herstellers, wo es sich holen lässt. Ein Stapel mit Verknüpfungen wurde in einer Kanzlei importiert und öffnete seine Belege; was noch offen ist, steht auf der Seite [Übergabe](docs/de/uebergabe.md#was-nicht-geprüft-ist).
- **App, Datenmodell und Übergabe** (`kanzleibote/`): je Unternehmen die Einstellungen Steuerkanzlei mit Konten und Kostenstellen als Verknüpfungen, eine Übergabe je Unternehmen und Zeitraum, die in Hintergrundjobs erstellt und gebucht wird, ihre Ablehnungen mit dem Ausweg zeigt, Freigaben mit Grund annimmt, ihre genaue Eingabe und ihre Dateien aufbewahrt und zum Download anbietet, und das Verzeichnis der Belegkennungen mit einer gültigen Kennung je Beleg, die die Datenbank sicherstellt; die Rollen Kanzleibote Manager und Kanzleibote User, beschränkt durch User Permission auf Company ([Anleitung](docs/de/anleitung.md)). Dateien, deren Weg es sagt, gehen je einmal an den Kanzleibote Connector, und ihre Status werden abgeholt. Die Website-Benutzer der Kanzlei laden die gebuchten Übergaben der Unternehmen, die ihre Zugänge nennen, auf einer eigenen Seite herunter, jeder Download geprüft und protokolliert.
- **App, Leseseite** (`kanzleibote/`): die App mit Arbeitsbereich, Eintrag in der Leiste und Infobox; sie baut die Eingabe einer Übergabe für ein Unternehmen und einen Zeitraum aus den gebuchten Sales Invoices, Purchase Invoices, Journal Entries und Payment Entries und ihren Hauptbucheinträgen, macht die Einträge jedes Belegs zu Zeilen gegen seine Partei (oder sein Bankkonto), die ausgeglichen sind und keinen Steuerschlüssel tragen, braucht das unveränderliche Hauptbuch und weist je Beleg ab, was sie nicht ohne Raten übergeben kann ([ERPNext](docs/de/erpnext.md)). Die Unternehmensnummern kommen aus den Einstellungen Steuerkanzlei des Unternehmens.
- **Kanzleibote Connector:** legt per HTTP übergebene Dateien in den Ordner, den das Upload-Programm überwacht, für jedes erlaubte Unternehmen und meldet je Datei, ob sie wartet, hochgeladen oder abgelehnt ist, mit Grund und Code des Programms ([Doku](docs/de/connector.md)).

## Voraussetzungen

- Frappe 16 und ERPNext 16, jeweils mindestens 16.52.0 (das Entfernen der App nutzt eine Funktion der Leiste, die Frappe ab 16.52.0 hat); Installation und Migration weisen ältere Versionen ab. Unterstützt wird nur die aktuelle Hauptversion.
- Python 3.14 für die App; Java 25 und GraalVM zum Bauen des Connectors; eine Container-Laufzeit für den Desktop.

## Dokumentation

- [Überblick](docs/de/index.md): was eine Übergabe ist und wie die Teile zusammenpassen
- [Das Formatpaket](docs/de/formatpaket.md): eine Anleitung zu kanzleibote-format und seiner Kommandozeile, mit Beispielen
- [Übergabe](docs/de/uebergabe.md): was die Dateien enthalten, was die Formate verlangen, die getroffenen Entscheidungen und was nicht geprüft ist
- [Eingabeformat](docs/de/eingabeformat.md): die neutrale Eingabe des Formatpakets, Feld für Feld, und ihre Kompatibilitätsregel
- [Anleitung](docs/de/anleitung.md): die Einstellungen eines Unternehmens, eine Übergabe vom Entwurf bis zum Download, Freigaben, Belegkennungen und der Buchungszeitraum
- [ERPNext](docs/de/erpnext.md): was die App liest, die Regel von Hauptbucheinträgen zu Zeilen, was sie abweist und wo die Unternehmensnummern ihren Platz haben
- [Entwicklung](docs/de/entwicklung.md): Tests, Linter, Übersetzungen und wie eine Änderung nach `main` kommt
- [Haftungsausschluss](docs/de/haftungsausschluss.md): keine Gewährleistung, keine Steuerberatung, die Bedingungen des Herstellers und die Verantwortung für jede Übergabe
- [Mitmachen](CONTRIBUTING.md), [Hinweise für Coding-Agenten](AGENTS.md), [Sicherheit](SECURITY.md)

## Mitmachen und Gemeinschaft

### Beiträge sind willkommen

Kanzleibote lebt davon, dass Menschen mit anderen Kanzleien, Kontenrahmen und Unternehmen mitmachen. Sie können

- **Maintainer werden**, für einen Teil oder das ganze Projekt,
- **Pull Requests öffnen** für Korrekturen, Zuordnungen und Dokumentation,
- **testen**, besonders mit anderen Kontenrahmen, Steuerfällen und Kanzleien als unseren,
- **Dokumentation und Beispiele verbessern**,
- **Probleme melden** oder Funktionen vorschlagen.

Jeder Beitrag zählt.

### So geht es

1. Repository forken und einen Branch anlegen
2. Die Änderung mit ihren Tests schreiben (Test zuerst, siehe [Mitmachen](CONTRIBUTING.md))
3. Lokal prüfen: `pre-commit run --all-files` und `pytest`
4. Einen Pull Request mit kurzer Beschreibung und der Quelle der Regel öffnen, der er folgt
5. Gemeinsam durch das Review gehen, bis es passt

### Maintainer werden

Wer dauerhaft Verantwortung übernehmen will, zeigt das am besten durch Pull Requests und Hilfe in Issues und Diskussionen und schreibt dann an **oss@encircle360.com**.

Wer die Projekte nutzt, steht bei ERP-Germany unter [Adopters](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Unterstützung und professionelle Dienste

### Unterstützung aus der Gemeinschaft

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) für den direkten Austausch mit Maintainern und Nutzern
- **Issues:** [Probleme und Wünsche zu Kanzleibote](https://github.com/encircle360-oss/kanzleibote/issues)
- **Diskussionen:** [Fragen und Austausch](https://github.com/encircle360-oss/kanzleibote/discussions)
- **Probleme in ERPNext oder Frappe selbst** bitte beim jeweiligen Projekt melden: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professionelle Unterstützung

Für Hilfe beim Betrieb Ihres eigenen Kanzleiboten für Ihr Unternehmen, bei der Einrichtung der Übergabe mit Ihrer Kanzlei und für Schulungen: **hello@encircle360.com**. Kanzleibote ist kein Dienst, der für andere betrieben wird; jedes Unternehmen betreibt seinen eigenen.

## Haftungsausschluss

Kanzleibote wird ohne jede Gewährleistung und, soweit das Gesetz es erlaubt, ohne Haftung bereitgestellt (Abschnitte 15 und 16 der [Lizenz](LICENSE)). Kanzleibote ist Software, keine Steuerberatung. Wer es betreibt, bleibt für jede Buchung und jeden Beleg verantwortlich, die der Kanzlei übergeben werden, und dafür, die Programme des Herstellers nach dessen Bedingungen zu nutzen. Es steht vor 1.0 und ist noch nicht im regelmäßigen Einsatz. Was das im Einzelnen bedeutet, steht auf der Seite [Haftungsausschluss](docs/de/haftungsausschluss.md).

Kanzleibote ist kein Angebot der Frappe Technologies Pvt. Ltd. oder der DATEV eG und mit keiner von beiden verbunden. ERPNext ist eine Marke der Frappe Technologies Pvt. Ltd.; DATEV ist eine Marke der DATEV eG.

## Lizenz

Kanzleibote ist freie Software unter der [GNU Affero General Public License v3.0 oder später](LICENSE) (AGPL-3.0-or-later), von der encircle360 GmbH und allen Mitwirkenden.

Einführung, Betrieb und Unterstützung: [encircle360.com](https://encircle360.com/?ref=kanzleibote)
