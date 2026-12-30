<!-- translated from docs/en/connector.md sha256 2d2992d25358fe9837f78a5cbeb84fd9d92e30699e25fd5f0c055819ca75aef9 -->
# Kanzleibote Connector

[English](../en/connector.md)

Der Kanzleibote Connector ist ein kleiner HTTP-Dienst. Er nimmt Dateien an, prüft sie und legt jede atomar in einen Ordner, den die eigene Kopie des Upload-Programms des Herstellers im Desktop-Container daneben überwacht. Das Upload-Programm, vom Unternehmen selbst mit der persönlichen Anmeldung einer seiner Personen betrieben, lädt sie hoch. Der Connector liest das Ergebnisprotokoll des Programms und meldet je Datei, ob sie wartet, hochgeladen oder abgelehnt ist, mit dem Grund und dem Code, die das Programm protokolliert hat.

Der Connector steht für sich: Jedes System, das eine HTTP-Anfrage senden kann, kann ihm Dateien übergeben, nicht nur die Frappe-App dieses Repositorys. Er ist keine Schnittstelle der Online-Dienste des Herstellers und keine zu ihnen; er schreibt nur in einen Ordner auf dem eigenen Rechner des Unternehmens. Jedes Unternehmen betreibt ihn für sich selbst, mit seiner eigenen Anmeldung, nicht als Dienst für andere.

Die Schnittstelle ist in [connector/openapi.yaml](../../connector/openapi.yaml) beschrieben (OpenAPI 3.1); ein Test hält sie mit dem Code in Einklang.

## Wie es zusammenhängt

```
beliebiges System ──HTTP, Bearer-Token──▶ Connector :8090 (127.0.0.1)
                                      │ prüft, dann Staging → Hardlink (atomar)
                                      ▼
                    Dokumenten-Volume /data/docs
                      belege/<Mandant>/<Belegart>/   ◀── vom Upload-Programm überwacht
                      archiv/                        ◀── hierhin verschiebt das Programm hochgeladene Dateien
                      .kanzleibote/                  ◀── Datensätze, Staging und targets.json des Connectors
                                      ▲
Desktop-Container: das Upload-Programm unter Wine ──▶ Belegablage des Herstellers
Status-Volume /data/status (für den Connector nur lesbar): setup.json, session.json, log/
```

Der Connector teilt das Dokumenten-Volume und den PID-Namensraum des Desktops, damit er sieht, ob das Upload-Programm läuft. Er liest das Status-Volume, das der Desktop schreibt. Das Wine-Präfix, in dem die Anmeldung liegt, bindet er nie ein.

## Dateien übergeben

Jeder Aufruf außer den beiden Proben braucht das Bearer-Token. Der Rumpf einer Anfrage ist die Datei selbst (rohe Bytes, `Content-Length` erforderlich); der Dateiname steht in der Query; ein vom Aufrufer gewählter `Idempotency-Key`-Header macht einen wiederholten Aufruf sicher.

Eine einzelne Datei:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: ER-2026-0041' \
     -H 'Content-Type: application/octet-stream' --data-binary @ER-2026-0041.pdf \
     'http://127.0.0.1:8090/v1/items/invoice-in?filename=ER-2026-0041.pdf'
# 201 {"id":"5f0c…","target":"invoice-in","folder":"belege/1001-1/Rechnungseingang","client":"1001-1",
#      "created_at":"2026-12-30T13:00:00.250Z","state":"waiting",
#      "files":[{"name":"ER-2026-0041.pdf","size":48211,"sha256":"…","state":"waiting"}]}
# derselbe Aufruf noch einmal: 200 mit demselben Eintrag, keine zweite Kopie
```

Ein Paket im Format der XML-Schnittstelle des Herstellers (Belege und `document.xml` in einem ZIP), ungeöffnet abgelegt:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: period-2026-11' \
     --data-binary @period-2026-11.zip \
     'http://127.0.0.1:8090/v1/items/xml?filename=period-2026-11.zip'
```

Ein ZIP an `invoice-in`, `invoice-out`, `cash` oder `other` wird entpackt, und jeder Beleg wird einzeln abgelegt.

