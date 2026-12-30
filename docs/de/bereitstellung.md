<!-- translated from docs/en/deployment.md sha256 b39e61fc50c8f16bf46edfbb53ae57988059aecf73b05742804f19a21453d3d1 -->
# Bereitstellung

[English](../en/deployment.md)

Jedes System liefert Dateien über die schlichte HTTP-Schnittstelle von Kanzleibote Connector ein ([Connector](connector.md)), und der Connector liefert sie in einem von zwei Modi an den Belegspeicher des Herstellers, die sich unabhängig voneinander einschalten lassen:

- **Ordner-Modus:** Der Connector legt Belege in einen Ordner, den die eigene Installation des Upload-Programms des Nutzers im Desktop daneben überwacht. Er braucht den Desktop und die persönliche Anmeldung einer Person.
- **Mail-Modus:** Der Connector schickt jeden Beleg selbst per Mail an die Upload-Adresse des Belegspeichers für sein Unternehmen und seine Art. Er braucht keinen Desktop und keine Anmeldung, schickt aber nur Belege, ohne Beleg-IDs, daher sind die Buchungen bei der Kanzlei nicht mit ihren Bildern verknüpft.

Keiner der beiden Modi ist eine Schnittstelle der Online-Dienste des Herstellers oder zu ihnen, und jedes Unternehmen betreibt den Connector für sich selbst, nicht als Dienst für andere. `deploy/` enthält beide Formen, jeweils als Compose-Datei für eine Maschine und als Kubernetes-Beispiel mit einem Pod. Sie sind ein Ausgangspunkt zum Lesen und Anpassen, keine fertige Installation. Was der Desktop ist und was nicht, und alles über ihn, steht auf der Seite [Desktop](desktop.md).

## Welche Form passt

