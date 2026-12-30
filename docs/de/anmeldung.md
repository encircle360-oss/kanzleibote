<!-- translated from docs/en/sign-in.md sha256 83fdbcb6929ee30dc57fee0179531f23dd2a13ecbd4ff6f5c2427bd4c5bfa53a -->
# Anmeldung am Upload-Programm, Schritt für Schritt

[English](../en/sign-in.md)

Einmal nach der Einrichtung, danach etwa alle 30 Tage oder wenn der Connector meldet, dass keine Anmeldung gespeichert ist. Die Anmeldung geschieht immer von Hand, durch eine Person des Unternehmens mit ihrer eigenen persönlichen Anmeldung an den Diensten des Herstellers (SmartLogin oder SmartCard, mit dem Recht „Belege | Standardrechte" für den Bestand des Unternehmens). Nichts in Kanzleibote gibt diese Anmeldung ein, speichert sie in eigenem Namen oder gibt sie weiter. Hintergrund zum Desktop steht auf der Seite [Desktop](desktop.md). Diese Seite gilt für die Desktop-Form; die Mail-Form hat keinen Desktop und keine Anmeldung ([Bereitstellung](bereitstellung.md#welche-form-passt)).

Ein Desktop hält die Anmeldung einer Person. Nach der Anmeldung listet das Upload-Programm die Unternehmen, die diese Person betreuen darf; ein Desktop bedient sie alle, jedes im Connector erlaubt. Unternehmen, die die Anmeldung einer anderen Person brauchen, brauchen einen zweiten Desktop mit eigener Anmeldung ([Bereitstellung](bereitstellung.md#mehrere-unternehmen)).

Die Schritte verwenden die Compose-Datei aus [Bereitstellung](bereitstellung.md); für das Kubernetes-Beispiel weichen die Befehle ab, wie dort beschrieben. Die Bilder der Schritte im Upload-Programm sind gezeichnete Schemata: Die Zahlen in den Bildern sind die Nummern der Schritte, und die Beschriftungen sind die des Programms.

## Vorbereitung (nur beim ersten Mal)

1. In der Datei `.env` neben `deploy/compose/desktop/compose.yaml` den Wert `DESKTOP_ACCEPT_VENDOR_TERMS=yes` setzen. Damit darf der erste Start das Upload-Programm von DATEV und die Microsoft-.NET-Laufzeiten von Microsoft herunterladen und installieren. **Damit nehmen Sie die Nutzungsbedingungen der DATEV ([go.datev.de/agb](https://go.datev.de/agb)) und die Lizenz von Microsoft für die .NET-Laufzeiten ([license-information.md](https://github.com/dotnet/core/blob/main/license-information.md)) an**, siehe [Desktop](desktop.md#erster-start-und-der-annahmeschalter).
2. Im Ordner `deploy/compose/desktop/` ausführen: `docker compose up -d`
3. Etwa zwei Minuten warten. `docker compose logs desktop` muss `desktop-setup: done` zeigen. Ohne den Schalter zeigt es stattdessen, was fehlt, und wartet:

   ![Die Meldung des Desktops ohne den Annahmeschalter](../bilder/desktop-waiting.svg)

## Die Fernansicht öffnen

1. Auf Ihrem eigenen Rechner einen Tunnel zu der Maschine öffnen, auf der der Desktop läuft:
   `ssh -L 6080:127.0.0.1:6080 <benutzer>@<host>`
   (für das Kubernetes-Beispiel: `kubectl port-forward`, siehe [Bereitstellung](bereitstellung.md#kubernetes)).
2. Im Browser öffnen: <http://127.0.0.1:6080/vnc.html>
3. Den Benutzer `desktop` (1) und das Passwort aus `DESKTOP_VIEW_PASSWORD` in `.env` (2) eingeben und bestätigen (3).

   ![Die Passwortabfrage der Fernansicht](../bilder/remote-view-password.de.svg)

4. Auf **Verbinden** klicken (1). Ein zweites Passwort gibt es nicht. Die Zwischenablage zwischen Ihrem Rechner und der Fernansicht ist aus.

   ![Die Verbindungsseite der Fernansicht](../bilder/remote-view-connect.de.svg)

## Anmelden

1. Im Fenster des Upload-Programms die Meldung „Betriebssystem nicht unterstützt" mit **Ignorieren** schließen (1). Zeigt das Programm seinen Neuigkeiten-Dialog, ihn lesen und schließen.
2. Oben auf **Anmelden** klicken (2). Firefox öffnet sich mit der Anmeldeseite des Herstellers.

   ![Schritt 1 und 2 im Upload-Programm](../bilder/program-sign-in.de.svg)

3. **DATEV SmartLogin** wählen (1) und auf **Weiter** klicken (2).
4. Den angezeigten QR-Code (3) mit der App SmartLogin auf Ihrem Telefon scannen und in der App bestätigen.

   ![Schritt 3 und 4 auf der Anmeldeseite](../bilder/program-login.de.svg)

5. Wenn Firefox meldet, dass die Anmeldung abgeschlossen ist: Firefox schließen (Kreuz oben rechts).

## Den Unternehmensordner einrichten (nur beim ersten Mal)

1. Im Upload-Programm Berater und Mandant wählen (1).
2. Den Unternehmensordner anlegen und als Schema für den Ordnernamen **Beraternummer - Mandantennummer** wählen (2). Der Connector findet die Ordner des Unternehmens an diesem Namen, zum Beispiel `29098-55003`.
3. Den Basisordner beim vorgegebenen `D:\belege` lassen (3). Das Programm legt unter dem Unternehmensordner je Belegtyp, den der Belegspeicher des Unternehmens anbietet, einen Unterordner an.

   ![Schritte 1 bis 3 für den Unternehmensordner](../bilder/program-company-folder.de.svg)

4. XML-Pakete brauchen keinen eigenen Ordner: Das Programm holt sie aus dem Ordner „ohne Belegtyp", den es mit dem Unternehmensordner anlegt. Das Unternehmen nur dann in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` eintragen, wenn sein Bestand auf der vorigen Version des Belegspeichers des Herstellers ist; auf der neuen Version werden Pakete abgewiesen ([Desktop](desktop.md#beobachtet)).
5. **Einstellungen** öffnen (1). Unter „Umgang mit hochgeladenen Belegen" muss **Ablegen** gewählt sein (2), mit dem Ordner `D:\archiv` (3). Auf **Speichern** klicken (4).

   ![Schritt 5 in den Einstellungen](../bilder/program-settings.de.svg)

## Das Unternehmen im Connector erlauben

Der Connector bedient nur die Unternehmen, die seine Konfiguration nennt; als Vorgabe keines.

1. Das Unternehmen mit Berater- und Mandantennummer in `KANZLEIBOTE_COMPANIES_ALLOWED` in `.env` eintragen, mehrere durch Kommas getrennt, zum Beispiel `KANZLEIBOTE_COMPANIES_ALLOWED=29098-55003` (für das Kubernetes-Beispiel in `deployment.yaml`).
2. Den Connector neu starten: `docker compose up -d connector`
3. Prüfen, dass der Connector das Unternehmen und seine Ordner findet:

   ```sh
   curl -s -H "Authorization: Bearer <KANZLEIBOTE_API_TOKEN aus .env>" http://127.0.0.1:8090/v1/companies
   ```

   Was die Antwort enthält und wie Dateien eingeliefert werden, steht auf der Seite [Connector](connector.md).

## Das automatische Hochladen einschalten

Erst wenn alles geprüft ist: es von Hand einschalten, oben rechts **Automatisch hochladen** (1); nichts in Kanzleibote schaltet es ein. Von da an lädt das Programm jede Datei hoch, die der Connector in einen überwachten Ordner legt. Der Schalter wird einmal gesetzt und bleibt über Neustarts an. Die Meldung „Betriebssystem nicht unterstützt" bei jedem Start hält Uploads nicht auf.

![Das automatische Hochladen einschalten](../bilder/program-auto-upload.de.svg)

## Prüfen

- Der Gesundheitsstatus des Connectors zeigt, ob das Programm läuft und ob eine Anmeldung gespeichert ist ([Connector](connector.md)).
- Bei der Kanzlei oder im Online-Belegspeicher des Herstellers prüfen, dass hochgeladene Belege angekommen sind.

**Wichtig:** Wer das Volume `kanzleibote-wine` lesen kann, kann die Anmeldung nutzen. Beschränken Sie den Zugang zur Maschine entsprechend ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)).

## Nicht geprüft

Beobachtet mit Version 5.51: die Anmeldung von Hand, dass sie Neustarts und das Neuanlegen der Container übersteht, das unbeaufsichtigte Hochladen unter Wine und der Aufbau der Ablage ([Desktop](desktop.md#beobachtet)). Nicht geprüft: wie lange eine Anmeldung ohne neue hält (der Hersteller nennt 30 Tage), die Anmeldung mit einer SmartCard und diese Schritte auf einem zweiten Desktop.
