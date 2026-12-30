<!-- translated from docs/en/deployment.md sha256 d2c19bbfded2320d79f280fb4edea2b391c6903fa354764c99f5d2d3c3d93fc6 -->
# Bereitstellung

[English](../en/deployment.md)

Der Desktop und Kanzleibote Connector laufen zusammen, für ein Unternehmen: Der Connector legt Belege in einen Ordner, den die eigene Installation des Upload-Programms des Unternehmens im Desktop daneben überwacht. Jedes System liefert Dateien über die schlichte HTTP-Schnittstelle des Connectors ein ([Connector](connector.md)); der Connector bedient nur die Unternehmen (Berater- und Mandantennummer) des Upload-Programms, die seine Konfiguration erlaubt. Keiner der beiden Teile ist eine Schnittstelle der Online-Dienste des Herstellers oder zu ihnen, und jedes Unternehmen betreibt sie für sich selbst, mit der persönlichen Anmeldung einer seiner Personen, nicht als Dienst für andere.

`deploy/` enthält zwei Beispiele: eine Compose-Datei für eine Maschine und ein Kubernetes-Beispiel mit einem Pod. Beide sind ein Ausgangspunkt zum Lesen und Anpassen, keine fertige Installation. Was der Desktop ist und was nicht, und alles über ihn, steht auf der Seite [Desktop](desktop.md).

## Voraussetzungen