Der Zustand eines Eintrags, den der Connector bei jedem Lesen ableitet:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/items/5f0c…
# {"id":"5f0c…","target":"invoice-in","client":"1001-1","state":"failed",
#  "files":[{"name":"ER-2026-0041.pdf","state":"failed","result_at":"2026-12-30T13:05:12.431Z",
#            "reason":"Der Beleg konnte nicht übernommen werden. …","code":"DCO01301",…}],…}
```

Die 100 neuesten Einträge, der neueste zuerst:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/items
# {"items":[{…},{…}]}
```

Was der Connector ist und was er anbietet, damit ein Aufrufer prüfen kann, mit wem er spricht:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1
# {"name":"Kanzleibote Connector","version":"0.1.0-SNAPSHOT","interface":1,
#  "states":["not_placed","failed","waiting","gone","uploaded"],
#  "limits":{"max_file_bytes":20971520,"max_zip_entries":5000,"max_filename_length":180},
#  "targets":[{"name":"invoice-in","ready":true,"accepts":["pdf","png","gif","jpg","jpeg","tif","tiff","xml","zip"],"zip":"unpacked"},
#             …,
#             {"name":"xml","ready":false,"accepts":["zip"],"zip":"placed unopened, with document.xml at its root"}]}
```

`interface` ist die Nummer im Pfad `/v1`; sie ändert sich nur bei einer inkompatiblen Änderung. `ready` sagt, ob das Ziel zugeordnet und nutzbar ist. Die Antwort nennt keinen Ordner und keinen Mandanten. Sie braucht das Token wie jeder andere Aufruf, damit ein Aufrufer ohne Token nichts über die Installation erfährt; wer das Token hat, kann prüfen, mit wem er spricht.

### Prüfungen

Nichts erreicht einen überwachten Ordner, bevor diese Prüfungen bestanden sind. Eine Ablehnung ist `{"error": code, "message": …}` mit ihrem Status:

| Prüfung | Status / Code |
|---|---|
| Bearer-Token | 401 `unauthorized` |
| unbekanntes Ziel / Ziel nicht oder ohne Mandant zugeordnet | 404 `unknown_target` / 503 `target_not_configured` |
| Header `Idempotency-Key`, 1–128 Zeichen aus `A-Z a-z 0-9 . _ : -` | 400 `idempotency_key_required` |
| gleicher Schlüssel, andere Anfrage | 409 `idempotency_conflict` |
| Dateiname: kein Pfad, kein `..`, keine `<>:"/\|?*` oder Steuerzeichen, kein Punkt oder Leerzeichen am Anfang oder Ende, keine Windows-Gerätenamen, höchstens 180 Zeichen | 400 `bad_filename` |
| Endung in der Liste des Ziels | 415 `unsupported_type` |
| Inhalt passt zur Endung (führende Bytes; XML ohne DTD oder Entities) | 415 `content_mismatch` |
| höchstens 20 MB je Datei, die angegebene Länge wird vor dem Lesen des Rumpfs geprüft | 413 `too_large`, 411 `length_required` |
| ZIP: höchstens 5.000 Einträge, kein Passwort, keine Ordner, kein ZIP im ZIP, keine Doppelten, zentrales Verzeichnis gleich den gestreamten Einträgen, kein ZIP64 | 413 / 415 / 400 |
| `xml`: ein ZIP mit `document.xml` in seiner Wurzel | 415 `zip_required` / 400 `missing_document_xml` |
| eine gleichnamige Datei liegt noch im Ordner | 409 `name_in_use` |
| der Connector konnte die Datei nicht schreiben | 500 `write_failed`, der Eintrag `not_placed` |

Jede Datei wird in `.kanzleibote/staging` auf demselben Dateisystem geschrieben und synchronisiert und dann per Hardlink in den überwachten Ordner gelegt. Der Link erscheint vollständig oder gar nicht, und er ersetzt nie eine vorhandene Datei.

## Zustände

