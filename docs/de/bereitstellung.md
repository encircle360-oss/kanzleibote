<!-- translated from docs/en/deployment.md sha256 1ca60164532dee874e1ba7c2aa483e81dcdda3deb6e8d51102a8659199ebfef4 -->
# Bereitstellung

[English](../en/deployment.md)

Der Desktop und Kanzleibote Connector laufen zusammen, für ein Unternehmen: Der Connector legt Belege in einen Ordner, den die eigene Installation des Upload-Programms des Unternehmens im Desktop daneben überwacht. Jedes System liefert Dateien über die schlichte HTTP-Schnittstelle des Connectors ein ([Connector](connector.md)); jedes seiner Ziele ist einem Ordner eines Unternehmens (Mandanten) im Upload-Programm zugeordnet. Keiner der beiden Teile ist eine Schnittstelle der Online-Dienste des Herstellers oder zu ihnen, und jedes Unternehmen betreibt sie für sich selbst, mit der persönlichen Anmeldung einer seiner Personen, nicht als Dienst für andere.

`deploy/` enthält zwei Beispiele: eine Compose-Datei für eine Maschine und ein Kubernetes-Beispiel mit einem Pod. Beide sind ein Ausgangspunkt zum Lesen und Anpassen, keine fertige Installation.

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

`.env.example` nennt jede Variable mit leerem Wert. Ohne `DESKTOP_ACCEPT_VENDOR_TERMS=yes` lädt der Desktop nichts herunter und wartet; der Connector läuft trotzdem und meldet den Stand. Mit dem Schalter nehmen Sie die Bedingungen des Herstellers und von Microsoft an ([Desktop](desktop.md#erster-start-und-der-annahmeschalter)). Dann melden Sie sich an, wie die Seite [Anmeldung](anmeldung.md) es beschreibt, über einen SSH-Tunnel zu Port 6080.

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
4. Wenn Sie entschieden haben, die Bedingungen des Herstellers und von Microsoft anzunehmen, `DESKTOP_ACCEPT_VENDOR_TERMS` in `deployment.yaml` auf `"yes"` setzen und erneut anwenden.
5. Die Fernansicht auf Ihrem eigenen Rechner öffnen und sich anmelden ([Anmeldung](anmeldung.md)):

   ```sh
   kubectl -n <namespace> port-forward deployment/kanzleibote 6080:6080
   ```

   dann <http://127.0.0.1:6080/vnc.html>. Die Fernansicht hat absichtlich keinen Service und kein Ingress.

Systeme im Cluster erreichen den Connector unter `http://kanzleibote-connector.<namespace>.svc:8090`. Das Status-Volume ist ein `emptyDir`: Der Desktop schreibt es bei jedem Start und alle 30 Sekunden, es lebt so lange wie der Pod, und nichts darin muss den Pod überdauern, daher braucht es keinen eigenen Speicher. `/dev/shm` des Desktops ist ein `emptyDir` im Arbeitsspeicher mit 512 MiB, wie bei Compose.

Der Pod läuft als uid und gid 1000 mit `fsGroup: 1000`, der Connector als uid 1001 in der Gruppe 1000, und `fsGroupChangePolicy: OnRootMismatch`, damit die Volumes beschreibbar werden, ohne bei jedem Start die Gruppenrechte jeder Datei zu öffnen. Das Wine-Präfix liegt im Unterordner `prefix` des Volumes, den der Desktop mit dem Modus `700` anlegt. Beide Container laufen ohne Capabilities und ohne Rechteausweitung; der Connector zusätzlich mit nur lesbarem Wurzeldateisystem. Der Connector hat Liveness- und Readiness-Proben; der Desktop hat keine, weil seine Fernansicht nicht läuft, solange er auf den Annahmeschalter wartet.

`networkpolicy.yaml` ist ein Beispiel für Cluster, deren Netzwerk-Plugin NetworkPolicies durchsetzt: Es lässt nur den Port des Connectors herein, von Pods mit dem Label `kanzleibote-client: "true"`, und lässt DNS und HTTPS zu öffentlichen Adressen hinaus. Versehen Sie die Pods des Systems, das Dateien einliefert, mit dem Label.

Die Manifeste werden in der CI gegen die Kubernetes-Schemata geprüft (`kubectl kustomize` und `kubeconform`). Das Beispiel ist in keinem Cluster gelaufen.

## Sicherheit

- **Das Wine-Volume enthält die Anmeldung** ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)). Verschlüsselter Speicher, keine geteilten Sicherungen, Zugang nur für die Personen, die die Anmeldung nutzen dürfen.
- Der Connector teilt den Prozess-Namespace des Desktops, aber nicht seine Benutzer-ID: Er sieht Namen und Befehlszeilen der Prozesse des Desktops, nicht ihre Dateien oder ihre Umgebung ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)). Halten Sie die Benutzer-ID des Connectors verschieden von der des Desktops.
- Die Fernansicht und der Connector werden nie auf einer öffentlichen Adresse veröffentlicht.
- Ein Unternehmen je Installation, mit der Anmeldung einer seiner Personen.
