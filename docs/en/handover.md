# Hand-over

[Deutsch](../de/uebergabe.md)

What the files of a hand-over contain, what the published formats demand, which decisions Kanzleibote takes where the formats leave a choice, and what is not verified. The files are built by the format package [kanzleibote-format](../../format/README.md) from the neutral input described on the page [Input format](input-format.md). This page is for maintainers and for anyone who checks the files against the formats; it links the vendor's public documentation instead of quoting it at length.

## The files

A package hand-over consists of:

1. **`package-<period>.zip`** (or `package-<period>-partNN.zip` when split): the document package in the format of the vendor's *XML-Schnittstelle online*, a `document.xml` with the document images. Each voucher with an image becomes one document under a document id (GUID) that Kanzleibote chose.
2. **`EXTF_Buchungsstapel_<period>.csv`**: the booking batch in the *DATEV-Format* (EXTF, header version 700, format category 21 "Buchungsstapel", format version 13). Each row carries its voucher's document id in field 20 "Beleglink" as `BEDI "<GUID>"`, so that after the tax office imports the batch each booking opens its document image.
3. **The state of the document ids**, which the caller keeps outside the folder of the files: which id was issued for which voucher, with the SHA-256 of its files, and which vouchers were handed over without one.

For a data set on the new version of the vendor's document store, which does not take the package yet ([Observed with the vendor's document store](#observed-with-the-vendors-document-store-december-2026)), a hand-over consists of the batch **without** document links and the document images as plain files, each named by its voucher's own number (its `document_number`, such as a supplier's bill number, else its `number`; never the Belegfeld 1 of its rows, which for a payment names the invoice it settles) (`<number>.pdf`, a second file `<number>_2.pdf`); no document ids are issued, and the state records the vouchers without one. The plain files alone can also be built for either version. Bookings link to their documents only with a document package carried to a data set on the previous store version. Plain files, however they reach the document store (the connector's watched folder or its mail mode, or a download by a person who uploads them), carry no id and are not linked to their bookings; a person at the tax office can search for them by the invoice number in the file name.

Recommended order at the tax office: the documents first, then the batch import ([Order of upload and import](#order-of-upload-and-import)). The upload program takes a package placed in the company's folder "ohne Belegtyp" without further configuration.

## Sources

All pages were read on 2026-12-30. The developer portal and the help platform render their text with JavaScript; the developer portal's text was read from the portal's own content interface, the help documents with a headless browser.

- [S1] Developer portal, *DATEV XML-Schnittstelle online* (pages "Einstieg", "Zeichensatz", "Formatbeschreibung", "Werkzeuge", "XSD-Files", "Changelog"): <https://developer.datev.de/de/file-formats>
- [S2] same, pages "Verwaltungsdatendatei" (document.xml) and "Belegsatzdatendatei" (ledger data)
- [S3] the schema files of version 6.0, <https://developer.datev.de/assets/XSD_3c866dbe96.zip> (attribute documentation of `Document_v060.xsd`); never copied into the repository, see [The vendor's schema](#the-vendors-schema)
- [S4] help document 1035732, *DATEV XML-Schnittstelle online – allgemeine Informationen*: <https://wissensplattform.apps.datev.de/help/document/1035732>
- [S5] help document 1020025, *Übersicht und Funktionen im DATEV Belegtransfer*: <https://wissensplattform.apps.datev.de/help/document/1020025>
- [S6] help document 1071558, *Belege hochladen – Überblick*: <https://wissensplattform.apps.datev.de/help/document/1071558>
- [S7] Developer portal, *DATEV-Format* (pages "Einstieg", "Zeichensatz", "Header", "Buchungsstapel", "Werkzeuge"): <https://developer.datev.de/de/file-formats/details/datev-format/getting-started>, <https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch>
- [S8] help document 1003221, *ASCII-Import: Feldbeschreibungen für Standardformate*: <https://wissensplattform.apps.datev.de/help/document/1003221>
- [S9] *Schnittstellenvorgaben für DXSO-Format*: <https://developer.datev.de/de/product-detail/accounting-dxso-jobs/2.0/documentation/interface-requirements-file>
- [S10] *Schnittstellenvorgaben für DATEV-Format*: <https://developer.datev.de/de/product-detail/accounting-extf-files/2.0/documentation/interface-requirements-file>
- [S11] *Schnittstellenvorgaben Buchungsdatenservice*: <https://developer.datev.de/de/product-detail/accounting-extf-files/2.0/documentation/interface-requirements>
- [S13] help document 0907054, *SKR03 / SKR04: Steuerschlüssel-Tabelle*: <https://wissensplattform.apps.datev.de/help/document/0907054>
- [S14] help document 1070393, *DATEV XML-Schnittstelle online – Prüftool*: <https://wissensplattform.apps.datev.de/help/document/1070393>
- [S17] help document 1028796, *Belege löschen in DATEV Belege online*: <https://wissensplattform.apps.datev.de/help/document/1028796>
- [S20] help document 1049583, *Belege löschen oder wiederherstellen* (new version): <https://wissensplattform.apps.datev.de/help/document/1049583>
- [S22] *Nutzungsbedingungen DATEV Developer Portal und DATEV-Schnittstellen*, version 19.08.2024: <https://developer.datev.de/de/assets/Nutzungsbedingungen_DATEV_Developer_Portal_und_DATEV_Schnittstellen.pdf>
- [S23] help document 1027787, *Neue Version DATEV Belege online – Einschränkungen und Funktionen*: <https://wissensplattform.apps.datev.de/help/document/1027787>

Community threads of the vendor were seen only as search snippets (the pages are behind a bot check); where they are mentioned below, they are marked as unconfirmed.

## The document package

### Which XML variant

The XML interface defines the administrative file `document.xml` (exactly once per package), a ledger data file ("Belegsatzdatendatei", `LedgerImport` 6.0) and an older invoice data file [S1]. Kanzleibote uses **neither data file**, only `document.xml` with image files (reason under [What the package carries](#what-the-package-carries)). Schema version 6.0, namespace `http://xml.datev.de/bedi/tps/document/v06.0` [S1, S3].

### Structure of document.xml

`archive` (attributes `version="6.0"`, `generatingSystem` up to 40 characters) → `header/date` (creation time without time zone) → `content` → 1 to 4999 `document` [S2, S3]. Each `document` has, in this order: `description` (up to 40 characters), `keywords` (up to 255), 1 to 50 `extension`, and a `repository` with three levels (category, folder, register; names up to 30 characters, created when missing) [S3]. Its attributes are `guid` (pattern 8-4-4-4-12 hex), `type` (1 incoming invoice, 2 outgoing invoice, absent "ohne Belegtyp") and `processID` (1 inbox, 2 filed and locked) [S2, S3]. An extension `xsi:type="File" name="…"` names one file of the ZIP; several File extensions are stapled into one document [S3]. The vendor advises against adviser and client numbers in the header, because they are chosen at upload time [S2].

Characters: UTF-8 restricted to the published character set; file names in the ZIP ASCII only; no folders in the ZIP [S1].

### Document ids

The document id is generated by the delivering system and must be unique; an id already present in the document store makes the store skip that document and process the rest of the package; the id links the document to its booking [S3]. The vendor's interface requirements say the same: each id can be used only once [S11]. **A second upload under a known id is skipped silently, and an id cannot replace a document.** Hence the rules in [Decisions](#decisions).

### Limits

A package of at most 465 MB technically, about 100 MB recommended; at most 20 MB per file [S1]; at most 5,000 files per ZIP including the XML files, no password [S5]; at most 4999 documents per `document.xml` (schema; the prose says 5000, the schema is declared decisive) [S2, S3]; at most 50 files per document [S3]. File types for the upload program: PDF, GIF, JPG, JPEG, TIF, TIFF, PNG, XML for every version of the document store; BMP, CSV, DOC, DOCX, MSG, ODS, ODT, PKCS7, RTF, TXT, XLS, XLSX, ZIP only for the previous version [S6].

### What the package carries

A ledger data file would make the document store propose a booking for each position and hand it to the accounting program [S4], so every voucher would reach the tax office twice, once from the batch and once from the proposal; and a document with ledger data cannot be linked to an id through `document.xml` [S3]. Without a data file a document carries `description`, `keywords` (shown as a note), `type`, `repository` and `processID` [S3]. **Decision:** no ledger data. The partner's name goes into `description`, voucher number, date, amount, partner account and due date into `keywords`, where they are visible but book nothing.

### Document state

| Setting | XML | Meaning [S2, S3] |
|---|---|---|
| `filed` (default) | `processID="2"` | the document is filed in the repository and locked; the document store does not offer it for booking or payment again |
| `inbox` | `processID="1"` | the document lands in the inbox, the repository is ignored; with the store's booking proposals ("Buchungsassistent") on, the store proposes invoice data, which the vendor itself warns may book the voucher twice when bookings also arrive another way |

Because the store ignores the repository for `processID=1`, Kanzleibote writes no `<repository>` for `inbox`. `filed` stays the default: the bookings come from the batch. Deleting: an untouched inbox document can be moved to the trash with the standard rights; a filed document is locked and needs the special rights [S17]; in the new version the condition is that the document is not booked [S20]. Whether the store frees an id when its document is deleted is not known.

## The booking batch

File name prefix `EXTF_`; line 1 the header (31 fields), line 2 the column headings, then the rows; fields separated by `;`, every line ends with CR/LF, text in double quotes with inner quotes doubled, no control characters, decimal comma, no thousands separator; code page Windows-1252 [S7]. The year of the document date (`DDMM`) comes from header field 13, the start of the fiscal year [S7]. One batch per period, as the vendor recommends one file per booking period [S7].

| # | Field | Value | Rule (`R` refuse, `T` cut) |
|---|---|---|---|
| 1 | Umsatz | the row amount | R: greater than 0, at most 10 integer digits, 2 decimals; given as string or integer, floats refused |
| 2 | Soll/Haben | `side` S or H, relating to field 7 | R |
| 3–6 | currency fields | empty (header default EUR) | R: vouchers in another currency are refused |
| 7, 8 | Konto, Gegenkonto | the input | R: digits, not zero, at most account length + 1 |
| 9 | BU-Schlüssel | `tax_key` | R: 1 to 4 digits or empty |
| 10 | Belegdatum | booking date as DDMM | R: date outside the period; the period must lie in the fiscal year of header field 13 |
| 11 | Belegfeld 1 | `document_number` (default: the voucher number) | R: up to 36 of `A-Z a-z 0-9 _ $ & % * + - /`; it is the key of open items, so it is never altered |
| 12 | Belegfeld 2 | `document_field_2` | R: up to 12 (help document 1003221; the portal says 36), same characters |
| 14 | Buchungstext | `text` | T at 60 with a warning; control characters become spaces, and characters outside Windows-1252 become their base letter (`Łódź` becomes `Lódz`) or `_`, with a warning: the text is informational |
| 20 | Beleglink | `BEDI "<GUID>"` | generated; empty for a voucher without image and for the new store version |
| 37 | KOST1 | `cost_center` | R: 1 to 8 letters and digits, a length every version of the vendor's programs takes |
| 40 | EU-Land u. UStID (Bestimmung) | `eu_vat_id` | R: the code of an EU member state (`EL` for Greece, `XI` for Northern Ireland) and 2 to 13 capitals or digits |
| 115 | Leistungsdatum | `service_date` as DDMMYYYY | R: an ISO date in the input |
| 117 | Fälligkeit | `due_date` of the row as DDMMYYYY | R: an ISO date in the input |
| others | empty | text columns as `""`, the others empty, as in the vendor's example file | |

Header: field 8 origin `""`, 17 description (R: up to 30 of `A-Z a-z 0-9 _ . / -` and space), 18 dictation code (R: empty, 2 or 4 capitals), 19 = 1 (financial accounting), 20 = 0, **21 Festschreibung = 0 by default**, so that the tax office can still correct imported bookings (`batch.lock: true` writes 1), 22 `EUR`, 27 `03` or `04` from the chart [S7]. Encoding Windows-1252, CR/LF after every line including the last, no byte order mark.

### Accounting checks

- **Each voucher balances.** For an invoice, the rows' net movement on the partner account equals the gross amount (debit for an outgoing invoice, credit for an incoming one; a negative gross amount is a credit note). For another voucher without partner account the row amounts add up to the gross amount. Net plus tax equals gross where both are given.
- **Two different accounts.** A row whose account equals its contra account is refused: it moves nothing and can only come from a pairing error. A row of a personal account against a personal account is accepted with a warning: neither the format description nor the vendor's public help says whether the import takes it ([What is not verified](#what-is-not-verified)); a clearing account between the two is the safe way.
- **No tax computed twice.** Tax keys work only on accounts without an automatic tax function [S13]. A tax key other than 40 on an automatic account is refused, a tax key on a tax account is refused, and a voucher that books its tax explicitly on a tax account uses neither tax keys nor automatic accounts, except an automatic account with key 40, which lifts the automatic function [S13]. Three ways are therefore accepted: explicit tax rows on non-automatic accounts without key, gross rows with a key on non-automatic accounts, or gross rows on automatic accounts without key. The lists of automatic and tax accounts come from the adviser's chart; without them a warning is given.
- Every problem is collected and reported together; nothing is written on a refusal.

### Tax and the VAT return

A batch with explicit tax rows carries the tax as booking rows on the tax accounts and **no tax key**; an automatic account with key 40 has its automatic function lifted. The tax office's accounting program therefore books the amounts, but it has no tax base and no tax rate per booking from which to derive the lines of a VAT return, to reconcile tax against revenue, or to fill the recapitulative statement of intra-community supplies. Which tax return lines the program fills from such rows is not verified. A company that hands over such batches must agree with its tax office who prepares and files the VAT return, and from which figures. Field 40 (EU country and VAT id) is written only where the input gives it.

## Order of upload and import

The vendor recommends, for the online counterpart of exactly this pair of files, to send all linked documents first and the batch afterwards; the link is made through field 20 [S11]. It is a recommendation, not a stated hard rule; a community post reports the link also appears when the batch comes first (unconfirmed). **Recommendation: documents first, then the batch.**

## One document and several rows

A row has one Beleglink field with one program code and one id [S7, S8], so a row cannot link several documents; several files can be stapled into one document with one id [S3], which Kanzleibote does for attachments. That several rows link the same id is forbidden nowhere, and the vendor's own ledger path links one document to every position of an invoice [S3, S4]. Kanzleibote writes the voucher's id on every row of that voucher. **Not yet confirmed by an import.**

## Registration

The vendor's review process applies to integrations of its online data services [S9, S10]. For files, the portal terms say that file format interfaces can be used without registration, from the freely accessible documentation [S22, A.2.3 and part C]. The client company needs its own document store contract and a personal sign-in with the right "Belege – Standardrechte" [S4, S6].

## The vendor's schema

The portal terms reserve the distribution of the portal contents [S22, E.2.3], so the schema files are neither in the repository nor in the package. `format/scripts/fetch_schemas.py` downloads the vendor's ZIP, checks the pinned SHA-256 and extracts `Document_v060.xsd` and `Document_types_v060.xsd` into `~/.cache/kanzleibote/xsd` or `$KANZLEIBOTE_XSD_DIR`. The format package checks its own rules, written from the public documentation, always; the schema check is extra and runs only when the files are in the cache and lxml is installed (lxml comes with Frappe 16 as a dependency of its dependencies, and is pinned in `requirements-dev.txt` and in the extra `schema` of the package at the version a Frappe 16 site resolves). Without it a build warns that the schema check was skipped. The tests that need the schema fetch it and are skipped with the reason when that fails; the CI fetches it first, warns when the portal cannot be reached, and fails when the download differs from the pinned SHA-256, since that means the vendor changed the schema.

## Observed with the vendor's document store (December 2026)

Uploads and an import with invented data, as reported by the people who made them:

- **Data set on the previous version of the document store:** the package was accepted; the documents arrived with the document type from the XML. The `keywords` arrived verbatim as the document's note ("Notiz"), the `description` as the business partner's name ("Geschäftspartner-Name"). Invoice number, date and amount were read by the document store itself from the PDF.
- **Import at a tax office:** a batch of three rows with Beleglinks was imported into the tax office's accounting program; every booking opened its uploaded document through its Beleglink, and the import marked the linked documents as booked in the document store.
- **The vendor's check programs:** the vendor's checking program for the DATEV format accepted a generated batch (0 messages on the header and 0 on the records; field 9 passes empty, unpadded and padded), and the vendor's check tool for the XML interface accepted a generated `document.xml` in all ten steps. Both are Windows programs of the vendor and are not part of Kanzleibote.
- **Data set on the new version of the document store:** the package was refused with the message #DCO01301 that the company uses the new version; plain files were accepted. Documents delivered as plain files carry no id and cannot be linked to a booking. Help document 1027787 expects the XML interface through the upload program back "voraussichtlich ab Q4/2027" [S23]. The conversion of a data set to the new version is made by the tax office and cannot be undone.

Consequences: `description` carries the partner's name (40 characters, cut at a word boundary), the rest goes into `keywords`. With `company.store_version: new` no package is built: the batch carries no document links, no document ids are issued, and the document files are named by invoice number, so that a person can search for them; there is no link.

## The test period

A test period (`"purpose": "test"`) lands in the live document store, since there is no separate test data set. The format package therefore enforces markings that make it unmistakable: voucher numbers start with `TEST-`, file names with `TEST_`, partner names or designations with `Test`, booking texts and the batch description with `TEST`; the keywords of each document start with `TEST - nicht buchen` (a hyphen, because the en dash is outside the character set of the XML). Its document ids are kept in a state of their own, and a test state refuses a real period and the other way round. The invented example `format/examples/test-period/` uses the inbox state, so that the documents can be removed again with the least rights; its PDFs carry "TEST – KEIN ECHTER BELEG – NICHT BUCHEN" at the top and bottom of every page. Its batch is meant for the vendor's checking program only and must not be imported by anybody.

## Decisions

Package
- Pure archive documents: File extensions, `guid`, `type`, `processID` and a repository only for `filed`; no ledger data.
- Repository: category `Buchhaltung Export` (configurable), a folder per voucher kind, register `YYYY-MM`.
- One voucher is one document; attachments are stapled to it. File names in the ZIP: `<voucher number with non-alphanumerics as _>_<first 8 characters of the id>_<n>.<ext>`.
- The header carries only `date`.
- Description and keywords: typographic characters become ASCII, other characters outside the character set become `_` with a warning (informational fields only). Every `document.xml` is checked against the character set before anything is written, and against the vendor's schema when it is in the cache.
- File types: the set valid for every version by default; `--extended-file-types` adds the types of the previous version. PDF files must start with `%PDF-`. Empty files and files over 20,000,000 bytes are refused.
- Splitting: a new ZIP when the next document would exceed 4999 documents, 5000 ZIP entries or the size limit (default 100 MB, at most 465 MB).
- Writing: the files of a hand-over are written into a hidden folder beside the output folder, on the same file system, and moved into the output folder one by one once all of them are there. A failure while writing leaves nothing in the output folder; a failure while moving, which is rare, can leave a part, so the write is not all-or-none. Nothing is staged inside the output folder, which may be a folder an upload program watches.
- The list of a folder's files lives beside it as `.<folder>.kanzleibote-files.json`, not in it: it records the data set and the state of document ids the files were written with, and the files each write of a period put there. A write removes only files that an earlier write of the same period put into the folder and this one no longer has; without that list only package parts of the same period, by their exact names. Nothing else in the folder is touched. A write of another data set into the folder, or one with another state, is refused, and two writers into one folder take turns on the lock of that list. A state of document ids inside the output folder is refused.
- An incoming or outgoing invoice without document image is refused unless the input releases it with a reason (`document_missing_reason`): a booking without its document cannot be checked, and an image added after the rows were imported cannot be linked without importing them again. Another voucher without image, and a released invoice, gets no id and no document; its rows carry an empty Beleglink, and the warning, with the reason, is part of the result, so that the caller keeps it with the hand-over.
- Plain files are named by their voucher's own number (`document_number`, else `number`), never by the Belegfeld 1 of its rows; letters, digits, `-` and `_` are kept and every other character becomes `_`. A second file of a voucher gets `_2`; a name another file already has gets the next free counter, so no file is dropped.

Document ids
- `uuid4`, upper case, the same in XML and batch.
- The state is keyed by the voucher's `source` where the input gives one (a stable identity in the producing system, such as voucher type and name), else by `<kind>|<voucher number>`. Without a source a journal entry and a payment of the same number, both of kind `other`, would share an entry; with it they never do. An entry kept under `<kind>|<number>` moves to the source's key when the voucher first carries a source only when its files are the voucher's, for every kind; otherwise the voucher is refused with the instruction to move the entry by hand, also under `--reissue-changed`. The input never holds two vouchers of one kind and number.
- A second build reuses the id. If the files of a voucher changed, the build is refused, since the document store would skip the known id and the new content would never arrive; reissuing gives a new id and keeps the old one under `superseded` (the old document stays in the store and is dealt with there).
- Every voucher handed over is recorded, with its id or without one (no image, or the new store version), and with the period of its first hand-over, so that a caller can tell later what the tax office already has.
- One state per data set, by default `document-ids-<adviser>-<client>.json` (`.test.json` for test periods) in `$KANZLEIBOTE_STATE_DIR`, else in the user's data folder (`$XDG_DATA_HOME/kanzleibote` or `~/.local/share/kanzleibote`): the state is data that must outlive every output folder, and the output folder is written, cleaned and delivered. A missing state is never taken for a data set without ids: the command line refuses it unless `--new-state` starts it for the first hand-over of a data set, and refuses `--new-state` when the state exists. A refused or failed build that started a state with `--new-state` removes it again, and the folder is checked before the state is saved. The flag is a guard, not a protection: `--new-state` with a fresh state folder and a fresh output folder, or `--state` pointing at an old copy, can still issue new ids; the protection is a registry of the issued ids, such as the one of the Frappe app.
- Order: the state with the new ids is saved first, each new id marked `pending`, then the files are written, then the state is saved again with the ids confirmed. An id that is issued and never used does no harm; an id that is used and forgotten uploads a duplicate. A later build that finds a pending entry uses the same id and warns. A build confirms only the ids whose files it wrote; a pending id of another period stays pending.
- A build holds an exclusive lock on `<state>.lock` from loading the state to confirming it; a second build of the same data set waits (30 seconds by default) and then stops with exit code 4, writing nothing.

## What is not verified

Checked by the tests: `document.xml` against the vendor's schema and character set, ZIP layout and limits, the batch against the published field expressions, Windows-1252 bytes, CR/LF and field counts. Observed beyond them: the import with links and the vendor's two check programs ([Observed with the vendor's document store](#observed-with-the-vendors-document-store-december-2026)). Not verified:

- that several rows may link the same id (the import above had one row per document);
- the length of Belegfeld 2 (12 or 36), handled by the stricter value;
- tax keys in a real import (the rows Kanzleibote writes from ERPNext carry none; key 40 only where the settings allow it);
- how the tax office's program treats explicit tax rows on tax accounts in its VAT reconciliation and its VAT return; the batch carries the tax as rows of its own and no tax key, so the program cannot derive a tax base from it ([Tax and the VAT return](#tax-and-the-vat-return));
- whether the import refuses a row whose account equals its contra account (the format package refuses it before) or a personal account against a personal account (warned);
- the rules for fields 37, 40, 115 and 117, written conservatively and not yet checked against the published expressions or an import;
- documents uploaded after the batch import, and locked (`processID=2`) documents;
- whether a document id becomes free again after its document was deleted;
- where plain files appear in the new version of the document store.
