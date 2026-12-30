<!-- translated from docs/en/connector.md sha256 98849db0f68163c21c6a2d5b33fa5679a33cd8829c98f82b564081bf91da71a2 -->
# Kanzleibote Connector

[English](../en/connector.md)

Der Kanzleibote Connector ist ein kleiner HTTP-Dienst. Ein System übergibt ihm einen Beleg für ein Unternehmen; der Connector prüft die Datei und legt sie atomar in den Ordner, den die eigene Kopie des Upload-Programms des Herstellers für dieses Unternehmen und diese Belegart überwacht. Das Upload-Programm, vom Unternehmen selbst mit der persönlichen Anmeldung einer seiner Personen betrieben, lädt sie hoch. Der Connector liest das Ergebnisprotokoll des Programms und meldet je Datei, ob sie wartet, hochgeladen oder abgelehnt ist, mit dem Grund und dem Code, die das Programm protokolliert hat.

![Der Start des Connectors](../bilder/connector-banner.svg)

## Was er ist und was nicht

- **Er ist** ein eigenständiger Dienst mit einer einfachen HTTP-Schnittstelle. Jedes System, das eine HTTP-Anfrage senden kann, kann ihn nutzen, nicht nur die Frappe-App dieses Repositorys. Ein Connector bedient jedes Unternehmen, dessen Ordner das Upload-Programm daneben führt.
- **Er ist keine** Schnittstelle der Online-Dienste des Herstellers und keine zu ihnen. Er schreibt nur in Ordner auf dem eigenen Rechner des Unternehmens; den Rest erledigt das Upload-Programm.
- **Er ist kein** Dienst für andere. Jeder Benutzer betreibt ihn für seine eigenen Unternehmen, mit seiner eigenen persönlichen Anmeldung im Upload-Programm.
- **Er bedient das Upload-Programm nicht**: Nichts klickt oder tippt in seinem Fenster, und es gibt keinen Rat, es zu automatisieren. Er kümmert sich nicht um die Anmeldung: Eine Person meldet sich von Hand in der Fernansicht des Desktops an.
- **Er verspricht nicht, dass der Hersteller eine Datei annimmt.** Eine Datei, die die Prüfungen des Connectors besteht, kann trotzdem abgelehnt werden; der Zustand `failed` zeigt dann den Grund des Programms.
- **Er kennt kein Buchhaltungssystem.** Was eine Datei ist und zu welchem Zeitraum sie gehört, ist Sache des Aufrufers.

Die Schnittstelle ist in [connector/openapi.yaml](../../connector/openapi.yaml) beschrieben (OpenAPI 3.1); ein Test hält sie mit dem Code in Einklang.

## Wie es zusammenhängt

```
beliebiges System ──HTTP, Bearer-Token──▶ Connector :8090 (127.0.0.1)
                                      │ prüft, dann Staging → Hardlink (atomar)
                                      ▼
                    Dokumenten-Volume /data/docs
                      belege/<Berater>-<Mandant>/            ◀── ein Ordner je Unternehmen
                      belege/<Berater>-<Mandant>/<Belegart>/ ◀── ein Ordner je Belegart, überwacht
                      .kanzleibote/staging/                  ◀── Staging des Connectors; seine Datensätze liegen in KANZLEIBOTE_RECORDS
                                      ▲
Desktop-Container: das Upload-Programm unter Wine ──▶ Belegablage des Herstellers
Status-Volume /data/status (für den Connector nur lesbar): setup.json, session.json, log/
```

Der Connector teilt das Dokumenten-Volume und den PID-Namensraum des Desktops, damit er sieht, ob das Upload-Programm läuft. Er liest das Status-Volume, das der Desktop schreibt. Das Wine-Präfix, in dem die Anmeldung liegt, bindet er nie ein.

## Voraussetzungen

- Der Desktop-Container mit dem Upload-Programm, eingerichtet und angemeldet, sein Ordner-Namensschema auf „Beraternummer - Mandantennummer" gestellt (siehe [Unternehmen und Arten](#unternehmen-und-arten)).
- Eine Container-Laufzeit für das Image, gebaut für `linux/amd64` und `linux/arm64`; oder das Jar oder das native Programm auf einem Host ([Ohne Container betreiben](ohne-container.md)).
- Ein Token aus mindestens 32 zufälligen Zeichen.

## Installation

Der Connector läuft als zweiter Container neben dem Desktop. Die Seite [Bereitstellung](bereitstellung.md) beschreibt den ganzen Aufbau mit Compose und Kubernetes, [Desktop](desktop.md) den Desktop und [Anmeldung](anmeldung.md) die Anmeldung; der eigene Teil des Connectors ist dieser:

