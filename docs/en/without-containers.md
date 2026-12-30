# Running the connector without containers

[Deutsch](../de/ohne-container.md)

The Kanzleibote Connector is also built as files that run without a container: the executable jar for every system with Java 25, and the native program for Linux on `amd64` and `arm64`. It is the same service with the same configuration, port, endpoints, health output and log as in the [image](connector.md). The native program is exactly the file `/kanzleibote-connector` from the image built in the same run, not a second build.

The image is built for both architectures, `linux/amd64` and `linux/arm64`, each on a runner of its own platform. Kanzleibote has no release yet: the CI workflow `connector.yml` builds the files, names them after the version, writes `SHA256SUMS` and keeps them as artifacts of the run. Nothing is published, and no multi-platform image index is created.

## Which file for whom

| | Executable jar | Native program |
|---|---|---|
| File | `kanzleibote-connector-X.Y.Z.jar` | `kanzleibote-connector-X.Y.Z-linux-amd64`, `kanzleibote-connector-X.Y.Z-linux-arm64` |
| runs on | every system on which Java 25 runs | Linux on `amd64` or `arm64` with glibc |
| needs | a Java 25 runtime | glibc **2.34** or newer, nothing else |
| checked by CI | on Linux `amd64` with the Java 25 runtime, with the smoke test | on a runner of its own platform with the smoke test; also that it needs no library other than glibc and no newer glibc than stated above |

If you can run a container, use the image: the connector then shares exactly the documents volume, the status volume and the PID namespace of the desktop, and nothing else of the host.

## Requirements

