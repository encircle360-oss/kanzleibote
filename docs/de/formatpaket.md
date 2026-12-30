<!-- translated from docs/en/format-package.md sha256 67f33c650253d750d35f4c17553e053f62d1b158364f86c04b07253ee91d74ad -->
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

Alle drei lesen die Eingabe, prüfen alles und weisen mit Exit-Code 2 ab, wenn etwas falsch ist; dann wird nichts geschrieben. Die übrigen Exit-Codes: 3 bei falscher Verwendung der Kommandozeile, 4, wenn ein anderer Bau desselben Bestands den Stand hält ([unten](#der-stand-der-beleg-ids)), 5, wenn eine Datei nicht gelesen oder geschrieben werden konnte; die Dateien einer Übergabe werden dann vollständig oder gar nicht geschrieben.

**check** nennt, was `build` schreiben würde, und schreibt nichts:

```sh
kanzleibote-format check period-2026-11/input.json --out out --state document-ids.json
```

![check: was geschrieben würde](../bilder/format-check.svg)

**build** schreibt das Belegpaket, den Stapel und den neuen Stand der Beleg-IDs. `--created-at` legt die Erstellungszeit für reproduzierbare Dateien fest; ohne es gilt die aktuelle Zeit. `--require-schema` weist eine Übergabe ab, deren `document.xml` sich nicht gegen das Schema des Herstellers prüfen lässt, statt zu warnen:

```sh
kanzleibote-format build period-2026-11/input.json --out out --state document-ids.json
```

![build: das Paket, der Stapel und der Stand](../bilder/format-build.svg)

Übergeben Sie zuerst das Paket und importieren Sie danach den Stapel ([Übergabe](uebergabe.md#reihenfolge-von-hochladen-und-import)); das Upload-Programm übernimmt ein Paket, das im Ordner „ohne Belegtyp" des Unternehmens liegt, ohne weitere Einstellung. Für einen Bestand auf der neuen Version des Belegspeichers schreibt `build` stattdessen den Stapel ohne Verknüpfungen neben den Belegdateien ([unten](#die-neue-version-des-belegspeichers)):

![build für die neue Version des Belegspeichers: einfache Dateien und der Stapel ohne Verknüpfungen](../bilder/format-build-new-store.svg)

**plain** schreibt nur die Belegbilder, jedes nach der eigenen Nummer seines Belegs benannt (seine `document_number`, etwa die Rechnungsnummer eines Lieferanten, sonst seine `number`; nie das Belegfeld 1 seiner Zeilen, das bei einer Zahlung die Rechnung nennt, die sie ausgleicht), ohne XML, Stapel und Beleg-IDs, nach denselben Prüfungen der Dateien; hier für das Beispiel mit `"store_version": "new"`:

```sh
kanzleibote-format plain period-2026-11/input-new-store.json --out plain
```

![plain: nur die Belegdateien](../bilder/format-plain.svg)

Das Paket baut Dateien und versendet nichts. Buchungen sind nur mit einem Belegpaket, das einen Bestand auf der bisherigen Version des Belegspeichers erreicht, mit ihren Belegen verknüpft. Einfache Dateien, gleich wie sie in den Belegspeicher kommen (über den überwachten Ordner des Connectors oder seinen Mail-Modus oder durch eine Person, die sie herunterlädt und hochlädt), tragen keine ID und sind nicht mit ihren Buchungen verknüpft; eine Person in der Kanzlei kann sie über die Rechnungsnummer im Dateinamen suchen.

**Der Ausgabeordner** enthält die Dateien von Übergaben und sonst nichts von Wert: Schreiben Sie dorthin und tragen Sie die Dateien dann von dort weiter, statt direkt in einen Ordner zu schreiben, den ein Upload-Programm überwacht. Ein Schreibvorgang legt seine Dateien in einem versteckten Ordner neben dem Ausgabeordner bereit und verschiebt sie dann einzeln hinein; ein Fehler beim Bereitlegen hinterlässt nichts, ein seltener Fehler beim Verschieben kann einen Teil hinterlassen. Er entfernt nur, was ein früherer Schreibvorgang desselben Zeitraums dorthin gelegt hat; andere Dateien bleiben. Die Liste dessen, was geschrieben wurde, mit dem Bestand und dem verwendeten Stand, liegt neben dem Ordner als `.<Ordner>.kanzleibote-files.json`: einen anderen Bestand in den Ordner zu schreiben oder mit einem anderen Stand zu bauen wird abgewiesen. Ein Stand der Beleg-IDs im Ausgabeordner wird abgewiesen.

Weitere Optionen von `check` und `build`: `--max-package-mb` (Teilungsgröße, Vorgabe 100, höchstens 465), `--extended-file-types` (auch BMP, CSV, DOC(X), ODT, ODS, PKCS7, RTF, TXT, XLS(X), nur für die bisherige Version des Belegspeichers) und `--reissue-changed` ([Der Stand der Beleg-IDs](#der-stand-der-beleg-ids)). `kanzleibote-format --help` listet sie auf.

## Abweisungen

Eine Abweisung nennt alle Probleme auf einmal, jedes mit der Stelle der Eingabe, die es betrifft:

![eine Abweisung mit zwei Problemen](../bilder/format-refused.svg)

Die häufigsten:

| Meldung enthält | Bedeutung und Abhilfe |
|---|---|
| `invoice without a document image` | eine Eingangs- oder Ausgangsrechnung hat kein `file`; hängen Sie das Bild an oder geben Sie den Beleg mit `document_missing_reason` und der Begründung frei, die die Übergabe als Warnung behält |
| `account and contra account are both` | eine Zeile bewegt ein Konto gegen sich selbst; korrigieren Sie die Zeilen |
| `does not balance` | die Zeilen eines Belegs bewegen seinen Bruttobetrag nicht auf dem Personenkonto oder ergeben ihn nicht; korrigieren Sie die Zeilen oder den Bruttobetrag |
| `automatic account`, `second time` | ein Steuerschlüssel auf einem Automatikkonto oder ausdrückliche Steuerzeilen neben einem Automatikkonto; der Import berechnete die Steuer doppelt. Fragen Sie die Kanzlei, welche Konten Automatikkonten sind, buchen Sie auf Konten ohne Automatik oder nutzen Sie den Steuerschlüssel 40 |
| `Belegfeld 1` | die Belegnummer hat Leerzeichen, Umlaute, Punkte oder mehr als 36 Zeichen; sie ist der Schlüssel offener Posten und wird nie verändert, geben Sie deshalb eine passende `document_number` an |
| `outside the period`, `fiscal year` | ein Buchungsdatum außerhalb des Zeitraums oder ein Zeitraum außerhalb des Wirtschaftsjahrs, das mit `fiscal_year_start` beginnt |
| `files changed since document id` | die Dateien eines Belegs weichen von denen ab, für die seine Beleg-ID vergeben wurde ([unten](#der-stand-der-beleg-ids)) |
| `unknown input format` | die Eingabe nennt eine Version des Eingabeformats, die dieses Release nicht liest; aktualisieren Sie das Paket oder schreiben Sie die genannte Version |
| `not allowed`, `20 MB`, `not a PDF`, `file not found` | ein Belegbild eines Typs, einer Größe oder eines Inhalts, den der Upload nicht annimmt, oder ein falscher Pfad |

Eine Warnung hält den Bau nicht auf: Sie sagt zum Beispiel, dass ein Buchungstext auf 60 Zeichen gekürzt wurde oder Zeichen außerhalb von Windows-1252 ersetzt wurden, dass ein Beleg kein Belegbild und seine Zeilen keine Verknüpfung haben oder dass die Prüfung gegen das Schema des Herstellers ausgelassen wurde. Die Warnungen gehören zum Ergebnis; bewahren Sie sie mit der Übergabe auf.

## Der Stand der Beleg-IDs

Der Belegspeicher nimmt eine Beleg-ID nur einmal an und übergeht ein Dokument, dessen ID er schon kennt. Der Stand der Beleg-IDs ist deshalb das Gedächtnis, welche ID für welchen Beleg vergeben wurde und welche Belege übergeben wurden:

- **Wo er liegt.** Als Vorgabe `document-ids-<Berater>-<Mandant>.json` (`.test.json` für einen Testzeitraum) in `$KANZLEIBOTE_STATE_DIR`, sonst in Ihrem Datenordner, `~/.local/share/kanzleibote` (oder `$XDG_DATA_HOME/kanzleibote`); `--state DATEI` nennt eine andere Datei. **Die erste Übergabe eines Bestands braucht `--new-state`**; ohne es wird ein fehlender Stand abgewiesen, damit ein Bau mit einem anderen Heimatordner oder einem vertippten Pfad nie einen neuen Stand beginnt und alle IDs erneut vergibt. Ein abgewiesener oder gescheiterter Bau, der mit `--new-state` einen Stand begonnen hat, entfernt ihn wieder, und der Ordner wird geprüft, bevor der Stand gespeichert wird. Die Option ist eine Sperre, kein Schutz: `--new-state` mit einem neuen Ordner für den Stand und einem neuen Ausgabeordner, oder `--state` auf eine alte Kopie, kann noch neue IDs vergeben; den Schutz bietet ein Verzeichnis der vergebenen IDs, etwa das der Frappe-App. Er liegt nie im Ausgabeordner, der beschrieben, bereinigt und ausgeliefert wird; ein Stand dort wird abgewiesen, mit dem Ort, an den er gehört. Ein Stand des früheren Formats `kanzleibote-document-ids/1` wird gelesen und im aktuellen Format zurückgeschrieben.
- **Führen Sie einen Stand je Bestand** (Berater- und Mandantennummer) und bewahren Sie ihn sicher auf, bei Ihrer Buchhaltung und in deren Sicherungen. Ein Stand eines anderen Bestands wird abgewiesen. Mehrere Unternehmen bedeuten je eine Eingabe, eine Übergabe und einen Stand: Dieselbe Belegnummer in zwei Unternehmen bekommt zwei Beleg-IDs, und ein Stapel oder Paket enthält nie Belege zweier Unternehmen.
- **Löschen Sie ihn nie und beginnen Sie nie einen neuen** für einen Bestand, der schon Belege bekommen hat: Ein erneut übergebener Beleg bekäme eine neue ID und käme ein zweites Mal an.
- **Ein geänderter Beleg** wird abgewiesen: Der Speicher überginge die bekannte ID, und der neue Inhalt käme nie an. Stellen Sie die ursprüngliche Datei wieder her oder bauen Sie mit `--reissue-changed`, das eine neue ID vergibt und die alte unter `superseded` behält; das alte Dokument bleibt im Speicher und wird dort behandelt.
- `build` speichert den Stand mit den neuen IDs **vor** dem Schreiben der Dateien, jede neue ID als `pending` vermerkt, und bestätigt sie, sobald die Dateien geschrieben sind: Eine ID, die vergeben und nie genutzt wird, schadet nicht, eine ID, die genutzt und vergessen wird, lädt ein Duplikat hoch. Ein späterer Bau, der eine ausstehende ID findet, nutzt sie wieder und warnt; prüfen Sie dann, ob die früheren Dateien die Kanzlei erreicht haben. `check` und eine Abweisung lassen den Stand, wie er war.
- `build` hält eine Sperre (`<Stand>.lock`) vom Lesen des Stands bis zu seiner Bestätigung. Ein zweiter Bau desselben Bestands wartet bis zu `--wait` Sekunden (als Vorgabe 30) und bricht dann mit Exit-Code 4 ab, ohne etwas zu schreiben.
- Geben Sie jedem Beleg in der Eingabe eine `source`, eine stabile Identität in Ihrer Buchhaltung wie Belegart und Nummer; der Stand ist dann danach geordnet, und zwei Arten von Belegen mit derselben Nummer teilen sich nie eine ID.

## Die neue Version des Belegspeichers

Ein Bestand auf der neuen Version des Belegspeichers des Herstellers weist das Belegpaket über das Upload-Programm derzeit ab; der Hersteller erwartet, diese Einschränkung ab Q4/2027 aufzuheben ([Übergabe](uebergabe.md#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)). Setzen Sie `"store_version": "new"` im Abschnitt des Unternehmens: `build` schreibt dann den Stapel **ohne** Belegverknüpfungen und die Belegbilder als einfache Dateien, die beide Versionen annehmen, jede nach ihrer Rechnungsnummer benannt (`<Nummer>.pdf`, eine zweite Datei `<Nummer>_2.pdf`); Beleg-IDs werden nicht vergeben, und der Stand verzeichnet die Belege ohne ID. Die Belege sind nicht mit ihren Buchungen verknüpft; eine Person in der Kanzlei kann jeden über die Rechnungsnummer in seinem Dateinamen suchen. Die Umstellung auf die neue Version nimmt die Kanzlei vor, und sie lässt sich nicht rückgängig machen.

## Testzeiträume

Einen eigenen Testbestand gibt es nicht: Was hochgeladen wird, landet im echten Belegspeicher. Ein Testzeitraum (`"purpose": "test"`) wird deshalb unverwechselbar gemacht, und das Paket erzwingt es: Belegnummern beginnen mit `TEST-`, Dateinamen mit `TEST_`, Partnernamen oder Bezeichnungen mit `Test`, Buchungstexte und die Bezeichnung des Stapels mit `TEST`, und die Notiz jedes Dokuments beginnt mit `TEST - nicht buchen`. Seine Beleg-IDs stehen in einem eigenen Stand (als Vorgabe `document-ids.test.json`); ein Teststand weist einen echten Zeitraum ab und umgekehrt. Das erfundene Beispiel `format/examples/test-period/` legt seine Dokumente in den Posteingang, damit sie sich mit den geringsten Rechten entfernen lassen; `python format/examples/test-period/make_test_pdfs.py` schreibt seine PDFs mit der Zeile „TEST – KEIN ECHTER BELEG – NICHT BUCHEN" auf jeder Seite. Sein Stapel ist für das Prüfprogramm des Herstellers gedacht und darf nicht importiert werden.

## Fehlersuche

- **`warning: document.xml was not checked against the vendor's schema`**: lxml fehlt oder das Schema liegt nicht im Cache. Installieren Sie das Extra `schema` und führen Sie `python format/scripts/fetch_schemas.py` aus; mit `KANZLEIBOTE_XSD_DIR` nutzen Sie einen anderen Ordner.
- **`SHA-256 mismatch`** beim Holen des Schemas: Der Hersteller hat unter derselben Adresse eine neue Version veröffentlicht; prüfen Sie das Developer Portal und übergeben Sie die neue Adresse und den Hash mit `--url` und `--sha256`.
- **`characters outside code page Windows-1252 in the booking text replaced`**: Der Stapel wird in Windows-1252 geschrieben; Buchstaben wie `Ł` werden zu ihrem Grundbuchstaben, andere Zeichen zu `_`. Belegfeld 1 wird nie verändert und stattdessen abgewiesen.
- **`there is no state of document ids for data set …`**: Der Bau hat dort, wo er suchte, keinen Stand gefunden. Hatte der Bestand noch nie eine Übergabe, bauen Sie mit `--new-state`; andernfalls nennen Sie seinen Stand mit `--state` oder setzen `KANZLEIBOTE_STATE_DIR` und stellen ihn aus einer Sicherung wieder her, wenn er verloren ist. Beginnen Sie nie einen neuen Stand für einen Bestand, der Belege erhalten hat.
- **`were written with the state of document ids …`** oder **`holds the files of data set …`**: Der Ausgabeordner gehört zu einem anderen Stand oder einem anderen Bestand; bauen Sie mit dem in der Meldung genannten Stand oder schreiben Sie in einen eigenen Ordner.
- **`Busy. Nothing was written`** (Exit-Code 4): Ein anderer Bau desselben Bestands läuft oder sein Programm hängt; warten Sie darauf oder beenden Sie es. Die Sperre gibt das System frei, wenn dieses Programm endet.
- **Mehrere Pakete statt einem**: Ein Paket fasst höchstens 4999 Dokumente, 5000 Dateien und die Größengrenze; die Teile heißen `package-<Zeitraum>-partNN.zip` und gehören alle zur Übergabe.
- **Ein Beleg kam doppelt oder gar nicht an**: Vergleichen Sie den Stand der Beleg-IDs mit dem Speicher; bearbeiten Sie den Stand nie von Hand.
