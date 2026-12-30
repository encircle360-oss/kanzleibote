<!-- translated from docs/en/connector.md sha256 ad54c2c837d679da316287c03ffa2320e693a4b60cc9b57a10417353f1105bd5 -->
# Kanzleibote Connector

[English](../en/connector.md)

Der Kanzleibote Connector ist ein kleiner HTTP-Dienst. Ein System übergibt ihm einen Beleg für ein Unternehmen; der Connector prüft die Datei und übergibt sie in dem Modus, den seine Konfiguration für dieses Unternehmen und diese Art festlegt: Im Ordner-Modus legt er die Datei atomar in den Ordner, den die eigene Kopie des Upload-Programms des Herstellers für dieses Unternehmen und diese Belegart überwacht, im Mail-Modus sendet er den Beleg per E-Mail an die Upload-Adresse der Belegablage des Unternehmens ([Modi](#modi)). Das Upload-Programm, vom Unternehmen selbst mit der persönlichen Anmeldung einer seiner Personen betrieben, lädt sie hoch. Der Connector liest das Ergebnisprotokoll des Programms und meldet je Datei, ob sie wartet, hochgeladen oder abgelehnt ist, mit dem Grund und dem Code, die das Programm protokolliert hat.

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
| `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` | keine | die Unternehmen, deren Belegablage auf der vorigen Version ist, die einzigen, die die Art package nehmen, durch Kommas getrennt |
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

Ein Unternehmen bietet nur die Arten an, für die es Ordner hat; die Menge ist je Unternehmen verschieden. Ein Aufruf für eine Art, die das Unternehmen nicht anbietet, wird mit 404 `kind_not_offered` abgelehnt. Ein Unterordner mit anderem Namen steht unter `unknown_folders` und wird nie genutzt; fügt der Hersteller eine Belegart hinzu, lernt der Connector ihren Schlüssel in einer neuen Version.

`GET /v1/companies` listet jeden gefundenen Unternehmensordner, erlaubt oder nicht, mit seinen Arten und Ordnernamen; `GET /v1/companies/{company}` zeigt einen:

![Ein Unternehmen mit seinen Arten](../bilder/connector-company.svg)

## Modi

Der Connector ist der eine Übergabedienst für alle Unternehmen eines Benutzers. Allein die Konfiguration entscheidet je erlaubtem Unternehmen und je Art, wie ein Beleg übergeben wird; ein Aufruf nennt nur Unternehmen und Art und kann den Modus nicht wählen. Beide Modi können zugleich an sein, jeder für sich:

| Modus | Schalter | Was er tut | Braucht |
|---|---|---|---|
| `folder` | `KANZLEIBOTE_MODES_FOLDER_ENABLED` (Vorgabe `true`) | legt die Datei in den Ordner, den die Kopie des Upload-Programms des Benutzers für Unternehmen und Art überwacht | einen Desktop je angemeldeter Person, Dokumenten- und Status-Volume |
| `mail` | `KANZLEIBOTE_MODES_MAIL_ENABLED` (Vorgabe `false`) | sendet den Beleg per E-Mail an die Upload-Adresse der Belegablage des Unternehmens für diese Art | einen SMTP-Server und die Upload-Adressen; keinen Desktop |

Eine Art, die für ein Unternehmen im Mail-Modus konfiguriert ist, wird per Mail bedient; jede andere Art, die der Ordner des Unternehmens anbietet, über den Ordner. Die Antworten von `GET /v1`, `GET /v1/companies` und die Health-Komponente `delivery` nennen den Modus jedes erlaubten Unternehmens und jeder Art. Mit dem Mail-Modus allein startet der Connector und ist gesund ohne Desktop, Status-Volume, überwachten Ordner oder geteilten PID-Namensraum; er braucht nur ein beschreibbares `KANZLEIBOTE_RECORDS` für seine Datensätze und seinen Postausgang.

**Version der Belegablage.** Die Art `package` (Belege mit IDs im Format der XML-Schnittstelle des Herstellers) gibt es nur in der vorigen Version der Belegablage. Sie wird nur für Unternehmen angeboten, die in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` stehen; für jedes andere Unternehmen wird ein Paket mit 409 `kind_not_supported_by_store` abgelehnt. Der Mail-Modus nimmt nie ein Paket.

### Ordner-Modus und mehrere Standorte

Ein Desktop hält die Anmeldung einer Person und bedient jedes Unternehmen, das diese Person bedienen darf. Unternehmen, die die Anmeldung einer anderen Person brauchen, brauchen einen zweiten Desktop. Ein Connector bedient mehrere Desktops als Ordner-Standorte: Der Standard-Standort kommt aus `KANZLEIBOTE_ROOT`, `KANZLEIBOTE_COMPANIES_BASE` und `KANZLEIBOTE_WATCHER_*`; weitere Standorte stehen unter `kanzleibote.modes.folder.sites`:

```yaml
kanzleibote:
  modes:
    folder:
      sites:
        - name: second                      # Kleinbuchstaben, Ziffern, Bindestriche
          root: /data/second/docs           # das Dokumenten-Volume des zweiten Desktops
          companies-base: /data/second/docs/belege   # Vorgabe <root>/belege
          status: /data/second/status
          log-directory: /data/second/status/log
          log-time-zone: Europe/Berlin       # Pflicht für jeden Standort
          # proc und process-name nur, wenn der Connector den PID-Namensraum dieses Desktops teilt;
          # ohne sie zeigt die Health nur die Statusdateien des Standorts
```

Jedes Unternehmen gehört zu dem Standort, dessen Basis seinen Ordner enthält. Ein Unternehmen, das auf zwei Standorten gefunden wird, wird auf keinem genutzt und mit 409 `company_on_two_sites` abgelehnt; die Health listet es unter `conflictingCompanies`. Jeder Standort hat seinen eigenen Staging-Ordner unter seinem eigenen Root, auf dem Dateisystem seiner überwachten Ordner. Bisher ist nur ein Standort von Ende zu Ende geprüft.

### Mail-Modus

Der Connector sendet jeden Beleg als einzigen Anhang einer Mail an die Upload-Adresse, die der Hersteller der Belegablage des Unternehmens für diese Art gibt. Die Adressen stehen in einer Konfigurationsdatei, weil ihre Schlüssel sich nicht als Variablen schreiben lassen:

```yaml
# /config/application.yaml, gelesen mit SPRING_CONFIG_ADDITIONAL_LOCATION=file:/config/
kanzleibote:
  modes:
    mail:
      companies:
        "[1001-1]":
          kinds:
            invoice-in: <Upload-Adresse von 1001-1 für Rechnungseingang>
            cash: <Upload-Adresse von 1001-1 für Kasse>
        "[29098-55003]":
          kinds:
            invoice-in: <Upload-Adresse von 29098-55003 für Rechnungseingang>
```

Jedes dort genannte Unternehmen muss erlaubt sein. Der SMTP-Server und der Absender:

| Variable | Vorgabe | Bedeutung |
|---|---|---|
| `KANZLEIBOTE_MODES_MAIL_SMTP_HOST` | – | der SMTP-Server |
| `KANZLEIBOTE_MODES_MAIL_SMTP_PORT` | `587` | sein Port |
| `KANZLEIBOTE_MODES_MAIL_SMTP_TLS` | `starttls` | `starttls` (Pflicht, bevor etwas gesendet wird), `implicit` (TLS ab dem ersten Byte) oder `none` |
| `KANZLEIBOTE_MODES_MAIL_SMTP_ALLOW_PLAIN` | `false` | muss für `none` `true` sein; sonst verweigert der Connector den Start |
| `KANZLEIBOTE_MODES_MAIL_SMTP_USERNAME` | – | die Anmeldung am Server; keine, wenn nicht gesetzt |
| `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD` | – | ihr Passwort; oder `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE` mit dem Passwort in einer Zeile, nie beides |
| `KANZLEIBOTE_MODES_MAIL_SMTP_FROM` | – | die Absenderadresse |
| `KANZLEIBOTE_MODES_MAIL_LIMITS_MAX_BYTES` | `20MB` | die größte Mail, mit kodiertem Anhang |
| `KANZLEIBOTE_MODES_MAIL_LIMITS_MAX_ATTACHMENTS` | `10` | die meisten Anhänge je Mail |
| `KANZLEIBOTE_MODES_MAIL_RETRY_ATTEMPTS` | `5` | wie oft eine Mail versucht wird |
| `KANZLEIBOTE_MODES_MAIL_RETRY_BACKOFF` | `1m` | die Wartezeit nach dem ersten gescheiterten Versuch, nach jedem weiteren verdoppelt |
| `KANZLEIBOTE_MODES_MAIL_POLL_INTERVAL` | `5s` | wie oft der Postausgang nach fälligen Mails sieht |

Die beiden Grenzen sind, was Nutzer der Belegablage berichten, etwa 20 MB je Mail und etwa zehn Anhänge; der Hersteller hat sie nicht bestätigt. Eine Mail ist größer als ihr Beleg, weil der Anhang kodiert wird: Ein Beleg von etwa 15 MB ist das Meiste, was in 20 MB passt.

Ein gemailter Eintrag, wie der Connector ihn meldet, sobald der Mailserver die Mail angenommen hat:

![Ein gemailter Eintrag](../bilder/connector-mail-item.svg)

Was der Mail-Modus nimmt und was er nicht kann:

- **Nur PDF und TIFF.** Die Belegablage liest Anhänge dieser Typen; eine PDF-E-Rechnung mit eingebettetem XML ist ein PDF. Eine reine XML-Datei wird mit 415 `unsupported_type_for_mail` abgelehnt, eine Mail über der Grenze mit 413 `too_large_for_mail`. Ein ZIP aus PDF- und TIFF-Dateien wird entpackt, eine Mail je Beleg.
- **Ein Beleg je Mail.** Mehrere Belege in einer Mail zu bündeln, wird noch nicht angeboten.
- **Keine IDs, keine Verknüpfung mit Buchungen.** Ein gemailter Beleg trägt keine Beleg-ID, ist also mit keiner Buchung verknüpft; die Art `package` und ihre Beschreibungsdatei werden abgelehnt.
- **Nur, was der Mailserver sagt.** Der Connector weiß, ob sein Mailserver eine Mail angenommen oder abgelehnt hat; ob die Mail die Belegablage erreicht hat, lässt sich in diesem Modus nicht wissen, und kein Zustand behauptet es.
- **Dieselben Prüfungen vorher.** Typ nach Inhalt, Größe, Dateiname und Idempotenzschlüssel werden geprüft, bevor etwas gespeichert wird; ein wiederholter Aufruf sendet nie eine zweite Mail.
- **Ein gespeicherter Postausgang.** Der Eintrag und eine Kopie jedes Belegs werden gespeichert, bevor der Aufruf zurückkehrt, nur für den Eigentümer lesbar, und die Kopie wird entfernt, sobald ihre Mail angenommen oder aufgegeben ist. Neue Versuche überstehen einen Neustart. Ein Versuch wird markiert, bevor seine Mail hinausgeht; hält der Connector währenddessen an, wird die Datei `interrupted` und nie erneut gesendet, weil unbekannt ist, ob der Server sie angenommen hat.
- **Keine Adressen im Log.** Das Log nennt Eintrag, Dateiname, Unternehmen, Art und Ergebnis, nie eine Adresse oder einen Inhalt; Beschreibung und Health zeigen nie eine Adresse. Die `reply` einer abgelehnten Mail ist der eigene Text des Mailservers und kann die Upload-Adresse nennen; sie steht im Eintrag, weil der Aufrufer das Unternehmen selbst ist, und wird nie protokolliert.
- **Versuche, die nicht fertig wurden.** Der Postausgang synchronisiert jede Kopie und ihren Ordner, bevor der Eintrag gespeichert wird, und die Markierung eines Versuchs, bevor die Mail hinausgeht. Ein Versuch, der beim nächsten Lauf des Postausgangs oder beim Start des Connectors noch markiert ist, wurde nicht fertig: Die Datei wird `interrupted` und nicht erneut gesendet. Die Wartezeit zwischen zwei Versuchen beträgt höchstens sechs Stunden. Eintrag, sein Platz im Index des Unternehmens und der Schlüssel werden vor der Markierung geschrieben, mit der der Postausgang ihn sendet; ein Start nach einem Anhalten dazwischen sendet den Eintrag, wenn sein Schlüssel geschrieben war, und markiert ihn sonst `not_sent` mit `error` `interrupted`, sodass ein Aufruf nie zu zwei Mails führt. Der Postausgang liest nur die Einträge, die noch eine Mail zu senden haben. Beim Start werden Kopien entfernt, deren Eintrag nichts mehr zu senden hat oder die zu keinem Eintrag gehören.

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
| `sending` | Mail-Modus: die Mail wartet auf ihren ersten oder einen weiteren Versuch |
| `accepted` | Mail-Modus: der Mailserver hat die Mail angenommen, um `accepted_at`; ob sie die Belegablage erreicht hat, ist unbekannt |
| `failed` (Mail) | Mail-Modus: der Mailserver hat die Mail abgelehnt, mit `reply_code` und `reply`; eine 5xx-Antwort sofort, eine 4xx-Antwort nach dem letzten Versuch |
| `not_sent` | Mail-Modus: in allen Versuchen hat kein Mailserver geantwortet; `reason` sagt warum |
| `interrupted` | Mail-Modus: der Connector hat während eines Versuchs angehalten; ob die Mail angenommen wurde, ist unbekannt, darum wird sie nicht erneut gesendet |

Jeder Eintrag nennt seinen `mode`. Ein Eintrag hat den dringendsten Zustand seiner Dateien, in der Reihenfolge `not_placed`, `not_sent`, `failed`, `interrupted`, `waiting`, `sending`, `gone`, `uploaded`, `accepted`.

Was das Programm protokolliert, wie beobachtet:

- **Eine einzelne Datei hochgeladen:** Das Abschlussprotokoll hat genau eine Zeile für sie, `state=FileDeletedOrMoved`, sobald das Programm sie hochgeladen und ins Archiv verschoben hat. Für eine einzelne Datei ist diese Zeile der Erfolg: `uploaded`.
- **Ein Paket angenommen:** Das Abschlussprotokoll hat `state=JobDeletedOrMoved` und etwa zwei Sekunden später `state=JobProtocolEntriesSuccess`, beide mit leerem `category=` und `documentName=ohne Belegtyp`. Ein Paket ist nur mit der zweiten Zeile `uploaded`; nach der ersten bleibt es bis zu zehn Minuten `waiting` (ein beobachteter Fall brauchte 33 Sekunden) und gilt als `gone`, wenn die zweite bis dahin nicht gekommen ist. Dieses `gone` ist nicht endgültig: Eine später eintreffende Protokollzeile macht das Paket noch `uploaded`.
- **Eine Datei abgelehnt:** Das Abschlussprotokoll hat `state=JobCreationFailed` mit Grund und Code des Programms, und die Datei bleibt im überwachten Ordner; das Programm zeigt auf dem Desktop einen Fehlerdialog. Der Eintrag ist `failed`, obwohl die Datei noch da ist. Der Connector nimmt die abgelehnte Datei, die er abgelegt hat, dann wieder aus dem Ordner, und die Datei des Eintrags zeigt `removed_from_folder`, damit das Programm sie nicht weiter versucht und ihr Name frei ist; derselbe Dateiname wurde Minuten später für ein anderes Unternehmen angenommen. Nur `JobCreationFailed` ist eine Ablehnung. Jeder andere Zustand, der auf `Failed` endet und von denen keiner beobachtet wurde, steht an der Datei als `last_problem` mit Zeit, Einzelheiten und Code und ändert weder den Zustand noch den Ordner. Eine Ablehnung, die innerhalb von zwei Sekunden nach der Ablage einer Datei gestempelt ist, die einem früheren Eintrag gleichen Namens und Ordners folgt, kann zum früheren gehören; eine solche Ablehnung wird an der neuen Datei weder gezeigt noch befolgt, und war es doch ihre eigene, bleibt die Datei als `waiting` im Ordner.
- **Dauer:** Eine einzelne Datei war fünf bis elf Sekunden nach dem Aufruf im Archiv; ein Paket hatte sein Endergebnis nach etwa zehn Sekunden, einmal nach 33 Sekunden.

Eine abgelehnte Datei sieht so aus:

![Eine Datei, die das Upload-Programm abgelehnt hat](../bilder/connector-failed.svg)

Der Zustand kommt aus dem Ergebnisprotokoll, je Unternehmen: Eine Zeile zählt für eine Datei, wenn sie das Unternehmen des Eintrags und den Namen der Datei nennt, in `documentName=` den Ordner des Eintrags nennt (oder keinen) und in das Fenster des Eintrags fällt: ab der Sekunde der Ablage, weniger zwei Sekunden, bis zur Ablage des nächsten Eintrags gleichen Namens im selben Ordner desselben Unternehmens. Von den zählenden Zeilen entscheidet die neueste Ablehnung oder der neueste Erfolg; eine Zeile, dass die Datei gelöscht oder verschoben wurde, zählt nur, wenn es keins von beidem gibt, und nie für ein Paket, und macht darum nie aus einer Ablehnung einen Upload. Ein einmal gelesenes Ergebnis bleibt beim Eintrag gespeichert, damit es die Rotation des Protokolls übersteht; nur eine neuere Ablehnung oder ein neuerer Erfolg ersetzt es. Eine Datei gleichen Inhalts im Archiv entscheidet nichts, denn derselbe Beleg kann für ein anderes Unternehmen hochgeladen worden sein. Eine Ablehnung für ein Unternehmen berührt nie die Einträge eines anderen.

`placing` ist der kurze Zustand zwischen dem Schreiben des Datensatzes und dem Verlinken der Dateien: Datensatz, Schlüssel und das Ende des Fensters des früheren Eintrags werden geschrieben und synchronisiert, bevor etwas im überwachten Ordner erscheint, und jede gestagte Datei wird markiert, sobald sie verlinkt ist. Ein Start nach einem Anhalten regelt einen solchen Eintrag aus dem Gestagten: Eine Datei, die noch im Ordner liegt, ist `waiting`, eine verlinkte, aber verschwundene Datei kann hochgeladen sein und ist `gone`, eine nie verlinkte ist `not_placed`. Eintrag und Schlüssel bleiben, solange eine Datei verlinkt wurde; nur wenn keine verlinkt wurde, ist der Eintrag `not_placed` (`error` `interrupted`) und sein Schlüssel wieder frei, und dabei wird nie etwas aus einem überwachten Ordner entfernt. Der Staging-Ordner eines Eintrags wird angelegt, bevor sein Datensatz geschrieben wird, und erst entfernt, wenn jede Datei verlinkt ist; ein Eintrag ohne ihn hatte also alle Dateien verlinkt, und Staging-Ordner, die kein Datensatz nennt, werden beim Start entfernt. Ein Staging-Ordner wird umbenannt, bevor seine Dateien gelöscht werden, sodass ein Anhalten während des Entfernens nie einen Ordner hinterlässt, der scheinbar nicht verlinkte Dateien enthält. Schlägt ein Schreibvorgang fehl, wird der Eintrag als `not_placed` gespeichert, bevor seine verlinkten Dateien aus dem Ordner genommen werden; schlägt dieses Speichern fehl, bleiben die Dateien und der Staging-Ordner, und der nächste Start regelt den Eintrag aus ihnen.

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

`/actuator/health` braucht das Token. Es hat zwei eigene Komponenten:

- `delivery`, immer oben: die eingeschalteten `modes`; je erlaubtem Unternehmen und Art der Modus, der sie bedient, im Ordner-Modus mit Standort und Ordner und nie mit einer Adresse; unter `missingCompanies` die erlaubten Unternehmen, die weder ein Ordner-Standort noch die Mail-Konfiguration kennt; unter `conflictingCompanies` die Unternehmen, die auf zwei Ordner-Standorten gefunden wurden. Ein Problem eines Unternehmens blockiert nie ein anderes.
- `watcher`, nur mit dem Ordner-Modus: je Ordner-Standort, ob sein Upload-Programm läuft (wenn der Connector den PID-Namensraum dieses Desktops teilt), die Anmeldung, wie der Desktop sie in `session.json` meldet (nie eine Zugangsinformation), und der Einrichtungszustand des Desktops. Sie ist unten, solange das Programm eines Standorts nicht läuft.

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
| ein Mail-Eintrag bleibt `sending` | der Mailserver hat mit 4xx oder gar nicht geantwortet; der Eintrag zeigt `reply_code`, `reply` oder `reason` und `next_attempt_at` |
| ein Mail-Eintrag ist `failed` mit Antwortcode | der Mailserver hat die Mail abgelehnt; der Antworttext ist der des Servers |
| ein Mail-Eintrag ist `interrupted` | der Connector hat beim Senden angehalten; in der Belegablage prüfen, ob der Beleg angekommen ist, bevor er mit neuem Schlüssel erneut gesendet wird |
| der Connector startet nicht | das Log nennt die Einstellung: Token fehlt oder doppelt, ein erlaubtes Unternehmen, das kein `Berater-Mandant` ist, eine Basis außerhalb des Dokumentenordners |

**Bekannte Fehler.** Eine abgelehnte Datei bleibt im überwachten Ordner, bis jemand sie entfernt, und das Programm zeigt für sie einen Fehlerdialog. Eine Zeile des Abschlussprotokolls in einer Form, die der Parser nicht kennt, wird übersprungen, und die Datei bleibt dann `waiting` oder `gone`.

**Das Archiv.** Das Programm verschiebt eine hochgeladene Datei nach `<Archiv>/<Berater>-<Mandant>-Archiv/<Belegart>-Archiv/<Name>-<yymmdd>-<hhmmss>.<Endung>`, mit einem Zeitstempel umbenannt. Der Connector nutzt das Archiv nicht für den Zustand.

## Bilder dieser Seite

Die Bilder entstehen aus einem echten Lauf des Jars mit erfundenen Daten, nie von Hand: `scripts/make_connector_pictures.sh` startet das Jar gegen einen temporären Ordner mit zwei erfundenen Unternehmen, eine Art des zweiten im Mail-Modus gegen einen kleinen eigenen SMTP-Server auf Loopback, macht die oben gezeigten Aufrufe und zeichnet die Antworten mit `scripts/render_terminal.py` nach `docs/bilder/connector-*.svg`. Es läuft in der Wurzel des Repositorys mit Java 25, curl und Python 3; ohne Argument baut es zuerst das Jar.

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
- **Der Mail-Modus gegen die echte Belegablage.** Der Connector wurde nur mit einem nachgebildeten Mailserver geprüft: TLS, Anmeldung, die Grenzen von etwa 20 MB und zehn Anhängen je Mail und wie die Belegablage die Anhänge liest, wurden nicht gegen den Dienst des Herstellers geprüft.
- **Mehrere Ordner-Standorte von Ende zu Ende.** Nur ein Standort lief mit einem Desktop.
- **Andere Endzustände.** Das Abschlussprotokoll eines echten Tages enthielt nur `FileDeletedOrMoved`, `JobDeletedOrMoved`, `JobCreationFailed` und `JobProtocolEntriesSuccess`; das Zustandsprotokoll, das der Connector nicht liest, zeigte `Undefined`, `WaitForUpload`, `Uploading`, `UploadSucceeded`, `FileDeletedOrMoved`, `JobCreating`, `JobCreated`, `JobFinalizing`, `JobFinalized` und `JobGetStatusSucceeded`. Kein anderer Fehler als `JobCreationFailed` wurde gesehen.
