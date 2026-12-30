#!/usr/bin/env bash
# Checks a built desktop image without accepting the vendor's terms: it holds no file of another vendor, and
# started without the acceptance switch and without a network it downloads nothing, says what is missing, keeps
# its status writer running and waits. A process with the connector's user id and group, in the desktop's PID
# namespace, reads the status and shares the documents, but cannot open the desktop's files or environment. With
# the display and the remote view running, a process with the connector's user id in the desktop's network or PID
# namespace reaches neither the X server nor VNC.
# Usage: check-desktop.sh <image>
set -euo pipefail

image="$1"
name="kanzleibote-ci-desktop"
running="kanzleibote-ci-running"
volumes=(kanzleibote-ci-wine kanzleibote-ci-documents kanzleibote-ci-status
  kanzleibote-ci-running-wine kanzleibote-ci-running-documents kanzleibote-ci-running-status)

cleanup() {
  docker rm -f "$name" "$running" > /dev/null 2>&1 || true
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

echo "No tool that drives windows is installed:"
docker run --rm --network none --entrypoint bash "$image" -c '
  set -uo pipefail
  found=0
  for tool in xdotool wmctrl xte ydotool ydotoold autokey autokey-gtk autokey-qt xmacroplay xautomation sikulix; do
    if command -v "$tool" > /dev/null; then echo "installed: $tool"; found=1; fi
  done
  if dpkg-query -W -f "\${Package}\n" 2> /dev/null | grep -E "^(xdotool|wmctrl|xautomation|ydotool|autokey|python3-pyautogui|python3-xlib|xmacro)"; then found=1; fi
  for module in pyautogui pynput Xlib; do
    if python3 -I -c "import $module" 2> /dev/null; then echo "importable: $module"; found=1; fi
  done
  exit "$found"
' || failed "the image holds a tool that drives windows"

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

# The display and the remote view, as after an installation: the state file says installed, there is no program,
# so supervisord starts everything but the program.
docker run --rm --network none -v kanzleibote-ci-running-wine:/data/wine --entrypoint bash "$image" -c \
  'mkdir -p "$WINEPREFIX" && printf "{\"state\": \"installed\"}\n" > "$WINEPREFIX/desktop-setup.json"'
docker run -d --name "$running" --init --network none --cap-drop ALL --security-opt no-new-privileges:true \
  -e DESKTOP_VIEW_PASSWORD=ci-throwaway-password \
  -v kanzleibote-ci-running-wine:/data/wine -v kanzleibote-ci-running-documents:/data/docs \
  -v kanzleibote-ci-running-status:/data/status "$image" > /dev/null
# supervisord starts the display and the remote view within seconds; give them up to 30.
for _ in $(seq 30); do
  if docker exec "$running" test -S /tmp/desktop/vnc/vnc.sock 2> /dev/null \
    && docker exec "$running" supervisorctl -c /etc/desktop/supervisord.conf status remote-view 2> /dev/null | grep -q RUNNING; then
    break
  fi
  sleep 1
done

docker exec "$running" bash -c '
  set -euo pipefail
  python3 -I -c "
import socket
client = socket.socket(socket.AF_UNIX)
client.connect(\"/tmp/desktop/vnc/vnc.sock\")
greeting = client.recv(12)
assert greeting.startswith(b\"RFB \"), greeting
"
  python3 -I -c "
import base64, urllib.error, urllib.request
def status(credentials):
    request = urllib.request.Request(\"http://127.0.0.1:6080/vnc.html\")
    if credentials:
        request.add_header(\"Authorization\", \"Basic \" + base64.b64encode(credentials.encode()).decode())
    try:
        return urllib.request.urlopen(request).status
    except urllib.error.HTTPError as error:
        return error.code
assert status(None) == 401
assert status(\"desktop:\" + \"ci-throwaway-password\") == 200
"
  ! tr "\0" "\n" < "/proc/$(pgrep -o -f websockify)/environ" | grep -q "^DESKTOP_VIEW_PASSWORD="
  ! tr "\0" "\n" < "/proc/$(pgrep -o -f openbox)/environ" | grep -q "^DESKTOP_VIEW_PASSWORD="
' || failed "the remote view does not serve VNC behind its password, or a program inherits the password"

probe='
import os, socket, sys
reached = []
def tries(family, address):
    client = socket.socket(family)
    client.settimeout(2)
    try:
        client.connect(address)
        reached.append(repr(address))
    except OSError:
        pass
    finally:
        client.close()
tries(socket.AF_UNIX, "\0/tmp/.X11-unix/X1")
for path in sys.argv[1:]:
    tries(socket.AF_UNIX, path)
for port in (5900, 5901, 6000, 6001):
    tries(socket.AF_INET, ("127.0.0.1", port))
if reached:
    print("reached:", ", ".join(reached))
    sys.exit(1)
'
docker run --rm --network "container:$running" --user 1001:1000 --cap-drop ALL \
  --security-opt no-new-privileges:true --read-only --entrypoint python3 "$image" -I -c "$probe" \
  /tmp/.X11-unix/X1 /tmp/desktop/vnc/vnc.sock \
  || failed "the connector's user id in the desktop's network namespace reaches the X server or VNC"
xvfb=$(docker exec "$running" pgrep -o Xvfb)
vnc=$(docker exec "$running" pgrep -o x11vnc)
docker run --rm --network none --pid "container:$running" --user 1001:1000 --cap-drop ALL \
  --security-opt no-new-privileges:true --read-only --entrypoint python3 "$image" -I -c "$probe" \
  "/proc/$xvfb/root/tmp/.X11-unix/X1" "/proc/$vnc/root/tmp/desktop/vnc/vnc.sock" \
  || failed "the connector's user id in the desktop's PID namespace reaches the X server or VNC"

echo "The desktop waits without the acceptance switch, downloads nothing and writes its status;"
echo "the connector's user id reads the status and shares the documents, but not the desktop's files or environment,"
echo "and reaches neither the X server nor VNC; no tool that drives windows is installed."
