# Changelog

[Deutsch](CHANGELOG.de.md)

All notable changes to Kanzleibote are recorded in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The German mirror is [CHANGELOG.de.md](CHANGELOG.de.md); a change is entered in both in the same pull request.

## [Unreleased]

### Added

- The repository with its licence, the READMEs in English and German with what Kanzleibote is and is not, the documentation pages Overview, Development and Disclaimer in both languages, the rules for contributions, the linters and the security checks.
- The desktop: a container that runs the vendor's upload program under Wine with a remote view behind a password and a status writer for the connector; it holds no vendor files and downloads the program and Microsoft's runtimes, with signature and hash checks, only after the explicit acceptance switch. Deployment examples with compose and Kubernetes for the desktop shape (amd64) and the mail shape (connector alone), with a sketch of a second desktop, the guides Desktop, Sign-in and Deployment with pictures made by `scripts/desktop_pictures.py`, and a CI workflow that builds the image and checks the examples.
