#!/usr/bin/env bash
# shellcheck disable=SC2016 # the commands shown in the pictures carry $TOKEN literally
# Makes the pictures of the connector's guide (docs/bilder/connector-*.svg) from a real run with
# invented data: it starts the executable jar against a temporary documents folder with two invented
# companies, in folder mode and, for one kind of the second company, in mail mode against a small
# SMTP server of its own on loopback, makes the calls the guide shows and renders their answers with
# render_terminal.py. Nothing leaves the machine; no window of another program is shown.
#
#   scripts/make_connector_pictures.sh [connector.jar]
#
# Without an argument it builds the jar with ./gradlew bootJar in connector/. Needs java 25, curl
# and python3.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
jar=${1:-}
if [[ -z $jar ]]; then
  (cd "$repo/connector" && ./gradlew --no-daemon --quiet bootJar)
  jar=$(ls "$repo"/connector/build/libs/kanzleibote-connector-*.jar)
fi
port=18091
token=picture-token-invented-0123456789abcdef
work=$(mktemp -d)
pid=""
smtp_pid=""
cleanup() {
  for process in "$pid" "$smtp_pid"; do
    if [[ -n $process ]]; then
      kill "$process" 2> /dev/null || true
      wait "$process" 2> /dev/null || true
    fi
  done
  rm -rf "$work"
}
trap cleanup EXIT

docs=$work/docs
for folder in 1001-1/Rechnungseingang 1001-1/Kontoauszug "1001-1/ohne Belegtyp" \
  29098-55003/Rechnungseingang 29098-55003/Gutschriftseingang "29098-55003/ohne Belegtyp"; do
  mkdir -p "$docs/belege/$folder"
done
mkdir -p "$work/status/log" "$work/proc/4242"
printf 'C:\\Program Files\\upload\\upload.exe\0' > "$work/proc/4242/cmdline"
printf '{"state": "installed", "message": "program installed"}\n' > "$work/status/setup.json"
printf '{"credentialEntries": 2, "credentialWrittenAt": "2026-12-28T08:15:00Z", "updatedAt": "2026-12-30T13:00:00Z"}\n' \
  > "$work/status/session.json"
printf '%%PDF-1.7\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%%%EOF\n' > "$work/ER-2026-0041.pdf"

# A mail server that accepts every mail and keeps none.
cat > "$work/smtp.py" << 'PYTHON'
import socketserver, sys