| | Desktop-Form (`deploy/compose/desktop/`, `deploy/kubernetes/desktop/`) | Mail-Form (`deploy/compose/mail/`, `deploy/kubernetes/mail/`) |
|---|---|---|
| Container | Desktop und Connector, mit geteiltem Prozess-Namespace | nur der Connector |
| Modi | Ordner-Modus; der Mail-Modus lässt sich zusätzlich einschalten | Mail-Modus |
| Architektur | nur amd64 | amd64 oder arm64 |
| Anmeldung | die persönliche Anmeldung einer Person, von Hand, etwa alle 30 Tage | keine; ein SMTP-Konto und die Upload-Adressen |
| Beleg-IDs, Buchungen mit Bildern verknüpft | über das XML-Paket (die Art package), nur für Unternehmen, deren Belegspeicher auf der vorigen Version ist, aufgeführt in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` ([Desktop](desktop.md#beobachtet)) | nein; die Art package wird nie gemailt |
| Was zu schützen ist | das Wine-Volume mit der Anmeldung | das SMTP-Passwort |

Nehmen Sie die Mail-Form, wenn die Kanzlei nur die Belege braucht, oder als Anfang ohne Desktop. Nehmen Sie die Desktop-Form, wenn die Buchungen mit ihren Bildern verknüpft sein sollen oder die Uploads über das Upload-Programm laufen sollen.

## Voraussetzungen

- **Desktop-Form: nur amd64.** Das Upload-Programm ist ein Windows-x64-Programm, daher gibt es das Desktop-Image nur für amd64 (x86-64); es läuft nicht auf arm64, und Emulation wird nicht unterstützt. Der Connector wird für amd64 und arm64 gebaut, teilt aber Pod oder Maschine des Desktops, daher braucht die ganze Desktop-Form amd64. Die Mail-Form läuft auf amd64 und arm64. In einem Cluster mit arm64-Nodes wählt das Kubernetes-Beispiel mit `nodeSelector: kubernetes.io/arch: amd64` amd64-Nodes.
- Compose: Docker oder Podman mit Compose auf einer Maschine. Kubernetes: ein Cluster mit mindestens einem amd64-Node, eine Storage-Class (verschlüsselt für das Wine-Volume) und `kubectl`.
- Arbeitsspeicher, Platte, der Vertrag mit dem Hersteller und die persönliche Anmeldung wie auf der Seite [Desktop](desktop.md#voraussetzungen).

## Die Desktop-Form

### Aufbau

| | Compose (`deploy/compose/desktop/`) | Kubernetes (`deploy/kubernetes/desktop/`) |
|---|---|---|
| Desktop und Connector | zwei Dienste; der Connector teilt den PID-Namespace des Desktops (`pid: service:desktop`) | ein Pod mit beiden Containern und `shareProcessNamespace: true` |
| Wine-Präfix mit der Anmeldung | Volume `kanzleibote-wine`, nur der Desktop | PersistentVolumeClaim `kanzleibote-wine`, nur der Desktop |
| Dokumente (`/data/docs`) | Volume `kanzleibote-documents`, beide | PersistentVolumeClaim `kanzleibote-documents`, beide |
| Status (`/data/status`, `/watch/status`) | Volume `kanzleibote-status`, für den Connector nur lesbar | `emptyDir`, für den Connector nur lesbar |
| Die Aufzeichnungen des Connectors (`/data/records`) | Volume `kanzleibote-records`, nur der Connector | PersistentVolumeClaim `kanzleibote-records`, nur der Connector |
| Fernansicht, Port 6080 | nur Loopback des Hosts | nicht veröffentlicht; `kubectl port-forward` |
| Connector, Port 8090 | nur Loopback des Hosts | Service `kanzleibote-connector`, Typ ClusterIP |
| Geheimnisse | `.env` neben der Compose-Datei, nie eingecheckt | ein Secret, das Sie anlegen; nur über seinen Namen referenziert |

Der Connector bindet das Wine-Präfix nie ein. Er läuft nur lesend, ohne Capabilities, ohne neue Rechte und unter seiner eigenen Benutzer-ID 1001 in der Gruppe 1000 des Desktops, mit einem temporären `/tmp`. Der Desktop läuft als uid und gid 1000, ebenfalls ohne Capabilities und ohne neue Rechte. Der Desktop braucht im Leerlauf etwa 350 bis 470 MB Arbeitsspeicher, der Connector etwa 40 MB; die Grenzen sind 3 GiB und 256 MiB.

### Compose auf einer Maschine

```sh
cd deploy/compose/desktop
cp .env.example .env    # DESKTOP_VIEW_PASSWORD und KANZLEIBOTE_API_TOKEN ausfüllen
docker compose up -d    # baut den Desktop aus desktop/ und den Connector aus connector/
docker compose logs desktop
```

![docker compose ps nach dem Start](../bilder/compose-ps.svg)

`.env.example` nennt jede Variable mit leerem Wert. Ohne `DESKTOP_ACCEPT_VENDOR_TERMS=yes` lädt der Desktop nichts herunter und wartet; der Connector läuft trotzdem und meldet den Stand. Mit dem Schalter nehmen Sie die Bedingungen des Herstellers und von Microsoft an ([Desktop](desktop.md#erster-start-und-der-annahmeschalter)). Dann melden Sie sich an, wie die Seite [Anmeldung](anmeldung.md) es beschreibt, über einen SSH-Tunnel zu Port 6080.

Sobald der Unternehmensordner im Programm angelegt ist, das Unternehmen in `KANZLEIBOTE_COMPANIES_ALLOWED` eintragen und den Connector neu starten ([Erlaubte Unternehmen](#erlaubte-unternehmen)).

Der Connector lauscht auf `127.0.0.1:8090` des Hosts. Ein System auf einer anderen Maschine erreicht ihn über einen Tunnel oder einen Reverse Proxy mit TLS davor; jeder Aufruf trägt `KANZLEIBOTE_API_TOKEN`.

### Kubernetes

**Das Beispiel ist für genau eine Replik gedacht.** Skalieren Sie das Deployment nie hoch und betreiben Sie nie eine zweite Kopie davon für dasselbe Unternehmen: Zwei Instanzen würden dieselben Dateien zweimal hochladen und sich die Anmeldung einer Person teilen und sie dabei zerstören. `strategy: Recreate` hält den alten Pod an, bevor ein neuer startet.

**Der PersistentVolumeClaim `kanzleibote-wine` enthält die Anmeldung des Nutzers.** Legen Sie ihn auf eine verschlüsselte Storage-Class (`storageClassName` in `persistentvolumeclaim-wine.yaml` setzen), halten Sie ihn aus geteilten Sicherungen und Snapshots heraus, und beschränken Sie, wer ihn lesen darf: RBAC auf dem Namespace und Zugang zu den Nodes. Ein Namespace je Unternehmen hält die Anmeldungen auseinander.

1. Beide Images bauen und in eine Registry schieben, aus der der Cluster ziehen kann; noch ist kein Image veröffentlicht. Registry und Version unter `images` in `deploy/kubernetes/desktop/kustomization.yaml` eintragen.
2. Das Secret mit Ihren eigenen Werten anlegen, zum Beispiel:

   ```sh
   kubectl -n <namespace> create secret generic kanzleibote \
     --from-literal=desktop-view-password='<mindestens 12 Zeichen>' \
     --from-literal=api-token='<mindestens 32 Zeichen>'
   ```

   Das Beispiel referenziert dieses Secret nur über seinen Namen (`secretKeyRef`); das Repository enthält kein Secret.
3. Das Beispiel anwenden: `kubectl -n <namespace> apply -k deploy/kubernetes/desktop`

   ![Pod, Claims und Service des Beispiels](../bilder/kubernetes-get.svg)
4. Wenn Sie entschieden haben, die Bedingungen des Herstellers und von Microsoft anzunehmen, `DESKTOP_ACCEPT_VENDOR_TERMS` in `deployment.yaml` auf `"yes"` setzen und erneut anwenden.
5. Die Fernansicht auf Ihrem eigenen Rechner öffnen und sich anmelden ([Anmeldung](anmeldung.md)):

   ```sh
   kubectl -n <namespace> port-forward deployment/kanzleibote 6080:6080
   ```

   ![kubectl port-forward zur Fernansicht](../bilder/kubernetes-port-forward.svg)

   dann <http://127.0.0.1:6080/vnc.html>. Die Fernansicht hat absichtlich keinen Service und kein Ingress.
6. Wenn der Unternehmensordner im Programm eingerichtet ist, das Unternehmen in `KANZLEIBOTE_COMPANIES_ALLOWED` in `deployment.yaml` eintragen und erneut anwenden ([Erlaubte Unternehmen](#erlaubte-unternehmen)).

Systeme im Cluster erreichen den Connector unter `http://kanzleibote-connector.<namespace>.svc:8090`. Das Status-Volume ist ein `emptyDir`: Der Desktop schreibt es bei jedem Start und alle 30 Sekunden, es lebt so lange wie der Pod, und nichts darin muss den Pod überdauern, daher braucht es keinen eigenen Speicher. `/dev/shm` des Desktops ist ein `emptyDir` im Arbeitsspeicher mit 512 MiB, wie bei Compose.

