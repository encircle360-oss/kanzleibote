<!-- translated from docs/en/without-containers.md sha256 5cb57869a9c109553a24db6999ec10c9e30874b7e26f86516ee4758bb846dee6 -->
# Den Connector ohne Container betreiben

[English](../en/without-containers.md)

Der Kanzleibote Connector wird auch als Dateien gebaut, die ohne Container laufen: das ausführbare Jar für jedes System mit Java 25 und das native Programm für Linux auf `amd64` und `arm64`. Es ist derselbe Dienst mit derselben Konfiguration, demselben Port, denselben Endpunkten, derselben Health-Ausgabe und demselben Log wie im [Image](connector.md). Das native Programm ist genau die Datei `/kanzleibote-connector` aus dem Image desselben Laufs, kein zweiter Build.

Das Image wird für beide Architekturen gebaut, `linux/amd64` und `linux/arm64`, jede auf einem Runner ihrer eigenen Plattform. Kanzleibote hat noch kein Release: Der CI-Workflow `connector.yml` baut die Dateien, benennt sie nach der Version, schreibt `SHA256SUMS` und behält sie als Artefakte des Laufs. Nichts wird veröffentlicht, und es wird kein Multi-Plattform-Image-Index angelegt.

## Welche Datei für wen

| | Ausführbares Jar | Natives Programm |
|---|---|---|
| Datei | `kanzleibote-connector-X.Y.Z.jar` | `kanzleibote-connector-X.Y.Z-linux-amd64`, `kanzleibote-connector-X.Y.Z-linux-arm64` |
| läuft auf | jedem System, auf dem Java 25 läuft | Linux auf `amd64` oder `arm64` mit glibc |
| braucht | eine Java-25-Laufzeit | glibc **2.34** oder neuer, sonst nichts |
| von der CI geprüft | auf Linux `amd64` mit der Java-25-Laufzeit, mit dem Smoke-Test | auf einem Runner seiner eigenen Plattform mit dem Smoke-Test; außerdem, dass es keine Bibliothek außer glibc und keine neuere glibc als oben angegeben braucht |

Wer einen Container betreiben kann, nimmt das Image: Der Connector teilt dann genau das Dokumenten-Volume, das Status-Volume und den PID-Namensraum des Desktops und sonst nichts vom Host.

## Voraussetzungen

