# Kanzleibote Connector

[Deutsch](../de/connector.md)

The Kanzleibote Connector is a small HTTP service. A system hands a document to it for a company; the connector checks the file and places it atomically in the folder that the user's own copy of the vendor's upload program watches for that company and document type. The upload program, run by the company itself with the personal sign-in of one of its people, uploads it. The connector reads the program's result log and reports per file whether it is waiting, uploaded or refused, with the reason and code the program logged.

![The start of the connector](../bilder/connector-banner.svg)

## What it is and is not

- **It is** a stand-alone service with a plain HTTP interface. Any system that can send an HTTP request can use it, not only the Frappe app of this repository. One connector serves every company whose folders the upload program next to it holds.
- **It is not** an interface of or to the vendor's online services. It only writes into folders on the company's own machine; the upload program does the rest.
- **It is not** a service for others. Each user runs it for their own companies, with their own personal sign-in in the upload program.
- **It does not operate the upload program**: nothing clicks or types in its window, and there is no advice to automate it. It does not handle the sign-in: a person signs in by hand in the desktop's remote view.
- **It does not promise that the vendor accepts a file.** A file that passes the connector's checks may still be refused; the state `failed` then shows the program's reason.
- **It knows no bookkeeping system.** What a file is, and for which period, is the caller's business.

The interface is described in [connector/openapi.yaml](../../connector/openapi.yaml) (OpenAPI 3.1); a test keeps it in line with the code.

## How it fits together

```
any system ──HTTP, bearer token──▶ connector :8090 (127.0.0.1)
                                      │ checks, then staging → hard link (atomic)
                                      ▼
                    documents volume /data/docs
                      belege/<adviser>-<client>/            ◀── one folder per company
                      belege/<adviser>-<client>/<type>/     ◀── one folder per document type, watched
                      .kanzleibote/staging/                 ◀── the connector's staging; its records live in KANZLEIBOTE_RECORDS
                                      ▲
desktop container: the upload program under Wine ──▶ the vendor's document store
status volume /data/status (read-only for the connector): setup.json, session.json, log/
```

The connector shares the documents volume and the desktop's PID namespace, so that it sees whether the upload program runs. It reads the status volume, which the desktop writes. It never mounts the Wine prefix, where the sign-in is stored.

## Requirements

