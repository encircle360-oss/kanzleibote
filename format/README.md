# kanzleibote-format

The files a company hands its tax office for one period, built from a neutral JSON input: the booking batch in the DATEV format (EXTF "Buchungsstapel"), the document package with a document id per voucher that links each booking to its image, or the plain document files. The input can come from any bookkeeping, for example from an ERP; the package needs nothing but Python 3.14 and its standard library.

It is the format part of [Kanzleibote](../README.md) and is installed on its own. It builds files; it does not upload them. Whoever uses them carries them to the tax office, for example by placing them in the folder their own copy of the vendor's upload program watches.

DATEV is a trademark of DATEV eG. kanzleibote-format is independent and is not developed, approved, certified, supported or endorsed by DATEV eG; the name is used only to say which file formats it writes.

## Install

From the repository, at a commit (the folder `format` is its own distribution):

```sh
pip install "kanzleibote-format @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format"
# with the optional check against the vendor's schema:
pip install "kanzleibote-format[schema] @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format"
```

## Use

```sh
kanzleibote-format check input.json --out out/   # check everything, name what would be written, write nothing
kanzleibote-format build input.json --out out/   # write package(s), batch and the state of the document ids
                                                 # (new store version: the batch without links and the plain files)
kanzleibote-format plain input.json --out out/   # write the document files alone, named by invoice number
```

`python -m kanzleibote_format` works the same. A refusal exits with code 2, lists every problem and writes nothing. Keep the state of the document ids safe, one per data set: it is the memory of which document ids were issued. It lives outside the output folder, by default in `~/.local/share/kanzleibote` (or `$KANZLEIBOTE_STATE_DIR`), or where `--state FILE` says; the first hand-over of a data set needs `--new-state`, and a missing state is refused otherwise.

The guide with examples, refusals and troubleshooting is the page [The format package](../docs/en/format-package.md). The input format `kanzleibote-handover/1` is described field by field, with its compatibility rule, on the page [Input format](../docs/en/input-format.md); what the files contain and why is on the page [Hand-over](../docs/en/handover.md). The folder `examples/` holds an invented period and an invented test period; their PDFs are written by `python examples/make_example_pdfs.py` and `python examples/test-period/make_test_pdfs.py`.

## The vendor's schema

The vendor's schema files are not part of this package. `python scripts/fetch_schemas.py` fetches them from the vendor's developer portal, checks the pinned SHA-256 and keeps the two files needed in `~/.cache/kanzleibote/xsd` or in `$KANZLEIBOTE_XSD_DIR`. When they are there and lxml is installed, every `document.xml` is also checked against them; the rules written from the public documentation are checked always.

## Tests

```sh
pip install -e ".[schema]" pytest pytest-cov
python scripts/fetch_schemas.py   # optional: the tests that need the schema are skipped without it
python -m pytest --cov
```

## Versions

kanzleibote-format has its own version, in `kanzleibote_format/__init__.py`, independent of the Frappe app, following Semantic Versioning: a fix is a patch, reading a new input format version or a new optional field is a minor version, and dropping an input format version or changing what a written file contains for the same input is a major version. Which input format versions a release reads is listed on the page [Input format](../docs/en/input-format.md#compatibility).

## Licence

GNU Affero General Public License v3.0 or later ([LICENSE](LICENSE)), by encircle360 GmbH and all contributors.
