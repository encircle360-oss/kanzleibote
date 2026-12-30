# Notes for coding agents

Coding agents may work on this project, for maintainers and contributors alike. The person who opens a pull request remains responsible for it and must understand the change. This file is the entry point; the rules are in [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/en/development.md](docs/en/development.md) and apply to people and agents alike.

## What an agent needs to know

- **Project:** Kanzleibote hands a company's bookkeeping from ERPNext 16 to its tax office: per period a hand-over with a booking batch in the DATEV format, the document images and a document id per voucher ([docs/en/index.md](docs/en/index.md)). Three parts with one version: the Frappe app `kanzleibote` at the root (Python 3.14, tabs, `ruff`), the service Kanzleibote Connector in `connector/` (Java 25, Spring Boot 4, Gradle wrapper, GraalVM native image) and the desktop container in `desktop/`.
- **Format package:** `format/` is the distribution `kanzleibote-format` (import `kanzleibote_format`), with its own version, `pyproject.toml`, tests and 100 % coverage gate; standard library only, no Frappe, nothing that names ERPNext as a requirement. Its input format `kanzleibote-handover/1` is a contract ([docs/en/input-format.md](docs/en/input-format.md)): a change of meaning or a new required field makes `/2`.
- **App:** pure modules (`about`, `requirements`, `settings`, `ledger_rows`, `vouchers`) are covered to 100 % without a bench; `reading.py` reads ERPNext and is tested on a site (`tests/test_reading.py`). The app depends on the format package at a commit of this repository (`pyproject.toml`); move the pin when the app needs a change in `format/`.
- **Vocabulary:** name things by what they are for the tax office: a hand-over, a period, a delivery channel, a download. The vendor's upload program is one delivery channel, not the name of anything.
- **Tests:** the app's tests without a bench run with `pytest --cov`; the tests on a site run with a bench, which the CI provides. The connector's tests run with `./gradlew check` in `connector/`. Do not build a bench or a native image locally when memory is short.
- **Languages:** code, comments, commit messages and pull requests are English. The user interface has English source texts and a complete German translation. The documentation is English with a German mirror; `test_docs.py` fails when they drift apart.
- **Commits:** English, imperative, lower case, without prefixes and without trailers, completing "If applied, this commit will …".
- **The vendor:** no file of the vendor (program, installer, schema or sample file, other content of its developer portal) in the repository or in an image; tests fetch schema files with a pinned hash and are skipped with a reason when they cannot. Nothing automates the vendor's program or advises to: nothing clicks or types in its window, nothing enters, stores or forwards its sign-in, no screenshots of its programs or pages. Its name never names the project, a package, an image, a class or a configuration key, and nothing reads as approved or supported by it.
- **Desktop and deployment:** `desktop/` is the Wine container for the upload program, `deploy/` holds compose and Kubernetes examples for the desktop shape and the mail shape; `test_desktop.py` and `.github/workflows/desktop.yml` check them. Never start the desktop with `DESKTOP_ACCEPT_VENDOR_TERMS=yes` in a test or in the CI, never give the connector the Wine volume or the desktop's user id, and make the pictures of its guides with `scripts/desktop_pictures.py`, never as captures of the vendor's program.

## Guard rails

1. **Test first, visible in the history.** First a commit with the failing test, then the commit that makes it pass. No test is weakened, skipped or deleted to get green.
2. **A document id is issued once and never lost.** The vendor's document store accepts an id only once; a correction after a hand-over is a later entry.
3. **Fail closed.** What cannot be mapped, checked or confirmed is reported, never passed on.
4. **No real data.** No real names, companies, adviser or client numbers, account numbers, amounts, addresses, credentials or host names in code, tests, fixtures, logs, issues, commits or pull requests. Test data is invented; the vendor's public example numbers are fine; addresses use `example.com`.
5. **No secrets.** An agent never asks for, reads, stores or logs a password, API key, token or certificate of a real system.
6. **One pull request, one topic.** Documentation in both languages and the changelog entry in both changelogs come in the same pull request.
7. **Nothing unreviewed on `main`.** Every change reaches `main` through a pull request with green CI.
8. **Pinned dependencies.** Whatever is added is pinned exactly and justified; actions by commit SHA with the version as a comment.
9. **New DocTypes and custom fields only with the maintainer's approval.**
10. **No mention of AI tools.** Code, documentation, commits and pull requests do not name AI tools, coding agents or assistants as authors of or contributors to a change, not even in trailers or footers.
11. **Name only what the app builds on.** Frappe and ERPNext, the apps of this family and, only as a functional description, the vendor's programs and formats may be named; other products are not, except the tools the deployment itself runs on.
12. **The documentation describes what exists.** Planned behaviour is not described as if it were built.
13. **No import of another app of the family.** Other apps are read by name at call time and through declared hooks, and every such interface is documented.

- **Connector:** Gradle project in `connector/`, package `com.encircle360.oss.kanzleibote`: `check/` (file names, content, ZIP), `company/` (`Companies` discovers the company folders and their kinds on every folder site, `Kind` maps folder names to stable keys), `delivery/` (`Routing` decides from configuration alone the mode of each company and kind and refuses what is not allowed), `folder/` (`Site`), `mail/` (`Outbox`, `Mailer`; decided at start, never by a bean condition, as conditions are fixed in the native image), `store/` (`ItemStore` places files and derives their state, per company), `result/` (`ResultLog` parses the upload program's result log, `Results.latest` picks the deciding entry), `web/` (`ItemController` under `/v1`, every item call names the company), `watcher/` (health). Tests under `connector/src/test/java` next to their package, invented log lines in `testing/ResultLines`; `./gradlew check` keeps 100 % of lines and branches. `connector/openapi.yaml` is the interface; `OpenApiTest` compares it with the code ([docs/en/connector.md](docs/en/connector.md)).

## Recurring tasks

- **A text in the user interface:** English source text in the code, its German row in `kanzleibote/translations/de.csv`.
- **A page of the documentation:** the English page under `docs/en/`, the German page under `docs/de/` with the same headings and a link to each other, and the first line of the German page as the failing `test_docs.py` shows it.
- **A new state rule in the connector:** a test with invented, realistic log lines in `ResultLogTest` or `ItemStoreTest` (always per company), the rule in `result/Results` or `ItemStore.refresh`, a new state in `store/FileState`, `connector/openapi.yaml` and the table "States" of `docs/en/connector.md` and its mirror; what is assumed about the log goes under "Not verified" there.
