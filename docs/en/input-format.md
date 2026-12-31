# Input format

[Deutsch](../de/eingabeformat.md)

The neutral input of a hand-over, which the format package [kanzleibote-format](../../format/README.md) reads: one JSON document (or the same structure as a mapping in Python) per period of a company. It is a contract: any bookkeeping, for example an ERP, can produce it, and the format package turns it into the files described on the page [Hand-over](handover.md). The Frappe app of Kanzleibote is one producer among others.

## Compatibility

The input names its version in `format`. The current version is **`kanzleibote-handover/1`**.

- An **additive, optional** field keeps the version: a release of the format package that knows the field reads inputs with and without it, and an older release ignores it.
- **A change of meaning** of an existing field, **a new required field**, a removed field or a stricter rule for an existing value makes a new version, `kanzleibote-handover/2`.
- A release of the format package reads every version it lists and refuses any other version with a message that names the versions it reads. Release 0.1 reads `kanzleibote-handover/1`.
- What the package builds from an input is not part of the contract; a change of output is a matter of the package's own version.
- Dropping the support of a version is a major version of the format package (its [README](../../format/README.md#versions)).

The state of the document ids has its own version, `kanzleibote-document-ids/2`, under the same rule; release 0.1 reads `/1` as well and writes it back as `/2`.

## Example

The invented example `format/examples/period-2026-11/input.json`, shortened:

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

The account numbers follow common SKR03 usage for illustration only; which accounts are automatic accounts in the client's chart comes from the tax office.

## General rules

- Amounts are strings or integers with at most two decimals (`"119.00"`, `119`); a floating-point number is refused.
- Dates are ISO dates `YYYY-MM-DD`.
- File names are relative to the folder of the input file (or the folder given to `model.load`), or absolute.
- Every problem is collected; a refusal names all of them, and nothing is written.

## Top level

| Field | Required | Meaning |
|---|---|---|
| `format` | yes | the version of the input, `kanzleibote-handover/1` |
| `period` | yes | the label of the period, 1 to 40 of `A-Z a-z 0-9 - _`; part of the file names. A label `YYYY-MM` gives the dates of the month |
| `date_from`, `date_to` | when `period` is no month | first and last day of the period; both inside the fiscal year |
| `purpose` | no | `real` (default) or `test`: a test period with enforced markings and its own state of document ids ([Hand-over](handover.md#the-test-period)) |
| `company` | yes | [Company](#company) |
| `batch` | no | [Batch](#batch) |
| `documents` | no | `{"state": "filed"}` (default, `processID` 2) or `{"state": "inbox"}` (`processID` 1) |
| `package` | no | [Package](#package) |
| `vouchers` | yes | at least one [voucher](#vouchers) |
| `bookings` | yes | at least one [booking row](#bookings) |

## Company

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | the company's name |
| `adviser_number` | yes | the tax adviser's number, integer 1001 to 9999999 (header field 11) |
| `client_number` | yes | the client number at the tax office, integer 1 to 99999 (header field 12) |
| `fiscal_year_start` | yes | the first day of the fiscal year, the first of a month (header field 13) |
| `account_length` | yes | the length of the general ledger accounts, 4 to 8 (header field 14); personal accounts have one digit more |
| `chart` | yes | `SKR03` or `SKR04` (header field 27) |
| `automatic_accounts` | no | the accounts with an automatic tax function in the adviser's chart; without them and without `tax_accounts` a warning is given |
| `tax_accounts` | no | the input and output tax accounts |
| `store_version` | no | `previous` (default) or `new`: the version of the vendor's document store the data set runs. With `new` no package is built: the batch carries no document links, no document ids are issued, the state records the vouchers without one, and the document files are named by invoice number |

## Batch

| Field | Required | Meaning |
|---|---|---|
| `description` | no | header field 17, up to 30 of `A-Z a-z 0-9 _ . / -` and space; default `Buchungsstapel <period>` |
| `dictation_code` | no | header field 18, empty, 2 or 4 capitals |
| `lock` | no | `false` (default) or `true`: header field 21, whether the import locks the bookings |

## Package

| Field | Required | Meaning |
|---|---|---|
| `generating_system` | no | attribute `generatingSystem`, up to 40 characters; default `Kanzleibote` |
| `repository.category` | no | level 1 of the filing place, 1 to 30 characters; default `Buchhaltung Export` |
| `repository.folders` | no | level 2 per voucher kind, 1 to 30 characters each; defaults `Eingangsrechnungen`, `Ausgangsrechnungen`, `Sonstige Belege` |

## Vouchers

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | the key the booking rows refer to, unique in the input |
| `kind` | yes | `incoming_invoice`, `outgoing_invoice` or `other` |
| `number` | yes | the voucher number, unique per kind; the key of its document id where it has no `source` |
| `document_number` | no | the voucher's own Belegfeld 1, such as a supplier's bill number; the default of its rows' Belegfeld 1 and the name of its plain files; default `number` |
| `date` | yes | the voucher date; outside the fiscal year it gives a warning |
| `partner_name` | for invoices | the business partner's name; the document's description |
| `partner_account` | for invoices | the partner's personal account (account length + 1 digits at most); for another voucher optional |
| `designation` | no | the description of a voucher without partner |
| `gross_amount` | yes | the gross amount; a negative amount is a credit note |
| `net_amount`, `tax_amount` | no | when both are given, their sum equals `gross_amount` |
| `currency` | no | `EUR` (default); any other currency is refused |
| `due_date` | no | shown in the document's keywords |
| `source` | no | a stable identity of the voucher in the producing system, unique across all its vouchers and periods, for example `Journal Entry ACC-JV-2026-00011`; the key of its entry in the state of the document ids |
| `document_date` | no | the date on the document, such as a supplier's invoice date; shown in the document's note instead of `date` |
| `file` | for invoices | the document image; an incoming or outgoing invoice without it is refused unless `document_missing_reason` is given; another voucher without it has no document and its rows no link (a warning) |
| `attachments` | no | further files stapled to the same document; only with `file` |
| `settled_in_voucher` | no | `true` for an invoice paid within its own voucher, such as a sale at the till: its rows leave the partner account where it began instead of moving the gross amount |
| `document_missing_reason` | no | releases a voucher without `file` with the reason; the reason is in the warnings of the hand-over. Refused next to `file` |
| `reversal` | no | `true` for a voucher handed over before and cancelled since: its rows reverse the rows the tax office has, dated in this period, and link the document id the state holds for the same `source` (or `<kind>\|<number>`); it carries no `file`, gets no new id, and is refused when the state does not hold the voucher. Its amounts are those of the original with the opposite sign |
| `keeps_document` | no | `true` for a voucher handed over before whose rows go out again as they went out, in a period built anew after its hand-over was cancelled: its rows link the document id the state holds for it, like a reversal, and it carries no `file`; a voucher is either a reversal or keeps its document |

## Bookings

| Field | Required | Meaning |
|---|---|---|
| `voucher` | yes | the `id` of the voucher |
| `amount` | yes | the row amount, greater than 0 |
| `side` | yes | `S` (debit on `account`) or `H` (credit on `account`) |
| `account`, `contra_account` | yes | account numbers of digits, not zero, at most account length + 1 digits; two different accounts |
| `tax_key` | no | 1 to 4 digits or empty ([accounting checks](handover.md#accounting-checks)) |
| `date` | yes | inside the period |
| `document_number` | no | Belegfeld 1; default the voucher's `document_number` |
| `document_field_2` | no | Belegfeld 2, up to 12 characters |
| `text` | no | the booking text; cut at 60 characters, characters outside Windows-1252 replaced, each with a warning |
| `cost_center` | no | field 37 KOST1, 1 to 8 letters and digits |
| `eu_vat_id` | no | field 40, the EU country code and VAT id of the partner, for example `ATU12345678` |
| `general_reversal` | no | `true` writes `1` into field 118 *Generalumkehr (GU)*: the row is written like any reversal, with the sides of the row it reverses swapped and the plain tax key, and the import posts it as a negative amount on the side of that row; only for a row of a voucher with `reversal` |
| `service_date` | no | field 115, the date of the supply or service |
| `due_date` | no | field 117, the due date of the row |

## The state of the document ids

The state is a JSON document the caller keeps, one per data set (and one per data set for test periods):

```json
{
  "format": "kanzleibote-document-ids/2",
  "client": "1001/1",
  "purpose": "real",
  "vouchers": {
    "incoming_invoice|ER-2026-0041": {
      "guid": "AF62CA47-C148-4C22-BEC1-7B6573A01B4C",
      "sha256": ["001260b7b4e4b18c1c1b9cae0a069f1c589c91831678558b64afc23cfd1921f3"],
      "issued": "2026-12-01T09:00:00",
      "period": "2026-11",
      "superseded": []
    },
    "source:Journal Entry ACC-JV-2026-00011": {
      "guid": null,
      "sha256": [],
      "issued": "2026-12-01T09:00:00",
      "period": "2026-11"
    }
  }
}
```

`client` is adviser and client number, `purpose` `real` or `test`; a state of another data set or purpose is refused. Each voucher handed over has an entry, keyed by `source:<source>` where the input gives a source, else by `<kind>|<number>`. It holds the id (`null` for a voucher handed over without one), the SHA-256 of each file in order, when it was issued, the period of its first hand-over, the ids it replaced, and `"pending": true` while the files of the build that issued it are not confirmed as written. In `/1` the entries were under `documents` and only vouchers with an id had one; `/1` is read as `/2`.
