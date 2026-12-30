<div align="center">

# Kanzleibote

**Hands a company's bookkeeping from ERPNext 16 to its tax office: once per period a booking batch and the document images, each booking linked to its image.**

Part of [ERP-Germany](https://github.com/encircle360-oss/erp-germany), the free ERP for German companies, built on ERPNext.

[![Linters](https://github.com/encircle360-oss/kanzleibote/actions/workflows/linters.yml/badge.svg)](https://github.com/encircle360-oss/kanzleibote/actions/workflows/linters.yml)
[![Security](https://github.com/encircle360-oss/kanzleibote/actions/workflows/security.yml/badge.svg)](https://github.com/encircle360-oss/kanzleibote/actions/workflows/security.yml)
[![Last commit](https://img.shields.io/github/last-commit/encircle360-oss/kanzleibote?label=Last%20commit)](https://github.com/encircle360-oss/kanzleibote/commits/main)
[![License](https://img.shields.io/github/license/encircle360-oss/kanzleibote?label=License)](LICENSE)
[![ERPNext 16](https://img.shields.io/badge/ERPNext-16-0089FF)](https://github.com/frappe/erpnext)
[![Matrix](https://img.shields.io/badge/Matrix-Join%20Chat-0dbd8b?logo=matrix&logoColor=white)](https://matrix.to/#/#oss:encircle360.com)

[State](#state) · [What this is and is not](#what-this-is-and-is-not) · [Documentation](#documentation) · [Community](#contributing-and-community) · [Deutsch](README.de.md)

</div>

> **Status: in development, not yet fit for use.** Kanzleibote is before 1.0 and is not yet in regular use. What exists already is listed under [State](#state).

**Which part to take:**

- **I use ERPNext:** the Frappe app `kanzleibote`, which builds each hand-over from ERPNext's own records.
- **I have another system and want to hand in documents over HTTP:** Kanzleibote Connector with the desktop. The connector places the files in the folder that your own copy of the vendor's upload program watches; it is no interface of or to the vendor's service, and each company runs it for itself with its own personal sign-in.
- **I only need the files (package and batch) and upload them myself:** the format package [kanzleibote-format](format/README.md) and its command line, installed on its own, from a neutral JSON input.

Kanzleibote hands a company's bookkeeping to its tax office. Many German tax offices work with the programs of DATEV eG; they take a period's bookings as a booking batch in the DATEV format, a file they import, and they read the document images in the company's document store at DATEV. Kanzleibote builds both from ERPNext's own records: for each period a hand-over with the batch, the document images and a document id per voucher that links each booking to its image. "Kanzlei" is German for the tax office, "Bote" for messenger; the name follows the naming of its sibling projects.

A hand-over can reach the tax office in more than one way. The first delivery channel is the upload of the document images through the vendor's own free Windows upload program, which each company runs itself, with its own personal sign-in, in a container next to its ERPNext. Others, such as a download by a person, are meant to follow on the same model.

## What Kanzleibote is made of

- **The Frappe app `kanzleibote`** at the root of the repository: it reads a company's submitted vouchers and their general ledger entries for a period and builds the hand-over. It builds the neutral input of the format package and leaves the files to it.
- **The format package kanzleibote-format** in `format/`: a Python package of its own with a command line, without Frappe, that writes the booking batch, the document package with its document ids and the plain document files from a neutral JSON input ([Input format](docs/en/input-format.md)).
- **Kanzleibote Connector** in `connector/`: a small service (Java 25, Spring Boot, GraalVM native image) that takes the files of a hand-over, checks them and places each one atomically in the folder the upload program watches. It reports for each file whether it is waiting, uploaded or refused, with the reason the upload program logged.
- **The desktop** in `desktop/`: a container that runs the upload program under Wine, with a remote view in the browser for the person who signs in. It contains no file of the vendor: the program is fetched on the first start only when the user accepts the vendor's terms.

## What this is and is not

DATEV, DATEV Unternehmen online, DATEV Belege online and DATEV Belegtransfer are trademarks of DATEV eG. Kanzleibote is independent and is not developed, approved, certified, supported or endorsed by DATEV eG. It contains no DATEV software, no DATEV schema files and no other content of DATEV's developer portal. The names are used only to say which programs and file formats Kanzleibote works with.

- **It is** software that writes files in published formats from a company's own bookkeeping, and a container setup in which a company runs the vendor's upload program for itself.
- **It is not** a product of the vendor, not checked or certified by the vendor, and not an interface of the vendor's online services. A file that passes Kanzleibote's checks is not thereby accepted by the vendor's programs.
- **Every company uses its own sign-in.** The upload program is run by the company itself, under its own contract, with the personal sign-in of a person of that company, who signs in by hand. Kanzleibote never enters, stores on its own behalf or forwards that sign-in, and nothing in it clicks or types in the upload program's window. Running it for other companies, or holding another person's sign-in, is not what it is for.
- **No vendor files are shipped.** Neither this repository nor an image built from it contains the upload program, the runtimes it needs or the vendor's schema files. The desktop fetches the program and Microsoft's runtimes from their publishers only after the user sets the acceptance switch, which names the vendor's terms of use and Microsoft's licence. The tests fetch the schema files from the vendor's portal with a pinned hash.
- **The vendor may change its programs at any time** in a way that stops Kanzleibote from working. Check at the tax office that every hand-over arrived before relying on it.

## State

**Status: in development, not yet fit for use.** This repository holds the licence, the documentation, the contribution rules, the linters and the security checks, and the parts listed here.

- **Desktop and deployment examples:** the desktop container for the upload program (no vendor files; downloads only after the acceptance switch), the deployment examples for the desktop shape and the mail shape, each with compose and Kubernetes ([Desktop](docs/en/desktop.md), [Deployment](docs/en/deployment.md)). Built and checked in the CI without the vendor's program; the Kubernetes examples have not run in a cluster.

- **Format package** (`format/`): the booking batch, the document package with document ids, the plain document files named by invoice number (with a batch without links for the new store version) and the state of the document ids, from the input format `kanzleibote-handover/1`, with the command line `check`, `build` and `plain`; tested without a bench, against the vendor's schema where it can be fetched. A batch with links was imported at a tax office and opened its documents; what is still open is on the page [Hand-over](docs/en/handover.md#what-is-not-verified).
- **App, data model and hand-over** (`kanzleibote/`): per company the Tax Adviser Settings with its accounts and cost centres as links, a hand-over per company and period that is built and submitted in background jobs, shows its refusals with the way out, takes releases with a reason, stores its exact input and its files and offers them for download, and the registry of document ids with one live id per voucher kept by the database; roles Kanzleibote Manager and Kanzleibote User limited by User Permission on Company ([User guide](docs/en/user-guide.md)). Files whose route says so go to the Kanzleibote Connector, once each, with their states fetched back. The tax office's website users download the submitted hand-overs of the companies their access rows name on a page of their own, each download checked and logged.
- **App, read side** (`kanzleibote/`): the app with its workspace, rail entry and about box; it builds the input of a hand-over for a company and a period from the submitted Sales Invoices, Purchase Invoices, Journal Entries and Payment Entries and their general ledger entries, turns the entries of each voucher into rows against its party (or its bank account) that balance and carry no tax key, needs the immutable ledger, and refuses per voucher what it cannot hand over without guessing ([ERPNext](docs/en/erpnext.md)). The company numbers come from the Tax Adviser Settings of the company.
- **Kanzleibote Connector:** places files handed over by HTTP in the folder the upload program watches, for each allowed company, and reports per file whether it is waiting, uploaded or refused, with the program's reason and code ([docs](docs/en/connector.md)).

## Requirements

- Frappe 16 and ERPNext 16, at least 16.52.0 of each (removing the app uses a function of the rail that Frappe has from 16.52.0); install and migrate refuse older versions. Only the current major version is supported.
- Python 3.14 for the app; Java 25 and GraalVM for building the connector; a container runtime for the desktop.

## Documentation

- [Overview](docs/en/index.md): what a hand-over is and how the parts fit together
- [The format package](docs/en/format-package.md): a guide to kanzleibote-format and its command line, with examples
- [Hand-over](docs/en/handover.md): what the files contain, what the formats demand, the decisions taken and what is not verified
- [Input format](docs/en/input-format.md): the neutral input of the format package, field by field, and its compatibility rule
- [User guide](docs/en/user-guide.md): the settings of a company, a hand-over from its draft to the download, releases, document ids and the Accounting Period
- [ERPNext](docs/en/erpnext.md): what the app reads, the rule from ledger entries to rows, what it refuses and where the company numbers live
- [Development](docs/en/development.md): tests, linters, translations and how a change reaches `main`
- [Disclaimer](docs/en/disclaimer.md): no warranty, no tax advice, the vendor's terms and responsibility for every hand-over
- [Contributing](CONTRIBUTING.md), [Notes for coding agents](AGENTS.md), [Security](SECURITY.md)

## Contributing and community

### Contributions are welcome

Kanzleibote lives from people with different tax offices, charts of accounts and companies taking part. You can

- **become a maintainer**, for one part or the whole project,
- **open pull requests** for fixes, mappings and documentation,
- **test**, especially with other charts of accounts, tax cases and tax offices than ours,
- **improve documentation and examples**,
- **report problems** or propose functions.

Every contribution counts.

### How it works

1. Fork the repository and create a branch
2. Write the change with its tests (test first, see [Contributing](CONTRIBUTING.md))
3. Check locally: `pre-commit run --all-files` and `pytest`
4. Open a pull request with a short description and the source of the rule it follows
5. Go through the review together until it fits

### Becoming a maintainer

Whoever wants to take on lasting responsibility shows it best through pull requests and help in issues and discussions, and then writes to **oss@encircle360.com**.

Who uses the projects is listed at ERP-Germany under [Adopters](https://github.com/encircle360-oss/erp-germany/blob/main/ADOPTERS.md).

## Support and professional services

### Community support

- **Matrix:** [#oss:encircle360.com](https://matrix.to/#/#oss:encircle360.com) for direct exchange with maintainers and users
- **Issues:** [problems and wishes for Kanzleibote](https://github.com/encircle360-oss/kanzleibote/issues)
- **Discussions:** [questions and exchange](https://github.com/encircle360-oss/kanzleibote/discussions)
- **Problems in ERPNext or Frappe themselves** please report to the respective project: [frappe/erpnext](https://github.com/frappe/erpnext/issues), [frappe/frappe](https://github.com/frappe/frappe/issues)

### Professional support

For help to run your own Kanzleibote for your company, to set up the hand-over with your tax office, and for training: **hello@encircle360.com**. Kanzleibote is not a service run for others; each company runs its own.

## Disclaimer

Kanzleibote is provided without any warranty and, as far as the law allows, without liability (sections 15 and 16 of the [licence](LICENSE)). Kanzleibote is software, not tax advice. Whoever runs it stays responsible for every booking and every document handed to the tax office, and for using the vendor's programs under the vendor's terms. It is before 1.0 and not yet in regular use. What this means in detail is on the page [Disclaimer](docs/en/disclaimer.md).

Kanzleibote is not an offer of Frappe Technologies Pvt. Ltd. or of DATEV eG and is affiliated with neither. ERPNext is a trademark of Frappe Technologies Pvt. Ltd.; DATEV is a trademark of DATEV eG.

## Licence

Kanzleibote is free software under the [GNU Affero General Public License v3.0 or later](LICENSE) (AGPL-3.0-or-later), by encircle360 GmbH and all contributors.

Introduction, operation and support: [encircle360.com](https://encircle360.com/?ref=kanzleibote)
