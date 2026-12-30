"""kanzleibote-format builds the files a company hands its tax office for one period, from a neutral JSON input.

A hand-over is the booking batch in the DATEV format (EXTF "Buchungsstapel"), the document package with a document id
per voucher (`document.xml` and the document images in ZIP files) or, for a data set on the new version of the vendor's
document store, the plain document files, and the state of the document ids issued. Building a hand-over never
transports it: whoever uses the files (a person who uploads them, a folder the user's own copy of the upload program
watches, later others) only carries what was built here. The package needs nothing but Python's standard library.

- `model`: reads and checks the input (input format `kanzleibote-handover/1`, docs/en/input-format.md)
- `accounting`: refuses booking rows that do not balance or would let the import compute tax twice
- `batch`: writes the booking batch
- `document_files`: checks the document images against the limits of the formats
- `document_package`: writes `document.xml` and the ZIP files of the document package
- `plain_files`: lists the document images alone, without XML
- `document_ids`: issues each document id once and keeps it
- `schema`: the optional check of `document.xml` against the vendor's schema, fetched into a local cache
- `handover`: builds a hand-over from the parts and writes it into a folder
- `__main__`: the command line with `check`, `build` and `plain`
"""

__version__ = "0.1.0.dev0"