Der Pod läuft als uid und gid 1000 mit `fsGroup: 1000`, der Connector als uid 1001 in der Gruppe 1000, und `fsGroupChangePolicy: OnRootMismatch`, damit die Volumes beschreibbar werden, ohne bei jedem Start die Gruppenrechte jeder Datei zu öffnen. Das Wine-Präfix liegt im Unterordner `prefix` des Volumes, den der Desktop mit dem Modus `700` anlegt. Beide Container laufen ohne Capabilities und ohne Rechteausweitung; der Connector zusätzlich mit nur lesbarem Wurzeldateisystem. Der Connector hat Liveness- und Readiness-Proben; der Desktop hat keine, weil seine Fernansicht nicht läuft, solange er auf den Annahmeschalter wartet.

`networkpolicy.yaml` ist ein Beispiel für Cluster, deren Netzwerk-Plugin NetworkPolicies durchsetzt: Es lässt nur den Port des Connectors herein, von Pods mit dem Label `kanzleibote-client: "true"`, und lässt DNS, HTTPS und, für die Sperrlisten der Zertifizierungsstellen, die die Signaturprüfung des ersten Starts braucht, HTTP (Port 80) zu öffentlichen Adressen hinaus, IPv4 und IPv6. Versehen Sie die Pods des Systems, das Dateien einliefert, mit dem Label. Die Fernansicht lauscht auf dem Loopback des Pods (`DESKTOP_VIEW_ADDRESS=127.0.0.1`), daher erreichen andere Pods sie auch ohne die Policy nicht, und ihr Passwort kommt als Datei aus dem Secret (`DESKTOP_VIEW_PASSWORD_FILE`). Der Pod hat 60 Sekunden zum Anhalten (`terminationGracePeriodSeconds`), damit Wine die gespeicherte Anmeldung schreibt.