class Session(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 pictures.invalid ESMTP\r\n")
        while line := self.rfile.readline():
            command = line[:4].upper()
            if command == b"DATA":
                self.wfile.write(b"354 go ahead\r\n")
                while self.rfile.readline() not in (b".\r\n", b""):
                    pass
                self.wfile.write(b"250 2.0.0 queued\r\n")
            elif command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 ok\r\n")

socketserver.TCPServer.allow_reuse_address = True
socketserver.TCPServer(("127.0.0.1", int(sys.argv[1])), Session).serve_forever()
PYTHON
python3 "$work/smtp.py" 18026 &
smtp_pid=$!
mkdir -p "$work/config"
cat > "$work/config/application.yaml" << 'YAML'
kanzleibote:
  modes:
    mail:
      companies:
        "[29098-55003]":
          kinds:
            invoice-in: invoices-29098-55003@upload.invalid
YAML

KANZLEIBOTE_API_TOKEN=$token SERVER_PORT=$port KANZLEIBOTE_ROOT=$docs KANZLEIBOTE_RECORDS=$work/records \
  KANZLEIBOTE_COMPANIES_ALLOWED=1001-1,29098-55003 \
  KANZLEIBOTE_MODES_MAIL_ENABLED=true KANZLEIBOTE_MODES_MAIL_SMTP_HOST=127.0.0.1 \
  KANZLEIBOTE_MODES_MAIL_SMTP_PORT=18026 KANZLEIBOTE_MODES_MAIL_SMTP_TLS=none \
  KANZLEIBOTE_MODES_MAIL_SMTP_ALLOW_PLAIN=true KANZLEIBOTE_MODES_MAIL_SMTP_FROM=connector@example.invalid \
  KANZLEIBOTE_MODES_MAIL_POLL_INTERVAL=1s SPRING_CONFIG_ADDITIONAL_LOCATION="file:$work/config/" \
  KANZLEIBOTE_WATCHER_STATUS=$work/status KANZLEIBOTE_WATCHER_LOG_DIRECTORY=$work/status/log \
  KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=UTC KANZLEIBOTE_WATCHER_PROC=$work/proc \
  KANZLEIBOTE_WATCHER_PROCESS_NAME=upload.exe \
  SPRING_OUTPUT_ANSI_ENABLED=always \
  java -jar "$jar" > "$work/service.log" 2>&1 &
pid=$!
curl --fail --silent --retry 30 --retry-delay 1 --retry-all-errors \
  "http://127.0.0.1:$port/actuator/health/liveness" > /dev/null

render() {
  python3 "$repo/scripts/render_terminal.py" --title "$1" - "$repo/docs/bilder/$2"
}

# The banner: everything the start prints before its first log line.
{
  echo "\$ java -jar kanzleibote-connector.jar"
  awk '{ line = $0; gsub(/\x1b\[[0-9;]*m/, "", line) } line ~ /^[0-9]{4}-[0-9]{2}-[0-9]{2}T/ { exit } { print }' \
    "$work/service.log" |
    # A terminal keeps a colour across lines, the renderer starts each line afresh: carry it over.
    python3 -c 'import re, sys
colour = ""
for line in sys.stdin.read().splitlines():
    print(colour + line)
    for code in re.findall(r"\x1b\[[0-9;]*m", line):
        colour = "" if code in ("\x1b[0m", "\x1b[39m", "\x1b[m") else code'
} | render "kanzleibote-connector" connector-banner.svg

call() {
  local shown=$1
  shift
  echo "\$ $shown"
  curl --silent -H "Authorization: Bearer $token" "$@" | python3 -m json.tool --indent 2 --no-ensure-ascii
}

call 'curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1' \
  "http://127.0.0.1:$port/v1" | render "GET /v1" connector-describe.svg

call 'curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/companies/29098-55003' \
  "http://127.0.0.1:$port/v1/companies/29098-55003" | render "GET /v1/companies/{company}" connector-company.svg

answer=$(curl --silent -H "Authorization: Bearer $token" -H 'Idempotency-Key: ER-2026-0041' \
  --data-binary @"$work/ER-2026-0041.pdf" \
  "http://127.0.0.1:$port/v1/companies/1001-1/items/invoice-in?filename=ER-2026-0041.pdf")
{
  echo "\$ curl -H \"Authorization: Bearer \$TOKEN\" -H 'Idempotency-Key: ER-2026-0041' \\"
  echo "    --data-binary @ER-2026-0041.pdf \\"
  echo "    'http://127.0.0.1:8090/v1/companies/1001-1/items/invoice-in?filename=ER-2026-0041.pdf'"
  python3 -m json.tool --indent 2 --no-ensure-ascii <<< "$answer"
} | render "POST /v1/companies/{company}/items/{kind}" connector-item.svg
id=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<< "$answer")

# An invented refusal in the shape of the observed fragments of the program's result log.
later=$(date -u -d '+1 minute' '+%d.%m.%y %H:%M:%S.000')
printf '%s ERR mandant=1001-1 category=incoming_invoices documentName=Rechnungseingang file=ER-2026-0041.pdf state=JobCreationFailed details=Der Beleg konnte nicht übernommen werden. Für den Mandanten ist kein Belegtyp Rechnungseingang eingerichtet. @@#DCO01301\n' \
  "$later" > "$work/status/log/final$(date -u '+%Y%m%d').log"
call "curl -H \"Authorization: Bearer \$TOKEN\" http://127.0.0.1:8090/v1/companies/1001-1/items/$id" \
  "http://127.0.0.1:$port/v1/companies/1001-1/items/$id" | render "GET /v1/companies/{company}/items/{id}" connector-failed.svg

call 'curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/actuator/health' \
  "http://127.0.0.1:$port/actuator/health" | render "GET /actuator/health" connector-health.svg

mailed=$(curl --silent -H "Authorization: Bearer $token" -H 'Idempotency-Key: ER-2026-0042' \
  --data-binary @"$work/ER-2026-0041.pdf" \
  "http://127.0.0.1:$port/v1/companies/29098-55003/items/invoice-in?filename=ER-2026-0042.pdf")
mail_id=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])' <<< "$mailed")
for _ in $(seq 1 20); do
  if curl --silent -H "Authorization: Bearer $token" \
    "http://127.0.0.1:$port/v1/companies/29098-55003/items/$mail_id" | grep -q '"state":"accepted"'; then
    break
  fi
  sleep 1
done
call "curl -H \"Authorization: Bearer \$TOKEN\" http://127.0.0.1:8090/v1/companies/29098-55003/items/$mail_id" \
  "http://127.0.0.1:$port/v1/companies/29098-55003/items/$mail_id" | render "GET /v1/companies/{company}/items/{id}" connector-mail-item.svg

echo "pictures written to docs/bilder/connector-*.svg"
