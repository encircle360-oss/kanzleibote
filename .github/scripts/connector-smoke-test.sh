#!/usr/bin/env bash
# Starts the built Kanzleibote Connector and hands a file to it over HTTP, in one of two forms:
#
#   connector-smoke-test.sh <image>
#     the container image, hardened (read-only root file system, tmpfs on /tmp only, no
#     capabilities, no new privileges) as the user 1001, with the token in a mounted file. The group
#     of the user running the test stands in for the group of the desktop user, so that the test can
#     read and remove what the connector writes; the image itself must name 1001:1000;
#   connector-smoke-test.sh --program <file>
#     the native program, or the executable jar (*.jar) with the java on the PATH, directly on this
#     machine, with the token in the environment.
#
# It checks the start banner, the open probes, that everything else needs the token, the
# description under GET /v1, that a PDF lands complete in the mapped folder of a temporary
# documents root with the mode 0660 and the group of the connector, that a repeated call creates no second copy, that a refusal in
# the result log (written in Windows-1252) shows as failed with its code, that the token never
# appears in the log, and that the connector refuses to start without a token. Then it starts the
# connector once more in mail mode alone, without desktop, status folder or watched folder, against
# a small SMTP server of its own on loopback (no mail leaves the machine), and checks that it is
# healthy, that a PDF is mailed once and accepted, and that no upload address appears in the log.
set -euo pipefail

port=18090
token="smoke-$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
work=$(mktemp -d)
container=kanzleibote-connector-smoke-$$
# A fresh named volume for the records, as compose creates one: it takes user, group and mode from the
# image, so the connector's user can write it.
records_volume=kanzleibote-connector-smoke-records-$$
mail_records_volume=kanzleibote-connector-smoke-mail-records-$$
pid=""
smtp_pid=""

fail() {
  echo "::error::smoke test failed: $1"
  exit 1
}

if [[ ${1:-} == --program ]]; then
  mode=program
  [[ -f ${2:-} ]] || fail "usage: $0 <image> | --program <file>"
  program=$(readlink -f "$2")
else
  mode=image
  [[ -n ${1:-} ]] || fail "usage: $0 <image> | --program <file>"
  image=$1
fi

cleanup() {
  if [[ $mode == image ]]; then
    docker rm -f "$container" > /dev/null 2>&1 || true
    docker volume rm "$records_volume" > /dev/null 2>&1 || true
    docker volume rm "$mail_records_volume" > /dev/null 2>&1 || true
  elif [[ -n $pid ]]; then
    kill "$pid" 2> /dev/null || true
    wait "$pid" 2> /dev/null || true
  fi
  if [[ -n $smtp_pid ]]; then
    kill "$smtp_pid" 2> /dev/null || true
    wait "$smtp_pid" 2> /dev/null || true
  fi
  rm -rf "$work" 2> /dev/null || true
}
trap cleanup EXIT

logs() {
  if [[ $mode == image ]]; then docker logs "$container" 2>&1; else cat "$work/service.log"; fi
}

command=()
if [[ $mode == program ]]; then
  if [[ $program == *.jar ]]; then command=(java -jar "$program"); else command=("$program"); fi
fi

docs="$work/docs"
folder="belege/1001-1/Rechnungseingang"
# Two invented companies as the upload program lays them out; only 1001-1 is allowed.
mkdir -p "$docs/$folder" "$docs/belege/1001-1/ohne Belegtyp" "$docs/belege/1001-2/Rechnungseingang" \
  "$docs/.kanzleibote" "$work/status/log" "$work/secrets" "$work/records"
printf '%%PDF-1.7\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%%%EOF\n' > "$work/invoice.pdf"
printf '%s\n' "$token" > "$work/secrets/token"
chmod -R a+rwX "$work"