Die Manifeste werden in der CI gegen die Kubernetes-Schemata geprüft (`kubectl kustomize` und `kubeconform`). Das Beispiel ist in keinem Cluster gelaufen.

## Die Mail-Form

Der Connector allein, mit `KANZLEIBOTE_MODES_MAIL_ENABLED=true` und ausgeschaltetem Ordner-Modus: kein Desktop, kein Status-Volume, kein geteilter Prozess-Namespace und kein Node-Selektor, da der Connector auf amd64 und arm64 läuft. Seine Einstellungen:

| Einstellung | Was sie ist |
|---|---|
| `KANZLEIBOTE_MODES_MAIL_SMTP_HOST`, `KANZLEIBOTE_MODES_MAIL_SMTP_PORT` | der Mailserver, über den der Connector sendet (als Vorgabe Port 587) |
| `KANZLEIBOTE_MODES_MAIL_SMTP_TLS` | `starttls` (Vorgabe), `implicit` oder `none`, das zusätzlich `KANZLEIBOTE_MODES_MAIL_SMTP_ALLOW_PLAIN=true` braucht |
| `KANZLEIBOTE_MODES_MAIL_SMTP_USERNAME` | das Konto auf dem Server |
| `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD` oder `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE` | sein Passwort, nie beides: bei Compose aus `.env`, bei Kubernetes als Datei aus dem Secret |
| `KANZLEIBOTE_MODES_MAIL_SMTP_FROM` | die Absenderadresse, eine Adresse des Unternehmens, die der Belegspeicher annimmt |
| `KANZLEIBOTE_COMPANIES_ALLOWED` | die Unternehmen, für die der Connector mailt; jedes Unternehmen der Konfigurationsdatei muss darin stehen |
| `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES` | wie weit ein ZIP, das entpackt wird, sich insgesamt ausdehnen darf, in jedem Modus (Vorgabe `200MB`) |
| `kanzleibote.modes.mail.companies."[Berater-Mandant]".kinds` | je Unternehmen und Belegart die Upload-Adresse, die der Belegspeicher dafür zeigt, in `/config/application.yaml`, gelesen mit `SPRING_CONFIG_ADDITIONAL_LOCATION=file:/config/` |

Der Connector hält seine Aufzeichnungen und seinen Mail-Ausgang in `KANZLEIBOTE_RECORDS` (`/data/records`), auf einem eigenen Volume, das nur der Benutzer des Connectors lesen kann. Das ist das Volume, auf das es in der Mail-Form ankommt; der Mail-Modus allein legt keine Datei in einen Ordner, daher hat die Mail-Form kein Dokumenten-Volume. Grenzen, Wiederholungen und alles, was der Connector mit jedem Beleg tut, stehen auf der Seite [Connector](connector.md).

**Compose:**

```sh
cd deploy/compose/mail
cp .env.example .env                          # Token, SMTP-Einstellungen, Absender
cp kanzleibote.example.yaml kanzleibote.yaml  # Unternehmen, Belegarten und Upload-Adressen
docker compose up -d
```

Das Volume `kanzleibote-mail-records` hält Aufzeichnungen und Mail-Ausgang des Connectors; Port 8090 wird nur auf dem Loopback des Hosts veröffentlicht.

**Kubernetes:** das Secret `kanzleibote-mail` mit den Schlüsseln `api-token` und `smtp-password` anlegen (`kubectl create secret generic … --from-literal`, wie in `kustomization.yaml`); das Passwort erreicht den Connector als Datei (`KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE`). Die Upload-Adressen in `configmap.yaml` und die erlaubten Unternehmen, SMTP-Host, Benutzer und Absender in `deployment.yaml` eintragen, dann `kubectl -n <namespace> apply -k deploy/kubernetes/mail`. Eine Replik mit `strategy: Recreate`, wie in der Desktop-Form: Zwei Instanzen würden jeden Beleg zweimal schicken. Die Beispiel-NetworkPolicy lässt DNS und SMTP-Einlieferung (587, 465) zu öffentlichen Adressen hinaus, IPv4 und IPv6.

