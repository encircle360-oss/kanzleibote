# Contributing to Kanzleibote

Issues and pull requests are welcome. Kanzleibote hands a company's bookkeeping from ERPNext to its tax office; it is before 1.0, and it is not yet in regular use. This page describes how a contribution works and which rules apply. The rules apply to people and coding agents alike, see [AGENTS.md](AGENTS.md).

## Reporting problems and ideas

Please open an [issue from the templates](https://github.com/encircle360-oss/kanzleibote/issues/new/choose). **No real names, companies, adviser or client numbers, account numbers, amounts, credentials or host names** in issues, screenshots, logs or pull requests; invented data is fine as long as it shows the problem. **No screenshots of the vendor's programs or web pages.** Security issues are not reported publicly but as described in [SECURITY.md](SECURITY.md).

## A pull request

1. **Branch by topic**, such as `batch-credit-note`.
2. **Test first.** Each change starts with a test that fails without it, as its own commit before the code. No existing test is weakened or deleted to get green. The modules of the app without Frappe and the connector stay at the coverage their gates demand.
3. **One topic per pull request**, with its documentation in English and German and its entry in both changelogs (`CHANGELOG.md`, `CHANGELOG.de.md`).
4. **Check locally:** `pytest --cov` and `pre-commit run --all-files` at the root of the repository, `./gradlew check` in `connector/` for a change to the connector; whoever changes the Frappe parts also runs `bench --site <site> run-tests --app kanzleibote` or relies on the CI, see [Development](docs/en/development.md).
5. **Open the pull request.** The template asks for the change and a checklist. The CI must be green.
6. **Review.** A maintainer reviews every change before it is merged. New DocTypes and custom fields need the maintainer's approval before they are built.

## Rules in the code

- **A document id is issued once and never lost.** A voucher keeps its id across hand-overs; a correction after a hand-over is a later entry.
- **Fail closed.** A voucher that cannot be turned into balanced rows, a file that fails a check, an upload the vendor's program refused: each is reported as such, never passed on as if it were fine.
- **Money is exact.** `Decimal` in Python, `BigDecimal` in Java, never floating point.
- **No files of other vendors.** No program, installer, schema or sample file of a vendor is committed or built into an image; tests fetch such files from their publisher with a pinned hash ([Development](docs/en/development.md#files-of-other-vendors)).
- **No automation of the vendor's program.** Nothing clicks or types in its window, and nothing enters, stores or forwards its sign-in.
- **Nothing secret and nothing personal** in logs, exceptions or error messages.
- **English in the code**, English and German in the documentation, English source texts with German translations in the user interface.
- **Comments explain why**, never what, and never the history of a change.
- **No new dependencies without a reason.** What is added is pinned exactly and justified in the pull request.
- **Style:** `ruff` with the configuration in `pyproject.toml` (tabs, 110 characters, double quotes); Spotless with google-java-format in `connector/`.

## Commits

Commit messages are English, in the imperative, in lower case, and complete the sentence "If applied, this commit will …": `test that a credit note books against the customer`, `report a refused upload with the reason the program logged`. No ticket prefixes, no trailers.

## Conduct

We treat each other with respect, take criticism of the work and not of the person, and assume that everyone does their best. Whoever does not keep to this is addressed by the maintainers and excluded if necessary.

## Licence of contributions

By contributing you agree that your contribution is published under the [AGPL-3.0-or-later](LICENSE), and you confirm that you have the right to contribute it under that licence.
