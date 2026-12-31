# Development

[Deutsch](../de/entwicklung.md)

## Layout

The repository holds four parts; the format package has a version of its own, the other three share one:

- the Frappe app at the root as the Python package `kanzleibote`; its modules without a Frappe import are tested without a bench and covered to 100 % of their lines and branches, and the modules that read and write a site are tested on a site with ERPNext 16 in the CI;
- the format package kanzleibote-format in `format/`, a distribution of its own with its own `pyproject.toml`, tests and coverage gate of 100 %; its tests run with `python -m pytest --cov` in `format/`, after `python scripts/fetch_schemas.py` for the tests against the vendor's schema;
- the service Kanzleibote Connector, a Gradle project in `connector/`; Gradle commands run there;
- the desktop in `desktop/`, a container build with its scripts.

## Tests and linters

At the root of the repository:

```sh
python -m pip install -r requirements-dev.txt
pytest
pre-commit run --all-files
```

Each part adds its own tests and its own CI workflow when it arrives.

## The format package as a dependency

The app names the format package in `pyproject.toml` as `kanzleibote-format @ git+https://github.com/encircle360-oss/kanzleibote@<commit>#subdirectory=format`, a commit of this repository whose folder `format/` it needs, until the format package has a release. A change to `format/` that the app uses is followed by a commit that moves this pin to it. The tests without a bench install `./format` from the checkout, and the Frappe site job installs it from the checkout over the pinned commit, so that the site tests always run against the format package of the same commit. A pinned commit of a branch stays reachable once that branch is merged with a merge commit; the pin then moves to the merge commit on `main`. The Frappe site job installs the app with the pinned format package anonymously over the network, as `bench get-app` from a tag in a container build does, so a pin that does not resolve fails there.

## Files of other vendors

No file of another vendor is committed: no program, no installer, no schema file, no sample file of a developer portal. A test that needs such a file fetches it in the CI from its publisher, checks a pinned hash and keeps it in a local cache; when it cannot be fetched, the test is skipped with a reason that says so. `.gitignore` refuses schema files as a reminder.

## Pictures of the desk

The pictures of the [User guide](user-guide.md) under `docs/bilder/en` and `docs/bilder/de` are taken by the browser tests of the Frappe site job (`kanzleibote/tests/e2e`), from the app's own forms on the CI's site with the invented hand-overs of `kanzleibote/tests/e2e_data.py`, once with the desk in English and once in German. The job keeps them in its artifact `browser-tests-<frappe>` under `pictures/`; a change to a form is followed by a commit that copies the pictures of the current run into `docs/bilder`. No picture shows a program or page of the vendor.

## Translations

The user interface has English source texts and German translations. The documentation is English under `docs/en/` with a German mirror under `docs/de/`; `README.md` and `CHANGELOG.md` have `README.de.md` and `CHANGELOG.de.md`. The first line of a German page names the SHA-256 of the English page it was translated from, so `test_docs.py` fails when an English page changes until its mirror follows; the failing test shows the line to write.

## A release

The app, the connector and the desktop share one version, set in `kanzleibote/__init__.py` and `connector/build.gradle.kts` (the desktop takes it from its build argument `VERSION`); the format package keeps a version of its own, in `format/kanzleibote_format/__init__.py`, and the app pins it by the commit that sets that version. A release moves both to the new version, sets the format package to a release version of its own in a commit of its own when it changed since its last release, so that no hand-over records a development version, and moves the app's pin to that commit, turns the section *Unreleased* of both changelogs into the section of that version with its date, and leaves an empty *Unreleased* above it. After its pull request is merged, the tag `v<version>` goes on that commit of `main`. No workflow runs on a tag and nothing is published by one: the app is installed from the tag with `bench get-app`, and the images of the desktop and the connector are built from it.

## A change

Every change reaches `main` through a pull request with green CI: first a commit with the failing test, then the commit that makes it pass, with the documentation in both languages and the entry in both changelogs ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