```yaml
connector:
  image: kanzleibote-connector:local        # gebaut aus connector/Containerfile
  user: "1001:1000"
  read_only: true
  tmpfs: [/tmp]
  cap_drop: [ALL]
  security_opt: [no-new-privileges:true]
  pid: "service:desktop"                    # sieht, ob das Upload-Programm läuft
  environment:
    SERVER_ADDRESS: 0.0.0.0
    KANZLEIBOTE_API_TOKEN_FILE: /run/secrets/kanzleibote-token
    KANZLEIBOTE_COMPANIES_ALLOWED: 1001-1,29098-55003
    KANZLEIBOTE_WATCHER_STATUS: /data/status
    KANZLEIBOTE_WATCHER_LOG_DIRECTORY: /data/status/log
    KANZLEIBOTE_WATCHER_LOG_TIME_ZONE: Europe/Berlin   # die Zone des Desktops, Pflicht
  volumes:
    - docs:/data/docs                       # mit dem Desktop geteilt
    - status:/data/status:ro                # vom Desktop geschrieben
    - records:/data/records                 # die eigenen Datensätze des Connectors, für niemanden sonst
  secrets: [kanzleibote-token]
  ports: ["127.0.0.1:8090:8090"]
```

Das Image baut `docker build -f connector/Containerfile -t kanzleibote-connector:local connector`. Kanzleibote veröffentlicht noch kein Image. In Kubernetes gehört ein neues Volume root, sofern der Pod nicht `securityContext.fsGroup: 1000` (und `runAsUser: 1001`) setzt; der Connector setzt den Modus seines Datensatzordners beim Start auf 0700 und hält mit einer Meldung an, die `KANZLEIBOTE_RECORDS` nennt, wenn er dort nicht schreiben kann. Das Image enthält `/data/records` (Eigentümer 1001:1000, Modus 0700) und `/data/docs` (1001:1000, 2770), damit ein neues benanntes Volume dort diesen Eigentümer und Modus übernimmt und der Connector es beschreiben kann.

## Konfiguration

Der Connector wird über Umgebungsvariablen konfiguriert (oder die gleichwertigen Schlüssel unter `kanzleibote.*`):

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `KANZLEIBOTE_API_TOKEN` | – | das Bearer-Token, mindestens 32 Zeichen |
| `KANZLEIBOTE_API_TOKEN_FILE` | – | stattdessen: eine Datei mit dem Token in einer Zeile; ein Zeilenende am Schluss wird ignoriert. Genau eins von beiden ist gesetzt |
| `KANZLEIBOTE_ROOT` | `/data/docs` | der mit dem Upload-Programm geteilte Dokumentenordner; der Staging-Ordner `.kanzleibote/staging` liegt darunter |
| `KANZLEIBOTE_RECORDS` | `/data/records` | der eigene Ordner des Connectors für Datensätze, Schlüssel und Verzeichnisse, auf einem eigenen Volume, nur für den Benutzer des Connectors lesbar (Ordner 0700, Dateien 0600) |
| `KANZLEIBOTE_COMPANIES_BASE` | `<root>/belege` | der Ordner, in dem das Upload-Programm je Unternehmen einen Ordner anlegt; innerhalb des Dokumentenordners |
| `KANZLEIBOTE_COMPANIES_ALLOWED` | keine | die Unternehmen, die der Connector nutzen darf, als `Berater-Mandant`, durch Kommas getrennt, etwa `1001-1,29098-55003` |
| `KANZLEIBOTE_WATCHER_STATUS` | – | der Statusordner des Desktops mit `setup.json` und `session.json`, nur lesbar eingebunden |
| `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` | – | der Ordner mit den Kopien des Ergebnisprotokolls, etwa `/data/status/log` |
| `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` | – | Pflicht: die Zeitzone des Desktops, in der das Protokoll des Programms seine Zeiten nennt, etwa `Europe/Berlin`; ohne sie verweigert der Connector den Start |
| `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES` | `200MB` | worauf sich ein entpacktes ZIP insgesamt ausdehnen darf; jeder Eintrag höchstens 20 MB |
| `KANZLEIBOTE_WATCHER_PROCESS_NAME` | `BTTMain.exe` | die ausführbare Datei des Upload-Programms, wie sie in einer Prozess-Befehlszeile erscheint |
| `KANZLEIBOTE_WATCHER_PROC` | `/proc` | das proc-Dateisystem des PID-Namensraums des Desktops |
| `KANZLEIBOTE_WATCHER_SESSION_DAYS` | `30` | wie lange eine Anmeldung gilt, für die Schätzung in der Health-Ausgabe |
| `SERVER_ADDRESS` | `127.0.0.1` | die Adresse, auf der der Connector lauscht; der Container setzt `0.0.0.0` und veröffentlicht den Port auf dem Loopback des Hosts |
| `SERVER_PORT` | `8090` | der Port |

Das Upload-Programm schreibt sein Protokoll in der Ortszeit des Desktop-Containers, ohne Versatz. `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` auf diese Zone setzen und dem Desktop dieselbe `TZ` geben. Zeilen, die bis zu zwei Sekunden vor einer Ablage gestempelt sind, zählen noch, für Uhren, die leicht auseinandergehen. In der Stunde, die sich am Ende der Sommerzeit wiederholt, wird eine Zeit im früheren Versatz gelesen.

