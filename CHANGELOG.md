# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Kanzleibote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The repository with its licence, the READMEs in English and German with what Kanzleibote is and is not, the documentation pages Overview, Development and Disclaimer in both languages, the rules for contributions, the linters and the security checks.
- Kanzleibote Connector in `connector/`: places files handed over by HTTP atomically in the folder the upload program watches, reads the program's result log per client and shows a refusal as `failed` with its reason and code; `GET /v1` describes the connector and its targets, `connector/openapi.yaml` its interface; native image and jar built and smoke-tested in CI.