group=$(id -g)
if [[ $mode == image ]]; then
  user=$(docker image inspect --format '{{.Config.User}}' "$image")
  [[ $user == 1001:1000 ]] || fail "the image runs as $user, not as 1001:1000"
  docker run --detach --name "$container" --network host --read-only --tmpfs /tmp \
    --cap-drop ALL --security-opt no-new-privileges --user "1001:$group" \
    --env KANZLEIBOTE_API_TOKEN_FILE=/run/secrets/token --env SERVER_PORT="$port" \
    --env KANZLEIBOTE_COMPANIES_ALLOWED=1001-1 --env KANZLEIBOTE_COMPANIES_PREVIOUS_STORE=1001-1 \
    --env KANZLEIBOTE_WATCHER_LOG_DIRECTORY=/data/status/log --env KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=UTC \
    --volume "$docs:/data/docs" --volume "$work/status:/data/status:ro" \
    --volume "$records_volume:/data/records" \
    --volume "$work/secrets:/run/secrets:ro" "$image" > /dev/null
else
  KANZLEIBOTE_API_TOKEN="$token" SERVER_PORT="$port" KANZLEIBOTE_ROOT="$docs" \
    KANZLEIBOTE_RECORDS="$work/records" KANZLEIBOTE_COMPANIES_ALLOWED=1001-1 \
    KANZLEIBOTE_COMPANIES_PREVIOUS_STORE=1001-1 \
    KANZLEIBOTE_WATCHER_LOG_DIRECTORY="$work/status/log" KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=UTC \
    "${command[@]}" > "$work/service.log" 2>&1 &
  pid=$!
fi

if ! curl --fail --silent --retry 30 --retry-delay 1 --retry-all-errors \
  "http://127.0.0.1:$port/actuator/health/liveness" > /dev/null; then
  logs | tail -n 40
  fail "the liveness probe did not answer"
fi
curl --fail --silent "http://127.0.0.1:$port/actuator/health/readiness" > /dev/null ||
  fail "the readiness probe did not answer"

for path in /v1 /v1/companies /v1/companies/1001-1/items /actuator/health; do
  status=$(curl --silent --output /dev/null --write-out '%{http_code}' "http://127.0.0.1:$port$path")
  [[ $status == 401 ]] || fail "GET $path without token answered $status"
done

description=$(curl --silent --fail -H "Authorization: Bearer $token" "http://127.0.0.1:$port/v1")
grep -q '"name":"Kanzleibote Connector"' <<< "$description" || fail "GET /v1 answered $description"
grep -q '"interface":1' <<< "$description" || fail "GET /v1 names no interface 1: $description"
grep -q '"company":"1001-1","folders_usable":true,"kinds":\[{"kind":"invoice-in","mode":"folder"},{"kind":"no-type","mode":"folder"},{"kind":"package","mode":"folder"}\]' <<< "$description" ||
  fail "GET /v1 does not offer the allowed company: $description"
if grep -q '1001-2' <<< "$description"; then fail "GET /v1 shows a company that is not allowed"; fi
status=$(curl --silent --output /dev/null --write-out '%{http_code}' -H "Authorization: Bearer $token" \
  --data-binary @"$work/invoice.pdf" -H 'Idempotency-Key: smoke-x' \
  "http://127.0.0.1:$port/v1/companies/1001-2/items/invoice-in?filename=invoice.pdf")
[[ $status == 403 ]] || fail "a company that is not allowed answered $status"
if grep -q 'belege' <<< "$description"; then fail "GET /v1 shows a folder: $description"; fi

hand_in() {
  curl --silent --output "$work/answer.json" --write-out '%{http_code}' \
    -H "Authorization: Bearer $token" -H 'Idempotency-Key: smoke-1' \
    --data-binary @"$work/invoice.pdf" \
    "http://127.0.0.1:$port/v1/companies/1001-1/items/invoice-in?filename=invoice.pdf"
}
status=$(hand_in)
[[ $status == 201 ]] || fail "placing the file answered $status: $(cat "$work/answer.json")"
placed="$docs/$folder/invoice.pdf"
cmp -s "$work/invoice.pdf" "$placed" || fail "the file did not land complete in the watched folder"
[[ $(stat -c %a "$placed") == 660 ]] || fail "the placed file has the mode $(stat -c %a "$placed"), not 660"
[[ $(stat -c %g "$placed") == "$group" ]] || fail "the placed file has the group $(stat -c %g "$placed"), not $group"
grep -q '"state" *: *"waiting"' "$work/answer.json" || fail "the item is not waiting: $(cat "$work/answer.json")"
id=$(grep -o '"id" *: *"[0-9a-f]*"' "$work/answer.json" | grep -o '[0-9a-f]\{32\}')