Der Connector verweigert den Start ohne Token, mit zwei Tokens, mit einer Token-Datei, die er nicht lesen kann oder die mehr als eine Zeile enthält, mit einem erlaubten Unternehmen, das kein `Berater-Mandant` ist, oder mit einer Basis außerhalb des Dokumentenordners, und nennt die Einstellung.

## Unternehmen und Arten

Ein Unternehmen wird durch seine Beraternummer und seine Mandantennummer bestimmt, mit Bindestrich verbunden: `1001-1`, `29098-55003`. Mehrere Unternehmen können eine Beraternummer teilen; Unternehmen verschiedener Kanzleien haben verschiedene. Führende Nullen bedeuten nichts, `01001-0001` ist also `1001-1`.

**Erkennung.** Mit dem Namensschema „Beraternummer - Mandantennummer" legt das Upload-Programm unter seinem Basisordner je Unternehmen einen Ordner an und darin je Belegart, die die Belegablage des Herstellers für dieses Unternehmen hat, einen Ordner. Der Connector liest diesen Baum bei jedem Aufruf; nichts muss von Hand zugeordnet werden. Nur Ordner, die genau `Berater-Mandant` heißen, sind Unternehmen. Ordner eines anderen Namensschemas, die den Namen des Unternehmens anhängen, werden ignoriert, damit nie ein Unternehmen aus einem Namen erraten wird: im Upload-Programm das Schema „Beraternummer - Mandantennummer" einstellen. Symbolischen Links folgt er nicht.

**Erlaubte Unternehmen.** Ein Unternehmen, das der Connector findet, wird erst genutzt, wenn es in `KANZLEIBOTE_COMPANIES_ALLOWED` steht. Vorgegeben ist kein Unternehmen erlaubt. Ein Aufruf für ein Unternehmen, das einen Ordner hat, aber nicht erlaubt ist, wird mit 403 `company_not_allowed` abgelehnt; ein Unternehmen ohne Ordner ist 404 `unknown_company`, erlaubt oder nicht.

**Arten.** Jeder Belegart-Ordner wird als Art mit einem festen Schlüssel angeboten, damit kein Aufrufer von den Ordnernamen des Programms abhängt:

| Art | Ordner des Upload-Programms | Nimmt |
|---|---|---|
| `invoice-in` | `Rechnungseingang` | einen Beleg (pdf, png, gif, jpg, jpeg, tif, tiff, xml) oder ein ZIP von Belegen, das entpackt wird |
| `invoice-out` | `Rechnungsausgang` | ebenso |
| `cash` | `Kasse` | ebenso |
| `other` | `Sonstige` | ebenso |
| `bank-statement` | `Kontoauszug` | ebenso |
| `credit-note-in` | `Gutschriftseingang` | ebenso |
| `no-type` | `ohne Belegtyp` | ebenso |
| `package` | `ohne Belegtyp`, der Ordner ohne Belegart | ein ZIP im Format der XML-Schnittstelle des Herstellers, mit `document.xml` in seiner Wurzel, ungeöffnet abgelegt; nur für ein Unternehmen, das diesen Ordner hat |

Ein Unternehmen bietet nur die Arten an, für die es Ordner hat; die Menge ist je Unternehmen verschieden. Ein Aufruf für eine Art, die das Unternehmen nicht anbietet, wird mit 404 `kind_not_offered` abgelehnt. Ein Unterordner mit anderem Namen steht unter `unknownFolders` und wird nie genutzt; fügt der Hersteller eine Belegart hinzu, lernt der Connector ihren Schlüssel in einer neuen Version.

`GET /v1/companies` listet jeden gefundenen Unternehmensordner, erlaubt oder nicht, mit seinen Arten und Ordnernamen; `GET /v1/companies/{company}` zeigt einen:

![Ein Unternehmen mit seinen Arten](../bilder/connector-company.svg)

## Dateien übergeben

Jeder Aufruf außer den beiden Proben braucht das Bearer-Token. Der Rumpf einer Anfrage ist die Datei selbst (rohe Bytes, `Content-Length` erforderlich); der Dateiname steht in der Query; ein vom Aufrufer gewählter `Idempotency-Key`-Header macht einen wiederholten Aufruf sicher. Der Schlüssel gehört zum Unternehmen: Derselbe Schlüssel für zwei Unternehmen ergibt zwei Einträge.

Eine einzelne Datei:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: ER-2026-0041' \
     -H 'Content-Type: application/octet-stream' --data-binary @ER-2026-0041.pdf \
     'http://127.0.0.1:8090/v1/companies/1001-1/items/invoice-in?filename=ER-2026-0041.pdf'