- **Nur amd64.** Das Upload-Programm ist ein Windows-x64-Programm, daher gibt es das Desktop-Image nur für amd64 (x86-64); es läuft nicht auf arm64, und Emulation wird nicht unterstützt. Der Connector wird für amd64 und arm64 gebaut, teilt aber Pod oder Maschine des Desktops, daher braucht die ganze Installation amd64. In einem Cluster mit arm64-Nodes wählt das Kubernetes-Beispiel mit `nodeSelector: kubernetes.io/arch: amd64` amd64-Nodes.
- Compose: Docker oder Podman mit Compose auf einer Maschine. Kubernetes: ein Cluster mit mindestens einem amd64-Node, eine Storage-Class (verschlüsselt für das Wine-Volume) und `kubectl`.
- Arbeitsspeicher, Platte, der Vertrag mit dem Hersteller und die persönliche Anmeldung wie auf der Seite [Desktop](desktop.md#voraussetzungen).

## Aufbau

| | Compose (`deploy/compose/`) | Kubernetes (`deploy/kubernetes/`) |
|---|---|---|
| Desktop und Connector | zwei Dienste; der Connector teilt den PID-Namespace des Desktops (`pid: service:desktop`) | ein Pod mit beiden Containern und `shareProcessNamespace: true` |
| Wine-Präfix mit der Anmeldung | Volume `kanzleibote-wine`, nur der Desktop | PersistentVolumeClaim `kanzleibote-wine`, nur der Desktop |
| Dokumente (`/data/docs`) | Volume `kanzleibote-documents`, beide | PersistentVolumeClaim `kanzleibote-documents`, beide |
| Status (`/data/status`, `/watch/status`) | Volume `kanzleibote-status`, für den Connector nur lesbar | `emptyDir`, für den Connector nur lesbar |
| Fernansicht, Port 6080 | nur Loopback des Hosts | nicht veröffentlicht; `kubectl port-forward` |
| Connector, Port 8090 | nur Loopback des Hosts | Service `kanzleibote-connector`, Typ ClusterIP |
| Geheimnisse | `.env` neben der Compose-Datei, nie eingecheckt | ein Secret, das Sie anlegen; nur über seinen Namen referenziert |

Der Connector bindet das Wine-Präfix nie ein. Er läuft nur lesend, ohne Capabilities, ohne neue Rechte und unter seiner eigenen Benutzer-ID 1001 in der Gruppe 1000 des Desktops, mit einem temporären `/tmp`. Der Desktop läuft als uid und gid 1000, ebenfalls ohne Capabilities und ohne neue Rechte. Der Desktop braucht im Leerlauf etwa 350 bis 470 MB Arbeitsspeicher, der Connector etwa 40 MB; die Grenzen sind 3 GiB und 256 MiB.

## Compose auf einer Maschine

```sh
cd deploy/compose
cp .env.example .env    # DESKTOP_VIEW_PASSWORD und KANZLEIBOTE_API_TOKEN ausfüllen
docker compose up -d    # baut den Desktop aus desktop/ und den Connector aus connector/
docker compose logs desktop
```

![docker compose ps nach dem Start](../bilder/compose-ps.svg)

`.env.example` nennt jede Variable mit leerem Wert. Ohne `DESKTOP_ACCEPT_VENDOR_TERMS=yes` lädt der Desktop nichts herunter und wartet; der Connector läuft trotzdem und meldet den Stand. Mit dem Schalter nehmen Sie die Bedingungen des Herstellers und von Microsoft an ([Desktop](desktop.md#erster-start-und-der-annahmeschalter)). Dann melden Sie sich an, wie die Seite [Anmeldung](anmeldung.md) es beschreibt, über einen SSH-Tunnel zu Port 6080.

Sobald der Unternehmensordner im Programm angelegt ist, das Unternehmen in `KANZLEIBOTE_COMPANIES_ALLOWED` eintragen und den Connector neu starten ([Erlaubte Unternehmen](#erlaubte-unternehmen)).

Der Connector lauscht auf `127.0.0.1:8090` des Hosts. Ein System auf einer anderen Maschine erreicht ihn über einen Tunnel oder einen Reverse Proxy mit TLS davor; jeder Aufruf trägt `KANZLEIBOTE_API_TOKEN`.

## Kubernetes

**Das Beispiel ist für genau eine Replik gedacht.** Skalieren Sie das Deployment nie hoch und betreiben Sie nie eine zweite Kopie davon für dasselbe Unternehmen: Zwei Instanzen würden dieselben Dateien zweimal hochladen und sich die Anmeldung einer Person teilen und sie dabei zerstören. `strategy: Recreate` hält den alten Pod an, bevor ein neuer startet.

**Der PersistentVolumeClaim `kanzleibote-wine` enthält die Anmeldung des Nutzers.** Legen Sie ihn auf eine verschlüsselte Storage-Class (`storageClassName` in `persistentvolumeclaim-wine.yaml` setzen), halten Sie ihn aus geteilten Sicherungen und Snapshots heraus, und beschränken Sie, wer ihn lesen darf: RBAC auf dem Namespace und Zugang zu den Nodes. Ein Namespace je Unternehmen hält die Anmeldungen auseinander.

1. Beide Images bauen und in eine Registry schieben, aus der der Cluster ziehen kann; noch ist kein Image veröffentlicht. Registry und Version unter `images` in `deploy/kubernetes/kustomization.yaml` eintragen.
2. Das Secret mit Ihren eigenen Werten anlegen, zum Beispiel:

   ```sh
   kubectl -n <namespace> create secret generic kanzleibote \
     --from-literal=desktop-view-password='<mindestens 12 Zeichen>' \
     --from-literal=api-token='<mindestens 32 Zeichen>'
   ```

   Das Beispiel referenziert dieses Secret nur über seinen Namen (`secretKeyRef`); das Repository enthält kein Secret.
3. Das Beispiel anwenden: `kubectl -n <namespace> apply -k deploy/kubernetes`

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

`networkpolicy.yaml` ist ein Beispiel für Cluster, deren Netzwerk-Plugin NetworkPolicies durchsetzt: Es lässt nur den Port des Connectors herein, von Pods mit dem Label `kanzleibote-client: "true"`, und lässt DNS und HTTPS zu öffentlichen Adressen hinaus. Versehen Sie die Pods des Systems, das Dateien einliefert, mit dem Label.

Die Manifeste werden in der CI gegen die Kubernetes-Schemata geprüft (`kubectl kustomize` und `kubeconform`). Das Beispiel ist in keinem Cluster gelaufen.

## Erlaubte Unternehmen

Der Connector bedient nur die Unternehmen des Upload-Programms, die `KANZLEIBOTE_COMPANIES_ALLOWED` nennt, als Berater- und Mandantennummer mit Bindestrich, mehrere durch Kommas getrennt, zum Beispiel `29098-55003`. Leer, wie in beiden Beispielen, heißt: keines. Der Ordner des Unternehmens im Programm muss nach dem Schema Beraternummer - Mandantennummer benannt sein ([Anmeldung](anmeldung.md#den-unternehmensordner-einrichten-nur-beim-ersten-mal)). Bei Compose kommt der Wert aus `.env`; bei Kubernetes ist er ein einfacher Wert in `deployment.yaml`, den stattdessen eine ConfigMap liefern kann. `GET /v1/companies` am Connector zeigt, welche Unternehmen er gefunden hat und bedient ([Connector](connector.md)).

## Zeitzone

Das Programm schreibt die Zeiten in sein Protokoll ohne Versatz, in der Zeitzone des Desktops, und der Connector liest sie in der Zone von `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. Beide Beispiele setzen deshalb eine Zone dreimal: `TZ` des Desktops, `TZ` des Connectors und `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. Bei Compose setzt `KANZLEIBOTE_TIME_ZONE` in `.env` alle drei (leer: `Europe/Berlin`); bei Kubernetes die drei Werte in `deployment.yaml` gemeinsam ändern.

## Aktualisierungen

- Die Images neu bauen ([Desktop](desktop.md#aktualisierungen) für Wine, das Programm und die Laufzeiten) und die Container neu anlegen: `docker compose up -d --build`, oder die neuen Images schieben, ihre Version unter `images` in `kustomization.yaml` ändern und erneut anwenden. `strategy: Recreate` hält den alten Pod zuerst an.
- Die Volumes bleiben, und mit ihnen das installierte Programm, seine Anmeldung und die Aufzeichnungen des Connectors.

## Fehlersuche

| Was Sie sehen | Warum | Was zu tun ist |
|---|---|---|
| Der Pod bleibt `Pending` mit „didn't match Pod's node affinity/selector" | kein amd64-Node | einen amd64-Node hinzufügen; der Desktop läuft nicht auf arm64 |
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
- Ein Unternehmen je Installation, mit der Anmeldung einer seiner Personen.
