# The format package

[Deutsch](../de/formatpaket.md)

A guide for everyone who wants the files of a hand-over without ERPNext: the format package **kanzleibote-format** and its command line. It turns a neutral JSON description of one period of a company into the files the tax office takes: the booking batch in the DATEV format, the document package with a document id per voucher, or the plain document files. The pictures on this page are made by `python format/scripts/make_pictures.py` from the invented example in `format/examples/`.

## What it is and is not

- **It is** a Python package with a command line that writes files in the published formats from your own bookkeeping data, and checks them against the rules of those formats before it writes anything.
- **It is not** an upload. It never signs in anywhere and sends nothing; you carry the files to the tax office yourself, for example by placing them in the folder that your own copy of the vendor's upload program watches, signed in with your own personal sign-in.
- **It is not** a product of DATEV eG, not checked or certified by it. A file that passes its checks is not thereby accepted by the vendor's programs; check at the tax office that each hand-over arrived.
- **It is not** tax advice. You stay responsible for every booking and document you hand over ([Disclaimer](disclaimer.md)).

## Requirements

- Python 3.14. Nothing else for the files.
- For the optional check against the vendor's schema: lxml (the extra `schema`) and the schema files in a local cache, fetched once by `python format/scripts/fetch_schemas.py`.
- At the tax office: the client's data set in the vendor's document store, adviser and client number, the account length, the chart (SKR03 or SKR04), and the lists of automatic and tax accounts of the adviser's chart.

## Installation

From the repository at a commit; the folder `format` is a distribution of its own:

```sh
pip install "kanzleibote-format[schema] @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format"
kanzleibote-format --version
```

Without the extra `schema` the package needs nothing but Python's standard library. While the repository is private, pip needs read access to it; once it is public, the line above works for anybody.

## The input

One JSON file per period in the input format `kanzleibote-handover/1`: the company's numbers, the vouchers with their document images and the booking rows. Every field, the rules for amounts and dates, and the compatibility rule of the format are on the page [Input format](input-format.md). File names in the input are relative to the JSON file. A complete invented example is `format/examples/period-2026-11/input.json`; `python format/examples/make_example_pdfs.py` writes its PDFs.

## The three commands