- The desktop container with the upload program, set up and signed in, its folder naming scheme set to "adviser number - client number" (see [Companies and kinds](#companies-and-kinds)).
- A container runtime for the image, built for `linux/amd64` and `linux/arm64`; or the jar or the native program on a host ([Running without containers](without-containers.md)).
- A token of at least 32 random characters.

## Installation

The connector runs as a second container next to the desktop. The page [Deployment](deployment.md) describes the whole setup with compose and Kubernetes, [Desktop](desktop.md) the desktop and [Sign-in](sign-in.md) the sign-in; the connector's own part is this:

```yaml
connector:
  image: kanzleibote-connector:local        # built from connector/Containerfile
  user: "1001:1000"
  read_only: true
  tmpfs: [/tmp]
  cap_drop: [ALL]
  security_opt: [no-new-privileges:true]
  pid: "service:desktop"                    # sees whether the upload program runs
  environment:
    SERVER_ADDRESS: 0.0.0.0
    KANZLEIBOTE_API_TOKEN_FILE: /run/secrets/kanzleibote-token
    KANZLEIBOTE_COMPANIES_ALLOWED: 1001-1,29098-55003
    KANZLEIBOTE_WATCHER_STATUS: /data/status
    KANZLEIBOTE_WATCHER_LOG_DIRECTORY: /data/status/log
    KANZLEIBOTE_WATCHER_LOG_TIME_ZONE: Europe/Berlin   # the desktop's zone, required
  volumes:
    - docs:/data/docs                       # shared with the desktop
    - status:/data/status:ro                # written by the desktop
    - records:/data/records                 # the connector's own records, nobody else's
  secrets: [kanzleibote-token]
  ports: ["127.0.0.1:8090:8090"]
```

Build the image with `docker build -f connector/Containerfile -t kanzleibote-connector:local connector`. Kanzleibote publishes no image yet. In Kubernetes a new volume belongs to root unless the pod sets `securityContext.fsGroup: 1000` (and `runAsUser: 1001`); the connector sets the mode of its records folder to 0700 at start, and stops with a message naming `KANZLEIBOTE_RECORDS` when it cannot write there. The image contains `/data/records` (user and group 1001:1000, mode 0700) and `/data/docs` (1001:1000, 2770), so that a fresh named volume mounted there takes these and the mode and the connector can write it.

## Configuration

The connector is configured by environment variables (or the equivalent keys under `kanzleibote.*`):

| Variable | Default | Meaning |
|---|---|---|
| `KANZLEIBOTE_API_TOKEN` | – | the bearer token, at least 32 characters |
| `KANZLEIBOTE_API_TOKEN_FILE` | – | instead: a file with the token on one line; a line ending at its end is ignored. Exactly one of both is set |
| `KANZLEIBOTE_ROOT` | `/data/docs` | the documents folder shared with the upload program; the staging folder `.kanzleibote/staging` lies below it |
| `KANZLEIBOTE_RECORDS` | `/data/records` | the connector's own folder for item records, keys and indexes, on a volume of its own, readable only by the connector's user (folders 0700, files 0600) |
| `KANZLEIBOTE_COMPANIES_BASE` | `<root>/belege` | the folder in which the upload program creates one folder per company; inside the root |
| `KANZLEIBOTE_COMPANIES_ALLOWED` | none | the companies the connector may use, as `adviser-client`, separated by commas, such as `1001-1,29098-55003` |
| `KANZLEIBOTE_WATCHER_STATUS` | – | the desktop's status folder with `setup.json` and `session.json`, mounted read-only |
| `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` | – | the folder with the copies of the result log, such as `/data/status/log` |
| `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` | – | required: the time zone of the desktop, in which the program's log names its times, such as `Europe/Berlin`; the connector refuses to start without it |
| `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES` | `200MB` | what a ZIP that is unpacked may expand to in all; each entry at most 20 MB |
| `KANZLEIBOTE_WATCHER_PROCESS_NAME` | `BTTMain.exe` | the upload program's executable as it appears in a process command line |
| `KANZLEIBOTE_WATCHER_PROC` | `/proc` | the proc file system of the desktop's PID namespace |
| `KANZLEIBOTE_WATCHER_SESSION_DAYS` | `30` | how long a sign-in lasts, for the estimate in the health output |
| `SERVER_ADDRESS` | `127.0.0.1` | the address the connector listens on; the container sets `0.0.0.0` and publishes the port on the host's loopback |
| `SERVER_PORT` | `8090` | the port |

The upload program writes its log in the local time of the desktop container, without an offset. Set `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` to that zone, and give the desktop the same `TZ`. Lines stamped up to two seconds before a placement still count, for clocks a little apart. In the hour that repeats when summer time ends, a time is read in the earlier offset.

The connector refuses to start without a token, with two tokens, with a token file it cannot read or that holds more than one line, with an allowed company that is no `adviser-client`, or with a base outside the root, and names the setting.

## Companies and kinds

A company is identified by its adviser number and its client number, joined by a hyphen: `1001-1`, `29098-55003`. Several companies may share an adviser number; companies of different tax offices have different ones. Leading zeros carry no meaning, so `01001-0001` is `1001-1`.

**Discovery.** With the naming scheme "adviser number - client number" the upload program lays out one folder per company below its base folder and, in it, one folder per document type the vendor's store has for that company. The connector reads this tree at every call; nothing has to be mapped by hand. Only folders named exactly `adviser-client` are companies. Folders of another naming scheme, which add the company's name, are ignored, so that a company is never guessed from a name: set the scheme "adviser number - client number" in the upload program. Symbolic links are not followed.

**Allowed companies.** A company the connector finds is not used until it is listed in `KANZLEIBOTE_COMPANIES_ALLOWED`. By default no company is allowed. A call for a company that has a folder but is not allowed is refused with 403 `company_not_allowed`; a company without a folder is 404 `unknown_company`, allowed or not.

**Kinds.** Each document type folder is offered as a kind with a stable key, so that no caller depends on the program's folder names:

| Kind | Folder of the upload program | Takes |
|---|---|---|
| `invoice-in` | `Rechnungseingang` | a document (pdf, png, gif, jpg, jpeg, tif, tiff, xml) or a ZIP of documents, which is unpacked |
| `invoice-out` | `Rechnungsausgang` | likewise |
| `cash` | `Kasse` | likewise |
| `other` | `Sonstige` | likewise |
| `bank-statement` | `Kontoauszug` | likewise |
| `credit-note-in` | `Gutschriftseingang` | likewise |
| `no-type` | `ohne Belegtyp` | likewise |
| `package` | `ohne Belegtyp`, the folder without document type | a ZIP in the format of the vendor's XML interface, with `document.xml` at its root, placed unopened; only for a company that has that folder |

A company offers only the kinds it has folders for; the set differs per company. A call for a kind the company does not offer is refused with 404 `kind_not_offered`. A subfolder with another name is listed under `unknownFolders` and never used; when the vendor adds a document type, the connector learns its key in a new version.

`GET /v1/companies` lists every company folder found, allowed or not, with its kinds and folder names; `GET /v1/companies/{company}` shows one:

![One company with its kinds](../bilder/connector-company.svg)

## Sending files

Every call except the two probes needs the bearer token. The body of a request is the file itself (raw bytes, `Content-Length` required); the file name goes in the query; an `Idempotency-Key` header chosen by the caller makes a repeated call safe. The key belongs to the company: the same key for two companies makes two items.

A plain file:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: ER-2026-0041' \
     -H 'Content-Type: application/octet-stream' --data-binary @ER-2026-0041.pdf \
     'http://127.0.0.1:8090/v1/companies/1001-1/items/invoice-in?filename=ER-2026-0041.pdf'
# 201 and the item; the same call again: 200 with the same item, no second copy
```

![A placed file](../bilder/connector-item.svg)

A package in the format of the vendor's XML interface (documents plus `document.xml` in one ZIP), placed unopened in the company's folder without document type:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: period-2026-11' \
     --data-binary @period-2026-11.zip \
     'http://127.0.0.1:8090/v1/companies/1001-1/items/package?filename=period-2026-11.zip'
```

A ZIP sent to any other kind is unpacked, and each document is placed on its own.

The state of an item, which the connector derives each time it is read, and the 100 most recently created items of a company, read from an index of the company without loading any other record:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/companies/1001-1/items/<id>
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/companies/1001-1/items
```

An item is found only under its own company. What the connector is and what it offers, so that a caller can check what it talks to:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1
```

![The description of the connector](../bilder/connector-describe.svg)

`interface` is the number in the path `/v1`; it changes only with an incompatible change. The answer lists the kinds with what each takes and the allowed companies that have a folder with the kinds they offer; it names no folder. It needs the token like every other call, so that nothing about the installation is shown to a caller without it.

### Checks

Nothing reaches a watched folder before these checks pass. A refusal is `{"error": code, "message": …}` with its status:

| Check | Status / code |
|---|---|
| bearer token | 401 `unauthorized` |
| the company has a folder / is allowed | 404 `unknown_company` / 403 `company_not_allowed` |
| the company offers the kind | 404 `kind_not_offered` |
| `Idempotency-Key` header, 1–128 of `A-Z a-z 0-9 . _ : -` | 400 `idempotency_key_required` |
| same key for the same company, different request | 409 `idempotency_conflict` |
| file name: no path, no `..`, no `<>:"/\|?*` or control characters, no invisible or direction characters, in Unicode NFC, no leading or trailing dot or space, no Windows device names (also with superscript digits), at most 180 characters | 400 `bad_filename` |
| extension in the list of the kind | 415 `unsupported_type` |
| content matches the extension (leading bytes; XML without DTD or entities) | 415 `content_mismatch` |
| at most 20 MB per file, the declared length checked before the body is read | 413 `too_large`, 411 `length_required` |
| ZIP: at most 5,000 entries, no password, no folders, no nested ZIP, no duplicates, central directory equal to the streamed entries and pointing at them, no ZIP64, expanded at most `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES`; entries are read again when they are written, never held in memory together | 413 / 415 / 400 |
| `package`: a ZIP with `document.xml` at its root | 415 `zip_required` / 400 `missing_document_xml` |
| a file of the same name still in the folder | 409 `name_in_use` |
| the connector could not write the file | 500 `write_failed`, the item `not_placed` |

Each file is written and synced in `.kanzleibote/staging` on the same file system, then hard-linked into the watched folder. The link appears complete or not at all, and it never replaces an existing file.

## States and failures

| State | Meaning |
|---|---|
| `waiting` | the file (same SHA-256) is still in the watched folder, and the result log names no result for it yet |
| `uploaded` | the result log names the upload's success, or the file leaving the folder through the program |
| `failed` | the upload program refused the file; `reason` and `code` carry what it logged |
| `gone` | the file left the folder, and the result log names no result for it: the program may still be working on it, or someone removed it |
| `not_placed` | the connector could not write the file; the key stays free for a retry |

An item has the most pressing state of its files, in the order `not_placed`, `failed`, `waiting`, `gone`, `uploaded`.

What the program logs, as observed:

- **A plain file uploaded:** the final log has exactly one line for it, `state=FileDeletedOrMoved`, once the program has uploaded it and moved it to the archive. For a plain file that line is the success: `uploaded`.
- **A package accepted:** the final log has `state=JobDeletedOrMoved` and about two seconds later `state=JobProtocolEntriesSuccess`, both with `category=` empty and `documentName=ohne Belegtyp`. A package is `uploaded` only with the second line; after the first it stays `waiting` for up to a minute, and counts as `gone` if the second has not come by then.
- **A file refused:** the final log has `state=JobCreationFailed` with the program's reason and code, and the file stays in the watched folder; the program shows an error dialog on the desktop. The item is `failed` although the file is still there. The connector then takes the refused file it placed back out of the folder, and the item's file shows `removed_from_folder`, so that the program stops trying it and its name is free; the same file name was accepted minutes later for another company. Only `JobCreationFailed` is a refusal. Any other state ending in `Failed`, none of which has been observed, is shown on the file as `last_problem` with its time, details and code, and changes neither the state nor the folder. A refusal stamped within two seconds after the placement of a file that follows an earlier item of the same name and folder may belong to the earlier one; such a refusal is neither shown on the new file nor acted on, so if it was in fact the new file's own, that file stays in the folder as `waiting`.
- **Timing:** a plain file reached the archive five to eleven seconds after the call; a package had its final result after about ten seconds, once after 33 seconds.

A refused file looks like this:

![A file the upload program refused](../bilder/connector-failed.svg)

The state comes from the result log, per company: an entry counts for a file when it names the item's company and the file's name, when it names the item's folder in `documentName=` (or names none), and when it falls in the item's window: from the second of the placement, less two seconds, up to the placement of the next item of the same name in the same folder of the same company. Of the entries that count, the newest refusal or success decides; an entry that the file was deleted or moved counts only when there is neither, and never for a package, so it never turns a refusal into an upload. A result once read is kept with the item, so that it survives the rotation of the log; only a newer refusal or success replaces it. A file with the same content in the archive decides nothing, because the same document may have been uploaded for another company. A refusal for one company never touches the items of another.

`placing` is the short state between writing the record and linking the files: the record, the key and the end of the earlier item's window are written and synced before anything appears in the watched folder, and each staged file is marked once it is linked. A start after a stop settles such an item from what was staged: a file still in its folder is `waiting`, a file that was linked but is gone may have been uploaded and is `gone`, a file never linked is `not_placed`. The item and its key stay as long as one file was linked; only when none was is the item `not_placed` (`error` `interrupted`) and its key free again, and nothing is ever removed from a watched folder by it. The staging folder of an item is made before its record is written and removed only once every file is linked, so an item without one had all its files linked; staging folders that no record names are removed at start.

### The result log

The upload program writes three log files a day, `final<yyyymmdd>.log`, `state<yyyymmdd>.log` and `details<yyyymmdd>.log`; the desktop copies the newest into `log/` of the status volume. Only the final log carries results, so the connector reads `final*.log` alone; the state log shows the steps of an upload (`Undefined`, `WaitForUpload`, `Uploading`) and is not read. The vendor does not document the format. Observed lines look like this, with invented numbers, in the local time of the desktop:

```
30.12.26 13:02:12.525 INF mandant=1001-1 category=other_documents documentName=Sonstige file=TEST_SO_0001.pdf state=FileDeletedOrMoved
… mandant=29098-55003 category= documentName=ohne Belegtyp file=package-x.zip state=JobCreationFailed details=<reason> @@#DCO01301
… mandant=29098-55003 category= documentName=ohne Belegtyp file=package-y.zip state=JobProtocolEntriesSuccess
```

`category=` is empty for the folder without document type.

The connector reads them tolerantly:

- A line counts when it starts with a timestamp it can read (the observed `30.12.26 13:02:12.525`, and also `30.12.2026 14:05:12`, `2026-12-30 14:05:12,431` or `2026-12-30T14:05:12Z`, optionally in square brackets, with or without fraction and offset; a level such as `INF` may follow) and carries `mandant=`, `file=` and one of the three states. Every other line is skipped.
- Tokens are `key=value` pairs in any order; each value runs to the next `key=`. `details=` runs to `@@#`, or to the end of the line, and the code is the word after `@@#`.
- The company is compared without leading zeros, the file name without its folder and without case.
- A timestamp without offset is read in `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`.
- A file is read as UTF-16 when it starts with its byte order mark, as UTF-8 when it is valid UTF-8, and as Windows-1252 otherwise.

## Health

`/actuator/health/liveness` and `/actuator/health/readiness` need no token and answer `{"status":"UP"}`; they do not depend on the upload program or on any company. The component `links` checks, at start and then at most once a minute and without creating anything in the watched folders, that every folder of every allowed company is on the same device as the staging folder and writable for the connector. A kind whose folder fails is refused with 503 `folder_not_usable`, after the idempotency key is checked, so a retry of an item already placed still gets its 200; the company shows the folders and reasons under `unusable_folders` in `GET /v1/companies/{company}` and `folders_usable: false` in `GET /v1`; its other kinds and every other company go on. The same device does not prove that a link works, as two mounts of one file system refuse it too; placement then refuses with the same code and the item is `not_placed`.

`/actuator/health` needs the token. Its component `watcher` is up while the upload program runs and shows the program's process, the sign-in as the desktop reports it in `session.json` (never a credential), the desktop's setup state, the allowed companies that have a folder with their kinds and folder names, and under `missingCompanies` the allowed companies without a folder:

![The health answer](../bilder/connector-health.svg)

## Restart and upgrades

- **Restart.** The connector keeps no state in memory that matters: its records are files in `KANZLEIBOTE_RECORDS`, written atomically. After a restart every item is there, a repeated call with the same key still answers 200 without a second copy, and states are derived again from the folder and the result log. A result read before the restart is kept even if its log has rotated meanwhile.
- **Configuration changes** take effect at the next start. Changes in the folder tree, such as a new company or a new document type folder, take effect at the next call.
- **Upgrades.** Replace the image or the program and start it again; the records stay. Read the entry of the version in the [changelog](../../CHANGELOG.md) first. The interface keeps its number `1` as long as it changes only compatibly.

## Security

- **The token** comes from the environment or from a file, is compared in constant time and never logged or shown. Every call but the two probes needs it.
- **Nothing is used without being allowed.** A company found in the tree is used only when it is listed in `KANZLEIBOTE_COMPANIES_ALLOWED`.
- **The connector never mounts the Wine prefix**, where the upload program keeps the sign-in. It reads only the status volume, which the desktop writes: the setup state, the number and write time of the credential entries (never their values) and the copies of the result log.
- **Its records are its own.** Item records, keys and indexes live in `KANZLEIBOTE_RECORDS`, on a volume of their own, readable only by the connector's user; only the files it places and their staging folder are shared with the desktop.
- **Calls without a valid token are logged**, at most one line a minute with their number, the last caller's address and path, never the header sent. `Bearer` is matched without regard to case.
- **Every error answers in one shape**, `{"error": code, "message": text}`: the connector's own codes, which `openapi.yaml` lists, and for errors of the HTTP layer the name of the status, such as `not_found` or `method_not_allowed`; an unexpected failure is `internal_error` without details.
- **It runs as a user of its own** (uid 1001) in the group of the desktop user (gid 1000). As another user it cannot read the files of the desktop's processes through the shared PID namespace. Every file it creates in the documents volume is set to 0660 and every folder to 2770, whatever the umask, so that the upload program can read, move and delete them; it expects the status files and logs to be readable for the group (0640).
- **The image** runs on a distroless base with a read-only root file system, a tmpfs on `/tmp`, no capabilities and no new privileges, which the smoke test checks.
- **It listens on loopback** unless configured otherwise. Reach it from another host only through a tunnel or a proxy with TLS.

## Troubleshooting

| What you see | What it means, what to do |
|---|---|
| 404 `unknown_company` for a company you expect | its folder is missing below `KANZLEIBOTE_COMPANIES_BASE`, or it is named after another scheme (with the company's name): set "adviser number - client number" in the upload program; `GET /v1/companies` shows what is found |
| 403 `company_not_allowed` | add the company to `KANZLEIBOTE_COMPANIES_ALLOWED` and restart |
| 404 `kind_not_offered` | the company has no folder of that document type in the upload program; `GET /v1/companies/{company}` lists its kinds |
| an allowed company under `missingCompanies` in the health | its folder does not exist (yet); the upload program creates it after the sign-in |
| 409 `name_in_use` | a file of the same name still waits in the folder; give the document a unique name |
| an item stays `waiting` | the upload program is not running, not signed in or its automatic upload is off; see the health component `watcher` |
| an item is `gone` and stays so | the file left the folder without a line in the copied result log: check that `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` points to the desktop's `log/` and that both containers share the time zone |
| `failed` with a reason and a code | the upload program refused the file; the reason is the program's own text. Fix the cause in the document or in the vendor's store and send it again with a new key |
| the health component `watcher` is `DOWN` | the upload program does not run, or the connector does not share the desktop's PID namespace |
| the connector does not start | the log names the setting: token missing or doubled, an allowed company that is no `adviser-client`, a base outside the root |

**Known faults.** A refused file stays in the watched folder until someone removes it, and the program shows an error dialog for it. A line of the final log in a shape the parser does not know is skipped, and the file then stays `waiting` or `gone`.

**The archive.** The program moves an uploaded file to `<archive>/<adviser>-<client>-Archiv/<document type>-Archiv/<name>-<yymmdd>-<hhmmss>.<ext>`, renamed with a time stamp. The connector does not use the archive for the state.

## Pictures of this page

The pictures are made from a real run of the jar with invented data, never by hand: `scripts/make_connector_pictures.sh` starts the jar against a temporary folder with two invented companies, makes the calls shown above and renders the answers with `scripts/render_terminal.py` into `docs/bilder/connector-*.svg`. Run it from the root of the repository with Java 25, curl and Python 3; without an argument it builds the jar first.

## Development

In `connector/`:

```sh
./gradlew check            # JUnit, Spotless (google-java-format), JaCoCo: 100 % of lines and branches
./gradlew bootJar          # build/libs/kanzleibote-connector-*.jar
docker build -f Containerfile -t kanzleibote-connector:local .     # native image
../.github/scripts/connector-smoke-test.sh kanzleibote-connector:local   # or: --program build/libs/*.jar
```

The native image builder is capped at 6 GB of heap. The CI workflow `connector.yml` runs the tests, builds the image and the native program on `amd64` and `arm64` runners and the executable jar, starts each with the smoke test, checks the programs' glibc needs against [Running without containers](without-containers.md), and keeps the files named after the version with their `SHA256SUMS` as artifacts. It pushes and publishes nothing.

## Known limits

- **A refused file is taken back when the item is read.** There is no scheduled refresh of open items; until a caller reads the item or the list, a refused file stays in the folder.
- **A stop right after a link.** If the connector stops between linking a file and marking it in staging, and the program deletes the file in that moment, the next start counts the file as never placed and frees the key, although the program has it.
- **Late refusals.** Whether a refusal within two seconds belongs to the earlier or the new file of the same name cannot be told from the final log; it is ignored for the new file.

## Not verified

- **The folder names of all document types.** Seen so far are the seven in the table; others are listed under `unknown_folders`.
- **Other final states.** The final log of a real day held only `FileDeletedOrMoved`, `JobDeletedOrMoved`, `JobCreationFailed` and `JobProtocolEntriesSuccess`; the state log, which the connector does not read, showed `Undefined`, `WaitForUpload`, `Uploading`, `UploadSucceeded`, `FileDeletedOrMoved`, `JobCreating`, `JobCreated`, `JobFinalizing`, `JobFinalized` and `JobGetStatusSucceeded`. No other failure than `JobCreationFailed` has been seen.
