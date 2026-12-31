<!-- translated from docs/en/erpnext.md sha256 70458cf92efb35afe71469dbf04c6172ab2a920c7ad4a50f193064403d1ed85e -->
# ERPNext

[English](../en/erpnext.md)

Wie die Frappe-App die Eingabe einer Übergabe aus den eigenen Datensätzen von ERPNext baut: was sie liest, die Regel, die Hauptbucheinträge zu Zeilen des Buchungsstapels macht, was der Stapel trägt und was nicht, was die App abweist und wo die Unternehmensnummern, die sie braucht, ihren Platz haben. Die App ist ein Nutzer des Formatpakets ([Eingabeformat](eingabeformat.md)); sie legt kein Custom Field an. Die Formulare im Desk beschreibt die [Anleitung](anleitung.md); darunter liegen `kanzleibote.reading.read` (die Eingabe und Hinweise) und `kanzleibote.reading.assemble` (die aus einer Eingabe gebaute Übergabe), die die Hintergrundjobs von `kanzleibote.building` aufrufen.

## Wie eine Übergabe entsteht

1. Die Leseseite prüft die Einstellungen, verlangt das unveränderliche Hauptbuch, findet das Wirtschaftsjahr und liest die Hauptbucheinträge des Zeitraums mit ihren Belegen, Konten, Parteien, Kostenstellen und Belegbildern ([Was gelesen wird](#was-gelesen-wird)).
2. Sie macht aus den Einträgen jedes Belegs Zeilen ([Von Hauptbucheinträgen zu Zeilen](#von-hauptbucheinträgen-zu-zeilen)) und setzt die neutrale Eingabe `kanzleibote-handover/1` zusammen; jedes Problem jedes Belegs wird gesammelt, jeweils mit seinem Beleg und dem Ausweg benannt, und jedes Problem weist die ganze Übergabe ab ([Was abgewiesen wird](#was-abgewiesen-wird)).
3. Das Formatpaket liest diese Eingabe, prüft sie noch einmal und baut die Dateien: das Belegpaket mit einer Beleg-ID je Beleg und den Buchungsstapel, oder für einen Bestand auf der neuen Version des Belegspeichers den Stapel ohne Belegverknüpfungen und die nach der Rechnungsnummer benannten einfachen Belegdateien ([Das Formatpaket](formatpaket.md)). Die `document.xml` muss das Schema des Herstellers bestehen; ein Bau ohne das Schema im Cache wird abgewiesen.
4. Die App nimmt die Belegkennungen der Belege des Zeitraums aus ihrem Verzeichnis (`Document Store ID`), nie aus einer Stand-Datei, und was frühere Übergaben übergeben haben aus deren Aufzeichnungen (`Handover Voucher`). Beim Buchen speichert sie die neuen Kennungen dauerhaft, bevor sie irgendeine Datei ablegt ([Anleitung](anleitung.md#buchen)).

`reading.read` nimmt neben Unternehmen, Zeitraum und Einstellungen eine Abfrage dessen, was frühere Übergaben übergeben haben: eine Funktion, die die Belege des Zeitraums als (Belegart, Name) bekommt und je `"<Belegart> <Name>"` den Zeitraum, die Übergabe, den SHA-256 jeder Datei und die Belegkennung zurückgibt. Ein übergebener Beleg behält die Dateien, mit denen er hinausging, und seine Stornierung wird abgewiesen statt weggelassen; die App übergibt ihre Aufzeichnungen immer, damit aus "übergeben und seitdem storniert" nie ein stilles Weglassen wird. `reading.assemble` gibt die Übergabe mit der genauen Eingabe zurück, aus der sie gebaut wurde, der Version des Formatpakets, dem File-Datensatz jedes Belegbilds und den Hinweisen und Warnungen als Zeilen aus Beleg, Code und Satz.

## Was gelesen wird

Für ein Unternehmen und einen Zeitraum (als Vorgabe ein Kalendermonat):

- **das unveränderliche Hauptbuch** (Accounts Settings, `enable_immutable_ledger`) muss eingeschaltet sein: mit ihm bucht ERPNext eine Stornierung als Umkehrbuchung am Tag der Stornierung und entfernt nie die Einträge eines Belegs, so dass ein Beleg, den die Kanzlei schon hat, bleibt, wie er übergeben wurde. Ohne es wird keine Übergabe gebaut;
- **die Hauptbucheinträge** des Zeitraums mit `is_cancelled = 0`, nach Beleg gruppiert; ihr Betrag ist Soll minus Haben in der Währung des Unternehmens, die EUR sein muss;
- **der Beleg jeder Gruppe**: Sales Invoice (Art Ausgangsrechnung), Purchase Invoice (Eingangsrechnung), Journal Entry und Payment Entry (sonstige);
- **das Wirtschaftsjahr** des ersten Tags des Zeitraums (`Fiscal Year`), dessen Beginn in Header-Feld 13 geht;
- **von jedem Konto** seine Nummer, Kontoart und Stammart (`Account.account_number`, `account_type`, `root_type`);
- **die Belegbilder**: für eine Sales Invoice ihr gespeichertes PDF, das die Apps der Familie beim Buchen im Anhangsfeld `invoice_pdf` halten (die im Feld genannte und an die Rechnung angehängte Datei; die Vorlage von Versandbote legt das Feld an, und eine App, die das hybride PDF speichert, füllt es). Für die anderen Belege die an sie angehängten Dateien (`File` mit `attached_to_doctype` und `attached_to_name`), die älteste zuerst: die erste ist das Belegbild, die übrigen werden angeheftet. Genommen werden nur Dateien der Typen, die jede Version des Belegspeichers annimmt (PDF, GIF, JPG, JPEG, TIF, TIFF, PNG, XML); andere bleiben mit Hinweis weg. Sobald ein Beleg mit einer Beleg-ID übergeben wurde, steht sein Bildsatz fest: die Dateien werden über die SHA-256 wiedergefunden, die der Stand der Beleg-IDs hält, und eine später angehängte Datei bleibt mit Hinweis weg, damit ein späterer Anhang den Beleg nicht „geändert" macht.

Jede Art von Datensatz wird mit einer Abfrage für den ganzen Zeitraum gelesen (Einträge, Konten, die Belege jedes Typs, ihre Dateien, die Rechnungsnummern der ausgeglichenen Eingangsrechnungen), nicht mit einer je Beleg.

## Was ausgegeben wird und was nicht

Je Beleg trägt die Eingabe:

| Eingabe | Sales Invoice | Purchase Invoice | Payment Entry | Journal Entry |
|---|---|---|---|---|
| `number`, `source` | Name; `Sales Invoice <name>` | Name; `Purchase Invoice <name>` | Name; `Payment Entry <name>` | Name; `Journal Entry <name>` |
| Belegfeld 1 | Name | `bill_no`, wo es ins Feld passt, sonst Name mit Hinweis | das Belegfeld 1 der Rechnung, die jede Zeile ausgleicht, sonst der eigene Name | Name |
| `partner_account` | Kunde (sein Name) | Lieferant (sein Name) | Partei, wo ihre Zeilen den Debitor oder Kreditor berühren | keins |
| `partner_name` | `customer_name` | `supplier_name` | `party_name` | keiner (`user_remark` oder `title` als Bezeichnung) |
| `gross_amount` | Gesamtbetrag in Unternehmenswährung (gerundeter Betrag, wo gerundet wird) | ebenso | zugeordneter plus nicht zugeordneter Betrag, wo die Partei in den Zeilen steht; sonst die Summe der Zeilen | Summe der Zeilen |
| `net_amount`, `tax_amount` | Nettosumme und Steuern in Unternehmenswährung, wo sie den Bruttobetrag ergeben | ebenso | keine | keine |
| Buchungstext | Kundenname | Lieferantenname | Name der Partei und die Nummer der Zahlung; sonst Bemerkung | `user_remark`, sonst `title`, sonst Name |
| Datum auf dem Beleg (im Hinweis) | Buchungsdatum | `bill_date` | Buchungsdatum | Buchungsdatum |

Je Zeile:

- **Belegfeld 1 für offene Posten**: Eine Zeile, die eine Rechnung ausgleicht (eine Zahlung oder eine Gutschrift zu ihrer Rechnung), trägt das Belegfeld 1 der Rechnung (ihren Namen, bei einer Eingangsrechnung `bill_no`, wo es passt), damit die Offene-Posten-Liste der Kanzlei Zahlung und Rechnung zusammenbringt; die eigene Nummer der Zahlung steht im Buchungstext.
- **KOST1** (Feld 37): die Kostenstelle eines Eintrags auf einem Erlös- oder Aufwandskonto, über die `cost_centers` der Einstellungen auf einen Code aus 1 bis 8 Buchstaben und Ziffern abgebildet; ohne diese Abbildung wird keine Kostenstelle geschrieben, und eine nicht abgebildete Kostenstelle wird abgewiesen.
- **Fälligkeitsdatum** (Feld 117): das `due_date` der Rechnung auf jeder Zeile einer Rechnung.
- **EU-Land und USt-IdNr.** (Feld 40): auf den Zeilen einer Sales Invoice, die auf einem Konto buchen, das die Einstellungen unter `intra_community_accounts` nennen, die `tax_id` der Rechnung, bereinigt (Leerzeichen, Punkte und Bindestriche entfernt, `GR` als `EL`); abgewiesen, wenn sie keine USt-IdNr. eines anderen EU-Mitgliedstaats ist. ERPNext selbst kennzeichnet eine Lieferung nicht als innergemeinschaftlich; das tut die Kontenliste der Einstellungen. Erwerbe werden nicht gekennzeichnet, da nicht feststeht, was Feld 40 für sie hält.

Nicht ausgegeben werden: das Leistungsdatum (Feld 115), da ERPNext an einer Rechnung kein Leistungsdatum führt (die Postendaten der Rechnungsabgrenzung sind keins); Steuerschlüssel und die übrigen Steuerfelder (siehe unten); Kostenstellen von Bestandskonten; die Zahlungsbedingungen über das Fälligkeitsdatum hinaus.

## Steuer und Umsatzsteuer-Voranmeldung

ERPNext bucht Steuer ausdrücklich auf Steuerkonten; der Stapel trägt die Steuer deshalb als eigene Zeilen auf den Steuerkonten und **keinen Steuerschlüssel**; ein Automatikkonto wird abgewiesen oder mit Schlüssel 40 geschrieben, der seine Automatikfunktion aufhebt. Das Buchhaltungsprogramm der Kanzlei bucht die Beträge also, bekommt aber aus einem solchen Stapel weder eine Steuerbemessungsgrundlage noch einen Steuersatz je Buchung: Es kann daraus die Kennzahlen der Umsatzsteuer-Voranmeldung nicht ableiten, Steuer nicht gegen Erlös abstimmen und die Zusammenfassende Meldung nicht daraus füllen. Welche Kennzahlen es aus ausdrücklichen Steuerzeilen füllt, ist nicht geprüft. **Ein Unternehmen, das solche Stapel übergibt, vereinbart mit seiner Kanzlei, wer die Umsatzsteuer-Voranmeldung erstellt und abgibt und aus welchen Zahlen** (zum Beispiel aus dem eigenen Umsatzsteuerbericht von ERPNext).

## Von Hauptbucheinträgen zu Zeilen

Die Regel, in `kanzleibote/ledger_rows.py`, schreibt die Zeilen so, wie eine Kanzlei einen Beleg liest: jedes Konto des Belegs gegen die Partei des Belegs.

1. **Kontonummer.** Ein Eintrag mit einem Customer oder Supplier auf einem Forderungskonto unter den Aktiva oder einem Verbindlichkeitskonto unter den Passiva trägt den Namen der Partei, der in dieser App-Familie ihre Debitoren- oder Kreditorennummer ist: Ziffern, Sachkontenlänge + 1 davon, Debitoren von 10000 bis 69999 und Kreditoren von 70000 bis 99999 bei Sachkontenlänge 4 (in beiden Kontenrahmen). Ein Supplier mit einer Debitorennummer oder ein Customer mit einer Kreditorennummer wird abgewiesen. Jeder andere Eintrag trägt die Nummer seines Kontos, auch ein Eintrag mit einer Partei eines anderen Typs als Customer oder Supplier (ein Employee, ein Shareholder), die bei der Kanzlei kein Personenkonto hat, selbst auf einem Forderungs- oder Verbindlichkeitskonto, und ein Eintrag mit einer Partei auf einem anderen Konto: eine erhaltene Anzahlung auf einem eigenen Personenkonto (ein Forderungskonto unter den Passiva) bleibt auf diesem Konto, und der Debitor wird nicht berührt.
2. **Saldieren.** Der Betrag jedes Eintrags ist Soll minus Haben; Einträge werden je Kontonummer (und Kostenstelle) saldiert, so dass keine Zeile ein Konto gegen sich selbst bewegt. Eine Partei behält ihre Beträge je Rechnung, auf die sie sich bezieht (`against_voucher`).
3. **Das Zentrum.** Eine Kontonummer ist das Zentrum, und jede andere bekommt eine Zeile dagegen: die eine Partei des Belegs; ohne Partei eine Kontonummer, die allein eine Seite bildet, ein Bank- oder Kassenkonto zuerst; ohne das das `clearing_account` der Einstellungen. Ein Beleg mit zwei Parteien nimmt das Verrechnungskonto oder ein Bank- oder Kassenkonto, das allein eine Seite bildet; sonst wird er abgewiesen, auch mit `pairing_fallback: greedy`, da eine Partei als Zentrum der anderen deren eigene Rechnungsreferenz verlöre. Ein Bankkonto, das seine Seite mit anderen Einträgen teilt, ist kein Zentrum: Ein Lohnbuchungssatz (Löhne und Sozialkosten im Soll; Bank, Lohnsteuer und Sozialversicherung im Haben) würde sonst die Lohnsteuer gegen die Bank buchen. Ein Beleg ohne Zentrum wird abgewiesen, außer die Einstellungen sagen `pairing_fallback: greedy`: dann werden beide Seiten der Reihe nach gepaart, mit Warnung. **Legen Sie vor der ersten Übergabe ein Verrechnungskonto fest:** Ohne es werden zusammengesetzte Buchungssätze mit mehreren Einträgen auf beiden Seiten (etwa eine Lohnabgrenzung) und Belege zweier Parteien ohne ein Bankkonto, das allein eine Seite bildet, abgewiesen.
4. **Parteien, die nicht das Zentrum sind.** Ist das Zentrum ein Bankkonto oder das Verrechnungskonto, bekommt jede Partei eine Zeile je Rechnung, die sie ausgleicht, jede mit der Referenz dieser Rechnung: Ein Buchungssatz, der Rechnungen zweier Kunden bezahlt oder einen Debitor gegen einen Kreditor aufrechnet, behält jede Referenz.
5. **Steuerschuld des Leistungsempfängers.** Vorsteuer und Umsatzsteuer desselben Betrags auf zwei Konten, die die Einstellungen in `reverse_charge_pairs` nennen (Vorsteuerkonto auf Umsatzsteuerkonto, etwa `{"1577": "1787"}`), bilden eine eigene Zeile statt zweier Zeilen gegen das Zentrum. Andere Steuereinträge, die sich aufheben, werden nicht gepaart: Sie gehen gegen das Zentrum, mit einem Hinweis, der die Einstellung nennt, so dass gewöhnliche Vorsteuer desselben Betrags nie mit Steuer der Steuerschuld des Leistungsempfängers gepaart wird.
6. **Mehrere Rechnungen.** Bezieht sich die Partei auf mehrere Rechnungen (eine Zahlung mehrerer Rechnungen oder einer Rechnung und einer Gutschrift), werden ihre Zeilen je Rechnung geteilt, so dass jede Zeile die Rechnung trägt, die sie ausgleicht: Der größte andere Eintrag (die Bank) nimmt den Betrag jeder Rechnung, und jeder weitere Eintrag, etwa ein Skonto, geht **ganz an die erste Rechnung**, nicht anteilig an jede.
7. **Automatikkonten.** Ein Eintrag auf einem Konto, das die Einstellungen als Automatikkonto nennen, wird abgewiesen; mit `automatic_accounts_mode: key_40` tragen die Zeilen, die es berühren, den Steuerschlüssel 40.

Jede Zeile trägt die Beleg-ID ihres Belegs; jeder Beleg ist ausgeglichen, und bei einer Rechnung ist die Nettobewegung auf dem Personenkonto gleich ihrem Bruttobetrag (null bei einer Rechnung, die in ihrem eigenen Beleg bezahlt ist), was das Formatpaket noch einmal prüft.

Beispiele mit den Nummern der Tests (SKR03, Sachkontenlänge 4):

| Beleg | Hauptbucheinträge (Soll + / Haben −) | Zeilen (Betrag, S/H, Konto, Gegenkonto) |
|---|---|---|
| Ausgangsrechnung | 10001 +119,00, 8401 −100,00, 1776 −19,00 | 100,00 H 8401 10001; 19,00 H 1776 10001 |
| Ausgangsrechnung mit Skontokonto | 10001 +1130,50, 8730 +50,00, 8401 −1000,00, 1776 −180,50 | 1000,00 H 8401 10001; 50,00 S 8730 10001; 180,50 H 1776 10001 |
| Gutschrift an einen Kunden | 10001 −119,00, 8401 +100,00, 1776 +19,00 | 100,00 S 8401 10001; 19,00 S 1776 10001, Belegfeld 1 die Rechnung |
| Eingangsrechnung | 4930 +100,00, 1576 +19,00, 70001 −119,00 | 100,00 S 4930 70001; 19,00 S 1576 70001 |
| Einkauf mit Steuerschuld des Leistungsempfängers (mit `reverse_charge_pairs` 1577 → 1787) | 4930 +100,00, 1577 +19,00, 70001 −100,00, 1787 −19,00 | 100,00 S 4930 70001; 19,00 S 1577 1787 |
| Eingangsrechnung, sofort bar bezahlt | 4930 +100,00, 1576 +19,00, 70001 −119,00 und +119,00, 1000 −119,00 | 100,00 S 4930 1000; 19,00 S 1576 1000 |
| Zahlung mit Skonto | 1200 +116,62, 8730 +2,00, 1776 +0,38, 10001 −119,00 | 116,62 S 1200 10001; 2,00 S 8730 10001; 0,38 S 1776 10001 |
| Zahlung zweier Rechnungen | 1200 +357,00, 10001 −119,00 (Rechnung 1), −238,00 (Rechnung 2) | 119,00 S 1200 10001 (Rechnung 1); 238,00 S 1200 10001 (Rechnung 2) |
| Zahlung einer Rechnung und einer Gutschrift | 1200 +119,00, 10001 −238,00 (Rechnung), +119,00 (Gutschrift) | 238,00 S 1200 10001 (Rechnung); 119,00 H 1200 10001 (Gutschrift) |
| Erhaltene Anzahlung auf einem eigenen Personenkonto | 1200 +119,00, 1710 −119,00 (mit dem Kunden) | 119,00 H 1710 1200 |
| Buchungssatz, je eine Zeile | 4970 +12,50, 1200 −12,50 | 12,50 S 4970 1200 |
| Lohnbuchungssatz | 4120 +2000, 4130 +400, 1200 −1500, 1741 −500, 1742 −400 | abgewiesen; mit Verrechnungskonto 1360: je Eintrag eine Zeile gegen 1360 |
| Buchungssatz, Bank und Kasse | 4930 +50, 4970 +70, 1200 −100, 1000 −20 | abgewiesen; mit Verrechnungskonto 1360: 20 H 1000 1360; 100 H 1200 1360; 50 S 4930 1360; 70 S 4970 1360 |

Ein Einkauf mit Steuerschuld des Leistungsempfängers ist in ERPNext 16 eine Purchase Invoice, deren Steuern auf die Nettosumme Vorsteuer hinzufügen und Umsatzsteuer abziehen (`add_deduct_tax: Deduct`), so dass der Gesamtbetrag der Nettobetrag ist. Das Skonto sind die Abzüge der Payment Entry: das Skonto auf seinem Konto und, wo die Steuer berichtigt wird, der Anteil der Umsatzsteuer auf dem Steuerkonto.

Eine nicht zugeordnete Zahlung, die ERPNext später mit einer Rechnung auf demselben Forderungskonto abstimmt, ergibt einen Beleg, dessen Einträge auf dem Debitor sich zu null saldieren: Er hat keine Zeile, eine Warnung sagt das, und die Zuordnung wird nie in der Kanzlei vorgenommen, wo die Zahlung ein offener Posten gegen den der Rechnung bleibt.

## Steuerschlüssel: entworfen, nicht gebaut

**Nicht verfügbar.** Ein Modus, der den Bruttobetrag mit einem Steuerschlüssel (BU-Schlüssel) statt ausdrücklicher Steuerzeilen schreibt, ist entworfen, nicht gebaut. Ein Beleg würde ihn nur nutzen, wenn er sauber abbildbar ist: Jeder Steuereintrag bildet über eine Schlüsseltabelle je Kontenrahmen und je Gültigkeitsjahr auf genau einen Schlüssel ab (zum Beispiel Umsatzsteuer 19 % auf 1776, Vorsteuer 19 % auf 1576 im SKR03); jeder Nettobetrag gehört nach dem Satz seiner Steuerzeile zu einem Erlös- oder Aufwandskonto; und die Steuer, die der Import aus dem Bruttobetrag errechnet, gleicht der Steuer von ERPNext auf den Cent. Der Modus gälte für einen ganzen Zeitraum oder gar nicht: Ein Rückfall auf ausdrückliche Steuerzeilen je Beleg ließe dem Programm der Kanzlei eine Bemessungsgrundlage nur für einen Teil der Buchungen des Zeitraums, was den Modus zunichte macht. Ein Steuerschlüssel auf einem Automatikkonto bleibt abgewiesen. Offene Fragen: die aktuelle Nummerierung der Schlüssel und die Schlüssel der Steuerschuld des Leistungsempfängers sowie innergemeinschaftlicher Lieferungen und Erwerbe; die Rundung des Imports je Zeile; Rechnungen mit mehreren Sätzen, Rabatte und Skonti mit Steuerberichtigung; ob Feld 40 und die Zusammenfassende Meldung die Schlüssel brauchen; ob die Kanzlei solche Stapel überhaupt will. Es müsste durch einen Import in einer Kanzlei bestätigt werden, bevor es gebaut wird.

## Was abgewiesen wird

Die Leseseite sammelt jedes Problem und weist die ganze Übergabe ab, mit jedem Beleg und dem Grund:

- das unveränderliche Hauptbuch ist ausgeschaltet;
- ein Eintrag auf einem Konto ohne Kontonummer oder mit mehr Stellen als die Sachkontenlänge;
- eine Partei, deren Name keine Debitoren- oder Kreditorennummer mit Sachkontenlänge + 1 Stellen ist, oder deren Nummer im Bereich des anderen Parteityps liegt;
- ein Beleg, dessen Soll- und Habenseite verschieden sind, oder der kein Zentrum hat, während die Einstellungen weder ein Verrechnungskonto nennen noch die Paarung der Reihe nach erlauben, oder der zwei Parteien ohne Verrechnungskonto und ohne ein Bankkonto hat, das allein eine Seite bildet;
- ein Automatikkonto, außer die Einstellungen erlauben den Steuerschlüssel 40;
- eine Kostenstelle ohne Code, wenn die Einstellungen Kostenstellen abbilden;
- eine innergemeinschaftliche Lieferung, deren Rechnung keine USt-IdNr. eines anderen EU-Mitgliedstaats hat;
- eine Rechnung ohne Belegbild, außer der Aufrufer gibt sie mit einem Grund frei (`releases`, nach `"<doctype> <name>"`); der Grund geht in die Warnungen der Übergabe. Andere Belege ohne Bild gehen mit Warnung hinaus;
- Hauptbucheinträge eines anderen Belegtyps als der vier ([Was die App nicht unterstützt](#was-die-app-nicht-unterstützt));
- ein stornierter Beleg, der nicht einfach weggelassen werden kann ([Stornierungen](#stornierungen));
- ein Unternehmen, dessen Währung nicht EUR ist;
- was das Formatpaket an der zusammengesetzten Eingabe abweist.

Jede Abweisung zeigt in der Übergabe einen Code und einen Ausweg; eine Abweisung ohne eigenen Code zeigt den allgemeinen Ausweg (`refused`).

## Was die App nicht unterstützt

- **Permanente Inventur**: Lagerbelege (Stock Entry, Purchase Receipt, Delivery Note, Stock Reconciliation, Landed Cost Voucher und dergleichen) werden abgewiesen, jeder mit diesem Grund. Die App ist für Buchhaltung ohne permanente Inventur.
- **Spesenabrechnungen** (Expense Claims): abgewiesen; buchen Sie die Abrechnung als Journal Entry oder Purchase Invoice.
- **Period Closing Voucher**: Seine Einträge werden mit Hinweis ausgelassen, in jedem Zeitraum und nie als später Beleg; die Kanzlei schließt das Jahr in ihrem eigenen Programm ab, daher hält es nichts auf, das Jahr in ERPNext abzuschließen, bevor die Übergabe für Dezember erstellt wird.
- **Eröffnungsbuchungen**, **andere Parteitypen als Customer und Supplier** auf Forderungs- oder Verbindlichkeitskonten, **Unternehmen in einer anderen Währung** als EUR.
- Von den Tests nicht abgedeckt: Zahlungen in anderer Währung, Kassenrechnungen eines POS-Profils, Ausbuchungen, Rechnungsabgrenzung und die Zuordnung von Anzahlungen zu Rechnungen; wo ihre Einträge nicht ausgeglichen sind, werden sie abgewiesen.

## Eröffnungsbuchungen

Ein als Eröffnung markierter Beleg (`is_opening`, der Beleg oder einer seiner Einträge), der auf dem ersten Tag eines Geschäftsjahres datiert ist, wird aus jeder Übergabe ausgelassen und als *Ausgelassen* geführt, mit einem Hinweis je Übergabe, der nennt, wie viele; an jedem anderen Tag wird er abgewiesen, bis eine Person ihn mit einem Grund freigibt (Freigabe *Eröffnungsbuchung*). Ein Zeitraum ohne anderes wird ohne Dateien erstellt und gebucht. Der Grund: Die Kanzlei führt die Eröffnungssalden und die offenen Posten der früheren Jahre in ihren eigenen Büchern. Keine andere Prüfung wird an ihm gemacht, und kein Bild von ihm geht hinaus. Eine Zahlung einer Eröffnungsrechnung geht normal mit dem Belegfeld 1 der Rechnung hinaus. ([Die erste Übergabe nach dem Start der Bücher](anleitung.md#die-erste-übergabe-nach-dem-start-der-bücher))

## Stornierungen

Mit dem unveränderlichen Hauptbuch lässt eine Stornierung die Einträge des Belegs, wie sie sind, und bucht ihre Umkehrung am Tag der Stornierung. Jeder übergebene Beleg steht im Stand der Beleg-IDs, mit oder ohne ID. Ein stornierter Beleg, dessen Einträge in den Zeitraum fallen, wird

- **mit Hinweis weggelassen**, wenn er nie übergeben wurde und seine Einträge und ihre Umkehrung beide in den Zeitraum fallen, so dass sie sich zu null saldieren;
- **umgekehrt übergeben**, wenn er früher übergeben wurde und nur seine Umkehrung in diesen Zeitraum fällt: Die Übergabe trägt die Zeilen, die die Kanzlei aus der ursprünglichen Übergabe hat, umgekehrt (Soll und Haben getauscht), datiert auf den Tag der Stornierung, mit dem Belegfeld 1 des Originals und einem Buchungstext, der mit *Storno* beginnt, und der Beleg-ID des Originals im Beleglink, so dass die Umkehrung im Programm der Kanzlei denselben Beleg öffnet. Es wird keine neue ID vergeben und kein Bild geht erneut hinaus; der Beleg steht in dieser Übergabe als *Umkehrung*. Die Zeilen sind die mit der ursprünglichen Übergabe aufbewahrten, nicht eine neue Paarung der Einträge der Umkehrung, so dass sie genau umkehren, was die Kanzlei gebucht hat. Steht **Umkehrungen als** in den Einstellungen Steuerkanzlei auf *Generalumkehr*, werden die Zeilen ebenso geschrieben, mit getauschten Seiten und dem Steuerschlüssel, wie er war, und tragen zusätzlich das Generalumkehr-Kennzeichen des Stapelformats (Feld 118 *Generalumkehr (GU)*, Wert `1`), mit dem der Import jede Zeile als negativen Betrag auf der Seite der Zeile bucht, die sie umkehrt; *Getauschte Seiten* ist die Vorgabe. Lassen Sie die Kanzlei das Ergebnis an einer importierten Umkehrung bestätigen, bevor die Generalumkehr im Ernst genutzt wird. Eine Umkehrung wird mit einer Zeile zur Freigabe abgewiesen, wenn die aufbewahrte Eingabe der ursprünglichen Übergabe den Beleg nicht enthält oder wenn seine Zeilen mit einer anderen Kontenlänge hinausgingen als der Stapel, in den sie gehen würden, da sie sich dann nicht so umkehren lassen, wie die Kanzlei sie hat; die Version der Hauptbuchregel spielt keine Rolle, da es die aufbewahrten Zeilen sind. Die Zeile der Umkehrung nennt die ursprüngliche Übergabe. Ein geänderter (amended) Beleg ist ein eigener Beleg und geht mit einer eigenen ID hinaus;
- **spät umgekehrt übergeben**, wenn er früher übergeben wurde und seine Umkehrung in einem Zeitraum datiert ist, den eine gebuchte reguläre Übergabe schon abgedeckt hat, etwa ein Beleg, der am 22. eines Monats storniert wurde, der am 20. übergeben wurde, oder eine Stornierung, die in einen übergebenen Zeitraum zurückgebucht wurde. Die nächste reguläre Übergabe des Unternehmens nimmt jede solche Umkehrung, die noch keine gebuchte Übergabe trägt, in welchem Zeitraum sie auch datiert ist, und führt sie als *Späte Umkehrung* mit dem Zeitraum, zu dem sie gehört, und der ursprünglichen Übergabe. Ihre Zeilen behalten den wahren Tag der Stornierung; das Stapelformat weist eine Zeile außerhalb der Daten des Stapels ab, daher gehen diese Zeilen in einem eigenen Stapel für diesen früheren Zeitraum in derselben Übergabe hinaus (`EXTF_Buchungsstapel_<Zeitraum>-Storno.csv`), umgekehrt oder als Generalumkehr wie jede Umkehrung, mit der Kontenlänge, mit der die Zeilen hinausgingen (ein später Stapel nimmt nur Zeilen einer Kontenlänge). Ein später Stapel für ein Geschäftsjahr, das ein Period Closing Voucher abgeschlossen hat, wird mit einer Warnung erstellt. Eine Test-Übergabe trägt nie eine, und ein freigegebener Beleg wird ausgelassen. Eine Übergabe wird beim Buchen mit dem Satz, sie erneut zu erstellen, abgewiesen, wenn eine gebuchte Übergabe bis dahin eine ihrer Umkehrungen trägt, gewöhnlich oder spät, so dass zwei offene Entwürfe nie dieselbe Umkehrung doppelt senden; ein erneut gebauter Zeitraum lässt eine Umkehrung aus, die eine gebuchte Übergabe bis dahin trägt, mit einem Hinweis, der diese Übergabe nennt;
- **mit seinen Zeilen beibehalten**, wenn ein Zeitraum erneut gebaut wird, nachdem seine Übergabe storniert wurde, der Beleg inzwischen storniert ist und eine gebuchte Übergabe seine Umkehrung schon trägt: Der Zeitraum behält die Zeilen, die die stornierte Übergabe übergeben hat, die, die diese Umkehrung umgekehrt hat, verknüpft mit seiner Beleg-ID und ohne sein Bild, so dass das Hauptbuch der Kanzlei das Original und seine Umkehrung je einmal hält;
- **abgewiesen, für diesen Beleg allein,** wenn nur sein Original oder nur seine Umkehrung in den Zeitraum fällt und er nie übergeben wurde, oder wenn der zu bauende Zeitraum seine ursprünglichen Einträge enthält, obwohl er übergeben wurde und keine gebuchte Übergabe seine Umkehrung trägt, oder wenn das Hauptbuch der Site bei seiner Stornierung nicht unveränderlich war. Der Ausweg, bis es Korrekturübergaben gibt: die Umkehrung in der Kanzlei von Hand buchen (oder den Beleg anders ausgleichen) und den Beleg in der Übergabe mit einem Grund freigeben (die Zeile, die die abgewiesene Erstellung unter Belege anlegt; das Argument `settled_cancellations` der Leseseite); seine Einträge werden dann in dieser Übergabe mit Hinweis weggelassen, und die Freigabe wird mit Person und Zeit aufbewahrt.

Andere Belege und spätere Zeiträume werden nicht blockiert: Die Prüfung sieht nur die stornierten Belege, deren Einträge im zu bauenden Zeitraum liegen.

**Späte Belege.** Die Leseseite nimmt die Hauptbucheinträge, die im zu bauenden Zeitraum datiert sind. Ein Beleg, der in einem Zeitraum datiert ist, den eine gebuchte reguläre Übergabe oder Korrektur abdeckt, den keine gebuchte Übergabe trägt, keine Person freigegeben hat und der nicht storniert ist, wann immer er gebucht wurde, und der kein Period Closing Voucher ist, wird für seinen eigenen Zeitraum gelesen und geht mit der nächsten regulären Übergabe in einem eigenen Stapel für diesen Zeitraum hinaus (`<Zeitraum>-Nachtrag`), mit seinem Bild und einer eigenen Beleg-ID, in der Eingabe unter `late_vouchers` aufbewahrt; die Übergabe führt ihn als *Später Beleg* mit dem Zeitraum, zu dem er gehört. Ein Zeitraum, den keine gebuchte Übergabe abdeckt, wird nicht einbezogen. Wird der frühere Zeitraum neu gebaut, wird ein später Beleg, den eine spätere Übergabe schon getragen hat, mit Hinweis ausgelassen; ein später Beleg, der storniert wurde, bevor er hinausging, wird mit seiner Umkehrung ausgelassen. Ein Beleg, dessen Einträge sich zu null saldieren, wird in der Übergabe seines Zeitraums als *Ausgelassen* mit Hinweis geführt, so dass keine spätere Erstellung ihn als spät nimmt; einer aus einer Übergabe, die vorher gemacht wurde, bleibt still aus dem späten Lesen, vor jeder anderen Prüfung. Ein später Beleg einer Art, die die App nicht übergibt, wird mit dem Satz seines eigenen Zeitraums abgewiesen, der diesen Zeitraum nennt.

**Geplant, nicht gebaut.** Eine eigentliche Korrektur-Übergabe ist nur für Belege gedacht, die sich an Ort und Stelle geändert haben (ihre Bilder, die Einstellungen oder die Version der Buchungsregel): Sie vergleicht die aufbewahrte Eingabe jedes Belegs mit einem frischen Lesen, kehrt die Zeilen, die die Kanzlei hat, mit Datum im eigenen Zeitraum der Korrektur um, fügt die neuen Zeilen an, vergibt eine neue Kennung nur für ein geändertes Bild über den geschützten Weg, der die alte ersetzt, und bittet die Kanzlei, den alten Beleg zu löschen; ein Beleg steht in höchstens einer offenen Korrektur.

Um einen übergebenen Monat in ERPNext zu schützen, hält ein Accounting Period (Accounting > Accounting Period) für das Unternehmen und den Monat, mit geschlossenen Belegtypen, neue oder geänderte Einträge darin auf. Eine gebuchte reguläre Übergabe bietet die Schaltfläche Buchungszeitraum anlegen an, die erst fragt und ihn dann für Unternehmen und Zeitraum der Übergabe anlegt; von selbst legt die App keinen an ([Anleitung](anleitung.md#den-zeitraum-schließen)).

## Berechtigungen und Leistung

Jede Methode hinter einer Schaltfläche einer Übergabe (`kanzleibote.api`) prüft die Rolle (Kanzleibote Manager oder Kanzleibote User), dass die Person für das Unternehmen der Übergabe handeln darf (User Permission auf Company, über `frappe.has_permission("Company", "select", doc=company)`: Select ist das Recht, das jeder Desk-Benutzer auf Company hat, und eine User Permission beschränkt es auf die Unternehmen, die sie nennt) und die Berechtigung auf die Übergabe selbst. Erstellen und Buchen laufen als Hintergrundjobs mit Fortschritt, da ein Monat mit vielen Belegen viele Dateien liest und hasht; jeder Job sperrt die Zeile der Einstellungen Steuerkanzlei des Unternehmens, bevor er liest, so dass die Erstellungen eines Unternehmens nacheinander laufen. Die Leseseite liest jede Art von Datensatz mit einer Abfrage je Zeitraum und nur den Zeitraum selbst, nicht die ganze Geschichte, und das Verzeichnis und die Aufzeichnungen früherer Übergaben nur für die Belege des Zeitraums.

## Unternehmensnummern

Die Übergabe braucht Nummern, die ERPNext nicht führt. Sie gehören je zu einer ERPNext-Company, in deren Datensatz `Tax Adviser Settings` (Einstellungen Steuerkanzlei), ebenso eine Übergabe: Jede Abfrage filtert nach diesem Unternehmen, und ein Unternehmen ohne eigene Einstellungen erstellt nichts; die Einstellungen eines anderen Unternehmens springen nie ein. Konten und Kostenstellen sind Verknüpfungen zu den Datensätzen des Unternehmens; die Nummern, die die Leseseite nimmt, kommen aus diesen Datensätzen (`kanzleibote.settings.from_record`), so dass niemand eine Kontonummer ein zweites Mal eintippt. Die Leseseite prüft sie als Mapping (`kanzleibote.settings.read`):

| Feld des Formulars | Einstellung der Leseseite | Bedeutung |
|---|---|---|
| Beraternummer, Mandantennummer | `adviser_number`, `client_number` | die Beraternummer und die Mandantennummer in der Kanzlei |
| Sachkontenlänge | `account_length` | die Länge der Sachkonten, 4 bis 8 |
| Kontenrahmen | `chart` | SKR03 oder SKR04 |
| Automatikkonten, Steuerkonten | `automatic_accounts`, `tax_accounts` | die Nummern der verknüpften Konten |
| Zeilen auf Automatikkonten | `automatic_accounts_mode` | Ablehnen (Vorgabe) oder Steuerschlüssel 40 |
| Verrechnungskonto | `clearing_account` | die Nummer des verknüpften Kontos, über das ein Beleg ohne Zentrum gebucht wird; ein Beleg mit zwei Parteien oder mehreren Einträgen auf beiden Seiten wird ohne es abgewiesen, wählen Sie es also vor der ersten Übergabe |
| Beleg ohne Mittelpunkt | `pairing_fallback` | Ablehnen (Vorgabe) oder Der Reihe nach: einen Beleg ohne Zentrum der Reihe nach paaren, mit Warnung |
| Kostenstellen | `cost_centers` | ERPNext-Kostenstelle → KOST1-Code (1 bis 8 Buchstaben und Ziffern); ohne Zeilen keine Kostenstellen |
| Konten innergemeinschaftlicher Lieferungen | `intra_community_accounts` | die Konten innergemeinschaftlicher Lieferungen, deren Zeilen die USt-IdNr. des Kunden tragen |
| Paare der Steuerschuldumkehr | `reverse_charge_pairs` | Vorsteuerkonto → Umsatzsteuerkonto der Steuerschuld des Leistungsempfängers, deren Einträge desselben Betrags eine Zeile bilden |
| Version der Belegablage | `store_version` | Bisherige (Vorgabe) oder Neu; mit Neu trägt der Stapel keine Belegverknüpfungen, die Belege gehen als einfache, nach der Rechnungsnummer benannte Dateien hinaus, und es werden keine Belegkennungen vergeben |
| Stapel beim Import festschreiben, Status gelieferter Belege | `batch_lock`, `document_state` | Header-Feld 21, und wie ein Dokument abgelegt wird |
| Zweck der Übergabe | `purpose` | Regulär und Korrektur sind `real`, Test ist `test` |

Der Beginn des Wirtschaftsjahrs kommt aus dem Fiscal Year von ERPNext. Die Wege des Stapels, des Pakets und der Belege jeder Belegart beschreibt die [Anleitung](anleitung.md#einstellungen).

## Nicht geprüft

- Die Zeilen wurden auf einer Site in der CI gegen die Belege oben geprüft. Ein Stapel des Formatpakets mit Verknüpfungen wurde in einer Kanzlei importiert und öffnete seine Belege ([Übergabe](uebergabe.md#beobachtet-mit-dem-belegspeicher-des-herstellers-dezember-2026)); ein aus dem Hauptbuch von ERPNext gebauter Stapel wurde noch nicht importiert, Steuerschlüssel ebenso wenig.
- Wie das Programm der Kanzlei die ausdrücklichen Steuerzeilen in seiner Umsatzsteuerabstimmung und -voranmeldung behandelt ([Steuer und Umsatzsteuer-Voranmeldung](#steuer-und-umsatzsteuer-voranmeldung)).
- Ob Feld 40 ohne Steuerschlüssel eine Wirkung hat und was es für einen innergemeinschaftlichen Erwerb enthalten soll.
- Die Form der Einträge von ERPNext, wenn eine nicht zugeordnete Zahlung später mit einer Rechnung abgestimmt wird, unter dem unveränderlichen Hauptbuch.
