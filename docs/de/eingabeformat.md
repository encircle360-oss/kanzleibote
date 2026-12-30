<!-- translated from docs/en/input-format.md sha256 5fa53a8530628745391ae8f8b46cbb45d16e2a9140b432604445247298dae23a -->
# Eingabeformat

[English](../en/input-format.md)

Die neutrale Eingabe einer Übergabe, die das Formatpaket [kanzleibote-format](../../format/README.md) liest: ein JSON-Dokument (oder dieselbe Struktur als Mapping in Python) je Zeitraum eines Unternehmens. Es ist ein Vertrag: Jede Buchhaltung, zum Beispiel ein ERP, kann es erzeugen, und das Formatpaket macht daraus die Dateien, die die Seite [Übergabe](uebergabe.md) beschreibt. Die Frappe-App von Kanzleibote ist ein Erzeuger unter anderen.

## Kompatibilität

Die Eingabe nennt ihre Version in `format`. Die aktuelle Version ist **`kanzleibote-handover/1`**.

- Ein **hinzugefügtes, optionales** Feld behält die Version: Ein Release des Formatpakets, das das Feld kennt, liest Eingaben mit und ohne es, und ein älteres Release übergeht es.
- **Eine geänderte Bedeutung** eines bestehenden Felds, **ein neues Pflichtfeld**, ein entferntes Feld oder eine strengere Regel für einen bestehenden Wert ergibt eine neue Version, `kanzleibote-handover/2`.
- Ein Release des Formatpakets liest jede Version, die es nennt, und weist jede andere Version mit einer Meldung ab, die die gelesenen Versionen nennt. Release 0.1 liest `kanzleibote-handover/1`.
- Was das Paket aus einer Eingabe baut, gehört nicht zum Vertrag: `store_version: new` wies den Stapel früher ab und ergibt jetzt einen Stapel ohne Verknüpfungen neben den einfachen Dateien. Das Feld bedeutet dasselbe, die Version des Speichers, auf der der Bestand läuft, deshalb bleibt die Eingabe `kanzleibote-handover/1`; die geänderte Ausgabe ist eine Sache der eigenen Version des Pakets.
- Die Unterstützung einer Version aufzugeben, ist eine Hauptversion des Formatpakets (sein [README](../../format/README.md#versions)).

Der Stand der Beleg-IDs hat eine eigene Version, `kanzleibote-document-ids/1`, nach derselben Regel.

## Beispiel

Das erfundene Beispiel `format/examples/period-2026-11/input.json`, gekürzt:

```json
{
  "format": "kanzleibote-handover/1",
  "period": "2026-11",
  "company": {
    "name": "Beispiel Handel GmbH", "adviser_number": 1001, "client_number": 1,
    "fiscal_year_start": "2026-01-01", "account_length": 4, "chart": "SKR03",
    "automatic_accounts": ["3300", "3400", "8300", "8400"],
    "tax_accounts": ["1571", "1576", "1771", "1776"]
  },
  "batch": {"description": "Buchungsstapel 2026-11", "dictation_code": "", "lock": false},
  "vouchers": [{
    "id": "PINV-0041", "kind": "incoming_invoice", "number": "ER-2026-0041", "date": "2026-11-03",
    "partner_name": "Papierwaren Fiktiv GmbH", "partner_account": "70001",
    "net_amount": "100.00", "tax_amount": "19.00", "gross_amount": "119.00", "currency": "EUR",
    "due_date": "2026-12-03", "file": "pdfs/er-2026-0041.pdf"
  }],
  "bookings": [
    {"voucher": "PINV-0041", "amount": "100.00", "side": "S", "account": "4930", "contra_account": "70001",
     "date": "2026-11-03", "text": "Bürobedarf Papierwaren Fiktiv"},
    {"voucher": "PINV-0041", "amount": "19.00", "side": "S", "account": "1576", "contra_account": "70001",
     "date": "2026-11-03", "text": "Vorsteuer 19% Papierwaren Fiktiv"}
  ]
}
```

Die Kontonummern folgen nur zur Veranschaulichung üblicher SKR03-Praxis; welche Konten im Kontenrahmen des Mandanten Automatikkonten sind, sagt die Kanzlei.

## Allgemeine Regeln

- Beträge sind Zeichenketten oder ganze Zahlen mit höchstens zwei Nachkommastellen (`"119.00"`, `119`); eine Gleitkommazahl wird abgewiesen.
- Daten sind ISO-Daten `JJJJ-MM-TT`.
- Dateinamen sind relativ zum Ordner der Eingabedatei (oder zum Ordner, der `model.load` übergeben wird) oder absolut.
- Jedes Problem wird gesammelt; eine Abweisung nennt alle, und nichts wird geschrieben.

## Oberste Ebene

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `format` | ja | die Version der Eingabe, `kanzleibote-handover/1` |
| `period` | ja | die Bezeichnung des Zeitraums, 1 bis 40 aus `A-Z a-z 0-9 - _`; Teil der Dateinamen. Eine Bezeichnung `JJJJ-MM` ergibt die Daten des Monats |
| `date_from`, `date_to` | wenn `period` kein Monat ist | erster und letzter Tag des Zeitraums; beide im Wirtschaftsjahr |
| `purpose` | nein | `real` (Vorgabe) oder `test`: ein Testzeitraum mit erzwungenen Kennzeichnungen und eigenem Stand der Beleg-IDs ([Übergabe](uebergabe.md#der-testzeitraum)) |
| `company` | ja | [Unternehmen](#unternehmen) |
| `batch` | nein | [Stapel](#stapel) |
| `documents` | nein | `{"state": "filed"}` (Vorgabe, `processID` 2) oder `{"state": "inbox"}` (`processID` 1) |
| `package` | nein | [Paket](#paket) |
| `vouchers` | ja | mindestens ein [Beleg](#belege) |
| `bookings` | ja | mindestens eine [Buchungszeile](#buchungen) |

## Unternehmen

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `name` | ja | der Name des Unternehmens |
| `adviser_number` | ja | die Beraternummer, ganze Zahl 1001 bis 9999999 (Header-Feld 11) |
| `client_number` | ja | die Mandantennummer in der Kanzlei, ganze Zahl 1 bis 99999 (Header-Feld 12) |
| `fiscal_year_start` | ja | der erste Tag des Wirtschaftsjahrs, ein Monatserster (Header-Feld 13) |
| `account_length` | ja | die Sachkontenlänge, 4 bis 8 (Header-Feld 14); Personenkonten haben eine Stelle mehr |
| `chart` | ja | `SKR03` oder `SKR04` (Header-Feld 27) |
| `automatic_accounts` | nein | die Konten mit Automatikfunktion im Kontenrahmen der Kanzlei; ohne sie und ohne `tax_accounts` gibt es eine Warnung |
| `tax_accounts` | nein | die Vorsteuer- und Umsatzsteuerkonten |
| `store_version` | nein | `previous` (Vorgabe) oder `new`: die Version des Belegspeichers des Herstellers, auf der der Bestand läuft. mit `new` entsteht kein Paket: Der Stapel trägt keine Belegverknüpfungen, Beleg-IDs werden nicht vergeben, und die Belegdateien sind nach der Rechnungsnummer benannt |

## Stapel

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `description` | nein | Header-Feld 17, bis 30 aus `A-Z a-z 0-9 _ . / -` und Leerzeichen; Vorgabe `Buchungsstapel <Zeitraum>` |
| `dictation_code` | nein | Header-Feld 18, leer, 2 oder 4 Großbuchstaben |
| `lock` | nein | `false` (Vorgabe) oder `true`: Header-Feld 21, ob der Import die Buchungen festschreibt |

## Paket

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `generating_system` | nein | Attribut `generatingSystem`, bis 40 Zeichen; Vorgabe `Kanzleibote` |
| `repository.category` | nein | Ebene 1 der Ablage, 1 bis 30 Zeichen; Vorgabe `Buchhaltung Export` |
| `repository.folders` | nein | Ebene 2 je Belegart, je 1 bis 30 Zeichen; Vorgaben `Eingangsrechnungen`, `Ausgangsrechnungen`, `Sonstige Belege` |

## Belege

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `id` | ja | der Schlüssel, auf den sich die Buchungszeilen beziehen, eindeutig in der Eingabe |
| `kind` | ja | `incoming_invoice`, `outgoing_invoice` oder `other` |
| `number` | ja | die Belegnummer, je Art eindeutig; Vorgabe für Belegfeld 1 und Schlüssel seiner Beleg-ID |
| `date` | ja | das Belegdatum; außerhalb des Wirtschaftsjahrs gibt es eine Warnung |
| `partner_name` | bei Rechnungen | der Name des Geschäftspartners; die Beschreibung des Dokuments |
| `partner_account` | bei Rechnungen | das Personenkonto des Partners (höchstens Sachkontenlänge + 1 Stellen); bei einem anderen Beleg optional |
| `designation` | nein | die Beschreibung eines Belegs ohne Partner |
| `gross_amount` | ja | der Bruttobetrag; ein negativer Betrag ist eine Gutschrift |
| `net_amount`, `tax_amount` | nein | sind beide angegeben, ist ihre Summe `gross_amount` |
| `currency` | nein | `EUR` (Vorgabe); jede andere Währung wird abgewiesen |
| `due_date` | nein | erscheint in den Keywords des Dokuments |
| `file` | nein | das Belegbild; ohne es hat der Beleg kein Dokument und seine Zeilen keine Verknüpfung (eine Warnung) |
| `attachments` | nein | weitere Dateien, an dasselbe Dokument geheftet; nur mit `file` |

## Buchungen

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `voucher` | ja | die `id` des Belegs |
| `amount` | ja | der Betrag der Zeile, größer 0 |
| `side` | ja | `S` (Soll auf `account`) oder `H` (Haben auf `account`) |
| `account`, `contra_account` | ja | Kontonummern aus Ziffern, nicht null, höchstens Sachkontenlänge + 1 Stellen |
| `tax_key` | nein | 1 bis 4 Ziffern oder leer ([buchhalterische Prüfungen](uebergabe.md#buchhalterische-prüfungen)) |
| `date` | ja | im Zeitraum |
| `document_number` | nein | Belegfeld 1; Vorgabe die `number` des Belegs |
| `document_field_2` | nein | Belegfeld 2, bis 12 Zeichen |
| `text` | nein | der Buchungstext; bei 60 Zeichen mit Warnung gekürzt |

## Der Stand der Beleg-IDs

Der Stand ist ein JSON-Dokument, das der Aufrufer aufbewahrt, eines je Bestand (und eines je Bestand für Testzeiträume):

```json
{
  "format": "kanzleibote-document-ids/1",
  "client": "1001/1",
  "purpose": "real",
  "documents": {
    "incoming_invoice|ER-2026-0041": {
      "guid": "AF62CA47-C148-4C22-BEC1-7B6573A01B4C",
      "sha256": ["001260b7b4e4b18c1c1b9cae0a069f1c589c91831678558b64afc23cfd1921f3"],
      "issued": "2026-12-01T09:00:00",
      "superseded": []
    }
  }
}
```

`client` ist Berater- und Mandantennummer, `purpose` `real` oder `test`; ein Stand eines anderen Bestands oder Zwecks wird abgewiesen. Jeder Eintrag ist nach `<Art>|<Nummer>` geordnet und hält die ID, den SHA-256 jeder Datei in Reihenfolge, wann sie vergeben wurde, und die IDs, die sie ersetzt hat.