# 201 und der Eintrag; derselbe Aufruf noch einmal: 200 mit demselben Eintrag, keine zweite Kopie
```

![Eine abgelegte Datei](../bilder/connector-item.svg)

Ein Paket im Format der XML-Schnittstelle des Herstellers (Belege und `document.xml` in einem ZIP), ungeöffnet im Ordner ohne Belegart des Unternehmens abgelegt:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: period-2026-11' \
     --data-binary @period-2026-11.zip \
     'http://127.0.0.1:8090/v1/companies/1001-1/items/package?filename=period-2026-11.zip'
```

Ein ZIP an jede andere Art wird entpackt, und jeder Beleg wird einzeln abgelegt.

Der Zustand eines Eintrags, den der Connector bei jedem Lesen ableitet, und die 100 zuletzt angelegten Einträge eines Unternehmens, gelesen aus einem Verzeichnis des Unternehmens, ohne einen anderen Datensatz zu laden:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/companies/1001-1/items/<id>
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1/companies/1001-1/items
```

Ein Eintrag wird nur unter seinem eigenen Unternehmen gefunden. Was der Connector ist und was er anbietet, damit ein Aufrufer prüfen kann, mit wem er spricht:

```sh
curl -sS -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8090/v1
```

![Die Beschreibung des Connectors](../bilder/connector-describe.svg)

`interface` ist die Nummer im Pfad `/v1`; sie ändert sich nur bei einer inkompatiblen Änderung. Die Antwort listet die Arten mit dem, was jede nimmt, und die erlaubten Unternehmen, die einen Ordner haben, mit den Arten, die sie anbieten; sie nennt keinen Ordner. Sie braucht das Token wie jeder andere Aufruf, damit ein Aufrufer ohne Token nichts über die Installation erfährt.

### Prüfungen

Nichts erreicht einen überwachten Ordner, bevor diese Prüfungen bestanden sind. Eine Ablehnung ist `{"error": code, "message": …}` mit ihrem Status:

| Prüfung | Status / Code |
|---|---|
| Bearer-Token | 401 `unauthorized` |
| das Unternehmen hat einen Ordner / ist erlaubt | 404 `unknown_company` / 403 `company_not_allowed` |
| das Unternehmen bietet die Art an | 404 `kind_not_offered` |
| Header `Idempotency-Key`, 1–128 Zeichen aus `A-Z a-z 0-9 . _ : -` | 400 `idempotency_key_required` |
| gleicher Schlüssel für dasselbe Unternehmen, andere Anfrage | 409 `idempotency_conflict` |
| Dateiname: kein Pfad, kein `..`, keine `<>:"/\|?*` oder Steuerzeichen, keine unsichtbaren oder Richtungszeichen, in Unicode NFC, kein Punkt oder Leerzeichen am Anfang oder Ende, keine Windows-Gerätenamen (auch mit hochgestellten Ziffern), höchstens 180 Zeichen | 400 `bad_filename` |
| Endung in der Liste der Art | 415 `unsupported_type` |
| Inhalt passt zur Endung (führende Bytes; XML ohne DTD oder Entities) | 415 `content_mismatch` |
| höchstens 20 MB je Datei, die angegebene Länge wird vor dem Lesen des Rumpfs geprüft | 413 `too_large`, 411 `length_required` |
| ZIP: höchstens 5.000 Einträge, kein Passwort, keine Ordner, kein ZIP im ZIP, keine Doppelten, zentrales Verzeichnis gleich den gestreamten Einträgen und auf sie zeigend, kein ZIP64, entpackt höchstens `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES`; Einträge werden beim Schreiben erneut gelesen, nie zusammen im Speicher gehalten | 413 / 415 / 400 |
| `package`: ein ZIP mit `document.xml` in seiner Wurzel | 415 `zip_required` / 400 `missing_document_xml` |
| eine gleichnamige Datei liegt noch im Ordner | 409 `name_in_use` |
| der Connector konnte die Datei nicht schreiben | 500 `write_failed`, der Eintrag `not_placed` |

Jede Datei wird in `.kanzleibote/staging` auf demselben Dateisystem geschrieben und synchronisiert und dann per Hardlink in den überwachten Ordner gelegt. Der Link erscheint vollständig oder gar nicht, und er ersetzt nie eine vorhandene Datei.

## Zustände und Fehler

| Zustand | Bedeutung |
|---|---|
| `waiting` | die Datei (gleicher SHA-256) liegt noch im überwachten Ordner, und das Ergebnisprotokoll nennt noch kein Ergebnis für sie |
| `uploaded` | das Ergebnisprotokoll nennt den Erfolg des Uploads oder dass die Datei den Ordner durch das Programm verlassen hat |
| `failed` | das Upload-Programm hat die Datei abgelehnt; `reason` und `code` tragen, was es protokolliert hat |
| `gone` | die Datei hat den Ordner verlassen, und das Ergebnisprotokoll nennt kein Ergebnis für sie: Das Programm arbeitet vielleicht noch daran, oder jemand hat sie entfernt |
| `not_placed` | der Connector konnte die Datei nicht schreiben; der Schlüssel bleibt für einen neuen Versuch frei |