- **Jar:** eine Java-25-Laufzeit (`java -version` meldet 25); ein JDK ist nicht nötig.
- **Natives Programm:** Linux auf `amd64` (x86-64) oder `arm64` (aarch64) mit glibc **2.34** oder neuer; `ldd --version` meldet die Version. Alles außer glibc ist in das Programm gelinkt. Systeme mit musl statt glibc, etwa Alpine, gehen nicht. macOS und Windows gehen nicht; dort das Jar nehmen.
- **Beide:** der Dokumentenordner des Desktops auf demselben Dateisystem wie der eigene Ordner `.kanzleibote/` des Connectors darunter, beschreibbar für den Benutzer des Connectors, und dieser Benutzer in der Gruppe des Desktop-Benutzers, damit das Upload-Programm lesen, verschieben und löschen kann, was der Connector ablegt ([Sicherheit](connector.md#sicherheit)). Ein beschreibbares Verzeichnis für temporäre Dateien (`/tmp`): Der eingebettete Tomcat legt dort sein Arbeitsverzeichnis an.

## Auf dem Host

Ohne Container gibt es keinen eigenen Netzwerk-Namensraum. Der Connector lauscht weiter auf `127.0.0.1:8090`, aber das ist jetzt die Loopback-Adresse des Hosts: Jeder Prozess des Hosts kann ihn erreichen, und nur das Token hält ihn draußen. Den Connector ohne Container nur auf einem Host betreiben, auf dem keine fremden Benutzer und Dienste laufen.

Die Health-Komponente `watcher` sucht den Prozess des Upload-Programms in `/proc`. Auf dem Host sieht sie die Prozesse des Desktop-Containers, solange `/proc` die Prozesse anderer Benutzer zeigt; mit `hidepid` oder `ProtectProc=invisible` sieht sie sie nicht, und die Komponente zeigt das Programm als nicht laufend. Das Ablegen von Dateien und das Lesen des Ergebnisprotokolls hängen nicht davon ab.

## Konfiguration

Der Connector liest dieselben Umgebungsvariablen wie im Image ([Konfiguration](connector.md#konfiguration)). Die Pfade sind Pfade auf dem Host: `KANZLEIBOTE_ROOT` ist der Ordner, den der Desktop als Dokumenten-Volume einbindet, `KANZLEIBOTE_WATCHER_STATUS` und `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` der Statusordner des Desktops und sein `log/`. Das Token steht in einer Datei, die nur der Benutzer des Connectors lesen kann, benannt über `KANZLEIBOTE_API_TOKEN_FILE`.

## Als systemd-Dienst

Ein eigener Systembenutzer `kanzleibote` in der Gruppe des Desktop-Benutzers, das Programm unter `/opt/kanzleibote-connector`, die Konfiguration in `/etc/kanzleibote-connector`. Die Beispiele nehmen die Dokumente des Desktops unter `/srv/kanzleibote/docs` und seinen Status unter `/srv/kanzleibote/status` an, beide in der Gruppe `kanzleibote-desktop`:

```bash
sudo useradd --system --gid kanzleibote-desktop --no-create-home --home-dir / --shell /usr/sbin/nologin kanzleibote
sudo install -d -m 0755 /opt/kanzleibote-connector
sudo install -m 0755 kanzleibote-connector-X.Y.Z-linux-amd64 /opt/kanzleibote-connector/kanzleibote-connector
# oder das Jar: sudo install -m 0644 kanzleibote-connector-X.Y.Z.jar /opt/kanzleibote-connector/kanzleibote-connector.jar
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

Die Unit `/etc/systemd/system/kanzleibote-connector.service`; für das Jar mit der zweiten `ExecStart`-Zeile statt der ersten:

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
# stattdessen das Jar, mit dem Pfad des java von Java 25:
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

Was die Unit erlaubt, und warum:

| Der Connector braucht | so in der Unit |
|---|---|
| in den Dokumentenordner schreiben | `ReadWritePaths=` nur für diesen Ordner; mit `ProtectSystem=strict` ist der Rest des Dateisystems schreibgeschützt |
| der Gruppe des Desktop-Benutzers geben, was er anlegt | `Group=` die Gruppe des Desktop-Benutzers; der Connector setzt 0660 und 2770 selbst, darum setzt die Unit keine `UMask=` und kein `RestrictSUIDSGID=`, das das setgid-Bit seiner Ordner verweigern würde |
| den Prozess des Upload-Programms sehen | kein `ProtectProc=invisible`, das ihn verbergen würde |
| ein beschreibbares `/tmp` für den eingebetteten Tomcat | `PrivateTmp=yes` |
| auf `127.0.0.1:8090` lauschen | `RestrictAddressFamilies` erlaubt IPv4 und IPv6; ein Port ab 1024 braucht keine Capability |
| keine Rechte über die des Benutzers hinaus | `NoNewPrivileges=yes`, `CapabilityBoundingSet=`, `SystemCallFilter=@system-service` |

`Restart=on-failure` startet den Connector nach einem Absturz neu. Ein Start ohne Token endet mit einer Meldung, die die Variablen nennt; die Unit versucht es dann alle 30 s erneut, und das Journal zeigt die Meldung jedes Mal.

## Aktualisierungen

Die neue Datei an die Stelle der alten legen und den Dienst neu starten:

```bash
sudo install -m 0755 kanzleibote-connector-X.Y.Z-linux-amd64 /opt/kanzleibote-connector/kanzleibote-connector
sudo systemctl restart kanzleibote-connector
```

Die Datensätze des Connectors in `KANZLEIBOTE_RECORDS` bleiben; siehe [Neustart und Aktualisierung](connector.md#neustart-und-aktualisierung).

## Was geprüft ist und was nicht

Geprüft in der CI, in jedem Pull Request, der den Connector, seinen Build oder diese Seite berührt:

- das native Programm für `linux/amd64` auf `ubuntu-latest` und für `linux/arm64` auf `ubuntu-26.04-arm`, jedes auf einem Runner seiner eigenen Plattform, direkt mit dem Smoke-Test gestartet; das Jar mit der Java-25-Laufzeit auf `ubuntu-latest`;
- dass das native Programm dieselbe Datei ist wie `/kanzleibote-connector` im geprüften Image (SHA-256), und dass es keine Bibliothek außer glibc und keine neuere glibc als oben angegeben braucht.

**Nicht geprüft:** die systemd-Unit oben (die CI startet das Programm direkt, nicht als Dienst), das Jar auf macOS, Windows und `arm64` und das native Programm mit einer älteren glibc als der des Runners.
