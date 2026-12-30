# Kanzleibote Connector

[Deutsch](../de/connector.md)

The Kanzleibote Connector is a small HTTP service. It takes files, checks them and places each one atomically in a folder that the user's own copy of the vendor's upload program watches, in the desktop container next to it. The upload program, run by the company itself with the personal sign-in of one of its people, uploads them. The connector reads the program's result log and reports per file whether it is waiting, uploaded or refused, with the reason and code the program logged.

The connector stands on its own: any system that can send an HTTP request can hand files to it, not only the Frappe app of this repository. It is not an interface of or to the vendor's online services; it only writes into a folder on the company's own machine. Each company runs it for itself, with its own sign-in, not as a service for others.

The interface is described in [connector/openapi.yaml](../../connector/openapi.yaml) (OpenAPI 3.1); a test keeps it in line with the code.

## How it fits together

```
any system ──HTTP, bearer token──▶ connector :8090 (127.0.0.1)
                                      │ checks, then staging → hard link (atomic)
                                      ▼
                    documents volume /data/docs
                      belege/<client>/<document type>/   ◀── watched by the upload program
                      archiv/                            ◀── the program moves uploaded files here
                      .kanzleibote/                      ◀── the connector's records, staging, targets.json
                                      ▲
desktop container: the upload program under Wine ──▶ the vendor's document store
status volume /data/status (read-only for the connector): setup.json, session.json, log/
```

The connector shares the documents volume and the desktop's PID namespace, so that it sees whether the upload program runs. It reads the status volume, which the desktop writes. It never mounts the Wine prefix, where the sign-in is stored.

## Sending files

Every call except the two probes needs the bearer token. The body of a request is the file itself (raw bytes, `Content-Length` required); the file name goes in the query; an `Idempotency-Key` header chosen by the caller makes a repeated call safe.

A plain file:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: ER-2026-0041' \
     -H 'Content-Type: application/octet-stream' --data-binary @ER-2026-0041.pdf \
     'http://127.0.0.1:8090/v1/items/invoice-in?filename=ER-2026-0041.pdf'
# 201 {"id":"5f0c…","target":"invoice-in","folder":"belege/1001-1/Rechnungseingang","client":"1001-1",
#      "created_at":"2026-12-30T13:00:00.250Z","state":"waiting",
#      "files":[{"name":"ER-2026-0041.pdf","size":48211,"sha256":"…","state":"waiting"}]}
# the same call again: 200 with the same item, no second copy
```

A package in the format of the vendor's XML interface (documents plus `document.xml` in one ZIP), placed unopened:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: period-2026-11' \
     --data-binary @period-2026-11.zip \
     'http://127.0.0.1:8090/v1/items/xml?filename=period-2026-11.zip'
```

A ZIP sent to `invoice-in`, `invoice-out`, `cash` or `other` is unpacked, and each document is placed on its own.

The state of an item, which the connector derives each time it is read:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/items/5f0c…
# {"id":"5f0c…","target":"invoice-in","client":"1001-1","state":"failed",
#  "files":[{"name":"ER-2026-0041.pdf","state":"failed","result_at":"2026-12-30T13:05:12.431Z",
#            "reason":"Der Beleg konnte nicht übernommen werden. …","code":"DCO01301",…}],…}
```

The 100 most recent items, newest first:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/items
# {"items":[{…},{…}]}
```

What the connector is and what it offers, so that a caller can check what it talks to:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1
# {"name":"Kanzleibote Connector","version":"0.1.0-SNAPSHOT","interface":1,
#  "states":["not_placed","failed","waiting","gone","uploaded"],
#  "limits":{"max_file_bytes":20971520,"max_zip_entries":5000,"max_filename_length":180},
#  "targets":[{"name":"invoice-in","ready":true,"accepts":["pdf","png","gif","jpg","jpeg","tif","tiff","xml","zip"],"zip":"unpacked"},
#             …,
#             {"name":"xml","ready":false,"accepts":["zip"],"zip":"placed unopened, with document.xml at its root"}]}
```

`interface` is the number in the path `/v1`; it changes only with an incompatible change. `ready` says whether the target is mapped and usable. The answer names no folder and no client. It needs the token like every other call, so that nothing about the installation is shown to a caller without it; a caller that has the token can check what it talks to.

### Checks

Nothing reaches a watched folder before these checks pass. A refusal is `{"error": code, "message": …}` with its status:

| Check | Status / code |
|---|---|
| bearer token | 401 `unauthorized` |
| unknown target / target not mapped or mapped without a client | 404 `unknown_target` / 503 `target_not_configured` |
| `Idempotency-Key` header, 1–128 of `A-Z a-z 0-9 . _ : -` | 400 `idempotency_key_required` |
| same key, different request | 409 `idempotency_conflict` |
| file name: no path, no `..`, no `<>:"/\|?*` or control characters, no leading or trailing dot or space, no Windows device names, at most 180 characters | 400 `bad_filename` |
| extension in the list of the target | 415 `unsupported_type` |
| content matches the extension (leading bytes; XML without DTD or entities) | 415 `content_mismatch` |
| at most 20 MB per file, the declared length checked before the body is read | 413 `too_large`, 411 `length_required` |
| ZIP: at most 5,000 entries, no password, no folders, no nested ZIP, no duplicates, central directory equal to the streamed entries, no ZIP64 | 413 / 415 / 400 |
| `xml`: a ZIP with `document.xml` at its root | 415 `zip_required` / 400 `missing_document_xml` |
| a file of the same name still in the folder | 409 `name_in_use` |
| the connector could not write the file | 500 `write_failed`, the item `not_placed` |

