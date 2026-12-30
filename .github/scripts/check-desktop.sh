#!/usr/bin/env bash
# Checks a built desktop image without accepting the vendor's terms: it holds no file of another vendor, and
# started without the acceptance switch and without a network it downloads nothing, says what is missing, keeps
# its status writer running and waits. A process with the connector's user id and group, in the desktop's PID
# namespace, reads the status and shares the documents, but cannot open the desktop's files or environment.
# Usage: check-desktop.sh <image>
set -euo pipefail

image="$1"
name="kanzleibote-ci-desktop"
volumes=(kanzleibote-ci-wine kanzleibote-ci-documents kanzleibote-ci-status)

cleanup() {
  docker rm -f "$name" > /dev/null 2>&1 || true
  docker volume rm "${volumes[@]}" > /dev/null 2>&1 || true
}
trap cleanup EXIT

failed() {
  echo "::error::$1"
  docker logs "$name" 2>&1 || true
  exit 1
}

echo "Files named like Windows programs, installers or schemas, each from a Debian or WineHQ package below /opt/wine-stable:"
docker run --rm --user 0 --network none --entrypoint bash "$image" -c '
  set -euo pipefail
  find / -xdev \( -iname "*.exe" -o -iname "*.msi" -o -iname "*.xsd" \) -type f > /tmp/found
  echo "$(wc -l < /tmp/found) files"
  outside=$(grep -v "^/opt/wine-stable/" /tmp/found || true)
  if [ -n "$outside" ]; then echo "outside Wine: $outside"; exit 1; fi
  while read -r file; do
    dpkg -S "$file" > /dev/null 2>&1 || { echo "not from a package: $file"; exit 1; }
  done < /tmp/found
  if [ -n "$(find /data -type f)" ]; then echo "files in /data"; find /data -type f; exit 1; fi
' || failed "the image holds a file that no Debian or WineHQ package installed"

for volume in "${volumes[@]}"; do docker volume create "$volume" > /dev/null; done
docker run -d --name "$name" --init --network none --cap-drop ALL --security-opt no-new-privileges:true \
  -e DESKTOP_VIEW_PASSWORD=ci-throwaway-password \
  -v kanzleibote-ci-wine:/data/wine -v kanzleibote-ci-documents:/data/docs -v kanzleibote-ci-status:/data/status \
  "$image" > /dev/null

# The status writer publishes its first session.json right after the start; give it up to 30 seconds.
for _ in $(seq 30); do
  if docker exec "$name" test -s /data/status/session.json 2> /dev/null; then break; fi
  sleep 1
done

[ "$(docker inspect -f '{{.State.Running}}' "$name")" = true ] || failed "the desktop did not keep waiting"
logs=$(docker logs "$name" 2>&1)
for expected in "nothing will be downloaded" "DESKTOP_ACCEPT_VENDOR_TERMS=yes" "https://go.datev.de/agb" \
  "https://github.com/dotnet/core/blob/main/license-information.md"; do
  grep -qF -- "$expected" <<< "$logs" || failed "the desktop's message lacks: $expected"
done

docker exec "$name" python3 -I -c '
import json, os, sys
setup = json.load(open("/data/status/setup.json"))
session = json.load(open("/data/status/session.json"))
prefix = sorted(os.listdir("/data/wine/prefix"))
print("setup.json:", setup)
print("session.json:", session)
print("prefix:", prefix)
ok = setup["state"] == "not-accepted" and session["credentialEntries"] == 0 and prefix == ["desktop-setup.json"]
sys.exit(0 if ok else 1)
' || failed "the status of the waiting desktop is not what it should be"

docker exec "$name" ps -eo args | grep -q "write-status.py" || failed "the status writer does not run"
others=$(docker exec "$name" ps -eo comm= | grep -vxE "docker-init|python3|ps" || true)
[ -z "$others" ] || failed "the waiting desktop runs more than its status writer: $others"
# A folder as the program would create it, under the umask its processes get.
docker exec "$name" bash -c 'umask 007; mkdir -p /data/docs/belege/client/invoices'
writer=$(docker exec "$name" pgrep -f write-status.py)
docker run --rm --network none --pid "container:$name" --user 1001:1000 --cap-drop ALL \
  --security-opt no-new-privileges:true --read-only --tmpfs /tmp \
  -v kanzleibote-ci-documents:/data/docs -v kanzleibote-ci-status:/watch/status:ro \
  -e WRITER="$writer" --entrypoint bash "$image" -c '
  set -euo pipefail
  if ls "/proc/$WRITER/root/data/wine" > /dev/null 2>&1; then echo "reads the Wine prefix through /proc"; exit 1; fi
  if cat "/proc/$WRITER/environ" > /dev/null 2>&1; then echo "reads the desktop environment"; exit 1; fi
  python3 -I -c "import json; json.load(open(\"/watch/status/session.json\"))"
  printf "invented\n" > /data/docs/belege/client/invoices/placed.pdf
  [ "$(cat /data/docs/belege/client/invoices/placed.pdf)" = invented ]
' || failed "the connector's user id reaches too much or too little"
docker exec "$name" rm /data/docs/belege/client/invoices/placed.pdf \
  || failed "the desktop cannot delete a file the connector placed"

echo "The desktop waits without the acceptance switch, downloads nothing and writes its status;"
echo "the connector's user id reads the status and shares the documents, but not the desktop's files or environment."