Ein Eintrag hat den dringendsten Zustand seiner Dateien, in der Reihenfolge `not_placed`, `failed`, `waiting`, `gone`, `uploaded`.

Was das Programm protokolliert, wie beobachtet:

- **Eine einzelne Datei hochgeladen:** Das Abschlussprotokoll hat genau eine Zeile für sie, `state=FileDeletedOrMoved`, sobald das Programm sie hochgeladen und ins Archiv verschoben hat. Für eine einzelne Datei ist diese Zeile der Erfolg: `uploaded`.
- **Ein Paket angenommen:** Das Abschlussprotokoll hat `state=JobDeletedOrMoved` und etwa zwei Sekunden später `state=JobProtocolEntriesSuccess`, beide mit leerem `category=` und `documentName=ohne Belegtyp`. Ein Paket ist nur mit der zweiten Zeile `uploaded`; nach der ersten bleibt es bis zu einer Minute `waiting` und gilt als `gone`, wenn die zweite bis dahin nicht gekommen ist.
- **Eine Datei abgelehnt:** Das Abschlussprotokoll hat `state=JobCreationFailed` mit Grund und Code des Programms, und die Datei bleibt im überwachten Ordner; das Programm zeigt auf dem Desktop einen Fehlerdialog. Der Eintrag ist `failed`, obwohl die Datei noch da ist. Der Connector nimmt die abgelehnte Datei, die er abgelegt hat, dann wieder aus dem Ordner, und die Datei des Eintrags zeigt `removed_from_folder`, damit das Programm sie nicht weiter versucht und ihr Name frei ist; derselbe Dateiname wurde Minuten später für ein anderes Unternehmen angenommen. Nur `JobCreationFailed` ist eine Ablehnung. Jeder andere Zustand, der auf `Failed` endet und von denen keiner beobachtet wurde, steht an der Datei als `last_problem` mit Zeit, Einzelheiten und Code und ändert weder den Zustand noch den Ordner. Eine Ablehnung, die innerhalb von zwei Sekunden nach der Ablage einer Datei gestempelt ist, die einem früheren Eintrag gleichen Namens und Ordners folgt, kann zum früheren gehören; eine solche Ablehnung wird an der neuen Datei weder gezeigt noch befolgt, und war es doch ihre eigene, bleibt die Datei als `waiting` im Ordner.
- **Dauer:** Eine einzelne Datei war fünf bis elf Sekunden nach dem Aufruf im Archiv; ein Paket hatte sein Endergebnis nach etwa zehn Sekunden, einmal nach 33 Sekunden.

Eine abgelehnte Datei sieht so aus:

![Eine Datei, die das Upload-Programm abgelehnt hat](../bilder/connector-failed.svg)

Der Zustand kommt aus dem Ergebnisprotokoll, je Unternehmen: Eine Zeile zählt für eine Datei, wenn sie das Unternehmen des Eintrags und den Namen der Datei nennt, in `documentName=` den Ordner des Eintrags nennt (oder keinen) und in das Fenster des Eintrags fällt: ab der Sekunde der Ablage, weniger zwei Sekunden, bis zur Ablage des nächsten Eintrags gleichen Namens im selben Ordner desselben Unternehmens. Von den zählenden Zeilen entscheidet die neueste Ablehnung oder der neueste Erfolg; eine Zeile, dass die Datei gelöscht oder verschoben wurde, zählt nur, wenn es keins von beidem gibt, und nie für ein Paket, und macht darum nie aus einer Ablehnung einen Upload. Ein einmal gelesenes Ergebnis bleibt beim Eintrag gespeichert, damit es die Rotation des Protokolls übersteht; nur eine neuere Ablehnung oder ein neuerer Erfolg ersetzt es. Eine Datei gleichen Inhalts im Archiv entscheidet nichts, denn derselbe Beleg kann für ein anderes Unternehmen hochgeladen worden sein. Eine Ablehnung für ein Unternehmen berührt nie die Einträge eines anderen.

`placing` ist der kurze Zustand zwischen dem Schreiben des Datensatzes und dem Verlinken der Dateien: Datensatz, Schlüssel und das Ende des Fensters des früheren Eintrags werden geschrieben und synchronisiert, bevor etwas im überwachten Ordner erscheint, und jede gestagte Datei wird markiert, sobald sie verlinkt ist. Ein Start nach einem Anhalten regelt einen solchen Eintrag aus dem Gestagten: Eine Datei, die noch im Ordner liegt, ist `waiting`, eine verlinkte, aber verschwundene Datei kann hochgeladen sein und ist `gone`, eine nie verlinkte ist `not_placed`. Eintrag und Schlüssel bleiben, solange eine Datei verlinkt wurde; nur wenn keine verlinkt wurde, ist der Eintrag `not_placed` (`error` `interrupted`) und sein Schlüssel wieder frei, und dabei wird nie etwas aus einem überwachten Ordner entfernt. Der Staging-Ordner eines Eintrags wird angelegt, bevor sein Datensatz geschrieben wird, und erst entfernt, wenn jede Datei verlinkt ist; ein Eintrag ohne ihn hatte also alle Dateien verlinkt, und Staging-Ordner, die kein Datensatz nennt, werden beim Start entfernt.

