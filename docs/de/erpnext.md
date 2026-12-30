<!-- translated from docs/en/erpnext.md sha256 55c05f6d49505e62c0eaa03c5ec6986c8803069588110891c0f284e75829cc05 -->
# ERPNext

[English](../en/erpnext.md)

Wie die Frappe-App die Eingabe einer Übergabe aus den eigenen Datensätzen von ERPNext baut: was sie liest, die Regel, die Hauptbucheinträge zu Zeilen des Buchungsstapels macht, was sie abweist und wo die Unternehmensnummern, die sie braucht, ihren Platz haben sollen. Die App ist ein Nutzer des Formatpakets ([Eingabeformat](eingabeformat.md)); sie legt keinen DocType und kein Custom Field an. Die Funktionen sind `kanzleibote.reading.read` (die Eingabe und Hinweise) und `kanzleibote.reading.build` (die Übergabe selbst); eine Oberfläche dafür gibt es noch nicht.

## Wie eine Übergabe entsteht

1. Die Leseseite prüft die Einstellungen, findet das Wirtschaftsjahr und liest die Hauptbucheinträge des Zeitraums mit ihren Belegen, Kontonummern, Parteien und Belegbildern ([Was gelesen wird](#was-gelesen-wird)).
2. Sie macht aus den Einträgen jedes Belegs Zeilen ([Von Hauptbucheinträgen zu Zeilen](#von-hauptbucheinträgen-zu-zeilen)) und setzt die neutrale Eingabe `kanzleibote-handover/1` zusammen; jedes Problem jedes Belegs wird gesammelt, und jedes Problem weist die ganze Übergabe ab ([Was abgewiesen wird](#was-abgewiesen-wird)).
3. Das Formatpaket liest diese Eingabe, prüft sie noch einmal und baut die Dateien: das Belegpaket mit einer Beleg-ID je Beleg und den Buchungsstapel, oder für einen Bestand auf der neuen Version des Belegspeichers den Stapel ohne Belegverknüpfungen und die nach der Rechnungsnummer benannten einfachen Belegdateien ([Das Formatpaket](formatpaket.md)).
4. Der Aufrufer liefert die Dateien aus und bewahrt danach den neuen Stand der Beleg-IDs auf.

Solange es keine Oberfläche gibt, lässt sich eine Übergabe in `bench --site <site> console` bauen, hier mit erfundenen Nummern:

```python
from kanzleibote import reading

settings = {
	"adviser_number": 1001,
	"client_number": 1,
	"account_length": 4,
	"chart": "SKR03",
	"automatic_accounts": ["8400"],
	"tax_accounts": ["1571", "1576", "1771", "1776"],
}
result = reading.read("Muster GmbH", "2026-11-01", "2026-11-30", settings)  # the input and the notes
handover = reading.build("Muster GmbH", "2026-11-01", "2026-11-30", settings, document_ids=None)
handover.names(), handover.warnings, handover.document_ids.to_state()
```

`kanzleibote_format.handover.write(handover, folder)` schreibt die Dateien in einen Ordner; bewahren Sie `handover.document_ids.to_state()` auf und übergeben Sie es als `document_ids` an die nächste Übergabe desselben Bestands.

## Was gelesen wird

Für ein Unternehmen und einen Zeitraum (als Vorgabe ein Kalendermonat):

- **die Hauptbucheinträge** des Zeitraums mit `is_cancelled = 0`, nach Beleg gruppiert; ihr Betrag ist Soll minus Haben in der Währung des Unternehmens, die EUR sein muss;
- **der Beleg jeder Gruppe**, gebucht: Sales Invoice (Art Ausgangsrechnung), Purchase Invoice (Eingangsrechnung), Journal Entry und Payment Entry (sonstige);
- **das Wirtschaftsjahr** des ersten Tags des Zeitraums (`Fiscal Year`), dessen Beginn in Header-Feld 13 geht;
- **die Kontonummer** jedes Kontos (`Account.account_number`) und der Name jeder Partei;
- **die Belegbilder**: für eine Sales Invoice ihr gespeichertes PDF, das die Apps der Familie beim Buchen im Anhangsfeld `invoice_pdf` halten (die im Feld genannte und an die Rechnung angehängte Datei; die Vorlage von Versandbote legt das Feld an, und eine App, die das hybride PDF speichert, füllt es); ohne das Feld oder eine gespeicherte Datei wird die Rechnung ohne Bild übergeben, mit Hinweis. Für die anderen Belege die an sie angehängten Dateien (`File` mit `attached_to_doctype` und `attached_to_name`), die älteste zuerst: die erste ist das Belegbild, die übrigen werden angeheftet.

Je Beleg trägt die Eingabe:

| Eingabe | Sales Invoice | Purchase Invoice | Payment Entry | Journal Entry |
|---|---|---|---|---|
| `number` | Name | Name | Name | Name |
| Belegfeld 1 | Name | `bill_no`, wo es ins Feld passt, sonst Name | Name | Name |
| `partner_account` | Kunde (sein Name) | Lieferant (sein Name) | Partei, bei Customer oder Supplier | keins |
| `partner_name` | `customer_name` | `supplier_name` | `party_name` | keiner (`user_remark` oder `title` als Bezeichnung) |
| `gross_amount` | Gesamtbetrag in Unternehmenswährung (gerundeter Betrag, wo gerundet wird) | ebenso | zugeordneter plus nicht zugeordneter Betrag | Summe der Soll-Einträge |
| `net_amount`, `tax_amount` | Nettosumme und Steuern, wo sie den Bruttobetrag ergeben | ebenso | keine | keine |
| Buchungstext | Kundenname | Lieferantenname | Name der Partei, sonst Bemerkung | `user_remark`, sonst `title`, sonst Name |

Der Buchungstext wird auf die 60 Zeichen gekürzt, die der Stapel erlaubt.

## Von Hauptbucheinträgen zu Zeilen

ERPNext bucht Steuer ausdrücklich auf Steuerkonten. Die Zeilen des Stapels tragen deshalb keinen Steuerschlüssel, jede Zeile steht auf einem Konto ohne Automatikfunktion, und ein Steuereintrag ist eine eigene Zeile; sonst berechnete der Import die Steuer ein zweites Mal ([Übergabe](uebergabe.md#buchhalterische-prüfungen)). Die Regel, in `kanzleibote/ledger_rows.py`:

1. **Kontonummer.** Ein Parteieintrag eines Customer oder Supplier trägt den Namen der Partei, der in dieser App-Familie ihre Debitoren- oder Kreditorennummer ist: Ziffern, Sachkontenlänge + 1 davon, nicht mit 0 beginnend. Jeder andere Eintrag trägt die Nummer seines Kontos: Ziffern, höchstens die Sachkontenlänge.
2. **Seiten.** Der Betrag jedes Eintrags ist Soll minus Haben; Einträge von null entfallen. Soll- und Habenseite müssen gleich sein.
3. **Ein Eintrag auf einer Seite.** Hat eine Seite genau einen Eintrag, ist er das Gegenkonto jeder Zeile, eine Zeile je Eintrag der anderen Seite; eine Zeile auf einem Soll-Eintrag hat die Seite S, auf einem Haben-Eintrag H. Haben beide Seiten je einen Eintrag, ist der Parteieintrag das Gegenkonto, sonst der Haben-Eintrag.
4. **Paarung.** Sonst werden beide Seiten geordnet (Parteieinträge zuerst, dann Einträge auf Konten, die keine Steuerkonten sind, dann Steuerkonten; innerhalb jeder Gruppe nach Kontonummer, dann nach dem Namen des Eintrags) und gepaart: Jede Zeile nimmt den kleineren der offenen Beträge des ersten Soll- und des ersten Haben-Eintrags. Keine Zeile hat mehr als einen Eintrag je Seite, und es gibt höchstens n + m − 1 Zeilen.
5. **Automatikkonten.** Ein Eintrag auf einem Konto, das die Einstellungen als Automatikkonto nennen, wird abgewiesen; mit `automatic_accounts_mode: key_40` tragen die Zeilen, die es berühren, den Steuerschlüssel 40, der die Automatik aufhebt.

Jede Zeile trägt die Beleg-ID ihres Belegs, Belegfeld 1 und den Buchungstext; jeder Beleg ist ausgeglichen, und bei einer Rechnung ist die Nettobewegung auf dem Personenkonto gleich ihrem Bruttobetrag, was das Formatpaket noch einmal prüft.

Beispiele mit den Nummern der Tests (SKR03, Sachkontenlänge 4):

| Beleg | Hauptbucheinträge (Soll + / Haben −) | Zeilen (Betrag, S/H, Konto, Gegenkonto) |
|---|---|---|
| Ausgangsrechnung | 10001 +119,00, 8401 −100,00, 1776 −19,00 | 100,00 H 8401 10001; 19,00 H 1776 10001 |
| Aufgeteilte Ausgangsrechnung | 10001 +172,50, 8401 −100,00, 8300 −50,00, 1776 −19,00, 1771 −3,50 | eine H-Zeile je Erlös- und Steuerkonto gegen 10001 |
| Gutschrift an einen Kunden | 10001 −119,00, 8401 +100,00, 1776 +19,00 | 100,00 S 8401 10001; 19,00 S 1776 10001 |
| Eingangsrechnung | 4930 +100,00, 1576 +19,00, 70001 −119,00 | 100,00 S 4930 70001; 19,00 S 1576 70001 |
| Einkauf mit Steuerschuld des Leistungsempfängers | 4930 +100,00, 1577 +19,00, 70001 −100,00, 1787 −19,00 | 100,00 S 4930 70001; 19,00 S 1577 1787 |
| Zahlung mit Skonto | 1200 +116,62, 8730 +2,00, 1776 +0,38, 10001 −119,00 | 116,62 S 1200 10001; 2,00 S 8730 10001; 0,38 S 1776 10001 |
| Buchungssatz, mehrere Zeilen | 4930 +50, 4970 +70, 1200 −100, 1000 −20 | 20 S 4930 1000; 30 S 4930 1200; 70 S 4970 1200 |
| Buchungssatz, je eine Zeile | 4970 +12,50, 1200 −12,50 | 12,50 S 4970 1200 |

Ein Einkauf mit Steuerschuld des Leistungsempfängers ist in ERPNext 16 eine Purchase Invoice, deren Steuern auf die Nettosumme Vorsteuer hinzufügen und Umsatzsteuer abziehen (`add_deduct_tax: Deduct`), so dass der Gesamtbetrag der Nettobetrag ist; die Regel paart Aufwand mit Kreditor und Vorsteuer mit Umsatzsteuer. Das Skonto sind die Abzüge der Payment Entry: das Skonto auf seinem Konto und, wo die Steuer berichtigt wird, der Anteil der Umsatzsteuer auf dem Steuerkonto.

## Was abgewiesen wird

Die Leseseite sammelt jedes Problem und weist die ganze Übergabe ab, mit jedem davon:

- ein Eintrag auf einem Konto ohne Kontonummer oder mit mehr Stellen als die Sachkontenlänge;
- eine Partei, deren Name keine Debitoren- oder Kreditorennummer mit Sachkontenlänge + 1 Stellen ist, oder eine Partei eines anderen Typs als Customer oder Supplier;
- ein Beleg, dessen Soll- und Habenseite verschieden sind;
- ein Automatikkonto, außer die Einstellungen erlauben den Steuerschlüssel 40;
- Hauptbucheinträge eines anderen Belegtyps als der vier (zum Beispiel Stock Entry, Purchase Receipt, Period Closing Voucher);
- ein stornierter Beleg, dessen Einträge im Hauptbuch bleiben, wie ERPNext Stornos mit dem unveränderlichen Hauptbuch bucht (Accounts Settings `enable_immutable_ledger`): die ursprünglichen Einträge und ihr Storno zählen beide, oft in verschiedenen Zeiträumen;
- ein Beleg, der im übergebenen Stand der Beleg-IDs steht, also übergeben wurde, und seither storniert ist;
- ein Unternehmen, dessen Währung nicht EUR ist;
- was das Formatpaket an der zusammengesetzten Eingabe abweist.

Ein im Zeitraum stornierter Beleg ohne unveränderliches Hauptbuch hat seine Einträge und deren Storno beide als `is_cancelled` markiert; er entfällt mit Hinweis. Ein Storno nach einer Übergabe braucht einen späteren Eintrag in der Kanzlei, den das vorgeschlagene Datenmodell festhalten soll; bis dahin wird er abgewiesen, nicht erraten. Ein Beleg ohne Belegbild hat keine Beleg-ID, sein Storno nach einer Übergabe ist am Stand deshalb nicht zu erkennen.

## Unternehmensnummern

Die Übergabe braucht Nummern, die ERPNext nicht führt. Sie gehören je zu einer ERPNext-Company, ebenso eine Übergabe: `read` und `build` nehmen das Unternehmen und seine Einstellungen, jede Abfrage filtert nach diesem Unternehmen, und nichts Siteweites gilt für ein zweites Unternehmen. Die Leseseite nimmt die Nummern als ausdrückliches Argument, ein Mapping, das `kanzleibote.settings.read` prüft:

| Einstellung | Bedeutung |
|---|---|
| `adviser_number`, `client_number` | die Beraternummer und die Mandantennummer in der Kanzlei |
| `account_length` | die Sachkontenlänge, 4 bis 8 |
| `chart` | `SKR03` oder `SKR04` |
| `automatic_accounts`, `tax_accounts` | Kontonummern des Kontenrahmens der Kanzlei, als Zeichenketten |
| `automatic_accounts_mode` | `refuse` (Vorgabe) oder `key_40` |
| `store_version` | `previous` (Vorgabe) oder `new`; mit `new` liefert `build` den Stapel ohne Belegverknüpfungen und die nach der Rechnungsnummer benannten einfachen Dateien, ohne Beleg-IDs |
| `batch_lock`, `document_state`, `purpose` | Header-Feld 21, wie ein Dokument abgelegt wird, `real` oder `test` |

**Vorgeschlagen, nicht gebaut:** ein Einstellungsdatensatz je Unternehmen (eine Zeile je Unternehmen auf einer Einstellungsseite der App, oder ein DocType „Kanzleibote Company Settings", benannt nach dem Unternehmen) mit diesen Werten, eine Untertabelle für die Automatik- und Steuerkonten mit je einem Link auf `Account`, und der Stand der Beleg-IDs je Bestand als eigener Datensatz mit einer Zeile je Beleg-ID, damit die vergebenen IDs mit dem Unternehmen in der Datenbank liegen. Als neue DocTypes brauchen sie die Zustimmung der Maintainer; bis dahin übergibt der Aufrufer die Werte und bewahrt den Stand auf.

## Nicht geprüft

- Die Zeilen wurden auf einer Site in der CI gegen die Belege oben geprüft. Ein Stapel des Formatpakets mit Verknüpfungen wurde in einer Kanzlei importiert und öffnete seine Belege ([Übergabe](uebergabe.md#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)); ein aus dem Hauptbuch von ERPNext gebauter Stapel wurde noch nicht importiert, Steuerschlüssel ebenso wenig.
- Zahlungen in anderer Währung, Kassenrechnungen, Rechnungen mit Ausbuchung oder Anzahlungsverrechnung und Rechnungsabgrenzung decken die Tests nicht ab; wo ihre Hauptbucheinträge nicht zum Bruttobetrag passen, werden sie abgewiesen.
