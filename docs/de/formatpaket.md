<!-- translated from docs/en/format-package.md sha256 26d970ed87235c25e5d66a54087a8665c0dcf504a14b66bee3c981b43dad2d9d -->
# Das Formatpaket

[English](../en/format-package.md)

Eine Anleitung für alle, die die Dateien einer Übergabe ohne ERPNext wollen: das Formatpaket **kanzleibote-format** und seine Kommandozeile. Es macht aus einer neutralen JSON-Beschreibung eines Zeitraums eines Unternehmens die Dateien, die die Kanzlei übernimmt: den Buchungsstapel im DATEV-Format, das Belegpaket mit einer Beleg-ID je Beleg oder die einfachen Belegdateien. Die Bilder dieser Seite macht `python format/scripts/make_pictures.py` aus dem erfundenen Beispiel in `format/examples/`.

## Was es ist und was nicht

- **Es ist** ein Python-Paket mit Kommandozeile, das aus den eigenen Buchhaltungsdaten Dateien in den veröffentlichten Formaten schreibt und sie vor dem Schreiben gegen die Regeln dieser Formate prüft.
- **Es ist kein** Hochladen. Es meldet sich nirgends an und versendet nichts; Sie bringen die Dateien selbst zur Kanzlei, zum Beispiel indem Sie sie in den Ordner legen, den Ihre eigene Kopie des Upload-Programms des Herstellers überwacht, angemeldet mit Ihrer eigenen persönlichen Anmeldung.
- **Es ist kein** Produkt der DATEV eG und nicht von ihr geprüft oder zertifiziert. Eine Datei, die seine Prüfungen besteht, ist dadurch nicht von den Programmen des Herstellers angenommen; prüfen Sie in der Kanzlei, dass jede Übergabe angekommen ist.
- **Es ist keine** Steuerberatung. Sie bleiben für jede Buchung und jeden Beleg verantwortlich, den Sie übergeben ([Haftungsausschluss](haftungsausschluss.md)).

## Voraussetzungen

- Python 3.14. Für die Dateien sonst nichts.
- Für die optionale Prüfung gegen das Schema des Herstellers: lxml (das Extra `schema`) und die Schemadateien in einem lokalen Cache, einmal geholt mit `python format/scripts/fetch_schemas.py`.
- Von der Kanzlei: der Bestand des Mandanten im Belegspeicher des Herstellers, Berater- und Mandantennummer, die Sachkontenlänge, der Kontenrahmen (SKR03 oder SKR04) und die Listen der Automatik- und Steuerkonten des Kontenrahmens der Kanzlei.

## Installation

Aus dem Repository zu einem Commit; der Ordner `format` ist eine eigene Distribution:

```sh
pip install "kanzleibote-format[schema] @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format"
kanzleibote-format --version
```

Ohne das Extra `schema` braucht das Paket nichts außer der Standardbibliothek von Python. Solange das Repository privat ist, braucht pip Lesezugriff darauf; ist es öffentlich, funktioniert die Zeile oben für jeden.

## Die Eingabe

Eine JSON-Datei je Zeitraum im Eingabeformat `kanzleibote-handover/1`: die Nummern des Unternehmens, die Belege mit ihren Belegbildern und die Buchungszeilen. Jedes Feld, die Regeln für Beträge und Daten und die Kompatibilitätsregel des Formats stehen auf der Seite [Eingabeformat](eingabeformat.md). Dateinamen in der Eingabe sind relativ zur JSON-Datei. Ein vollständiges erfundenes Beispiel ist `format/examples/period-2026-11/input.json`; `python format/examples/make_example_pdfs.py` schreibt seine PDFs.

## Die drei Befehle

Alle drei lesen die Eingabe, prüfen alles und weisen mit Exit-Code 2 ab, wenn etwas falsch ist; dann wird nichts geschrieben.

**check** nennt, was `build` schreiben würde, und schreibt nichts:

```sh
kanzleibote-format check period-2026-11/input.json --out out --state document-ids.json
```

![check: was geschrieben würde](../bilder/format-check.svg)

**build** schreibt das Belegpaket, den Stapel und den neuen Stand der Beleg-IDs. `--created-at` legt die Erstellungszeit für reproduzierbare Dateien fest; ohne es gilt die aktuelle Zeit:

```sh
kanzleibote-format build period-2026-11/input.json --out out --state document-ids.json
```

![build: das Paket, der Stapel und der Stand](../bilder/format-build.svg)