### Das Ergebnisprotokoll

Das Upload-Programm schreibt drei Protokolldateien am Tag, `final<yyyymmdd>.log`, `state<yyyymmdd>.log` und `details<yyyymmdd>.log`; der Desktop kopiert die neuesten nach `log/` im Status-Volume. Nur das Abschlussprotokoll trägt Ergebnisse, darum liest der Connector allein `final*.log`; das Zustandsprotokoll zeigt die Schritte eines Uploads (`Undefined`, `WaitForUpload`, `Uploading`) und wird nicht gelesen. Der Hersteller dokumentiert das Format nicht. Beobachtete Zeilen sehen so aus, mit erfundenen Nummern, in der Ortszeit des Desktops:

```
30.12.26 13:02:12.525 INF mandant=1001-1 category=other_documents documentName=Sonstige file=TEST_SO_0001.pdf state=FileDeletedOrMoved
… mandant=29098-55003 category= documentName=ohne Belegtyp file=package-x.zip state=JobCreationFailed details=<Grund> @@#DCO01301
… mandant=29098-55003 category= documentName=ohne Belegtyp file=package-y.zip state=JobProtocolEntriesSuccess
```

`category=` ist für den Ordner ohne Belegart leer.

Der Connector liest sie tolerant:

- Eine Zeile zählt, wenn sie mit einem Zeitstempel beginnt, den er lesen kann (das beobachtete `30.12.26 13:02:12.525` und auch `30.12.2026 14:05:12`, `2026-12-30 14:05:12,431` oder `2026-12-30T14:05:12Z`, wahlweise in eckigen Klammern, mit oder ohne Bruchteil und Versatz; eine Stufe wie `INF` darf folgen), und `mandant=`, `file=` und einen der drei Zustände trägt. Jede andere Zeile wird übersprungen.
- Tokens sind `key=value`-Paare in beliebiger Reihenfolge; jeder Wert reicht bis zum nächsten `key=`. `details=` reicht bis `@@#` oder bis zum Zeilenende, und der Code ist das Wort nach `@@#`.
- Das Unternehmen wird ohne führende Nullen verglichen, der Dateiname ohne seinen Ordner und ohne Groß- und Kleinschreibung.
- Ein Zeitstempel ohne Versatz wird in `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` gelesen.
- Eine Datei wird als UTF-16 gelesen, wenn sie mit dessen Byte Order Mark beginnt, als UTF-8, wenn sie gültiges UTF-8 ist, und sonst als Windows-1252.

## Health

`/actuator/health/liveness` und `/actuator/health/readiness` brauchen kein Token und antworten `{"status":"UP"}`; sie hängen weder vom Upload-Programm noch von einem Unternehmen ab. Die Komponente `links` prüft beim Start und danach höchstens einmal je Minute, ohne etwas in den überwachten Ordnern anzulegen, dass jeder Ordner jedes erlaubten Unternehmens auf demselben Gerät liegt wie der Staging-Ordner und für den Connector beschreibbar ist. Eine Belegart, deren Ordner durchfällt, wird mit 503 `folder_not_usable` abgelehnt, nachdem der Idempotenzschlüssel geprüft wurde, sodass die Wiederholung eines schon abgelegten Eintrags weiter ihr 200 bekommt; das Unternehmen zeigt die Ordner und Gründe unter `unusable_folders` in `GET /v1/companies/{company}` und `folders_usable: false` in `GET /v1`; seine anderen Belegarten und jedes andere Unternehmen arbeiten weiter. Dasselbe Gerät beweist nicht, dass ein Link geht, denn zwei Mounts eines Dateisystems verweigern ihn auch; die Ablage lehnt dann mit demselben Code ab, und der Eintrag ist `not_placed`.

`/actuator/health` braucht das Token. Seine Komponente `watcher` ist oben, solange das Upload-Programm läuft, und zeigt den Prozess des Programms, die Anmeldung, wie der Desktop sie in `session.json` meldet (nie eine Zugangsinformation), den Einrichtungszustand des Desktops, die erlaubten Unternehmen mit Ordner mit ihren Arten und Ordnernamen und unter `missingCompanies` die erlaubten Unternehmen ohne Ordner:

![Die Health-Antwort](../bilder/connector-health.svg)

## Neustart und Aktualisierung

