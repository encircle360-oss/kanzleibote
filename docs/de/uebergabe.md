<!-- translated from docs/en/handover.md sha256 8f98b4bb86396ad6e8890224101547caac7628ff2ff00d2789f3c9c8276a83aa -->
# Übergabe

[English](../en/handover.md)

Was die Dateien einer Übergabe enthalten, was die veröffentlichten Formate verlangen, welche Entscheidungen Kanzleibote trifft, wo die Formate eine Wahl lassen, und was nicht geprüft ist. Die Dateien baut das Formatpaket [kanzleibote-format](../../format/README.md) aus der neutralen Eingabe, die die Seite [Eingabeformat](eingabeformat.md) beschreibt. Diese Seite ist für Maintainer und für alle, die die Dateien gegen die Formate prüfen; sie verlinkt die öffentliche Dokumentation des Herstellers, statt sie ausführlich zu zitieren.

## Die Dateien

Eine Übergabe mit Paket besteht aus:

1. **`package-<Zeitraum>.zip`** (oder `package-<Zeitraum>-partNN.zip`, wenn geteilt): dem Belegpaket im Format der *XML-Schnittstelle online* des Herstellers, einer `document.xml` mit den Belegbildern. Jeder Beleg mit Bild wird ein Dokument unter einer Beleg-ID (GUID), die Kanzleibote gewählt hat.
2. **`EXTF_Buchungsstapel_<Zeitraum>.csv`**: dem Buchungsstapel im *DATEV-Format* (EXTF, Header-Version 700, Formatkategorie 21 „Buchungsstapel", Formatversion 13). Jede Zeile trägt die Beleg-ID ihres Belegs in Feld 20 „Beleglink" als `BEDI "<GUID>"`, so dass nach dem Import durch die Kanzlei jede Buchung ihr Belegbild öffnet.
3. **Dem Stand der Beleg-IDs**, den der Aufrufer außerhalb des Ordners der Dateien aufbewahrt: welche ID für welchen Beleg vergeben wurde, mit dem SHA-256 seiner Dateien, und welche Belege ohne ID übergeben wurden.

Für einen Bestand auf der neuen Version des Belegspeichers des Herstellers, die das Paket noch nicht annimmt ([Beobachtet mit dem Belegspeicher des Herstellers](#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)), besteht eine Übergabe aus dem Stapel **ohne** Belegverknüpfungen und den Belegbildern als einfache Dateien, jede nach der eigenen Nummer ihres Belegs benannt (seine `document_number`, etwa die Rechnungsnummer eines Lieferanten, sonst seine `number`; nie das Belegfeld 1 seiner Zeilen, das bei einer Zahlung die Rechnung nennt, die sie ausgleicht) (`<Nummer>.pdf`, eine zweite Datei `<Nummer>_2.pdf`); Beleg-IDs werden nicht vergeben, und der Stand verzeichnet die Belege ohne ID. Die einfachen Dateien allein lassen sich auch für beide Versionen bauen. Buchungen sind nur mit einem Belegpaket, das einen Bestand auf der bisherigen Version des Belegspeichers erreicht, mit ihren Belegen verknüpft. Einfache Dateien, gleich wie sie in den Belegspeicher kommen (über den überwachten Ordner des Connectors oder seinen Mail-Modus oder durch eine Person, die sie herunterlädt und hochlädt), tragen keine ID und sind nicht mit ihren Buchungen verknüpft; eine Person in der Kanzlei kann sie über die Rechnungsnummer im Dateinamen suchen.

Empfohlene Reihenfolge in der Kanzlei: zuerst die Belege, dann der Import des Stapels ([Reihenfolge von Hochladen und Import](#reihenfolge-von-hochladen-und-import)). Das Upload-Programm übernimmt ein Paket, das im Ordner „ohne Belegtyp" des Unternehmens liegt, ohne weitere Einstellung.

## Quellen

Alle Seiten wurden am 30.12.2026 gelesen. Developer Portal und Hilfe-Plattform zeigen ihren Text per JavaScript; der Text des Developer Portals wurde über die eigene Inhaltsschnittstelle des Portals gelesen, die Hilfedokumente mit einem Headless-Browser.

- [S1] Developer Portal, *DATEV XML-Schnittstelle online* (Seiten „Einstieg", „Zeichensatz", „Formatbeschreibung", „Werkzeuge", „XSD-Files", „Changelog"): <https://developer.datev.de/de/file-formats>
- [S2] ebenda, Seiten „Verwaltungsdatendatei" (document.xml) und „Belegsatzdatendatei" (Ledger-Daten)
- [S3] die Schemadateien der Version 6.0, <https://developer.datev.de/assets/XSD_3c866dbe96.zip> (Attributdokumentation von `Document_v060.xsd`); nie ins Repository kopiert, siehe [Das Schema des Herstellers](#das-schema-des-herstellers)
- [S4] Hilfedokument 1035732, *DATEV XML-Schnittstelle online – allgemeine Informationen*: <https://wissensplattform.apps.datev.de/help/document/1035732>
- [S5] Hilfedokument 1020025, *Übersicht und Funktionen im DATEV Belegtransfer*: <https://wissensplattform.apps.datev.de/help/document/1020025>
- [S6] Hilfedokument 1071558, *Belege hochladen – Überblick*: <https://wissensplattform.apps.datev.de/help/document/1071558>
- [S7] Developer Portal, *DATEV-Format* (Seiten „Einstieg", „Zeichensatz", „Header", „Buchungsstapel", „Werkzeuge"): <https://developer.datev.de/de/file-formats/details/datev-format/getting-started>, <https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch>
- [S8] Hilfedokument 1003221, *ASCII-Import: Feldbeschreibungen für Standardformate*: <https://wissensplattform.apps.datev.de/help/document/1003221>
- [S9] *Schnittstellenvorgaben für DXSO-Format*: <https://developer.datev.de/de/product-detail/accounting-dxso-jobs/2.0/documentation/interface-requirements-file>
- [S10] *Schnittstellenvorgaben für DATEV-Format*: <https://developer.datev.de/de/product-detail/accounting-extf-files/2.0/documentation/interface-requirements-file>
- [S11] *Schnittstellenvorgaben Buchungsdatenservice*: <https://developer.datev.de/de/product-detail/accounting-extf-files/2.0/documentation/interface-requirements>
- [S13] Hilfedokument 0907054, *SKR03 / SKR04: Steuerschlüssel-Tabelle*: <https://wissensplattform.apps.datev.de/help/document/0907054>
- [S14] Hilfedokument 1070393, *DATEV XML-Schnittstelle online – Prüftool*: <https://wissensplattform.apps.datev.de/help/document/1070393>
- [S17] Hilfedokument 1028796, *Belege löschen in DATEV Belege online*: <https://wissensplattform.apps.datev.de/help/document/1028796>
- [S20] Hilfedokument 1049583, *Belege löschen oder wiederherstellen* (neue Version): <https://wissensplattform.apps.datev.de/help/document/1049583>
- [S22] *Nutzungsbedingungen DATEV Developer Portal und DATEV-Schnittstellen*, Stand 19.08.2024: <https://developer.datev.de/de/assets/Nutzungsbedingungen_DATEV_Developer_Portal_und_DATEV_Schnittstellen.pdf>
- [S23] Hilfedokument 1027787, *Neue Version DATEV Belege online – Einschränkungen und Funktionen*: <https://wissensplattform.apps.datev.de/help/document/1027787>

Community-Beiträge des Herstellers wurden nur als Suchtreffer gesehen (die Seiten liegen hinter einer Bot-Prüfung); wo sie unten erwähnt sind, sind sie als unbestätigt gekennzeichnet.

## Das Belegpaket

### Welche XML-Variante

Die XML-Schnittstelle kennt die Verwaltungsdatei `document.xml` (genau einmal je Paket), eine Belegsatzdatendatei (`LedgerImport` 6.0) und eine ältere Rechnungsdatendatei [S1]. Kanzleibote nutzt **keine der Datendateien**, nur `document.xml` mit Bilddateien (Begründung unter [Was das Paket trägt](#was-das-paket-trägt)). Schemaversion 6.0, Namensraum `http://xml.datev.de/bedi/tps/document/v06.0` [S1, S3].

### Aufbau der document.xml

`archive` (Attribute `version="6.0"`, `generatingSystem` bis 40 Zeichen) → `header/date` (Erstellungszeit ohne Zeitzone) → `content` → 1 bis 4999 `document` [S2, S3]. Jedes `document` hat in dieser Reihenfolge: `description` (bis 40 Zeichen), `keywords` (bis 255), 1 bis 50 `extension` und ein `repository` mit drei Ebenen (Kategorie, Ordner, Register; Namen bis 30 Zeichen, fehlende werden angelegt) [S3]. Seine Attribute sind `guid` (Muster 8-4-4-4-12 hex), `type` (1 Rechnungseingang, 2 Rechnungsausgang, fehlend „ohne Belegtyp") und `processID` (1 Posteingang, 2 abgelegt und festgeschrieben) [S2, S3]. Eine Extension `xsi:type="File" name="…"` nennt eine Datei des ZIP; mehrere File-Extensions werden zu einem Dokument geheftet [S3]. Der Hersteller rät von Berater- und Mandantennummer im Header ab, weil sie beim Hochladen gewählt werden [S2].

Zeichen: UTF-8, beschränkt auf den veröffentlichten Zeichensatz; Dateinamen im ZIP nur ASCII; keine Ordner im ZIP [S1].

### Beleg-IDs

Die Beleg-ID erzeugt das liefernde System, sie muss eindeutig sein; eine im Belegspeicher schon vorhandene ID lässt den Speicher dieses Dokument überlesen und den Rest des Pakets verarbeiten; die ID verbindet das Dokument mit seiner Buchung [S3]. Die Schnittstellenvorgaben des Herstellers sagen dasselbe: jede ID kann nur einmal genutzt werden [S11]. **Ein zweites Hochladen unter einer bekannten ID wird still übergangen, und eine ID kann kein Dokument ersetzen.** Daher die Regeln unter [Entscheidungen](#entscheidungen).

### Grenzen

Ein Paket höchstens 465 MB technisch, etwa 100 MB empfohlen; höchstens 20 MB je Datei [S1]; höchstens 5.000 Dateien je ZIP einschließlich der XML-Dateien, ohne Passwort [S5]; höchstens 4999 Dokumente je `document.xml` (Schema; der Text sagt 5000, das Schema gilt als maßgeblich) [S2, S3]; höchstens 50 Dateien je Dokument [S3]. Dateitypen für das Upload-Programm: PDF, GIF, JPG, JPEG, TIF, TIFF, PNG, XML für jede Version des Belegspeichers; BMP, CSV, DOC, DOCX, MSG, ODS, ODT, PKCS7, RTF, TXT, XLS, XLSX, ZIP nur für die bisherige Version [S6].

### Was das Paket trägt

Eine Belegsatzdatendatei ließe den Belegspeicher für jede Position einen Buchungsvorschlag erzeugen und an das Rechnungswesen geben [S4], jeder Beleg käme also zweimal in der Kanzlei an, einmal aus dem Stapel und einmal aus dem Vorschlag; und ein Dokument mit Belegsatzdaten lässt sich über `document.xml` keiner ID zuordnen [S3]. Ohne Datendatei trägt ein Dokument `description`, `keywords` (als Notiz gezeigt), `type`, `repository` und `processID` [S3]. **Entscheidung:** keine Belegsatzdaten. Der Name des Geschäftspartners geht in `description`, Belegnummer, Datum, Betrag, Personenkonto und Fälligkeit in `keywords`, wo sie sichtbar sind, aber nichts buchen.

### Belegzustand

| Einstellung | XML | Bedeutung [S2, S3] |
|---|---|---|
| `filed` (Vorgabe) | `processID="2"` | das Dokument wird in der Ablage abgelegt und festgeschrieben; der Belegspeicher bietet es nicht noch einmal zum Buchen oder Zahlen an |
| `inbox` | `processID="1"` | das Dokument landet im Posteingang, die Ablage wird ignoriert; mit eingeschaltetem Buchungsassistenten schlägt der Speicher Rechnungsdaten vor, wovor der Hersteller selbst warnt, weil der Beleg doppelt gebucht werden kann, wenn Buchungen auch auf anderem Weg ankommen |

Weil der Speicher die Ablage bei `processID=1` ignoriert, schreibt Kanzleibote für `inbox` kein `<repository>`. `filed` bleibt die Vorgabe: Die Buchungen kommen aus dem Stapel. Löschen: Ein unbearbeitetes Dokument im Posteingang lässt sich mit den Standardrechten in den Papierkorb legen; ein abgelegtes ist festgeschrieben und braucht die Sonderrechte [S17]; in der neuen Version ist die Bedingung, dass der Beleg nicht gebucht ist [S20]. Ob der Speicher eine ID freigibt, wenn ihr Dokument gelöscht wird, ist nicht bekannt.

## Der Buchungsstapel

Dateiname mit Präfix `EXTF_`; Zeile 1 der Header (31 Felder), Zeile 2 die Spaltenüberschriften, dann die Zeilen; Felder durch `;` getrennt, jede Zeile endet mit CR/LF, Text in doppelten Anführungszeichen mit verdoppelten inneren Anführungszeichen, keine Steuerzeichen, Dezimalkomma, kein Tausendertrennzeichen; Codepage Windows-1252 [S7]. Das Jahr des Belegdatums (`DDMM`) kommt aus Header-Feld 13, dem Beginn des Wirtschaftsjahrs [S7]. Ein Stapel je Zeitraum, da der Hersteller eine Datei je Buchungszeitraum empfiehlt [S7].

| # | Feld | Wert | Regel (`R` abweisen, `T` kürzen) |
|---|---|---|---|
| 1 | Umsatz | der Betrag der Zeile | R: größer 0, höchstens 10 Vorkommastellen, 2 Nachkommastellen; als Zeichenkette oder ganze Zahl, Gleitkommazahlen abgewiesen |
| 2 | Soll/Haben | `side` S oder H, bezogen auf Feld 7 | R |
| 3–6 | Währungsfelder | leer (Vorgabe EUR im Header) | R: Belege in anderer Währung werden abgewiesen |
| 7, 8 | Konto, Gegenkonto | die Eingabe | R: Ziffern, nicht null, höchstens Sachkontenlänge + 1 |
| 9 | BU-Schlüssel | `tax_key` | R: 1 bis 4 Ziffern oder leer |
| 10 | Belegdatum | Buchungsdatum als DDMM | R: Datum außerhalb des Zeitraums; der Zeitraum muss im Wirtschaftsjahr von Header-Feld 13 liegen |
| 11 | Belegfeld 1 | `document_number` (Vorgabe: die Belegnummer) | R: bis 36 aus `A-Z a-z 0-9 _ $ & % * + - /`; es ist der Schlüssel offener Posten und wird deshalb nie verändert |
| 12 | Belegfeld 2 | `document_field_2` | R: bis 12 (Hilfedokument 1003221; das Portal nennt 36), dieselben Zeichen |
| 14 | Buchungstext | `text` | T bei 60 mit Warnung; Steuerzeichen werden Leerzeichen, und Zeichen außerhalb Windows-1252 werden ihr Grundbuchstabe (`Łódź` wird `Lódz`) oder `_`, jeweils mit Warnung: Der Text ist informativ |
| 20 | Beleglink | `BEDI "<GUID>"` | erzeugt; leer für einen Beleg ohne Bild und für die neue Version des Belegspeichers |
| 37 | KOST1 | `cost_center` | R: 1 bis 8 Buchstaben und Ziffern, eine Länge, die jede Version der Programme des Herstellers annimmt |
| 40 | EU-Land u. UStID (Bestimmung) | `eu_vat_id` | R: der Code eines EU-Mitgliedstaats (`EL` für Griechenland, `XI` für Nordirland) und 2 bis 13 Großbuchstaben oder Ziffern |
| 115 | Leistungsdatum | `service_date` als TTMMJJJJ | R: ein ISO-Datum in der Eingabe |
| 117 | Fälligkeit | `due_date` der Zeile als TTMMJJJJ | R: ein ISO-Datum in der Eingabe |
| übrige | leer | Textspalten als `""`, die übrigen leer, wie in der Beispieldatei des Herstellers | |

Header: Feld 8 Herkunft `""`, 17 Bezeichnung (R: bis 30 aus `A-Z a-z 0-9 _ . / -` und Leerzeichen), 18 Diktatkürzel (R: leer, 2 oder 4 Großbuchstaben), 19 = 1 (Finanzbuchführung), 20 = 0, **21 Festschreibung = 0 als Vorgabe**, damit die Kanzlei importierte Buchungen noch korrigieren kann (`batch.lock: true` schreibt 1), 22 `EUR`, 27 `03` oder `04` aus dem Kontenrahmen [S7]. Kodierung Windows-1252, CR/LF nach jeder Zeile einschließlich der letzten, keine Byte-Order-Mark.

### Buchhalterische Prüfungen

- **Jeder Beleg ist ausgeglichen.** Bei einer Rechnung ist die Nettobewegung der Zeilen auf dem Personenkonto gleich dem Bruttobetrag (Soll bei einer Ausgangsrechnung, Haben bei einer Eingangsrechnung; ein negativer Bruttobetrag ist eine Gutschrift). Bei einem anderen Beleg ohne Personenkonto ergeben die Beträge der Zeilen zusammen den Bruttobetrag. Netto plus Steuer ist Brutto, wo beide angegeben sind.
- **Zwei verschiedene Konten.** Eine Zeile, deren Konto ihrem Gegenkonto gleicht, wird abgewiesen: Sie bewegt nichts und kann nur aus einem Zuordnungsfehler stammen. Eine Zeile eines Personenkontos gegen ein Personenkonto wird mit Warnung angenommen: Weder die Formatbeschreibung noch die öffentliche Hilfe des Herstellers sagt, ob der Import sie annimmt ([Was nicht geprüft ist](#was-nicht-geprüft-ist)); ein Verrechnungskonto dazwischen ist der sichere Weg.
- **Keine doppelt berechnete Steuer.** Steuerschlüssel wirken nur auf Konten ohne Automatikfunktion [S13]. Ein Steuerschlüssel außer 40 auf einem Automatikkonto wird abgewiesen, ein Steuerschlüssel auf einem Steuerkonto wird abgewiesen, und ein Beleg, der seine Steuer ausdrücklich auf ein Steuerkonto bucht, nutzt weder Steuerschlüssel noch Automatikkonten, außer einem Automatikkonto mit Schlüssel 40, der die Automatik aufhebt [S13]. Angenommen werden also drei Wege: ausdrückliche Steuerzeilen auf Konten ohne Automatik ohne Schlüssel, Bruttozeilen mit Schlüssel auf Konten ohne Automatik, oder Bruttozeilen auf Automatikkonten ohne Schlüssel. Die Listen der Automatik- und Steuerkonten kommen aus dem Kontenrahmen der Kanzlei; ohne sie gibt es eine Warnung.
- Jedes Problem wird gesammelt und zusammen gemeldet; bei einer Abweisung wird nichts geschrieben.

### Steuer und Umsatzsteuer-Voranmeldung

Ein Stapel mit ausdrücklichen Steuerzeilen trägt die Steuer als Buchungszeilen auf den Steuerkonten und **keinen Steuerschlüssel**; ein Automatikkonto mit Schlüssel 40 hat seine Automatikfunktion aufgehoben. Das Rechnungswesen der Kanzlei bucht die Beträge also, hat aber je Buchung weder eine Bemessungsgrundlage noch einen Steuersatz, aus denen es die Zeilen einer Umsatzsteuer-Voranmeldung ableiten, die Steuer mit dem Umsatz abstimmen oder die Zusammenfassende Meldung für innergemeinschaftliche Lieferungen füllen könnte. Welche Zeilen der Steuererklärung das Programm aus solchen Zeilen füllt, ist nicht geprüft. Ein Unternehmen, das solche Stapel übergibt, muss mit seiner Kanzlei vereinbaren, wer die Umsatzsteuer-Voranmeldung erstellt und abgibt und aus welchen Zahlen. Feld 40 (EU-Land und USt-IdNr.) wird nur geschrieben, wo die Eingabe es angibt.

## Reihenfolge von Hochladen und Import

Der Hersteller empfiehlt für das Online-Gegenstück genau dieses Dateipaars, zuerst alle verknüpften Dokumente zu übermitteln und danach den Stapel; die Verknüpfung erfolgt über Feld 20 [S11]. Es ist eine Empfehlung, keine erklärte harte Regel; ein Community-Beitrag berichtet, dass die Verknüpfung auch erscheint, wenn der Stapel zuerst kommt (unbestätigt). **Empfehlung: zuerst die Belege, dann der Stapel.**

## Ein Dokument und mehrere Zeilen

Eine Zeile hat ein Feld Beleglink mit einem Programmkürzel und einer ID [S7, S8], eine Zeile kann also nicht mehrere Dokumente verknüpfen; mehrere Dateien lassen sich zu einem Dokument mit einer ID heften [S3], was Kanzleibote für Anhänge tut. Dass mehrere Zeilen dieselbe ID verknüpfen, verbietet keine Quelle, und der eigene Ledger-Weg des Herstellers verknüpft ein Dokument mit jeder Position einer Rechnung [S3, S4]. Kanzleibote schreibt die ID des Belegs auf jede Zeile dieses Belegs. **Durch einen Import noch nicht bestätigt.**

## Registrierung

Das Prüfverfahren des Herstellers gilt für Integrationen seiner Online-Datenservices [S9, S10]. Für Dateien sagen die Nutzungsbedingungen des Portals, dass Dateiformatschnittstellen ohne Registrierung aus der frei zugänglichen Dokumentation angebunden werden können [S22, A.2.3 und Teil C]. Das Unternehmen braucht seinen eigenen Vertrag für den Belegspeicher und eine persönliche Anmeldung mit dem Recht „Belege – Standardrechte" [S4, S6].

## Das Schema des Herstellers

Die Nutzungsbedingungen des Portals behalten die Verbreitung der Portalinhalte vor [S22, E.2.3], deshalb liegen die Schemadateien weder im Repository noch im Paket. `format/scripts/fetch_schemas.py` lädt das ZIP des Herstellers, prüft den festgelegten SHA-256 und entpackt `Document_v060.xsd` und `Document_types_v060.xsd` nach `~/.cache/kanzleibote/xsd` oder `$KANZLEIBOTE_XSD_DIR`. Das Formatpaket prüft seine eigenen, aus der öffentlichen Dokumentation geschriebenen Regeln immer; die Schemaprüfung kommt hinzu und läuft nur, wenn die Dateien im Cache liegen und lxml installiert ist (lxml kommt mit Frappe 16 als Abhängigkeit seiner Abhängigkeiten und ist in `requirements-dev.txt` und im Extra `schema` des Pakets auf die Version festgelegt, die eine Frappe-16-Site auflöst). Ohne sie warnt ein Bau, dass die Schemaprüfung ausgelassen wurde. Die Tests, die das Schema brauchen, holen es und werden mit dem Grund übersprungen, wenn das scheitert; die CI holt es zuerst, warnt, wenn das Portal nicht erreichbar ist, und schlägt fehl, wenn der Download vom festgelegten SHA-256 abweicht, denn dann hat der Hersteller das Schema geändert.

## Beobachtet mit dem Belegspeicher des Herstellers (Dezember 2026)

Uploads und ein Import mit erfundenen Daten, wie die Personen berichten, die sie gemacht haben:

- **Bestand auf der bisherigen Version des Belegspeichers:** Das Paket wurde angenommen; die Dokumente kamen mit dem Belegtyp aus der XML an. Die `keywords` kamen wörtlich als „Notiz" des Dokuments an, die `description` als „Geschäftspartner-Name". Rechnungsnummer, Datum und Betrag las der Belegspeicher selbst aus dem PDF.
- **Import in einer Kanzlei:** Ein Stapel mit drei Zeilen mit Beleglinks wurde in das Rechnungswesen der Kanzlei importiert; jede Buchung öffnete ihren hochgeladenen Beleg über ihren Beleglink, und der Import kennzeichnete die verknüpften Belege im Belegspeicher als gebucht.
- **Die Prüfprogramme des Herstellers:** Das Prüfprogramm des Herstellers für das DATEV-Format nahm einen erzeugten Stapel an (0 Meldungen zum Header und 0 zu den Datensätzen; Feld 9 besteht leer, ohne und mit Auffüllen), und das Prüftool des Herstellers für die XML-Schnittstelle nahm eine erzeugte `document.xml` in allen zehn Schritten an. Beides sind Windows-Programme des Herstellers und nicht Teil von Kanzleibote.
- **Bestand auf der neuen Version des Belegspeichers:** Das Paket wurde mit der Meldung #DCO01301 abgewiesen, das Unternehmen nutze die neue Version; einfache Dateien wurden angenommen. Als einfache Dateien gelieferte Belege tragen keine ID und lassen sich nicht mit einer Buchung verknüpfen. Hilfedokument 1027787 erwartet die XML-Schnittstelle über das Upload-Programm „voraussichtlich ab Q4/2027" zurück [S23]. Die Umstellung eines Bestands auf die neue Version nimmt die Kanzlei vor, und sie lässt sich nicht rückgängig machen.

Folgen: `description` trägt den Namen des Partners (40 Zeichen, an einer Wortgrenze gekürzt), der Rest geht in `keywords`. Mit `company.store_version: new` entsteht kein Paket: Der Stapel trägt keine Belegverknüpfungen, Beleg-IDs werden nicht vergeben, und die Belegdateien sind nach der Rechnungsnummer benannt, damit eine Person sie suchen kann; es gibt keine Verknüpfung.

## Der Testzeitraum

Ein Testzeitraum (`"purpose": "test"`) landet im echten Belegspeicher, da es keinen eigenen Testbestand gibt. Das Formatpaket erzwingt deshalb Kennzeichnungen, die ihn unverwechselbar machen: Belegnummern beginnen mit `TEST-`, Dateinamen mit `TEST_`, Partnernamen oder Bezeichnungen mit `Test`, Buchungstexte und die Bezeichnung des Stapels mit `TEST`; die Keywords jedes Dokuments beginnen mit `TEST - nicht buchen` (ein Bindestrich, weil der Halbgeviertstrich außerhalb des Zeichensatzes der XML liegt). Seine Beleg-IDs stehen in einem eigenen Stand, und ein Teststand weist einen echten Zeitraum ab und umgekehrt. Das erfundene Beispiel `format/examples/test-period/` nutzt den Zustand Posteingang, damit sich die Dokumente mit den geringsten Rechten wieder entfernen lassen; seine PDFs tragen „TEST – KEIN ECHTER BELEG – NICHT BUCHEN" oben und unten auf jeder Seite. Sein Stapel ist nur für das Prüfprogramm des Herstellers gedacht und darf von niemandem importiert werden.

## Entscheidungen

Paket
- Reine Archivdokumente: File-Extensions, `guid`, `type`, `processID` und eine Ablage nur für `filed`; keine Belegsatzdaten.
- Ablage: Kategorie `Buchhaltung Export` (einstellbar), ein Ordner je Belegart, Register `JJJJ-MM`.
- Ein Beleg ist ein Dokument; Anhänge werden angeheftet. Dateinamen im ZIP: `<Belegnummer mit _ statt Sonderzeichen>_<erste 8 Zeichen der ID>_<n>.<Endung>`.
- Der Header trägt nur `date`.
- Beschreibung und Keywords: typografische Zeichen werden ASCII, andere Zeichen außerhalb des Zeichensatzes mit Warnung `_` (nur informative Felder). Jede `document.xml` wird vor dem Schreiben gegen den Zeichensatz geprüft, und gegen das Schema des Herstellers, wenn es im Cache liegt.
- Dateitypen: als Vorgabe die für jede Version gültige Menge; `--extended-file-types` nimmt die Typen der bisherigen Version hinzu. PDF-Dateien müssen mit `%PDF-` beginnen. Leere Dateien und Dateien über 20.000.000 Bytes werden abgewiesen.
- Teilen: ein neues ZIP, wenn das nächste Dokument 4999 Dokumente, 5000 ZIP-Einträge oder die Größengrenze (Vorgabe 100 MB, höchstens 465 MB) überschritte.
- Schreiben: Die Dateien einer Übergabe werden in einen versteckten Ordner neben dem Ausgabeordner auf demselben Dateisystem geschrieben und einzeln in den Ausgabeordner verschoben, sobald alle da sind. Ein Fehler beim Schreiben hinterlässt nichts im Ausgabeordner; ein Fehler beim Verschieben, der selten ist, kann einen Teil hinterlassen, das Schreiben ist also nicht alles-oder-nichts. Nichts wird im Ausgabeordner bereitgelegt, der ein Ordner sein darf, den ein Upload-Programm überwacht.
- Die Liste der Dateien eines Ordners liegt neben ihm als `.<Ordner>.kanzleibote-files.json`, nicht in ihm: Sie verzeichnet den Bestand und den Stand der Beleg-IDs, mit denen die Dateien geschrieben wurden, und die Dateien, die jeder Schreibvorgang eines Zeitraums dorthin gelegt hat. Ein Schreibvorgang entfernt nur Dateien, die ein früherer Schreibvorgang desselben Zeitraums in den Ordner gelegt hat und die dieser nicht mehr hat; ohne diese Liste nur Paketteile desselben Zeitraums, nach ihren genauen Namen. Nichts sonst im Ordner wird angefasst. Das Schreiben eines anderen Bestands in den Ordner oder mit einem anderen Stand wird abgewiesen, und zwei Schreiber in einen Ordner kommen abwechselnd an die Sperre dieser Liste. Ein Stand der Beleg-IDs im Ausgabeordner wird abgewiesen.
- Eine Eingangs- oder Ausgangsrechnung ohne Belegbild wird abgewiesen, außer die Eingabe gibt sie mit einer Begründung frei (`document_missing_reason`): Eine Buchung ohne ihren Beleg lässt sich nicht prüfen, und ein Bild, das nach dem Import der Zeilen hinzukommt, lässt sich nicht verknüpfen, ohne sie erneut zu importieren. Ein anderer Beleg ohne Bild und eine freigegebene Rechnung bekommen keine ID und kein Dokument; ihre Zeilen tragen einen leeren Beleglink, und die Warnung mit der Begründung gehört zum Ergebnis, damit der Aufrufer sie mit der Übergabe aufbewahrt.
- Einfache Dateien sind nach der eigenen Nummer ihres Belegs benannt (`document_number`, sonst `number`), nie nach dem Belegfeld 1 seiner Zeilen; Buchstaben, Ziffern, `-` und `_` bleiben, jedes andere Zeichen wird `_`. Eine zweite Datei eines Belegs bekommt `_2`; ein Name, den schon eine andere Datei trägt, bekommt den nächsten freien Zähler, so dass keine Datei verloren geht.

Beleg-IDs
- `uuid4`, Großbuchstaben, in XML und Stapel gleich.
- Der Stand ist nach der `source` des Belegs geordnet, wo die Eingabe eine angibt (eine stabile Identität im erzeugenden System, etwa Belegart und Name), sonst nach `<Art>|<Belegnummer>`. Ohne `source` teilten sich eine Buchung und eine Zahlung derselben Nummer, beide von der Art `other`, einen Eintrag; mit ihr nie. Ein Eintrag unter `<Art>|<Nummer>` wandert zum Schlüssel der `source`, wenn der Beleg zum ersten Mal eine `source` trägt, nur wenn seine Dateien die des Belegs sind, für jede Art; andernfalls wird der Beleg mit der Anweisung abgewiesen, den Eintrag von Hand zu verschieben, auch unter `--reissue-changed`. Die Eingabe enthält nie zwei Belege derselben Art und Nummer.
- Ein zweiter Bau nutzt die ID wieder. Haben sich die Dateien eines Belegs geändert, wird der Bau abgewiesen, da der Belegspeicher die bekannte ID überginge und der neue Inhalt nie ankäme; Neuvergabe gibt eine neue ID und behält die alte unter `superseded` (das alte Dokument bleibt im Speicher und wird dort behandelt).
- Jeder übergebene Beleg wird verzeichnet, mit seiner ID oder ohne (kein Bild oder die neue Version des Belegspeichers) und mit dem Zeitraum seiner ersten Übergabe, damit ein Aufrufer später sagen kann, was die Kanzlei schon hat.
- Ein Stand je Bestand, als Vorgabe `document-ids-<Berater>-<Mandant>.json` (`.test.json` für Testzeiträume) in `$KANZLEIBOTE_STATE_DIR`, sonst im Datenordner des Benutzers (`$XDG_DATA_HOME/kanzleibote` oder `~/.local/share/kanzleibote`): Der Stand sind Daten, die jeden Ausgabeordner überdauern müssen, und der Ausgabeordner wird beschrieben, bereinigt und ausgeliefert. Ein fehlender Stand wird nie für einen Bestand ohne IDs gehalten: Die Kommandozeile weist ihn ab, außer `--new-state` beginnt ihn für die erste Übergabe eines Bestands, und weist `--new-state` ab, wenn der Stand existiert. Ein abgewiesener oder gescheiterter Bau, der mit `--new-state` einen Stand begonnen hat, entfernt ihn wieder, und der Ordner wird geprüft, bevor der Stand gespeichert wird. Die Option ist eine Sperre, kein Schutz: `--new-state` mit einem neuen Ordner für den Stand und einem neuen Ausgabeordner, oder `--state` auf eine alte Kopie, kann noch neue IDs vergeben; den Schutz bietet ein Verzeichnis der vergebenen IDs, etwa das der Frappe-App.
- Reihenfolge: Zuerst wird der Stand mit den neuen IDs gespeichert, jede neue ID als `pending` vermerkt, dann werden die Dateien geschrieben, dann wird der Stand mit den bestätigten IDs erneut gespeichert. Eine ID, die vergeben und nie genutzt wird, schadet nicht; eine ID, die genutzt und vergessen wird, lädt ein Duplikat hoch. Ein späterer Bau, der einen ausstehenden Eintrag findet, nutzt dieselbe ID und warnt. Ein Bau bestätigt nur die IDs, deren Dateien er geschrieben hat; eine ausstehende ID eines anderen Zeitraums bleibt ausstehend.
- Ein Bau hält eine exklusive Sperre auf `<Stand>.lock` vom Laden des Stands bis zu seiner Bestätigung; ein zweiter Bau desselben Bestands wartet (als Vorgabe 30 Sekunden) und bricht dann mit Exit-Code 4 ab, ohne etwas zu schreiben.

## Was nicht geprüft ist

Von den Tests geprüft: `document.xml` gegen das Schema und den Zeichensatz des Herstellers, Aufbau und Grenzen des ZIP, der Stapel gegen die veröffentlichten Feldausdrücke, Windows-1252-Bytes, CR/LF und Feldanzahlen. Darüber hinaus beobachtet: der Import mit Verknüpfungen und die beiden Prüfprogramme des Herstellers ([Beobachtet mit dem Belegspeicher des Herstellers](#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)). Nicht geprüft:

- dass mehrere Zeilen dieselbe ID verknüpfen dürfen (der Import oben hatte eine Zeile je Beleg);
- die Länge von Belegfeld 2 (12 oder 36), behandelt mit dem strengeren Wert;
- Steuerschlüssel in einem echten Import (die Zeilen, die Kanzleibote aus ERPNext schreibt, tragen keine; Schlüssel 40 nur, wo die Einstellungen ihn erlauben);
- wie das Programm der Kanzlei ausdrückliche Steuerzeilen auf Steuerkonten in seiner Umsatzsteuer-Abstimmung und seiner Umsatzsteuer-Voranmeldung behandelt; der Stapel trägt die Steuer als eigene Zeilen und keinen Steuerschlüssel, so dass das Programm daraus keine Bemessungsgrundlage ableiten kann ([Steuer und Umsatzsteuer-Voranmeldung](#steuer-und-umsatzsteuer-voranmeldung));
- ob der Import eine Zeile abweist, deren Konto ihrem Gegenkonto gleicht (das Formatpaket weist sie vorher ab) oder ein Personenkonto gegen ein Personenkonto (gewarnt);
- die Regeln für die Felder 37, 40, 115 und 117, vorsichtig geschrieben und noch nicht gegen die veröffentlichten Ausdrücke oder einen Import geprüft;
- Belege, die nach dem Import des Stapels hochgeladen werden, und festgeschriebene (`processID=2`) Belege;
- ob eine Beleg-ID nach dem Löschen ihres Dokuments wieder frei wird;
- wo einfache Dateien in der neuen Version des Belegspeichers erscheinen.
