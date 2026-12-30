# Kanzleibote documentation

[Deutsch](../de/index.md)

Kanzleibote hands a company's bookkeeping from ERPNext 16 to its tax office. It is before 1.0, and it is not yet in regular use ([README](../../README.md)).

## The hand-over

A hand-over is what a company gives its tax office for one period:

- **the booking batch**, a file in the DATEV format with one row per booking, which the tax office imports into its accounting program;
- **the document images**, the invoice PDFs and receipts behind the bookings;
- **a document id per voucher**, which the batch carries in the row of each booking and the document store at the tax office's side carries on the image, so that each booking opens its image.

A document id is single-use: once the document store has seen it, it never accepts another document under it. Kanzleibote therefore issues each id once, remembers it, and hands a correction after a hand-over over as a later entry, never as a replacement.

## Delivery channels

A hand-over is built once and can reach the tax office through a delivery channel. The first channel is the upload of the document images through the vendor's own free Windows upload program, which the company runs itself in a container: the connector places the files in the folder the program watches and reports what the program did with each of them. Other channels, such as a download by a person, are meant to follow on the same model.

## The parts

| Part | Where | What it does |
|---|---|---|
| Frappe app `kanzleibote` | root of the repository | reads a company's vouchers and general ledger entries for a period and builds the hand-over |
| Kanzleibote Connector | `connector/` | takes the files of a hand-over, checks them, places them in the watched folder and reports the result per file |
| Desktop | `desktop/` | runs the upload program under Wine for the company's own sign-in, with a remote view in the browser |

## What this is and is not

Kanzleibote is independent of DATEV eG and contains no file of DATEV: no program, no schema file, no other content of DATEV's developer portal. Each company runs the upload program itself, with its own contract and the personal sign-in of one of its people, and accepts the vendor's terms through an explicit switch before anything of the vendor is fetched. Nothing in Kanzleibote operates the upload program's window or its sign-in. The details are in the [README](../../README.md#what-this-is-and-is-not) and on the page [Disclaimer](disclaimer.md).

## Pages

- [The format package](format-package.md): a guide to kanzleibote-format and its command line, with examples
- [Hand-over](handover.md): what the files contain, what the formats demand, the decisions taken and what is not verified
- [Input format](input-format.md): the neutral input of the format package, field by field, and its compatibility rule
- [User guide](user-guide.md): the settings of a company, a hand-over from its draft to the download, releases, document ids and the Accounting Period
- [ERPNext](erpnext.md): what the app reads, the rule from ledger entries to rows, what it refuses and where the company numbers live
- [Kanzleibote Connector](connector.md): sending files for a company to the watched folder over HTTP, companies and kinds, states, troubleshooting
- [Running the connector without containers](without-containers.md): the jar and the native program, glibc, a systemd unit
- [Development](development.md): tests, linters, translations and how a change reaches `main`
- [Desktop](desktop.md): the container for the upload program, its acceptance switch and the security of its Wine volume
- [Sign-in](sign-in.md): the sign-in to the upload program, step by step
- [Deployment](deployment.md): the desktop shape and the mail shape, with compose and with Kubernetes
- [Disclaimer](disclaimer.md): no warranty, no tax advice, the vendor's terms and responsibility for every hand-over