- **Neustart.** Der Connector hält keinen Zustand im Speicher, auf den es ankommt: Seine Datensätze sind Dateien in `KANZLEIBOTE_RECORDS`, atomar geschrieben. Nach einem Neustart ist jeder Eintrag da, ein wiederholter Aufruf mit demselben Schlüssel antwortet weiter 200 ohne zweite Kopie, und die Zustände werden neu aus dem Ordner und dem Ergebnisprotokoll abgeleitet. Ein vor dem Neustart gelesenes Ergebnis bleibt, auch wenn sein Protokoll inzwischen rotiert ist.
- **Änderungen der Konfiguration** wirken beim nächsten Start. Änderungen im Ordnerbaum, etwa ein neues Unternehmen oder ein neuer Belegart-Ordner, wirken beim nächsten Aufruf.
- **Aktualisierung.** Image oder Programm ersetzen und neu starten; die Datensätze bleiben. Vorher den Eintrag der Version im [Änderungsprotokoll](../../CHANGELOG.de.md) lesen. Die Schnittstelle behält ihre Nummer `1`, solange sie sich nur kompatibel ändert.

## Sicherheit

- **Das Token** kommt aus der Umgebung oder aus einer Datei, wird in konstanter Zeit verglichen und nie protokolliert oder angezeigt. Jeder Aufruf außer den beiden Proben braucht es.
- **Nichts wird ohne Erlaubnis genutzt.** Ein im Baum gefundenes Unternehmen wird nur genutzt, wenn es in `KANZLEIBOTE_COMPANIES_ALLOWED` steht.
- **Der Connector bindet das Wine-Präfix nie ein**, in dem das Upload-Programm die Anmeldung aufbewahrt. Er liest nur das Status-Volume, das der Desktop schreibt: den Einrichtungszustand, Anzahl und Schreibzeit der Zugangseinträge (nie ihre Werte) und die Kopien des Ergebnisprotokolls.
- **Seine Datensätze gehören ihm.** Datensätze, Schlüssel und Verzeichnisse liegen in `KANZLEIBOTE_RECORDS`, auf einem eigenen Volume, nur für den Benutzer des Connectors lesbar; nur die abgelegten Dateien und ihr Staging-Ordner werden mit dem Desktop geteilt.
- **Aufrufe ohne gültiges Token werden protokolliert**, höchstens eine Zeile je Minute mit ihrer Zahl, Adresse und Pfad des letzten Aufrufers, nie mit dem gesendeten Header. `Bearer` wird ohne Groß- und Kleinschreibung erkannt.
- **Jeder Fehler antwortet in einer Form**, `{"error": code, "message": text}`: die eigenen Codes des Connectors, die `openapi.yaml` auflistet, und für Fehler der HTTP-Schicht der Name des Status, etwa `not_found` oder `method_not_allowed`; ein unerwarteter Fehler ist `internal_error` ohne Einzelheiten.
- **Er läuft als eigener Benutzer** (uid 1001) in der Gruppe des Desktop-Benutzers (gid 1000). Als anderer Benutzer kann er die Dateien der Desktop-Prozesse über den geteilten PID-Namensraum nicht lesen. Jede Datei, die er im Dokumenten-Volume anlegt, bekommt 0660 und jeder Ordner 2770, unabhängig von der umask, damit das Upload-Programm sie lesen, verschieben und löschen kann; er erwartet, dass Statusdateien und Protokolle für die Gruppe lesbar sind (0640).
- **Das Image** läuft auf einer Distroless-Basis mit schreibgeschütztem Wurzeldateisystem, einem tmpfs auf `/tmp`, ohne Capabilities und ohne neue Privilegien, was der Smoke-Test prüft.
- **Er lauscht auf Loopback**, sofern nicht anders konfiguriert. Von einem anderen Host aus nur über einen Tunnel oder einen Proxy mit TLS erreichen.

## Fehlersuche

| Was man sieht | Was es bedeutet, was zu tun ist |
|---|---|
| 404 `unknown_company` für ein erwartetes Unternehmen | sein Ordner fehlt unter `KANZLEIBOTE_COMPANIES_BASE`, oder er folgt einem anderen Schema (mit dem Namen des Unternehmens): im Upload-Programm „Beraternummer - Mandantennummer" einstellen; `GET /v1/companies` zeigt, was gefunden wird |
| 403 `company_not_allowed` | das Unternehmen in `KANZLEIBOTE_COMPANIES_ALLOWED` eintragen und neu starten |
| 404 `kind_not_offered` | das Unternehmen hat im Upload-Programm keinen Ordner dieser Belegart; `GET /v1/companies/{company}` listet seine Arten |
| ein erlaubtes Unternehmen unter `missingCompanies` in der Health | sein Ordner existiert (noch) nicht; das Upload-Programm legt ihn nach der Anmeldung an |
| 409 `name_in_use` | eine gleichnamige Datei wartet noch im Ordner; dem Beleg einen eindeutigen Namen geben |
| ein Eintrag bleibt `waiting` | das Upload-Programm läuft nicht, ist nicht angemeldet oder sein automatischer Upload ist aus; siehe die Health-Komponente `watcher` |
| ein Eintrag ist `gone` und bleibt es | die Datei hat den Ordner ohne Zeile im kopierten Ergebnisprotokoll verlassen: prüfen, dass `KANZLEIBOTE_WATCHER_LOG_DIRECTORY` auf `log/` des Desktops zeigt und beide Container dieselbe Zeitzone haben |
| `failed` mit Grund und Code | das Upload-Programm hat die Datei abgelehnt; der Grund ist der eigene Text des Programms. Die Ursache im Beleg oder in der Belegablage des Herstellers beheben und mit neuem Schlüssel erneut senden |
| die Health-Komponente `watcher` ist `DOWN` | das Upload-Programm läuft nicht, oder der Connector teilt den PID-Namensraum des Desktops nicht |
| der Connector startet nicht | das Log nennt die Einstellung: Token fehlt oder doppelt, ein erlaubtes Unternehmen, das kein `Berater-Mandant` ist, eine Basis außerhalb des Dokumentenordners |

