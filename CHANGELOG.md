# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Kanzleibote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The repository with its licence, the READMEs in English and German with what Kanzleibote is and is not, the documentation pages Overview, Development and Disclaimer in both languages, the rules for contributions, the linters and the security checks.
- Kanzleibote Connector in `connector/`: places files handed over by HTTP atomically in the folder the upload program watches, discovers the companies and their document type folders from the program's folder tree and uses only allowed ones, reads the program's result log per company and shows a refusal as `failed` with its reason and code; `GET /v1` describes the connector, `connector/openapi.yaml` its interface; image and native program for amd64 and arm64 and the jar built and smoke-tested in CI.
- Connector modes: per allowed company and kind, configuration decides between folder mode, with several folder sites for desktops of different people, and mail mode, in which the connector itself sends each PDF or TIFF document by e-mail to the store's upload address with a persisted outbox and bounded retries, and reports only what the mail server said; the package kind only for companies on the previous store version.
