# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Kanzleibote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The repository with its licence, the READMEs in English and German with what Kanzleibote is and is not, the documentation pages Overview, Development and Disclaimer in both languages, the rules for contributions, the linters and the security checks.
- The format package kanzleibote-format in `format/`, installable on its own: the booking batch in the DATEV format, the document package with a document id per voucher, the plain document files and the state of the document ids, from the documented input format `kanzleibote-handover/1`, with the command line `check`, `build` and `plain`, the fetch of the vendor's schema into a local cache, the pages The format package (a guide with pictures made by `format/scripts/make_pictures.py`), Hand-over and Input format in both languages.
- For a data set on the new store version the format package builds the batch without document links next to the plain files, and plain files are named by invoice number.
- The Frappe app with workspace, rail entry, about box, German translations and the check of the minimum Frappe and ERPNext 16.52.0 at install and migrate, and its read side: the input of a hand-over from ERPNext's submitted vouchers and general ledger entries, the rule that pairs the entries into balanced rows without tax key, the refusals, and the page ERPNext in both languages.