Each file is written and synced in `.kanzleibote/staging` on the same file system, then hard-linked into the watched folder. The link appears complete or not at all, and it never replaces an existing file.

## States

| State | Meaning |
|---|---|
| `waiting` | the file (same SHA-256) is still in the watched folder, and the result log names no result for it yet |
| `uploaded` | the result log names the upload's success, or the file leaving the folder through the program |
| `failed` | the upload program refused the file; `reason` and `code` carry what it logged |
| `gone` | the file left the folder, and the result log names no result for it: the program may still be working on it, or someone removed it |
| `not_placed` | the connector could not write the file; the key stays free for a retry |

An item has the most pressing state of its files, in the order `not_placed`, `failed`, `waiting`, `gone`, `uploaded`.

The state comes from the result log, per client: an entry counts for a file when it names the client of the item's target and the file's name, and when it was written in the second of the placement or later. Of the entries that count, the newest refusal or success decides; an entry that the file was deleted or moved counts only when there is neither. A result once read is kept with the item, so that it survives the rotation of the log; only a newer refusal or success replaces it. A file with the same content in the archive decides nothing, because the same document may have been uploaded for another client.

### The result log

The desktop copies the upload program's newest log files into `log/` of the status volume. The vendor does not document their format. What is known are fragments of observed lines:

```
mandant=<adviser>-<client> … file=<name> state=JobCreationFailed details=<reason> @@#<code>
mandant=<adviser>-<client> … file=<name> state=FileDeletedOrMoved
mandant=<adviser>-<client> … file=<name> state=JobProtocolEntriesSuccess
```

The connector reads them tolerantly:

- A line counts when it starts with a timestamp it can read (`2026-12-30 14:05:12,431`, `2026-12-30T14:05:12Z`, `30.12.2026 14:05:12`, optionally in square brackets, with or without fraction and offset) and carries `mandant=`, `file=` and one of the three states. Every other line is skipped.
- Tokens are `key=value` pairs in any order; each value runs to the next `key=`. `details=` runs to `@@#`, or to the end of the line, and the code is the word after `@@#`.
- The client is compared without leading zeros, the file name without its folder and without case.
- A timestamp without offset is read in `kanzleibote.watcher.log-time-zone`.
- A file is read as UTF-16 when it starts with its byte order mark, as UTF-8 when it is valid UTF-8, and as Windows-1252 otherwise.

## Configuration

The connector is configured by environment variables (or the equivalent keys under `kanzleibote.*`):

| Variable | Default | Meaning |
|---|---|---|
| `KANZLEIBOTE_API_TOKEN` | – | the bearer token, at least 32 characters |
| `KANZLEIBOTE_API_TOKEN_FILE` | – | instead: a file with the token on one line; a line ending at its end is ignored. Exactly one of both is set |
| `KANZLEIBOTE_ROOT` | `/data/docs` | the documents folder shared with the upload program |
| `KANZLEIBOTE_ARCHIVE` | `<root>/archiv` | the program's archive folder, never a target |
| `KANZLEIBOTE_WATCHER_STATUS` | – | the desktop's status folder with `setup.json` and `session.json`, mounted read-only |
| `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` | – | the folder with the copies of the result log, such as `/data/status/log` |
| `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` | the connector's own | the time zone of log timestamps without offset, such as `Europe/Berlin` |
| `KANZLEIBOTE_WATCHER_PROCESS_NAME` | `BTTMain.exe` | the upload program's executable as it appears in a process command line |
| `KANZLEIBOTE_WATCHER_PROC` | `/proc` | the proc file system of the desktop's PID namespace |
| `KANZLEIBOTE_WATCHER_SESSION_DAYS` | `30` | how long a sign-in lasts, for the estimate in the health output |
| `SERVER_ADDRESS` | `127.0.0.1` | the address the connector listens on; the container sets `0.0.0.0` and publishes the port on the host's loopback |
| `SERVER_PORT` | `8090` | the port |