- **Jar:** a Java 25 runtime (`java -version` reports 25); a JDK is not needed.
- **Native program:** Linux on `amd64` (x86-64) or `arm64` (aarch64) with glibc **2.34** or newer; `ldd --version` reports the version. Everything except glibc is linked into the program. Systems with musl instead of glibc, such as Alpine, do not work. macOS and Windows do not work; use the jar there.
- **Both:** the documents folder of the desktop on the same file system as the connector's own folder `.kanzleibote/` below it, writable for the connector's user, and that user in the group of the desktop user, so that the upload program can read, move and delete what the connector places ([Security](connector.md#security)). A writable directory for temporary files (`/tmp`): the embedded Tomcat creates its working directory there.

## On the host

Without a container there is no network namespace of its own. The connector still listens on `127.0.0.1:8090`, but that is now the loopback address of the host: every process of the host can reach it, and only the token keeps them out. Run the connector without a container only on a host on which no foreign users and services run.

The health component `watcher` looks for the upload program's process in `/proc`. On the host it sees the processes of the desktop container as long as `/proc` shows other users' processes; with `hidepid` or `ProtectProc=invisible` it does not, and the component shows the program as not running. Placing files and reading the result log do not depend on it.

## Configuration

The connector reads the same environment variables as in the image ([Configuration](connector.md#configuration)). The paths are paths on the host: `KANZLEIBOTE_ROOT` is the folder that the desktop mounts as its documents volume, `KANZLEIBOTE_WATCHER_STATUS` and `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` the desktop's status folder and its `log/`. The token goes in a file readable only by the connector's user, named by `KANZLEIBOTE_API_TOKEN_FILE`.

## As a systemd service

A dedicated system user `kanzleibote` in the group of the desktop user, the program under `/opt/kanzleibote-connector`, the configuration in `/etc/kanzleibote-connector`. The examples assume the desktop's documents under `/srv/kanzleibote/docs` and its status under `/srv/kanzleibote/status`, both owned by the group `kanzleibote-desktop`:

```bash
sudo useradd --system --gid kanzleibote-desktop --no-create-home --home-dir / --shell /usr/sbin/nologin kanzleibote
sudo install -d -m 0755 /opt/kanzleibote-connector
sudo install -m 0755 kanzleibote-connector-X.Y.Z-linux-amd64 /opt/kanzleibote-connector/kanzleibote-connector
# or the jar: sudo install -m 0644 kanzleibote-connector-X.Y.Z.jar /opt/kanzleibote-connector/kanzleibote-connector.jar
sudo install -d -o root -g kanzleibote-desktop -m 0750 /etc/kanzleibote-connector
sudo install -o root -g kanzleibote-desktop -m 0640 connector.env token /etc/kanzleibote-connector/
```

`/etc/kanzleibote-connector/connector.env`:

```ini
KANZLEIBOTE_API_TOKEN_FILE=/etc/kanzleibote-connector/token
KANZLEIBOTE_ROOT=/srv/kanzleibote/docs
KANZLEIBOTE_RECORDS=/var/lib/kanzleibote-connector
KANZLEIBOTE_COMPANIES_ALLOWED=1001-1,29098-55003
KANZLEIBOTE_WATCHER_STATUS=/srv/kanzleibote/status
KANZLEIBOTE_WATCHER_LOG_DIRECTORY=/srv/kanzleibote/status/log
KANZLEIBOTE_WATCHER_LOG_TIME_ZONE=Europe/Berlin
```

The unit `/etc/systemd/system/kanzleibote-connector.service`; for the jar, with the second `ExecStart` line instead of the first:

```ini
[Unit]
Description=Kanzleibote Connector
Documentation=https://github.com/encircle360-oss/kanzleibote/blob/main/docs/en/without-containers.md
Wants=network-online.target
After=network-online.target

[Service]
Type=exec
User=kanzleibote
Group=kanzleibote-desktop
EnvironmentFile=/etc/kanzleibote-connector/connector.env
ExecStart=/opt/kanzleibote-connector/kanzleibote-connector
# the jar instead, with the path of the java of Java 25:
# ExecStart=/usr/bin/java -jar /opt/kanzleibote-connector/kanzleibote-connector.jar
Restart=on-failure
RestartSec=30s
ReadWritePaths=/srv/kanzleibote/docs
StateDirectory=kanzleibote-connector
StateDirectoryMode=0700
NoNewPrivileges=yes
CapabilityBoundingSet=
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
RestrictNamespaces=yes
RestrictRealtime=yes
LockPersonality=yes
RemoveIPC=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallErrorNumber=EPERM

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now kanzleibote-connector
journalctl -u kanzleibote-connector -f
curl -s -H "Authorization: Bearer $(sudo cat /etc/kanzleibote-connector/token)" http://127.0.0.1:8090/v1
```

What the unit allows, and why:

| The connector needs | this way in the unit |
|---|---|
| to write into the documents folder | `ReadWritePaths=` for that folder only; with `ProtectSystem=strict` the rest of the file system is read-only |
| to give the group of the desktop user what it creates | `Group=` the desktop user's group; the connector sets 0660 and 2770 itself, so the unit sets no `UMask=` and no `RestrictSUIDSGID=`, which would refuse the setgid bit of its folders |
| to see the upload program's process | no `ProtectProc=invisible`, which would hide it |
| a writable `/tmp` for the embedded Tomcat | `PrivateTmp=yes` |
| to listen on `127.0.0.1:8090` | `RestrictAddressFamilies` allows IPv4 and IPv6; a port from 1024 up needs no capability |
| no permissions beyond those of the user | `NoNewPrivileges=yes`, `CapabilityBoundingSet=`, `SystemCallFilter=@system-service` |

`Restart=on-failure` restarts the connector after a crash. A start without token ends with a message that names the variables; the unit then retries every 30 s, and the journal shows the message each time.

## Updates

Put the new file in place of the old one and restart the service:

```bash
sudo install -m 0755 kanzleibote-connector-X.Y.Z-linux-amd64 /opt/kanzleibote-connector/kanzleibote-connector
sudo systemctl restart kanzleibote-connector
```

The connector's records in `KANZLEIBOTE_RECORDS` stay; see [Restart and upgrades](connector.md#restart-and-upgrades).

## What is tested and what is not

Tested in CI, in every pull request that touches the connector, its build or this page:

- the native program for `linux/amd64` on `ubuntu-latest` and for `linux/arm64` on `ubuntu-26.04-arm`, each on a runner of its own platform, started directly with the smoke test; the jar with the Java 25 runtime on `ubuntu-latest`;
- that the native program is the same file as `/kanzleibote-connector` in the tested image (SHA-256), and that it needs no library other than glibc and no newer glibc than stated above.

**Not tested:** the systemd unit above (CI starts the program directly, not as a service), the jar on macOS, Windows and `arm64`, and the native program with a glibc older than the runner's.
