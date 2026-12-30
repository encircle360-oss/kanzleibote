# Desktop

[Deutsch](../de/desktop.md)

The desktop in `desktop/` is the container in which a company runs the vendor's free Windows upload program, DATEV Belegtransfer, under Wine. It has a virtual display, a remote view in the browser for the person who signs in, and Firefox for the vendor's browser sign-in. Next to it runs Kanzleibote Connector, which hands documents to a folder that the user's own copy of the upload program watches. This page is the guide to the desktop: what it is, what it needs, how it starts, how it is kept safe, upgraded and repaired. How desktop and connector are installed together, with compose or with Kubernetes, is on the page [Deployment](deployment.md); the sign-in itself, step by step, on the page [Sign-in](sign-in.md).

## What it is and is not

- **It is** a container setup in which a company runs its own copy of the upload program, with its own contract and the personal sign-in of one of its people. Desktop and connector stand on their own: any system hands files in over the connector's plain HTTP interface ([Connector](connector.md)), and the connector serves only the companies (adviser and client numbers) of the upload program that its configuration allows. The desktop is needed only for the connector's folder mode; its mail mode needs no desktop ([Deployment](deployment.md#which-shape-to-take)).
- **One desktop, one person's sign-in, several companies.** The upload program lists the companies the signed-in person may serve, and one desktop serves all of them. Companies that need another person's sign-in need a second desktop with its own volumes ([Deployment](deployment.md#several-companies)).
- **It is not** an interface of or to the vendor's online services, not a product of the vendor, and not a service for others: each user runs it for their own company. Nothing in it enters, stores on its own behalf or forwards the sign-in, and nothing clicks or types in the program's window.
- **It holds no file of the vendor.** The program and Microsoft's runtimes are downloaded on the first start, and only after the explicit acceptance switch.
- The upload program is not supported by its vendor under Wine or Linux, and the vendor may change it at any time in a way that stops the desktop from working. Check at the tax office that every hand-over arrived before relying on it.

## Requirements

- **An amd64 (x86-64) machine or node.** The upload program is a Windows x64 program, and the desktop image exists for amd64 only; it does not run on arm64, and emulation is not supported. The connector is built for amd64 and arm64, but next to the desktop it runs where the desktop runs.
- A container runtime with compose, or a Kubernetes cluster with an amd64 node ([Deployment](deployment.md)).
- About 500 MB of memory at idle and up to 3 GB while the program works; about 5 GB of disk for the Wine volume and 4.8 GB for the image.
- The company's contract for the vendor's online document store and a personal sign-in of one of its people (SmartLogin with the app on a phone, or SmartCard), with the right "Belege | Standardrechte" for the company's data set.
- Access from the desktop to the internet over HTTPS, for the downloads of the first start, the sign-in and the uploads, and over HTTP (port 80) for the certificate authorities' revocation lists: the first start checks the installer's certificates against them, and they are fetched over plain HTTP, which is the norm because they are signed themselves.

## Security: whoever can read the Wine volume can use the sign-in

**After the sign-in, the program keeps its tokens, including the refresh token, through the Windows credential store. Wine stores them in `user.reg` inside the Wine prefix on the volume `kanzleibote-wine`, protected only by a key that is the same in every Wine installation. Anyone who can read that volume, a snapshot or a backup of it can use the sign-in until it expires or is revoked.** Treat the volume like a password:

- The Wine prefix is mode `700` and its registry files mode `600`, owned by the desktop's user (uid 1000); the desktop sets this at every start.
- Keep the volume on encrypted storage, keep it out of shared or unencrypted backups, and keep access to the host (root, the `docker` group) or to the namespace and its nodes to the people who may use the sign-in.
- The connector never mounts the Wine volume. The desktop writes what the connector may know into a separate volume, `kanzleibote-status`: the setup state, the number and write time of the credential entries (never their values), and copies of the program's final and state logs of the last three days.
- The connector shares the desktop's process namespace, so that it can see whether the program runs, but it runs under its own user id (uid 1001) in the desktop's group (gid 1000). It can therefore not open the files or the environment of the desktop's processes through `/proc/<pid>/`. What the shared namespace still shows it is what any process list shows: the process ids, user ids, names and command lines of the desktop's processes. The command lines hold no secret; the remote view's password is passed in the environment only.
- The connector reaches the documents and the status through the group: the desktop keeps the folders of the documents volume group-writable with the setgid bit (mode `2770`, no sticky bit, so that the program may move and delete the files the connector placed), and writes the status files and the copied logs readable for the group only (`0640`, folders `2750`).
- **The display and VNC are closed to the rest of the pod.** In Kubernetes the connector shares the desktop's network namespace. The X server therefore listens on no TCP port and no abstract socket, only on its file socket inside the desktop container, and wants a cookie that only the desktop's user can read; x11vnc listens on a unix socket in a folder only that user can open. A process with another user id in the network or PID namespace reaches neither; the CI checks this.
- To end the sign-in for good: sign out in the program, or revoke the session in the vendor's account settings, then delete the volume.

## What is in the image

Debian trixie (pinned by digest), Wine from WineHQ pinned to one build, Xvfb, openbox, x11vnc, noVNC with websockify, Firefox ESR, free fonts, supervisord, `osslsigncode` to check signatures, and the scripts of `desktop/rootfs`. **The image contains no file of the vendor and none of Microsoft**: neither the upload program nor the .NET runtimes it needs. Never publish a volume or an image into which the program was installed.

| Script | What it does |
|---|---|
| `desktop-entrypoint` | checks the acceptance switch, runs the first-start setup once, then starts supervisord |
| `desktop-setup` | downloads, checks and installs the runtimes and the program into the Wine prefix |
| `setup-fonts.sh` | copies free fonts into `C:\windows\Fonts` (see [Known faults under Wine](#known-faults-under-wine)) |
| `desktop-configure-app` | writes the folder settings of the program before its first start |
| `desktop-run-app` | starts the program on the virtual display |
| `desktop-browser` | Wine's browser: opens the sign-in page in Firefox and records where it started, without query values |
| `write-status.py` | writes the status for the connector every 30 seconds |
| `view_auth.py` | the password check of the remote view |

## Build

```sh
docker build -f desktop/Containerfile -t kanzleibote-desktop:local desktop
```

The image is about 4.8 GB and is built for amd64. Wine is pinned to the build the desktop was run with, see [Upgrades](#upgrades).

## First start and the acceptance switch

Without `DESKTOP_ACCEPT_VENDOR_TERMS=yes`, the desktop downloads nothing. It prints what is missing, where it would download it from and which terms apply, writes `{"state": "not-accepted"}` to `setup.json` in the status volume, and waits; its status writer keeps running, so that the connector can report the state.

![The desktop's message without the acceptance switch](../bilder/desktop-waiting.svg)

**Setting `DESKTOP_ACCEPT_VENDOR_TERMS=yes` is your acceptance of the vendor's and Microsoft's terms.** The first start then downloads the upload program from `download.datev.de` and the Microsoft .NET runtimes from `builds.dotnet.microsoft.com` and installs them silently into the Wine volume. The silent install skips the installer's consent step, so by setting the switch you accept:

- DATEV's terms of use, [go.datev.de/agb](https://go.datev.de/agb) (general terms including the special terms for software);
- Microsoft's licence for the .NET runtimes on Windows, [dotnet/core license-information.md](https://github.com/dotnet/core/blob/main/license-information.md).

You need your own contract with the vendor and your own personal sign-in. The .NET runtimes are not in the image either because Microsoft licenses their Windows builds under the ".NET Library License", not under MIT; they are fetched on the first start like the program.

With the switch set, `desktop-setup` runs once, on the volume:

| Step | Source (default) | Check |
|---|---|---|
| .NET Desktop Runtime 10.0.16 | `builds.dotnet.microsoft.com` | signed digest and signer `O=Microsoft Corporation`, pinned SHA-512 from Microsoft's release metadata (mandatory); Microsoft's code-signing roots are not in Debian's CA store, so the chain is not checked |
| ASP.NET Core Runtime 10.0.16 | `builds.dotnet.microsoft.com` | the same |
| DATEV Belegtransfer 5.51 (`belegtransfer551.exe`) | `download.datev.de/download/bedi/belegtransfer551.exe` | full Authenticode chain and signer `CN=DATEV eG`, pinned SHA-256 |

It then creates a 64-bit Wine prefix, installs both runtimes with `/install /quiet /norestart`, copies the fonts, installs the program with `/quiet /norestart`, registers Firefox as Wine's browser and writes `desktop-setup.json` into the prefix. If a download, a signature or a hash check fails, the container exits with the reason, and nothing is installed. The first start takes about two minutes.

Every URL and hash can be set in the environment: `APP_INSTALLER_URL`, `APP_INSTALLER_SHA256` (empty means the signer check alone), `APP_INSTALLER_SIGNER`, `DOTNET_DESKTOP_URL`, `DOTNET_DESKTOP_SHA512`, `DOTNET_ASPNET_URL`, `DOTNET_ASPNET_SHA512`. A newer version of the program needs a new URL and hash.

## Folder settings by script

The program keeps its configuration as JSON in its settings folder in the prefix (`APP_DATA_DIRECTORY`). Before the program's first start, `desktop-configure-app` writes the keys it owns and leaves every other key as the program wrote it:

| File | Written by the script | Left to the program |
|---|---|---|
| `settings.json` | base folder `D:\belege`, archive folder `D:\archiv`, what happens after an upload | everything else |
| `DirListWinProps.json` | automatic upload on sign-in off (`turnOnAutomaticUploadOnLogin`; the user switches it on once in the program's window, and it stays on), window maximised | everything else, the program's news dialog among it: the person reads and closes it |
| `repo.json` | nothing | the client folders and their document-type subfolders, created in the program after the sign-in |

`D:` is the documents volume (`/data/docs`). Environment: `APP_AFTER_UPLOAD` = `archive` (default) | `delete` | `delete-after-days`, `APP_DELETE_DAYS` (14). The automatic upload has no setting: the script always writes it off, and the person switches it on by hand in the program's window after checking. The program rewrites these files while it runs; to change them later, stop it first (`supervisorctl -c /etc/desktop/supervisord.conf stop app` in the container), run `desktop-configure-app`, then start `app` again; the automatic upload is then off again and is switched on again by hand.

## The remote view

noVNC on port 6080, behind HTTP basic authentication: user `desktop` (or `DESKTOP_VIEW_USER`) and a password of at least 12 characters, compared in constant time and never on a command line. The password comes from the file `DESKTOP_VIEW_PASSWORD_FILE` or from `DESKTOP_VIEW_PASSWORD`; the desktop hands it to the remote view as a file and removes the variable, so that neither the browser nor the program inherits it. noVNC reaches x11vnc through its unix socket; neither x11vnc nor the X server listens on a network port, see [Security](#security-whoever-can-read-the-wine-volume-can-use-the-sign-in). The clipboard between your computer and the remote view is off. noVNC listens on `DESKTOP_VIEW_ADDRESS`: `0.0.0.0` in compose, which publishes port 6080 on the host's loopback only, and `127.0.0.1` in the Kubernetes example, which `kubectl port-forward` reaches and other pods do not ([Deployment](deployment.md)). Reach it through an SSH tunnel or `kubectl port-forward`, never through a public address.

The browser first asks for the user and the password (1, 2, 3), then noVNC shows its own page with **Connect** (1); there is no second password.

![The remote view's password prompt](../bilder/remote-view-password.en.svg)

![The remote view's connect page](../bilder/remote-view-connect.en.svg)

## What survives a restart

- **Wine volume** (`/data/wine`): the prefix with the runtimes, the program, its settings and logs, and its stored sign-in. A restart installs nothing again.
- **Documents volume** (`/data/docs`): the watched folders, the archive, and the connector's staging folder in `.kanzleibote/`.
- **The connector's records volume** (`/data/records`): its item records, keys and indexes, readable only by the connector and never mounted into the desktop.
- **Status volume** (`/data/status`): rewritten by the desktop at every start and every 30 seconds; nothing in it needs to be kept.
- Not kept across the re-creation of the container: Firefox's profile, which is not needed after the sign-in, and the container's `/tmp`.

When the container stops, the program has 30 seconds: Wine is ended through wineserver, which writes the registry with the stored sign-in. The examples give the container 60 seconds before it is killed (`stop_grace_period`, `terminationGracePeriodSeconds`).

The program uploads only while it runs; supervisord starts it again when it exits. It looks for new versions at every start.

## Status for the connector

The desktop writes into the status volume, readable for the connector:

| File | Content |
|---|---|
| `setup.json` | the state of the first-start setup: `not-accepted`, `installing`, `installed` or `failed`, with a message |
| `session.json` | `credentialEntries` and `credentialWrittenAt` of the program's stored sign-in, never a value, and `updatedAt` |
| `log/` | copies of the program's `final<yyyymmdd>.log` and `state<yyyymmdd>.log` of the last three days, from which the connector tells whether a file was uploaded or refused |

## Time zone

The program writes the times in its log without an offset, in the desktop's time zone (`TZ`, `Europe/Berlin` by default). The connector reads those times in the zone named by `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. Both examples set `TZ` of both containers and that setting to one value, `KANZLEIBOTE_TIME_ZONE` in compose ([Deployment](deployment.md#time-zone)). If they differ, the connector matches log lines to the wrong files.

## Upgrades

- **Wine.** The build checks the fingerprint of WineHQ's signing key (`WINEHQ_FINGERPRINT`) before it uses the key; when WineHQ changes its key, check the new fingerprint against WineHQ's publication and set it. Wine is pinned to `WINE_VERSION=11.0.0.0~trixie-1` (packages `winehq-stable`, `wine-stable`, `wine-stable-amd64`, `wine-stable-i386`). To move it, list the versions and build with another one:

  ```sh
  docker run --rm --user 0 --entrypoint bash kanzleibote-desktop:local -c 'apt-get update -qq; apt-cache madison winehq-stable'
  docker build --build-arg WINE_VERSION=<version> -f desktop/Containerfile -t kanzleibote-desktop:local desktop
  ```

  Then repeat the first start against a fresh Wine volume and look at the program's windows before relying on the new build.
- **Debian packages** follow the base image, which is pinned by digest; a new digest in `desktop/Containerfile` and a rebuild bring Debian's updates.
- **The program.** The image names version 5.51 by default: `APP_INSTALLER_URL` and `APP_INSTALLER_SHA256`. The program also looks for new versions at every start and may update itself inside the Wine volume. For a fresh install of a newer version, set the new URL and the SHA-256 that you checked against the vendor's publication, keep `APP_INSTALLER_SIGNER`, and start against a fresh Wine volume; the setup refuses an installer whose signature or hash does not match. A fresh volume needs a new sign-in.
- **The .NET runtimes.** `DOTNET_DESKTOP_URL`, `DOTNET_DESKTOP_SHA512`, `DOTNET_ASPNET_URL` and `DOTNET_ASPNET_SHA512` name the runtimes; take URL and SHA-512 together from Microsoft's release metadata. They are installed on the first start only.
- **The image itself** is rebuilt and the container re-created; the Wine volume, and with it the installed program and the sign-in, stays.

## Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| The log says "nothing will be downloaded", the container waits | the acceptance switch is not set | read the terms and set `DESKTOP_ACCEPT_VENDOR_TERMS=yes` ([First start](#first-start-and-the-acceptance-switch)) |
| `desktop-setup: FAILED: … does not match the pinned value` | the publisher serves another file than the pinned one, usually a newer version | check the new version and set URL and hash ([Upgrades](#upgrades)) |
| `HTTP failure: Failed to get data from http://…crl` (from osslsigncode) followed by `desktop-setup: FAILED: … the revocation list could not be fetched: check firewall or proxy for HTTP (port 80)` | the set-up could not reach a certificate authority's revocation list, so it cannot tell whether the installer's certificate was revoked, and refuses | allow HTTP (port 80) out of the desktop, or configure the proxy for it, and start again |
| `desktop-setup: FAILED: download failed` | no HTTPS access to the publisher, or the vendor withdrew that version of the program | allow HTTPS out of the desktop; check the vendor's current version and set URL and hash ([Upgrades](#upgrades)) |
| The set-up failed, and after a fix it fails again in another place | a half-built Wine prefix from the failed attempt is reused | start again with a fresh Wine volume |
| The browser asks for the password again and again | wrong user or password | user `desktop` (or `DESKTOP_VIEW_USER`) and the password of `DESKTOP_VIEW_PASSWORD` or `DESKTOP_VIEW_PASSWORD_FILE` |
| The remote view stays black or noVNC cannot connect | the program or the display is still starting | wait a minute; `supervisorctl -c /etc/desktop/supervisord.conf status` in the container shows each part |
| The program's window does not appear | a fault under Wine | see [Known faults under Wine](#known-faults-under-wine) and `desktop-logs/app-stdout.log` in the prefix |
| The connector reports no stored sign-in | the session ended or was revoked | sign in again ([Sign-in](sign-in.md)) |
| The program shows an error dialog with `DCO01301` for an XML package, and the connector reports the file `removed_from_folder` | the company's data set uses the new version of the vendor's document store; the connector took the refused file back out of the folder | upload plain document files, and keep the company out of `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` ([Observed](#observed)) |
| Files stay in the watched folder | automatic upload is off, or the program is not signed in | switch on **Automatisch hochladen** after checking ([Sign-in](sign-in.md)) |

## Known faults under Wine

- **WPF needs fonts in `C:\windows\Fonts`.** In a fresh prefix that folder is empty, and the program dies at its first window (`FontFamily.get_FirstFontFamily`). `setup-fonts.sh` copies Wine's Tahoma and Debian's Liberation and DejaVu fonts there and registers them.
- After the first start and after an update, the program shows its news dialog; read and close it.
- The program shows the message "Betriebssystem nicht unterstützt" at every start, with Wine set to Windows 10 and to Windows 11. It can be dismissed and does not block uploads.
- The program logs an `ActiveDirectoryOperationException` (`0x8007232b`, no domain) and carries on.
- The installer's own window needs a person; `/quiet` installs its per-user package without it and logs harmless `0x80070006` pipe errors for its elevated part.
- Wine keeps credentials with a fixed key instead of DPAPI, see [Security](#security-whoever-can-read-the-wine-volume-can-use-the-sign-in).

## Fallback: a Windows guest

If the program stops working under Wine (a forced update, a sign-in or upload failure), the connector can stay as it is next to a Windows virtual machine:

- a Windows 11 guest (KVM/libvirt) with the program installed the supported way and a user that starts it at logon;
- the documents folder shared into the guest (virtiofs, or SMB from the host) at a fixed drive letter and chosen as the program's base and archive folder, while the connector keeps writing to the same host folder;
- instead of the shared process namespace, a scheduled task in the guest that writes a heartbeat file into the share, and the program's log read through the share;
- the sign-in through the guest's console (SPICE or VNC on loopback) instead of noVNC.

This needs a Windows licence and more resources, about 4 GB of memory and 40 GB of disk. It has not been built.

## Observed

Observed with version 5.51 of the program and Wine 11.0 (December 2026), with the sign-in made by hand:

- **Sign-in:** the sign-in with the vendor's phone app completes in Firefox inside the container. It survived a restart and a full re-creation of both containers with the volumes kept.
- **Automatic upload** is a switch the user sets once in the program's window; it persists across restarts. `desktop-configure-app` writes it off before the first start and never switches it on.
- **The notice "Betriebssystem nicht unterstützt"** appears at every start and does not block uploads.
- **Company folders** are created in the program's window after the sign-in, with the naming scheme adviser number - client number chosen there; each company gets one folder per document type its document store offers.
- **Plain document files** are uploaded unattended: 5 to 11 seconds from the call to the connector to the file in the archive.
- **XML packages** are picked up from the folder "ohne Belegtyp" without any further folder configuration and, on a data set of the previous version of the vendor's document store, uploaded in about 10 seconds, once in 33 seconds.
- **On a data set of the new version of the document store**, the package is refused (error `DCO01301`): the file stays in the folder and the program shows an error dialog; plain files are accepted. The connector now takes a refused file it placed back out of the folder (state `removed_from_folder`), so that the program stops trying it; nobody has to remove it by hand. The conversion to the new version is made by the tax office and cannot be undone. According to the vendor's help, the XML interface is expected for the new version "voraussichtlich ab Q4/2027".
- **Archive layout:** the program moves each uploaded file to `<archive>/<adviser>-<client>-Archiv/<document type>-Archiv/<name>-<yymmdd>-<hhmmss>.<ext>`.
- **Logs:** the program writes three logs per day, `final<yyyymmdd>.log` with the results, `state<yyyymmdd>.log` and `details<yyyymmdd>.log`. The status writer copies the final and state logs of the last three days.

## Not verified

The strict signature check of the first start is verified with the real installer of version 5.51, with network access: the signature and the revocation lists verify. Without HTTP to the revocation lists it refuses, as intended.

- **Kubernetes** in a real cluster; the manifests are validated against the Kubernetes schemas only.
- **The program without capabilities and without new privileges**, as both examples start the desktop: the virtual display, the remote view and the status writer run that way, the program itself has not been run that way.
- **A second desktop** for a second person's sign-in ([Deployment](deployment.md#several-companies)).
- **Forced updates** of the program under Wine.
- **How long the sign-in lasts** without a new one; the vendor names 30 days.
- **Which network destinations the program needs** beyond HTTPS and the revocation lists over HTTP.
- **Another Wine build** than the pinned one.
- **The Windows guest** described above.
- **The vendor's terms** for running the program in a container under Wine; see [Disclaimer](disclaimer.md).

## Pictures

The pictures of the pages Desktop, Sign-in and Deployment are made by `scripts/desktop_pictures.py` (`python3 scripts/desktop_pictures.py` at the root of the repository), with `scripts/render_terminal.py` for the terminal pictures. The desktop's message is taken from its entrypoint; the outputs of compose and kubectl are examples made from the files in `deploy/compose/desktop/` and `deploy/kubernetes/desktop/`. Every step inside the vendor's program is shown as a drawn diagram with numbered marks and the labels the program shows, never as a capture of the program or of the vendor's pages.