The connector refuses to start without a token, with two tokens, or with a token file it cannot read or that holds more than one line, and names the variable.

### Targets and clients

A target is a name a caller hands files to. Each target maps to one folder that the upload program watches and to the client of the tax office whose documents the program uploads from it, in `.kanzleibote/targets.json` below the documents root:

```json
{
  "invoice-in": {"folder": "belege/1001-1 Muster/Rechnungseingang", "client": "1001-1"},
  "invoice-out": {"folder": "belege/1001-1 Muster/Rechnungsausgang", "client": "1001-1"},
  "xml": {"folder": "belege/1001-1 Muster/XML", "client": "1001-1"}
}
```

- The targets are `invoice-in`, `invoice-out`, `cash`, `other` and `xml`.
- `folder` is relative to the documents root. It must exist, lie below the root and outside `.kanzleibote/` and the archive. The upload program creates the folders; the folder names above are examples.
- `client` is the client as the upload program names it, adviser number and client number joined by a hyphen, such as `1001-1` or `29098-55003`. It is required: without it a result in the log cannot be told apart from one for another client.
- An entry that cannot be used is refused with a reason, which the health output shows under `refusedTargets`; a call to such a target is answered with 503 `target_not_configured` and the reason.

The file is read at each call; a change takes effect without a restart.

## Health

`/actuator/health/liveness` and `/actuator/health/readiness` need no token and answer `{"status":"UP"}`; they do not depend on the upload program.

`/actuator/health` needs the token. Its component `watcher` is up while the upload program runs and shows:

- `running` and `pids` of the program;
- `session`: `signedIn`, `credentialEntries`, `credentialWrittenAt` and `estimatedSessionEnd` (last write plus the session days), as the desktop reports them in `session.json`; never a credential;
- `setup.state` and `setup.message` from `setup.json`;
- `targets` with folder and client of every usable target, and `refusedTargets` with the reason for every entry of `targets.json` that cannot be used.

## Security

- **The token** comes from the environment or from a file, is compared in constant time and never logged or shown. Every call but the two probes needs it.
- **The connector never mounts the Wine prefix**, where the upload program keeps the sign-in. It reads only the status volume, which the desktop writes: the setup state, the number and write time of the credential entries (never their values) and the copies of the result log.
- **It runs as a user of its own** (uid 1001) in the group of the desktop user (gid 1000). As another user it cannot read the files of the desktop's processes through the shared PID namespace. Every file it creates in the documents volume is set to 0660 and every folder to 2770, whatever the umask, so that the upload program can read, move and delete them; it expects the status files and logs to be readable for the group (0640).
- **The image** runs on a distroless base with a read-only root file system, a tmpfs on `/tmp`, no capabilities and no new privileges, which the smoke test checks.
- **It listens on loopback** unless configured otherwise. Reach it from another host only through a tunnel or a proxy with TLS.

## What the connector does not do

- It does not operate the upload program: nothing clicks or types in its window, and there is no advice to automate it.
- It does not handle the sign-in: a person of the company signs in by hand in the desktop's remote view. The connector never enters, stores or forwards a sign-in.
- It does not check that the vendor accepts a file. A file that passes the connector's checks may still be refused; the state `failed` then shows the program's reason.
- It knows no bookkeeping system. What a file is, and for which period, is the caller's business.

## Development

In `connector/`:

```sh
./gradlew check            # JUnit, Spotless (google-java-format), JaCoCo: 100 % of lines and branches
./gradlew bootJar          # build/libs/kanzleibote-connector-*.jar
docker build -f Containerfile -t kanzleibote-connector:local .     # native image
../.github/scripts/connector-smoke-test.sh kanzleibote-connector:local   # or: --program build/libs/*.jar
```

The native image builder is capped at 6 GB of heap. The CI workflow `connector.yml` runs the tests, builds the native image on amd64 and arm64 and the executable jar, and starts each with the smoke test. It pushes and publishes nothing.

## Not verified

- **The full format of a line of the result log.** Only the fragments above are known; the timestamp formats the parser accepts are assumptions. A line in another format is skipped, and the file then stays `waiting` or `gone`.
- **The time zone of the log's timestamps.** Set `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` to the zone of the desktop when the two differ.
- **What the program does with a refused file**: whether it leaves it in the folder, moves it or deletes it. The state follows the log either way.