| Zustand | Bedeutung |
|---|---|
| `waiting` | die Datei (gleicher SHA-256) liegt noch im überwachten Ordner, und das Ergebnisprotokoll nennt noch kein Ergebnis für sie |
| `uploaded` | das Ergebnisprotokoll nennt den Erfolg des Uploads oder dass die Datei den Ordner durch das Programm verlassen hat |
| `failed` | das Upload-Programm hat die Datei abgelehnt; `reason` und `code` tragen, was es protokolliert hat |
| `gone` | die Datei hat den Ordner verlassen, und das Ergebnisprotokoll nennt kein Ergebnis für sie: Das Programm arbeitet vielleicht noch daran, oder jemand hat sie entfernt |
| `not_placed` | der Connector konnte die Datei nicht schreiben; der Schlüssel bleibt für einen neuen Versuch frei |

Ein Eintrag hat den dringendsten Zustand seiner Dateien, in der Reihenfolge `not_placed`, `failed`, `waiting`, `gone`, `uploaded`.

Der Zustand kommt aus dem Ergebnisprotokoll, je Mandant: Eine Zeile zählt für eine Datei, wenn sie den Mandanten des Ziels des Eintrags und den Namen der Datei nennt und in der Sekunde der Ablage oder später geschrieben wurde. Von den zählenden Zeilen entscheidet die neueste Ablehnung oder der neueste Erfolg; eine Zeile, dass die Datei gelöscht oder verschoben wurde, zählt nur, wenn es keins von beidem gibt. Ein einmal gelesenes Ergebnis bleibt beim Eintrag gespeichert, damit es die Rotation des Protokolls übersteht; nur eine neuere Ablehnung oder ein neuerer Erfolg ersetzt es. Eine Datei gleichen Inhalts im Archiv entscheidet nichts, denn derselbe Beleg kann für einen anderen Mandanten hochgeladen worden sein.

### Das Ergebnisprotokoll

Der Desktop kopiert die neuesten Protokolldateien des Upload-Programms nach `log/` im Status-Volume. Der Hersteller dokumentiert ihr Format nicht. Bekannt sind Bruchstücke beobachteter Zeilen:

```
mandant=<adviser>-<client> … file=<name> state=JobCreationFailed details=<reason> @@#<code>
mandant=<adviser>-<client> … file=<name> state=FileDeletedOrMoved
mandant=<adviser>-<client> … file=<name> state=JobProtocolEntriesSuccess
```

Der Connector liest sie tolerant:

- Eine Zeile zählt, wenn sie mit einem Zeitstempel beginnt, den er lesen kann (`2026-12-30 14:05:12,431`, `2026-12-30T14:05:12Z`, `30.12.2026 14:05:12`, wahlweise in eckigen Klammern, mit oder ohne Bruchteil und Versatz), und `mandant=`, `file=` und einen der drei Zustände trägt. Jede andere Zeile wird übersprungen.
- Tokens sind `key=value`-Paare in beliebiger Reihenfolge; jeder Wert reicht bis zum nächsten `key=`. `details=` reicht bis `@@#` oder bis zum Zeilenende, und der Code ist das Wort nach `@@#`.
- Der Mandant wird ohne führende Nullen verglichen, der Dateiname ohne seinen Ordner und ohne Groß- und Kleinschreibung.
- Ein Zeitstempel ohne Versatz wird in `kanzleibote.watcher.log-time-zone` gelesen.
- Eine Datei wird als UTF-16 gelesen, wenn sie mit dessen Byte Order Mark beginnt, als UTF-8, wenn sie gültiges UTF-8 ist, und sonst als Windows-1252.

## Konfiguration