All three read the input, check everything and refuse with exit code 2 when anything is wrong; nothing is written then. The other exit codes: 3 for a wrong use of the command line, 4 when another build of the same data set holds the state ([below](#the-state-of-the-document-ids)), 5 when a file could not be read or written; the files of a hand-over are then written completely or not at all.

**check** names what `build` would write, and writes nothing:

```sh
kanzleibote-format check period-2026-11/input.json --out out --state document-ids.json
```

![check: what would be written](../bilder/format-check.svg)

**build** writes the document package, the batch and the new state of the document ids. `--created-at` fixes the creation time for reproducible files; without it the current time is used. `--require-schema` refuses a hand-over whose `document.xml` cannot be checked against the vendor's schema instead of warning:

```sh
kanzleibote-format build period-2026-11/input.json --out out --state document-ids.json
```

![build: the package, the batch and the state](../bilder/format-build.svg)

Hand the package over first and import the batch afterwards ([Hand-over](handover.md#order-of-upload-and-import)); the upload program takes a package placed in the company's folder "ohne Belegtyp" without further configuration. For a data set on the new store version, `build` writes the batch without links next to the document files instead ([below](#the-new-version-of-the-document-store)):

![build for the new store version: plain files and the batch without links](../bilder/format-build-new-store.svg)

**plain** writes the document images alone, each named by its voucher's own number (its `document_number`, such as a supplier's bill number, else its `number`; never the Belegfeld 1 of its rows, which for a payment names the invoice it settles), without XML, batch and document ids, after the same checks of the files; here for the example with `"store_version": "new"`:

```sh
kanzleibote-format plain period-2026-11/input-new-store.json --out plain
```

![plain: the document files alone](../bilder/format-plain.svg)

The package builds files and sends nothing. Bookings link to their documents only with a document package carried to a data set on the previous store version. Plain files, however they reach the document store (the connector's watched folder or its mail mode, or a download by a person who uploads them), carry no id and are not linked to their bookings; a person at the tax office can search for them by the invoice number in the file name.

**The output folder** holds the files of hand-overs and nothing else of value: write it, then carry the files from it, rather than writing straight into a folder an upload program watches. A write stages its files in a hidden folder beside the output folder and then moves them in one by one; a failure while staging leaves nothing, a rare failure while moving can leave a part. It removes only what an earlier write of the same period put there; other files stay. The list of what was written, with the data set and the state used, lives beside the folder as `.<folder>.kanzleibote-files.json`: writing another data set into the folder, or building with another state, is refused. A state of document ids inside the output folder is refused.

Further options of `check` and `build`: `--max-package-mb` (split size, default 100, at most 465), `--extended-file-types` (also BMP, CSV, DOC(X), ODT, ODS, PKCS7, RTF, TXT, XLS(X), for the previous store version only) and `--reissue-changed` ([The state of the document ids](#the-state-of-the-document-ids)). `kanzleibote-format --help` lists them.

## Refusals

A refusal lists every problem at once, each with the place in the input it concerns:

![a refusal with two problems](../bilder/format-refused.svg)

The most frequent ones:

| Message contains | Meaning and remedy |
|---|---|
| `invoice without a document image` | an incoming or outgoing invoice has no `file`; attach the image, or release the voucher with `document_missing_reason` and the reason, which the hand-over keeps as a warning |
| `account and contra account are both` | a row moves an account against itself; correct the rows |
| `does not balance` | the rows of a voucher do not move its gross amount on the partner account, or do not add up to it; correct the rows or the gross amount |
| `automatic account`, `second time` | a tax key on an automatic account, or explicit tax rows next to an automatic account; the import would compute the tax twice. Ask the tax office which accounts are automatic, book on accounts without automatic function, or use tax key 40 |
| `Belegfeld 1` | the voucher number has spaces, umlauts, dots or more than 36 characters; it is the key of open items and is never altered, so give a `document_number` that fits |
| `outside the period`, `fiscal year` | a booking date outside the period, or a period outside the fiscal year that `fiscal_year_start` begins |
| `files changed since document id` | the files of a voucher differ from those its document id was issued for ([below](#the-state-of-the-document-ids)) |
| `unknown input format` | the input names a version of the input format this release does not read; update the package or write the version it names |
| `not allowed`, `20 MB`, `not a PDF`, `file not found` | a document image of a type, size or content the upload does not take, or a wrong path |

A warning does not stop the build: it says, for example, that a booking text was cut to 60 characters or had characters outside Windows-1252 replaced, that a voucher has no document image and its rows no link, or that the check against the vendor's schema was skipped. The warnings are part of the result; keep them with the hand-over.

## The state of the document ids

The document store accepts a document id only once and skips a document whose id it already knows. The state of the document ids is therefore the memory of which id was issued for which voucher, and of every voucher handed over:

- **Where it lives.** By default `document-ids-<adviser>-<client>.json` (`.test.json` for a test period) in `$KANZLEIBOTE_STATE_DIR`, else in your data folder, `~/.local/share/kanzleibote` (or `$XDG_DATA_HOME/kanzleibote`); `--state FILE` names another file. **The first hand-over of a data set needs `--new-state`**; without it a missing state is refused, so that a build with another home folder or a mistyped path never starts a fresh state and issues every id again. A refused or failed build that started a state with `--new-state` removes it again, and the folder is checked before the state is saved. The flag is a guard, not a protection: `--new-state` with a fresh state folder and a fresh output folder, or `--state` pointing at an old copy, can still issue new ids; the protection is a registry of the issued ids, such as the one of the Frappe app. It never lives in the output folder, which is written, cleaned and delivered; a state there is refused, with the place to move it to. A state of the earlier format `kanzleibote-document-ids/1` is read and written back in the current format.
- **Keep one state per data set** (adviser and client number) and keep it safe, with your bookkeeping and in its backups. A state of another data set is refused. Several companies mean one input, one hand-over and one state each: the same voucher number in two companies gets two document ids, and a batch or package never holds vouchers of two companies.
- **Never delete it and never start a new one** for a data set that already received documents: a voucher handed over again would get a new id and arrive a second time.
- **A changed document** is refused: the store would skip the known id and the new content would never arrive. Restore the original file, or build with `--reissue-changed`, which issues a new id and keeps the old one under `superseded`; the old document stays in the store and is dealt with there.
- `build` saves the state with the new ids **before** it writes the files, each new id marked `pending`, and confirms them once the files are written: an id that is issued and never used does no harm, an id that is used and forgotten uploads a duplicate. A later build that finds a pending id uses it again and warns; check then whether the earlier files reached the tax office. `check` and a refusal leave the state as it was.
- `build` holds a lock (`<state>.lock`) from reading the state to confirming it. A second build of the same data set waits up to `--wait` seconds (30 by default) and then stops with exit code 4, writing nothing.
- Give each voucher a `source` in the input, a stable identity in your bookkeeping such as voucher type and number; the state is then keyed by it, and two kinds of voucher with the same number never share an id.

## The new version of the document store

A data set on the new version of the vendor's document store refuses the document package through the upload program at present; the vendor expects to lift this restriction from Q4/2027 ([Hand-over](handover.md#observed-with-the-vendors-document-store-december-2026)). Set `"store_version": "new"` in the company section: `build` then writes the batch **without** document links and the document images as plain files, which both versions accept, each named by its invoice number (`<number>.pdf`, a second file `<number>_2.pdf`); no document ids are issued, and the state records the vouchers without one. The documents are not linked to their bookings; a person at the tax office can search for each by the invoice number in its file name. The conversion to the new version is made by the tax office and cannot be undone.

## Test periods

There is no separate test data set: whatever is uploaded lands in the live document store. A test period (`"purpose": "test"`) is therefore made unmistakable, and the package enforces it: voucher numbers start with `TEST-`, file names with `TEST_`, partner names or designations with `Test`, booking texts and the batch description with `TEST`, and each document's note starts with `TEST - nicht buchen`. Its document ids are kept in a state of their own (`document-ids.test.json` by default); a test state refuses a real period and the other way round. The invented example `format/examples/test-period/` files its documents in the inbox, so that they can be removed with the least rights; `python format/examples/test-period/make_test_pdfs.py` writes its PDFs with the line "TEST – KEIN ECHTER BELEG – NICHT BUCHEN" on every page. Its batch is meant for the vendor's checking program and must not be imported.

## Troubleshooting

- **`warning: document.xml was not checked against the vendor's schema`**: lxml is missing or the schema is not in the cache. Install the extra `schema` and run `python format/scripts/fetch_schemas.py`; set `KANZLEIBOTE_XSD_DIR` to use another folder.
- **`SHA-256 mismatch`** when fetching the schema: the vendor published a new version under the same address; check the developer portal and pass the new address and hash with `--url` and `--sha256`.
- **`characters outside code page Windows-1252 in the booking text replaced`**: the batch is written in Windows-1252; letters such as `Ł` become their base letter, other characters `_`. Belegfeld 1 is never altered and is refused instead.
- **`there is no state of document ids for data set …`**: the build found no state where it looked. If the data set never had a hand-over, build with `--new-state`; otherwise name its state with `--state` or set `KANZLEIBOTE_STATE_DIR`, and restore it from a backup if it is lost. Never start a new state for a data set that received documents.
- **`were written with the state of document ids …`** or **`holds the files of data set …`**: the output folder belongs to another state or another data set; build with the state named in the message, or write into a folder of its own.
- **`Busy. Nothing was written`** (exit code 4): another build of the same data set is running or its program hangs; wait for it, or end it. The lock is released by the system when that program ends.
- **Several packages instead of one**: a package holds at most 4999 documents, 5000 files and the size limit; the parts are named `package-<period>-partNN.zip` and all belong to the hand-over.
- **A document arrived twice, or not at all**: compare the state of the document ids with the store; never edit the state by hand.