status=$(hand_in)
[[ $status == 200 ]] || fail "the repeated call answered $status"
[[ $(find "$docs/belege" -type f | wc -l) == 1 ]] || fail "the repeated call made a second copy"

# The program's logs in the observed shapes, with invented numbers, in the code page of the Windows
# program: a refusal (the refused file stays in the folder), a plain file uploaded (the state log
# shows the steps, the final log one line FileDeletedOrMoved), and a package accepted (the final
# log ends with JobProtocolEntriesSuccess a few seconds after FileDeletedOrMoved).
final="$work/status/log/final$(date -u '+%Y%m%d').log"
stamp() { date -u -d "+$1 seconds" '+%d.%m.%y %H:%M:%S.000'; }
printf '%s INF mandant=1001-1 category=incoming_invoices documentName=Rechnungseingang file=invoice.pdf state=JobCreationFailed details=Das Unternehmen ist Nutzer der neuen Version von Belege online. @@#DCO01301\r\n' \
  "$(stamp 5)" >> "$final"
item=$(curl --silent --fail -H "Authorization: Bearer $token" "http://127.0.0.1:$port/v1/companies/1001-1/items/$id")
grep -q '"state" *: *"failed"' <<< "$item" || fail "the refused item is not failed: $item"
grep -q '"code" *: *"DCO01301"' <<< "$item" || fail "the refused item shows no code: $item"
grep -q 'Nutzer der neuen Version von Belege online.' <<< "$item" || fail "the reason was not decoded: $item"
[[ ! -e $placed ]] || fail "the refused file was not taken back from the folder"

place_file() {
  curl --silent -H "Authorization: Bearer $token" -H "Idempotency-Key: $1" --data-binary @"$2" \
    "http://127.0.0.1:$port/v1/companies/1001-1/items/$3?filename=$4"
}
state_of() {
  curl --silent -H "Authorization: Bearer $token" "http://127.0.0.1:$port/v1/companies/1001-1/items/$1" |
    grep -o '"state" *: *"[a-z_]*"' | tail -n 1 | grep -o '"[a-z_]*"$' | tr -d '"'
}
cp "$work/invoice.pdf" "$work/plain.pdf"
plain=$(place_file smoke-plain "$work/plain.pdf" invoice-in plain.pdf | grep -o '"id" *: *"[0-9a-f]*"' | grep -o '[0-9a-f]\{32\}')
rm "$docs/$folder/plain.pdf"
for step in Undefined WaitForUpload Uploading; do
  printf '%s INF mandant=1001-1 category=incoming_invoices documentName=Rechnungseingang file=plain.pdf state=%s\r\n' \
    "$(stamp 6)" "$step" >> "$work/status/log/state$(date -u '+%Y%m%d').log"
done
printf '%s INF mandant=1001-1 category=incoming_invoices documentName=Rechnungseingang file=plain.pdf state=FileDeletedOrMoved\r\n' \
  "$(stamp 9)" >> "$final"
[[ $(state_of "$plain") == uploaded ]] || fail "the plain file is not uploaded: $(state_of "$plain")"

python3 -c 'import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.writestr("document.xml", "<?xml version=\"1.0\"?><archive/>")
    z.write(sys.argv[2], "plain.pdf")' "$work/package-y.zip" "$work/invoice.pdf"
package=$(place_file smoke-package "$work/package-y.zip" package package-y.zip | grep -o '"id" *: *"[0-9a-f]*"' | grep -o '[0-9a-f]\{32\}')
[[ -f "$docs/belege/1001-1/ohne Belegtyp/package-y.zip" ]] || fail "the package is not in the folder without document type"
rm "$docs/belege/1001-1/ohne Belegtyp/package-y.zip"
printf '%s INF mandant=1001-1 category= documentName=ohne Belegtyp file=package-y.zip state=JobDeletedOrMoved\r\n' \
  "$(stamp 10)" >> "$final"