## Mehrere Unternehmen

Ein Desktop hält die Anmeldung einer Person. Nach der Anmeldung listet das Upload-Programm die Unternehmen, die diese Person betreuen darf, und dieser eine Desktop bedient sie alle; jedes wird im Connector erlaubt ([Erlaubte Unternehmen](#erlaubte-unternehmen)).

Unternehmen, die die Anmeldung einer anderen Person brauchen, brauchen einen zweiten Desktop mit eigenen Wine-, Dokumenten- und Status-Volumes, den derselbe Connector als zweiten Ordner-Standort anspricht, eingetragen unter `kanzleibote.modes.folder.sites` in `/config/application.yaml` ([Connector](connector.md)). Der erste Desktop bleibt der Standard-Standort mit den Einstellungen `KANZLEIBOTE_WATCHER_*`. Zwei Desktops teilen nie ein Volume. **Geprüft ist die Form mit einem Desktop; der zweite Desktop ist eine Skizze, nicht durchgängig geprüft:**

- Compose: `compose.second-desktop.yaml` und `second-site.yaml` neben der Compose-Datei des Desktops, gestartet mit `docker compose -f compose.yaml -f compose.second-desktop.yaml up -d`; seine Fernansicht liegt auf `127.0.0.1:6081`, sein Passwort ist `DESKTOP_SECOND_VIEW_PASSWORD`.
- Kubernetes: `deploy/kubernetes/two-desktops`, die Desktop-Form mit einem zweiten Desktop in einem eigenen Pod, dem Standort in der ConfigMap `kanzleibote-sites`, einer NetworkPolicy, die nichts herein- und nur DNS, HTTPS und HTTP für die Sperrlisten hinauslässt, und dem Schlüssel `desktop-2-view-password` im Secret `kanzleibote`. Weil der Connector Dokumente und Status des zweiten Desktops einbindet, müssen bei ReadWriteOnce-Speicher beide Pods auf einem Node laufen (dafür sorgt eine Pod-Affinität).

Der zweite Desktop teilt den Prozess-Namespace des ersten nicht: Beide laufen unter derselben Benutzer-ID, und in einem Namespace könnte jeder die Anmeldung des anderen lesen. Der zweite Standort hat daher keine Einstellung `proc`: Der Connector sieht nicht, ob das zweite Programm läuft, und hat nur den Status des zweiten Desktops.

## Erlaubte Unternehmen

Der Connector bedient nur die Unternehmen des Upload-Programms, die `KANZLEIBOTE_COMPANIES_ALLOWED` nennt, als Berater- und Mandantennummer mit Bindestrich, mehrere durch Kommas getrennt, zum Beispiel `29098-55003`. Leer, wie in beiden Beispielen, heißt: keines. Der Ordner des Unternehmens im Programm muss nach dem Schema Beraternummer - Mandantennummer benannt sein ([Anmeldung](anmeldung.md#den-unternehmensordner-einrichten-nur-beim-ersten-mal)). Bei Compose kommt der Wert aus `.env`; bei Kubernetes ist er ein einfacher Wert in `deployment.yaml`, den stattdessen eine ConfigMap liefern kann. `GET /v1/companies` am Connector zeigt, welche Unternehmen er gefunden hat und bedient ([Connector](connector.md)).

## Zeitzone

Das Programm schreibt die Zeiten in sein Protokoll ohne Versatz, in der Zeitzone des Desktops, und der Connector liest sie in der Zone von `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. Mit eingeschaltetem Ordner-Modus ist `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` Pflicht, und jeder weitere Ordner-Standort braucht seine `log-time-zone`; ohne sie startet der Connector nicht. Beide Beispiele setzen deshalb eine Zone dreimal: `TZ` des Desktops, `TZ` des Connectors und `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`; der zweite Standort der Skizze setzt `log-time-zone`. Bei Compose setzt `KANZLEIBOTE_TIME_ZONE` in `.env` alle drei (leer: `Europe/Berlin`); bei Kubernetes die drei Werte in `deployment.yaml` gemeinsam ändern.

## Aktualisierungen

- Die Images neu bauen ([Desktop](desktop.md#aktualisierungen) für Wine, das Programm und die Laufzeiten) und die Container neu anlegen: `docker compose up -d --build`, oder die neuen Images schieben, ihre Version unter `images` in `kustomization.yaml` ändern und erneut anwenden. `strategy: Recreate` hält den alten Pod zuerst an.
- Die Volumes bleiben, und mit ihnen das installierte Programm, seine Anmeldung und die Aufzeichnungen des Connectors.

## Fehlersuche

| Was Sie sehen | Warum | Was zu tun ist |
|---|---|---|
| Der Pod bleibt `Pending` mit „didn't match Pod's node affinity/selector" | kein amd64-Node für die Desktop-Form | einen amd64-Node hinzufügen oder die Mail-Form nehmen |
| `exec format error` im Protokoll des Desktops | das Image läuft auf einer arm64-Maschine | auf amd64 betreiben |
| Der Pod bleibt `Pending` wegen seiner Claims | keine Storage-Class, oder keine gesetzt | `storageClassName` in den Claims setzen |
| `CreateContainerConfigError` | das Secret `kanzleibote` oder einer seiner Schlüssel fehlt | es wie in Schritt 2 anlegen |
| Der Connector bedient kein Unternehmen | `KANZLEIBOTE_COMPANIES_ALLOWED` ist leer, oder der Ordner ist nicht nach Berater-Mandant benannt | das Unternehmen eintragen und den Ordnernamen prüfen ([Erlaubte Unternehmen](#erlaubte-unternehmen)) |
| Uploads werden den falschen Dateien zugeordnet | die Zeitzonen weichen ab | eine Zone für beide Container setzen ([Zeitzone](#zeitzone)) |

Alles zum Desktop selbst steht unter [Fehlersuche](desktop.md#fehlersuche) auf der Seite Desktop.

## Sicherheit

- **Das Wine-Volume enthält die Anmeldung** ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)). Verschlüsselter Speicher, keine geteilten Sicherungen, Zugang nur für die Personen, die die Anmeldung nutzen dürfen.
- Der Connector teilt den Prozess-Namespace des Desktops, aber nicht seine Benutzer-ID: Er sieht Namen und Befehlszeilen der Prozesse des Desktops, nicht ihre Dateien oder ihre Umgebung ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)). Halten Sie die Benutzer-ID des Connectors verschieden von der des Desktops.
- Die Fernansicht und der Connector werden nie auf einer öffentlichen Adresse veröffentlicht.
- Die Anmeldung einer Person je Desktop; die Anmeldung einer zweiten Person bekommt einen zweiten Desktop mit eigenen Volumes ([Mehrere Unternehmen](#mehrere-unternehmen)).
- In der Mail-Form ist das SMTP-Passwort das Geheimnis, das zu schützen ist: in `.env` oder in einem Secret, nie im Repository.

In einem Pod ist die Fernansicht auf `127.0.0.1` vom Connector-Container über das geteilte Loopback erreichbar, geschützt nur durch ihr Passwort, ohne Grenze für Versuche. Wählen Sie ein langes Passwort und halten Sie den Port der Fernansicht geschlossen, außer während der Anmeldung; oder betreiben Sie den Desktop in einem eigenen Pod, mit den Dokumenten auf einem Volume, das beide Pods einbinden, was ReadWriteMany-Speicher braucht oder ReadWriteOnce mit beiden Pods auf einem Node. Beobachtet an einer angemeldeten, ruhenden Installation der Version 5.51: Das Programm selbst lauscht auf keinem Port; während der Anmeldung öffnet es kurz einen Port auf localhost für die Weiterleitung.

## Nicht geprüft

Die Desktop-Form mit Compose ist mit dem Programm gelaufen: Anmeldung, unbeaufsichtigte Uploads, Neustarts und Neuanlegen der Container ([Desktop](desktop.md#beobachtet)). Nicht geprüft: die Kubernetes-Beispiele in einem echten Cluster, das Programm ohne Capabilities und ohne neue Rechte, wie beide Beispiele es jetzt starten, der zweite Desktop, die Mail-Form gegen einen echten Mailserver und erzwungene Updates des Programms.
