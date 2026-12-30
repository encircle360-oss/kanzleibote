# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Kanzleibote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The repository with its licence, the READMEs in English and German with what Kanzleibote is and is not, the documentation pages Overview, Development and Disclaimer in both languages, the rules for contributions, the linters and the security checks.
- The format package kanzleibote-format in `format/`, installable on its own: the booking batch in the DATEV format, the document package with a document id per voucher, the plain document files and the state of the document ids, from the documented input format `kanzleibote-handover/1`, with the command line `check`, `build` and `plain`, the fetch of the vendor's schema into a local cache, the pages The format package (a guide with pictures made by `format/scripts/make_pictures.py`), Hand-over and Input format in both languages.
- For a data set on the new store version the format package builds the batch without document links next to the plain files, and plain files are named by invoice number.
- The state of the document ids lives outside the output folder, one file per data set in the user's data folder; it is saved with the new ids marked pending before any file is written and confirmed afterwards, a build holds a lock on it, it records every voucher handed over, with or without an id, and it is keyed by the voucher's optional `source`; states of the format `kanzleibote-document-ids/1` are read and written back as `/2`.
- A write removes only the files an earlier write of the same period put into the folder and writes all files of a hand-over or none; a state inside the output folder is refused.
- An invoice without a document image is refused unless the input releases it with a reason; a row whose account equals its contra account is refused, a personal account against a personal account is warned; booking texts outside Windows-1252 are transliterated with a warning; the optional fields cost centre, EU VAT id, service date and due date of a row and the date on the document; the option to require the check against the vendor's schema; exit codes of their own for wrong use, a held state and file errors.
- The command line refuses a missing state unless `--new-state` starts it, and a folder refuses the files of another data set or another state; the list of written files and the staging folder live beside the output folder; an earlier state entry is taken over only with the voucher's files; plain files are named by the voucher's own number and never overwrite each other.
- The Frappe app with workspace, rail entry, about box, German translations and the check of the minimum Frappe and ERPNext 16.52.0 at install and migrate, and its read side: the input of a hand-over from ERPNext's submitted vouchers and general ledger entries, the rule that turns the entries of each voucher into rows against its party, bank account or a clearing account, netted per account, with the invoice each payment row settles in Belegfeld 1, cost centres, due dates and the EU VAT id of intra-community supplies, the releases of invoices without image, the refusals per voucher with their way out, the requirement of the immutable ledger, and the page ERPNext in both languages.
