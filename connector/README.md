# Kanzleibote Connector

A small HTTP service that places files for a company in the folder that the user's own copy of an upload program watches, and reports per file what the program's result log says about it. Any system can hand files to it with plain HTTP:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: ER-2026-0041' \
     --data-binary @ER-2026-0041.pdf \
     'http://127.0.0.1:8090/v1/companies/1001-1/items/invoice-in?filename=ER-2026-0041.pdf'
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1
```

- Documentation: [docs/en/connector.md](../docs/en/connector.md) ([Deutsch](../docs/de/connector.md)): installation, configuration, companies and kinds, states, health, security, troubleshooting; [running without containers](../docs/en/without-containers.md).
- Interface: [openapi.yaml](openapi.yaml) (OpenAPI 3.1).
- Build and test: `./gradlew check`, `./gradlew bootJar`, `docker build -f Containerfile .`, then `../.github/scripts/connector-smoke-test.sh`.

AGPL-3.0-or-later, encircle360 GmbH.