[[ $(state_of "$package") == waiting ]] || fail "the package counts before its protocol entries: $(state_of "$package")"
printf '%s INF mandant=1001-1 category= documentName=ohne Belegtyp file=package-y.zip state=JobProtocolEntriesSuccess\r\n' \
  "$(stamp 12)" >> "$final"
[[ $(state_of "$package") == uploaded ]] || fail "the accepted package is not uploaded: $(state_of "$package")"

health=$(curl --silent -H "Authorization: Bearer $token" "http://127.0.0.1:$port/actuator/health")
grep -q '"watcher"' <<< "$health" || fail "the health answer has no watcher component: $health"

log=$(logs)
# The banner is a resource of the native image; without it the start prints no project address.
grep -q 'Kanzleibote Connector' <<< "$log" || fail "the start banner is missing"
grep -q 'https://github.com/encircle360-oss/kanzleibote' <<< "$log" ||
  fail "the start banner names no project address"
if grep -q "$token" <<< "$log"; then fail "the log shows the token"; fi

if [[ $mode == image ]]; then
  docker rm -f "$container" > /dev/null
  started=0
  docker run --name "$container" --network none --read-only --tmpfs /tmp --cap-drop ALL \
    --user "1001:$group" --env KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=UTC \
    --volume "$docs:/data/docs" --volume "$records_volume:/data/records" "$image" > "$work/empty.log" 2>&1 || started=$?
else
  kill "$pid"
  wait "$pid" 2> /dev/null || true
  pid=""
  started=0
  SERVER_PORT="$port" KANZLEIBOTE_ROOT="$docs" KANZLEIBOTE_RECORDS="$work/records" \
    KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=UTC "${command[@]}" > "$work/empty.log" 2>&1 || started=$?
fi
[[ $started != 0 ]] || fail "the connector started without a token"
grep -q 'KANZLEIBOTE_API_TOKEN or KANZLEIBOTE_API_TOKEN_FILE must be set' "$work/empty.log" || {
  cat "$work/empty.log"
  fail "the start without a token did not name the variables"
}
# --- mail mode alone ---------------------------------------------------------------------------

if [[ $mode == image ]]; then docker rm -f "$container" > /dev/null 2>&1 || true; fi
smtp_port=18025
mkdir -p "$work/mails" "$work/mail-records" "$work/config"
cat > "$work/smtp.py" << 'PYTHON'
import pathlib, socketserver, sys

class Session(socketserver.StreamRequestHandler):
    def reply(self, line):
        self.wfile.write((line + "\r\n").encode())

    def handle(self):
        self.reply("220 smoke.invalid ESMTP")
        while line := self.rfile.readline():
            command = line[:4].decode(errors="replace").upper()
            if command == "DATA":
                self.reply("354 go ahead")
                body = b""
                while (data := self.rfile.readline()) not in (b".\r\n", b""):
                    body += data
                count = len(list(pathlib.Path(sys.argv[2]).iterdir()))
                (pathlib.Path(sys.argv[2]) / f"{count}.eml").write_bytes(body)
                self.reply("250 2.0.0 queued")
            elif command == "QUIT":
                self.reply("221 bye")
                return
            else:
                self.reply("250 ok")

socketserver.TCPServer.allow_reuse_address = True
socketserver.TCPServer(("127.0.0.1", int(sys.argv[1])), Session).serve_forever()
PYTHON
python3 "$work/smtp.py" "$smtp_port" "$work/mails" &
smtp_pid=$!
# The upload addresses go in a configuration file: their map keys cannot be written as variables.
cat > "$work/config/application.yaml" << 'YAML'
kanzleibote:
  modes:
    mail:
      companies:
        "[1001-1]":
          kinds:
            invoice-in: invoices-smoke@upload.invalid