**Bekannte Fehler.** Eine abgelehnte Datei bleibt im überwachten Ordner, bis jemand sie entfernt, und das Programm zeigt für sie einen Fehlerdialog. Eine Zeile des Abschlussprotokolls in einer Form, die der Parser nicht kennt, wird übersprungen, und die Datei bleibt dann `waiting` oder `gone`.

**Das Archiv.** Das Programm verschiebt eine hochgeladene Datei nach `<Archiv>/<Berater>-<Mandant>-Archiv/<Belegart>-Archiv/<Name>-<yymmdd>-<hhmmss>.<Endung>`, mit einem Zeitstempel umbenannt. Der Connector nutzt das Archiv nicht für den Zustand.

## Bilder dieser Seite

Die Bilder entstehen aus einem echten Lauf des Jars mit erfundenen Daten, nie von Hand: `scripts/make_connector_pictures.sh` startet das Jar gegen einen temporären Ordner mit zwei erfundenen Unternehmen, macht die oben gezeigten Aufrufe und zeichnet die Antworten mit `scripts/render_terminal.py` nach `docs/bilder/connector-*.svg`. Es läuft in der Wurzel des Repositorys mit Java 25, curl und Python 3; ohne Argument baut es zuerst das Jar.

## Entwicklung

In `connector/`:

```sh
./gradlew check            # JUnit, Spotless (google-java-format), JaCoCo: 100 % der Zeilen und Zweige
./gradlew bootJar          # build/libs/kanzleibote-connector-*.jar
docker build -f Containerfile -t kanzleibote-connector:local .     # Native Image
../.github/scripts/connector-smoke-test.sh kanzleibote-connector:local   # oder: --program build/libs/*.jar
```

Der Native-Image-Builder ist auf 6 GB Heap begrenzt. Der CI-Workflow `connector.yml` führt die Tests aus, baut Image und natives Programm auf Runnern für `amd64` und `arm64` und das ausführbare Jar, startet jedes mit dem Smoke-Test, prüft den glibc-Bedarf der Programme gegen [Ohne Container betreiben](ohne-container.md) und behält die nach der Version benannten Dateien mit ihren `SHA256SUMS` als Artefakte. Er pusht und veröffentlicht nichts.

## Bekannte Grenzen

- **Eine abgelehnte Datei wird zurückgenommen, wenn der Eintrag gelesen wird.** Es gibt keine geplante Auffrischung offener Einträge; bis ein Aufrufer den Eintrag oder die Liste liest, bleibt eine abgelehnte Datei im Ordner.
- **Ein Anhalten direkt nach einem Link.** Hält der Connector zwischen dem Verlinken einer Datei und ihrer Markierung im Staging an, und löscht das Programm die Datei genau in diesem Moment, zählt der nächste Start sie als nie abgelegt und gibt den Schlüssel frei, obwohl das Programm sie hat.
- **Späte Ablehnungen.** Ob eine Ablehnung innerhalb von zwei Sekunden zur früheren oder zur neuen Datei gleichen Namens gehört, lässt sich dem Abschlussprotokoll nicht entnehmen; für die neue Datei wird sie übergangen.

## Nicht geprüft

- **Die Ordnernamen aller Belegarten.** Gesehen sind bisher die sieben in der Tabelle; andere stehen unter `unknown_folders`.
- **Andere Endzustände.** Das Abschlussprotokoll eines echten Tages enthielt nur `FileDeletedOrMoved`, `JobDeletedOrMoved`, `JobCreationFailed` und `JobProtocolEntriesSuccess`; das Zustandsprotokoll, das der Connector nicht liest, zeigte `Undefined`, `WaitForUpload`, `Uploading`, `UploadSucceeded`, `FileDeletedOrMoved`, `JobCreating`, `JobCreated`, `JobFinalizing`, `JobFinalized` und `JobGetStatusSucceeded`. Kein anderer Fehler als `JobCreationFailed` wurde gesehen.