Der Connector wird über Umgebungsvariablen konfiguriert (oder die gleichwertigen Schlüssel unter `kanzleibote.*`):

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `KANZLEIBOTE_API_TOKEN` | – | das Bearer-Token, mindestens 32 Zeichen |
| `KANZLEIBOTE_API_TOKEN_FILE` | – | stattdessen: eine Datei mit dem Token in einer Zeile; ein Zeilenende am Schluss wird ignoriert. Genau eins von beiden ist gesetzt |
| `KANZLEIBOTE_ROOT` | `/data/docs` | der mit dem Upload-Programm geteilte Dokumentenordner |
| `KANZLEIBOTE_ARCHIVE` | `<root>/archiv` | der Archivordner des Programms, nie ein Ziel |
| `KANZLEIBOTE_WATCHER_STATUS` | – | der Statusordner des Desktops mit `setup.json` und `session.json`, nur lesbar eingebunden |
| `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` | – | der Ordner mit den Kopien des Ergebnisprotokolls, etwa `/data/status/log` |
| `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` | die des Connectors | die Zeitzone von Protokollzeitstempeln ohne Versatz, etwa `Europe/Berlin` |
| `KANZLEIBOTE_WATCHER_PROCESS_NAME` | `BTTMain.exe` | die ausführbare Datei des Upload-Programms, wie sie in einer Prozess-Befehlszeile erscheint |
| `KANZLEIBOTE_WATCHER_PROC` | `/proc` | das proc-Dateisystem des PID-Namensraums des Desktops |
| `KANZLEIBOTE_WATCHER_SESSION_DAYS` | `30` | wie lange eine Anmeldung gilt, für die Schätzung in der Health-Ausgabe |
| `SERVER_ADDRESS` | `127.0.0.1` | die Adresse, auf der der Connector lauscht; der Container setzt `0.0.0.0` und veröffentlicht den Port auf dem Loopback des Hosts |
| `SERVER_PORT` | `8090` | der Port |

Der Connector verweigert den Start ohne Token, mit zwei Tokens oder mit einer Token-Datei, die er nicht lesen kann oder die mehr als eine Zeile enthält, und nennt die Variable.

### Ziele und Mandanten

Ein Ziel ist ein Name, an den ein Aufrufer Dateien übergibt. Jedes Ziel gehört zu einem Ordner, den das Upload-Programm überwacht, und zu dem Mandanten der Kanzlei, dessen Belege das Programm von dort hochlädt, in `.kanzleibote/targets.json` unter dem Dokumentenordner:

```json
{
  "invoice-in": {"folder": "belege/1001-1 Muster/Rechnungseingang", "client": "1001-1"},
  "invoice-out": {"folder": "belege/1001-1 Muster/Rechnungsausgang", "client": "1001-1"},
  "xml": {"folder": "belege/1001-1 Muster/XML", "client": "1001-1"}
}
```

- Die Ziele sind `invoice-in`, `invoice-out`, `cash`, `other` und `xml`.
- `folder` ist relativ zum Dokumentenordner. Er muss existieren, unter dem Dokumentenordner und außerhalb von `.kanzleibote/` und dem Archiv liegen. Das Upload-Programm legt die Ordner an; die Ordnernamen oben sind Beispiele.
- `client` ist der Mandant, wie das Upload-Programm ihn nennt, Beraternummer und Mandantennummer mit Bindestrich, etwa `1001-1` oder `29098-55003`. Er ist Pflicht: Ohne ihn lässt sich ein Ergebnis im Protokoll nicht von einem für einen anderen Mandanten unterscheiden.
- Ein Eintrag, der sich nicht nutzen lässt, wird mit einem Grund abgelehnt, den die Health-Ausgabe unter `refusedTargets` zeigt; ein Aufruf an ein solches Ziel wird mit 503 `target_not_configured` und dem Grund beantwortet.

Die Datei wird bei jedem Aufruf gelesen; eine Änderung wirkt ohne Neustart.

## Health

`/actuator/health/liveness` und `/actuator/health/readiness` brauchen kein Token und antworten `{"status":"UP"}`; sie hängen nicht vom Upload-Programm ab.

`/actuator/health` braucht das Token. Seine Komponente `watcher` ist oben, solange das Upload-Programm läuft, und zeigt:

- `running` und `pids` des Programms;
- `session`: `signedIn`, `credentialEntries`, `credentialWrittenAt` und `estimatedSessionEnd` (letzter Schreibzeitpunkt plus die Sitzungstage), wie der Desktop sie in `session.json` meldet; nie eine Zugangsinformation;
- `setup.state` und `setup.message` aus `setup.json`;
- `targets` mit Ordner und Mandant jedes nutzbaren Ziels und `refusedTargets` mit dem Grund für jeden Eintrag von `targets.json`, der sich nicht nutzen lässt.

## Sicherheit

- **Das Token** kommt aus der Umgebung oder aus einer Datei, wird in konstanter Zeit verglichen und nie protokolliert oder angezeigt. Jeder Aufruf außer den beiden Proben braucht es.
- **Der Connector bindet das Wine-Präfix nie ein**, in dem das Upload-Programm die Anmeldung aufbewahrt. Er liest nur das Status-Volume, das der Desktop schreibt: den Einrichtungszustand, Anzahl und Schreibzeit der Zugangseinträge (nie ihre Werte) und die Kopien des Ergebnisprotokolls.
- **Er läuft als eigener Benutzer** (uid 1001) in der Gruppe des Desktop-Benutzers (gid 1000). Als anderer Benutzer kann er die Dateien der Desktop-Prozesse über den geteilten PID-Namensraum nicht lesen. Jede Datei, die er im Dokumenten-Volume anlegt, bekommt 0660 und jeder Ordner 2770, unabhängig von der umask, damit das Upload-Programm sie lesen, verschieben und löschen kann; er erwartet, dass Statusdateien und Protokolle für die Gruppe lesbar sind (0640).
- **Das Image** läuft auf einer Distroless-Basis mit schreibgeschütztem Wurzeldateisystem, einem tmpfs auf `/tmp`, ohne Capabilities und ohne neue Privilegien, was der Smoke-Test prüft.
- **Er lauscht auf Loopback**, sofern nicht anders konfiguriert. Von einem anderen Host aus nur über einen Tunnel oder einen Proxy mit TLS erreichen.

## Was der Connector nicht tut

- Er bedient das Upload-Programm nicht: Nichts klickt oder tippt in seinem Fenster, und es gibt keinen Rat, es zu automatisieren.
- Er kümmert sich nicht um die Anmeldung: Eine Person des Unternehmens meldet sich von Hand in der Fernansicht des Desktops an. Der Connector gibt nie eine Anmeldung ein, speichert oder leitet sie weiter.
- Er prüft nicht, ob der Hersteller eine Datei annimmt. Eine Datei, die die Prüfungen des Connectors besteht, kann trotzdem abgelehnt werden; der Zustand `failed` zeigt dann den Grund des Programms.
- Er kennt kein Buchhaltungssystem. Was eine Datei ist und zu welchem Zeitraum sie gehört, ist Sache des Aufrufers.

## Entwicklung

In `connector/`:

```sh
./gradlew check            # JUnit, Spotless (google-java-format), JaCoCo: 100 % der Zeilen und Zweige
./gradlew bootJar          # build/libs/kanzleibote-connector-*.jar
docker build -f Containerfile -t kanzleibote-connector:local .     # Native Image
../.github/scripts/connector-smoke-test.sh kanzleibote-connector:local   # oder: --program build/libs/*.jar
```

Der Native-Image-Builder ist auf 6 GB Heap begrenzt. Der CI-Workflow `connector.yml` führt die Tests aus, baut das Native Image auf amd64 und arm64 und das ausführbare Jar und startet jedes mit dem Smoke-Test. Er pusht und veröffentlicht nichts.

## Nicht geprüft

- **Das vollständige Format einer Zeile des Ergebnisprotokolls.** Bekannt sind nur die Bruchstücke oben; die Zeitstempelformate, die der Parser annimmt, sind Annahmen. Eine Zeile in einem anderen Format wird übersprungen, und die Datei bleibt dann `waiting` oder `gone`.
- **Die Zeitzone der Zeitstempel des Protokolls.** `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` auf die Zone des Desktops setzen, wenn beide sich unterscheiden.
- **Was das Programm mit einer abgelehnten Datei tut**: ob es sie im Ordner lässt, verschiebt oder löscht. Der Zustand folgt in jedem Fall dem Protokoll.
