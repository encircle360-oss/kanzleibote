# Desktop

[Deutsch](../de/desktop.md)

The desktop in `desktop/` is the container in which a company runs the vendor's free Windows upload program, DATEV Belegtransfer, under Wine. It has a virtual display, a remote view in the browser for the person who signs in, and Firefox for the vendor's browser sign-in. Next to it runs Kanzleibote Connector, which hands documents to a folder that the user's own copy of the upload program watches. Desktop and connector stand on their own: any system hands files in over the connector's plain HTTP interface ([Connector](connector.md)), and each target there is mapped to a folder of one company (client) in the upload program. Neither is an interface of or to the vendor's online services. Each user runs them for their own company with their own personal sign-in, not as a service for others.

How both are started together is on the page [Deployment](deployment.md); the sign-in itself, step by step, on the page [Sign-in](sign-in.md).

The upload program is not supported by its vendor under Wine or Linux, and the vendor may change it at any time in a way that stops the desktop from working. Check at the tax office that every hand-over arrived before relying on it.

## Security: whoever can read the Wine volume can use the sign-in

**After the sign-in, the program keeps its tokens, including the refresh token, through the Windows credential store. Wine stores them in `user.reg` inside the Wine prefix on the volume `kanzleibote-wine`, protected only by a key that is the same in every Wine installation. Anyone who can read that volume, a snapshot or a backup of it can use the sign-in until it expires or is revoked.** Treat the volume like a password:

- The Wine prefix is mode `700` and its registry files mode `600`, owned by the desktop's user (uid 1000); the desktop sets this at every start.
- Keep the volume on encrypted storage, keep it out of shared or unencrypted backups, and keep access to the host (root, the `docker` group) or to the namespace and its nodes to the people who may use the sign-in.
- The connector never mounts the Wine volume. The desktop writes what the connector may know into a separate volume, `kanzleibote-status`: the setup state, the number and write time of the credential entries (never their values), and copies of the program's newest log files.
- The connector shares the desktop's process namespace, so that it can see whether the program runs, but it runs under its own user id (uid 1001) in the desktop's group (gid 1000). It can therefore not open the files or the environment of the desktop's processes through `/proc/<pid>/`. What the shared namespace still shows it is what any process list shows: the process ids, user ids, names and command lines of the desktop's processes. The command lines hold no secret; the remote view's password is passed in the environment only.
- The connector reaches the documents and the status through the group: the desktop keeps the folders of the documents volume group-writable with the setgid bit (mode `2770`, no sticky bit, so that the program may move and delete the files the connector placed), and writes the status files and the copied logs readable for the group only (`0640`, folders `2750`).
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

The image is about 4.8 GB. Wine is pinned to the build the desktop was run with, `WINE_VERSION=11.0.0.0~trixie-1` (packages `winehq-stable`, `wine-stable`, `wine-stable-amd64`, `wine-stable-i386`). To move it, list the versions and build with another one:

```sh
docker run --rm --entrypoint bash kanzleibote-desktop:local -c 'apt-get update -qq 2>/dev/null; apt-cache madison winehq-stable'
docker build --build-arg WINE_VERSION=<version> -f desktop/Containerfile -t kanzleibote-desktop:local desktop
```

The first command runs as the unprivileged user and may not be able to update the package lists; then run it with `--user 0`. After a move, repeat the first start against a fresh Wine volume and look at the program's windows before relying on the new build.

## First start and the acceptance switch

Without `DESKTOP_ACCEPT_VENDOR_TERMS=yes`, the desktop downloads nothing. It prints what is missing, where it would download it from and which terms apply, writes `{"state": "not-accepted"}` to `setup.json` in the status volume, and waits; its status writer keeps running, so that the connector can report the state.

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
| `DirListWinProps.json` | automatic upload on sign-in off, window maximised, the program's news dialog of version 5.51 marked as read | everything else |
| `repo.json` | nothing | the client folders and their document-type subfolders, created in the program after the sign-in |

`D:` is the documents volume (`/data/docs`). Environment: `APP_AFTER_UPLOAD` = `archive` (default) | `delete` | `delete-after-days`, `APP_DELETE_DAYS` (14), `APP_AUTO_UPLOAD` (`off`). The program rewrites these files while it runs; to change them later, stop it first (`supervisorctl -c /etc/desktop/supervisord.conf stop app` in the container), run `desktop-configure-app`, then start `app` again.

## The remote view

noVNC on port 6080, behind HTTP basic authentication: user `desktop` (or `DESKTOP_VIEW_USER`) and `DESKTOP_VIEW_PASSWORD`, at least 12 characters, compared in constant time and never on a command line. x11vnc itself listens inside the container only. The compose file publishes port 6080 on the host's loopback only; the Kubernetes example publishes it not at all ([Deployment](deployment.md)). Reach it through an SSH tunnel or `kubectl port-forward`, never through a public address.

## What survives a restart

- **Wine volume** (`/data/wine`): the prefix with the runtimes, the program, its settings and logs, and its stored sign-in. A restart installs nothing again.
- **Documents volume** (`/data/docs`): the watched folders, the archive and the connector's records.
- **Status volume** (`/data/status`): rewritten by the desktop at every start and every 30 seconds; nothing in it needs to be kept.
- Not kept: Firefox's profile, which is not needed after the sign-in, and the container's `/tmp`.

The program uploads only while it runs; supervisord starts it again when it exits. It looks for new versions at every start.

## Status for the connector

The desktop writes into the status volume, readable for the connector:

| File | Content |
|---|---|
| `setup.json` | the state of the first-start setup: `not-accepted`, `installing`, `installed` or `failed`, with a message |
| `session.json` | `credentialEntries` and `credentialWrittenAt` of the program's stored sign-in, never a value, and `updatedAt` |
| `log/` | copies of the program's five newest log files, from which the connector tells whether a file was uploaded or refused |

## Known faults under Wine

- **WPF needs fonts in `C:\windows\Fonts`.** In a fresh prefix that folder is empty, and the program dies at its first window (`FontFamily.get_FirstFontFamily`). `setup-fonts.sh` copies Wine's Tahoma and Debian's Liberation and DejaVu fonts there and registers them.
- The program shows the message "Betriebssystem nicht unterstützt" at every start, with Wine set to Windows 10 and to Windows 11. It can be dismissed.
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

Observed with version 5.51 of the program and Wine 11.0 (December 2026):

- the sign-in with the vendor's phone app completes in Firefox inside the container;
- plain document files and, on a data set of the previous version of the vendor's document store, the XML package are uploaded unattended within seconds once the program is signed in and its automatic upload is on;
- the sign-in survives restarts of the program and of the containers, and the re-creation of the containers;
- on a data set of the new version of the vendor's document store, the XML package is refused (error `DCO01301`), while plain files are uploaded.

## Not verified

- **Forced updates** of the program under Wine.
- **How long the sign-in lasts** without a new one; the vendor names 30 days.
- **The Kubernetes example** has not been run in a cluster; its manifests are validated against the Kubernetes schemas only.
- **The program without capabilities and without new privileges**, as both examples now start the desktop: the virtual display, the remote view and the status writer run that way, the program itself has not been run that way.
- **Which network destinations the program needs** beyond HTTPS.
- **Another Wine build** than the pinned one.
- **The Windows guest** described above.
- **The vendor's terms** for running the program in a container under Wine; see [Disclaimer](disclaimer.md).