Übergeben Sie zuerst das Paket und importieren Sie danach den Stapel ([Übergabe](uebergabe.md#reihenfolge-von-hochladen-und-import)); das Upload-Programm übernimmt ein Paket, das im Ordner „ohne Belegtyp" des Unternehmens liegt, ohne weitere Einstellung. Für einen Bestand auf der neuen Version des Belegspeichers schreibt `build` stattdessen den Stapel ohne Verknüpfungen neben den Belegdateien ([unten](#die-neue-version-des-belegspeichers)):

![build für die neue Version des Belegspeichers: einfache Dateien und der Stapel ohne Verknüpfungen](../bilder/format-build-new-store.svg)

**plain** schreibt nur die Belegbilder, jedes nach der Rechnungsnummer in Belegfeld 1 der Zeilen seines Belegs benannt, ohne XML, Stapel und Beleg-IDs, nach denselben Prüfungen der Dateien; hier für das Beispiel mit `"store_version": "new"`:

```sh
kanzleibote-format plain period-2026-11/input-new-store.json --out plain
```

![plain: nur die Belegdateien](../bilder/format-plain.svg)

Das Paket baut Dateien und versendet nichts. Buchungen sind nur mit einem Belegpaket, das einen Bestand auf der bisherigen Version des Belegspeichers erreicht, mit ihren Belegen verknüpft; einfache Dateien, gleich wie sie in den Belegspeicher kommen (über den überwachten Ordner des Connectors oder seinen Mail-Modus oder durch eine Person, die sie herunterlädt und hochlädt), findet man dort über die Rechnungsnummer in Belegfeld 1.

Weitere Optionen von `check` und `build`: `--max-package-mb` (Teilungsgröße, Vorgabe 100, höchstens 465), `--extended-file-types` (auch BMP, CSV, DOC(X), ODT, ODS, PKCS7, RTF, TXT, XLS(X), nur für die bisherige Version des Belegspeichers) und `--reissue-changed` ([Der Stand der Beleg-IDs](#der-stand-der-beleg-ids)). `kanzleibote-format --help` listet sie auf.

## Abweisungen

Eine Abweisung nennt alle Probleme auf einmal, jedes mit der Stelle der Eingabe, die es betrifft:

![eine Abweisung mit zwei Problemen](../bilder/format-refused.svg)

Die häufigsten:

| Meldung enthält | Bedeutung und Abhilfe |
|---|---|
| `does not balance` | die Zeilen eines Belegs bewegen seinen Bruttobetrag nicht auf dem Personenkonto oder ergeben ihn nicht; korrigieren Sie die Zeilen oder den Bruttobetrag |
| `automatic account`, `second time` | ein Steuerschlüssel auf einem Automatikkonto oder ausdrückliche Steuerzeilen neben einem Automatikkonto; der Import berechnete die Steuer doppelt. Fragen Sie die Kanzlei, welche Konten Automatikkonten sind, buchen Sie auf Konten ohne Automatik oder nutzen Sie den Steuerschlüssel 40 |
| `Belegfeld 1` | die Belegnummer hat Leerzeichen, Umlaute, Punkte oder mehr als 36 Zeichen; sie ist der Schlüssel offener Posten und wird nie verändert, geben Sie deshalb eine passende `document_number` an |
| `outside the period`, `fiscal year` | ein Buchungsdatum außerhalb des Zeitraums oder ein Zeitraum außerhalb des Wirtschaftsjahrs, das mit `fiscal_year_start` beginnt |
| `files changed since document id` | die Dateien eines Belegs weichen von denen ab, für die seine Beleg-ID vergeben wurde ([unten](#der-stand-der-beleg-ids)) |
| `unknown input format` | die Eingabe nennt eine Version des Eingabeformats, die dieses Release nicht liest; aktualisieren Sie das Paket oder schreiben Sie die genannte Version |
| `not allowed`, `20 MB`, `not a PDF`, `file not found` | ein Belegbild eines Typs, einer Größe oder eines Inhalts, den der Upload nicht annimmt, oder ein falscher Pfad |

Eine Warnung hält den Bau nicht auf: Sie sagt zum Beispiel, dass ein Buchungstext auf 60 Zeichen gekürzt wurde, dass ein Beleg kein Belegbild und seine Zeilen keine Verknüpfung haben oder dass die Prüfung gegen das Schema des Herstellers ausgelassen wurde.

## Der Stand der Beleg-IDs

Der Belegspeicher nimmt eine Beleg-ID nur einmal an und übergeht ein Dokument, dessen ID er schon kennt. Der Stand der Beleg-IDs (`document-ids.json` oder die mit `--state` genannte Datei) ist deshalb das Gedächtnis, welche ID für welchen Beleg vergeben wurde:

- **Führen Sie einen Stand je Bestand** (Berater- und Mandantennummer) und bewahren Sie ihn sicher auf, bei Ihrer Buchhaltung und in deren Sicherungen. Ein Stand eines anderen Bestands wird abgewiesen. Mehrere Unternehmen bedeuten je eine Eingabe, eine Übergabe und einen Stand: Dieselbe Belegnummer in zwei Unternehmen bekommt zwei Beleg-IDs, und ein Stapel oder Paket enthält nie Belege zweier Unternehmen.
- **Löschen Sie ihn nie und beginnen Sie nie einen neuen** für einen Bestand, der schon Belege bekommen hat: Ein erneut übergebener Beleg bekäme eine neue ID und käme ein zweites Mal an.
- **Ein geänderter Beleg** wird abgewiesen: Der Speicher überginge die bekannte ID, und der neue Inhalt käme nie an. Stellen Sie die ursprüngliche Datei wieder her oder bauen Sie mit `--reissue-changed`, das eine neue ID vergibt und die alte unter `superseded` behält; das alte Dokument bleibt im Speicher und wird dort behandelt.
- `build` schreibt den neuen Stand erst, nachdem die Dateien geschrieben sind; `check` und eine Abweisung lassen ihn, wie er war.

## Die neue Version des Belegspeichers

Ein Bestand auf der neuen Version des Belegspeichers des Herstellers weist das Belegpaket über das Upload-Programm derzeit ab; der Hersteller erwartet, diese Einschränkung ab Q4/2027 aufzuheben ([Übergabe](uebergabe.md#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)). Setzen Sie `"store_version": "new"` im Abschnitt des Unternehmens: `build` schreibt dann den Stapel **ohne** Belegverknüpfungen und die Belegbilder als einfache Dateien, die beide Versionen annehmen, jede nach ihrer Rechnungsnummer benannt (`<Nummer>.pdf`, eine zweite Datei `<Nummer>_2.pdf`); Beleg-IDs werden nicht vergeben, und kein Stand wird geschrieben. Die Kanzlei findet jeden Beleg im Speicher über die Rechnungsnummer seiner Buchung. Die Umstellung auf die neue Version nimmt die Kanzlei vor, und sie lässt sich nicht rückgängig machen.

## Testzeiträume

Einen eigenen Testbestand gibt es nicht: Was hochgeladen wird, landet im echten Belegspeicher. Ein Testzeitraum (`"purpose": "test"`) wird deshalb unverwechselbar gemacht, und das Paket erzwingt es: Belegnummern beginnen mit `TEST-`, Dateinamen mit `TEST_`, Partnernamen oder Bezeichnungen mit `Test`, Buchungstexte und die Bezeichnung des Stapels mit `TEST`, und die Notiz jedes Dokuments beginnt mit `TEST - nicht buchen`. Seine Beleg-IDs stehen in einem eigenen Stand (als Vorgabe `document-ids.test.json`); ein Teststand weist einen echten Zeitraum ab und umgekehrt. Das erfundene Beispiel `format/examples/test-period/` legt seine Dokumente in den Posteingang, damit sie sich mit den geringsten Rechten entfernen lassen; `python format/examples/test-period/make_test_pdfs.py` schreibt seine PDFs mit der Zeile „TEST – KEIN ECHTER BELEG – NICHT BUCHEN" auf jeder Seite. Sein Stapel ist für das Prüfprogramm des Herstellers gedacht und darf nicht importiert werden.

## Fehlersuche

- **`warning: document.xml was not checked against the vendor's schema`**: lxml fehlt oder das Schema liegt nicht im Cache. Installieren Sie das Extra `schema` und führen Sie `python format/scripts/fetch_schemas.py` aus; mit `KANZLEIBOTE_XSD_DIR` nutzen Sie einen anderen Ordner.
- **`SHA-256 mismatch`** beim Holen des Schemas: Der Hersteller hat unter derselben Adresse eine neue Version veröffentlicht; prüfen Sie das Developer Portal und übergeben Sie die neue Adresse und den Hash mit `--url` und `--sha256`.
- **`character … cannot be written in code page Windows-1252`**: Der Stapel wird in Windows-1252 geschrieben; ersetzen Sie das Zeichen im Buchungstext.
- **Mehrere Pakete statt einem**: Ein Paket fasst höchstens 4999 Dokumente, 5000 Dateien und die Größengrenze; die Teile heißen `package-<Zeitraum>-partNN.zip` und gehören alle zur Übergabe.
- **Ein Beleg kam doppelt oder gar nicht an**: Vergleichen Sie den Stand der Beleg-IDs mit dem Speicher; bearbeiten Sie den Stand nie von Hand.