YAML
chmod -R a+rwX "$work/mails" "$work/mail-records" "$work/config"
mail_env=(
  KANZLEIBOTE_MODES_FOLDER_ENABLED=false KANZLEIBOTE_MODES_MAIL_ENABLED=true
  KANZLEIBOTE_MODES_MAIL_SMTP_HOST=127.0.0.1 "KANZLEIBOTE_MODES_MAIL_SMTP_PORT=$smtp_port"
  KANZLEIBOTE_MODES_MAIL_SMTP_TLS=none KANZLEIBOTE_MODES_MAIL_SMTP_ALLOW_PLAIN=true
  KANZLEIBOTE_MODES_MAIL_SMTP_FROM=connector@smoke.invalid KANZLEIBOTE_MODES_MAIL_POLL_INTERVAL=1s
  KANZLEIBOTE_COMPANIES_ALLOWED=1001-1 "SERVER_PORT=$port"
)
if [[ $mode == image ]]; then
  env_args=()
  for variable in "${mail_env[@]}"; do env_args+=(--env "$variable"); done
  docker run --detach --name "$container" --network host --read-only --tmpfs /tmp \
    --cap-drop ALL --security-opt no-new-privileges --user "1001:$group" "${env_args[@]}" \
    --env KANZLEIBOTE_API_TOKEN_FILE=/run/secrets/token \
    --env SPRING_CONFIG_ADDITIONAL_LOCATION=file:/config/ \
    --volume "$mail_records_volume:/data/records" --volume "$work/config:/config:ro" \
    --volume "$work/secrets:/run/secrets:ro" "$image" > /dev/null
else
  env "${mail_env[@]}" KANZLEIBOTE_API_TOKEN="$token" KANZLEIBOTE_RECORDS="$work/mail-records" \
    SPRING_CONFIG_ADDITIONAL_LOCATION="file:$work/config/" \
    "${command[@]}" > "$work/service.log" 2>&1 &
  pid=$!
fi
if ! curl --fail --silent --retry 30 --retry-delay 1 --retry-all-errors \
  "http://127.0.0.1:$port/actuator/health/readiness" > /dev/null; then
  logs | tail -n 40
  fail "the connector in mail mode did not become ready"
fi
health=$(curl --silent -H "Authorization: Bearer $token" "http://127.0.0.1:$port/actuator/health")
grep -q '"status":"UP"' <<< "$health" || fail "the connector in mail mode is not healthy: $health"
grep -q '"watcher":{"details":{"folder":"off"}' <<< "$health" || fail "mail mode alone shows a desktop: $health"
grep -q '"modes":\["mail"\]' <<< "$health" || fail "the health names no mail mode: $health"
mail_call() {
  curl --silent -H "Authorization: Bearer $token" -H 'Idempotency-Key: smoke-mail' \
    --data-binary @"$work/invoice.pdf" \
    "http://127.0.0.1:$port/v1/companies/1001-1/items/invoice-in?filename=invoice.pdf"
}
answer=$(mail_call)
grep -q '"mode" *: *"mail"' <<< "$answer" || fail "the item is no mail item: $answer"
id=$(grep -o '"id" *: *"[0-9a-f]*"' <<< "$answer" | grep -o '[0-9a-f]\{32\}')
item=""
for _ in $(seq 1 30); do
  item=$(curl --silent -H "Authorization: Bearer $token" "http://127.0.0.1:$port/v1/companies/1001-1/items/$id")
  if ! grep -q '"state" *: *"sending"' <<< "$item"; then
    break
  fi
  sleep 1
done
grep -q '"state" *: *"accepted"' <<< "$item" || fail "the mail was not accepted: $item"
mail_call > /dev/null
sleep 3
[[ $(find "$work/mails" -type f | wc -l) == 1 ]] || fail "not exactly one mail reached the SMTP server"
grep -q 'filename=invoice.pdf' "$work"/mails/*.eml || fail "the mail carries no attachment invoice.pdf"
log=$(logs)
if grep -q 'invoices-smoke@upload.invalid' <<< "$log"; then fail "the log shows the upload address"; fi
if grep -q "$token" <<< "$log"; then fail "the log shows the token"; fi
echo "smoke test passed ($mode)"
