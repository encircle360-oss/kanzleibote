## What changes?

<!-- One topic per pull request. What changes for whoever runs Kanzleibote, and what internally? -->

## Checklist

- [ ] Test first: every change has a test that fails without it. No test was weakened.
- [ ] `pytest --cov` passes; for a change to the connector, `./gradlew check` in `connector/`; for changes to Frappe parts, the CI job "Frappe site (ERPNext v16)" passes too.
- [ ] `pre-commit run --all-files` passes.
- [ ] Documentation in `docs/en/` and `docs/de/`, the READMEs and both changelogs match the code.
- [ ] Every new text of the user interface has its German row in `translations/de.csv`.
- [ ] No new DocType or custom field without the maintainer's approval.
- [ ] No file of another vendor (program, installer, schema, sample) and no screenshot of the vendor's programs or pages.
- [ ] No real names, companies, adviser or client numbers, amounts, credentials or host names in code, tests, logs or screenshots.
