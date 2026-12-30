<!-- translated from docs/en/sign-in.md sha256 01ee800645a64d3f7089cc7186134eeff081ce30825980e2845bc102501495fb -->
# Anmeldung am Upload-Programm, Schritt für Schritt

[English](../en/sign-in.md)

Einmal nach der Einrichtung, danach etwa alle 30 Tage oder wenn der Connector meldet, dass keine Anmeldung gespeichert ist. Die Anmeldung geschieht immer von Hand, durch eine Person des Unternehmens mit ihrer eigenen persönlichen Anmeldung an den Diensten des Herstellers (SmartLogin oder SmartCard, mit dem Recht „Belege | Standardrechte" für den Bestand des Unternehmens). Nichts in Kanzleibote gibt diese Anmeldung ein, speichert sie in eigenem Namen oder gibt sie weiter. Hintergrund zum Desktop steht auf der Seite [Desktop](desktop.md).

Die Schritte verwenden die Compose-Datei aus [Bereitstellung](bereitstellung.md); für das Kubernetes-Beispiel weichen die Befehle ab, wie dort beschrieben.

## Vorbereitung (nur beim ersten Mal)

1. In der Datei `.env` neben `deploy/compose/compose.yaml` den Wert `DESKTOP_ACCEPT_VENDOR_TERMS=yes` setzen. Damit darf der erste Start das Upload-Programm von DATEV und die Microsoft-.NET-Laufzeiten von Microsoft herunterladen und installieren. **Damit nehmen Sie die Nutzungsbedingungen der DATEV ([go.datev.de/agb](https://go.datev.de/agb)) und die Lizenz von Microsoft für die .NET-Laufzeiten ([license-information.md](https://github.com/dotnet/core/blob/main/license-information.md)) an**, siehe [Desktop](desktop.md#erster-start-und-der-annahmeschalter).
2. Im Ordner `deploy/compose/` ausführen: `docker compose up -d`
3. Etwa zwei Minuten warten. `docker compose logs desktop` muss `desktop-setup: done` zeigen.

## Anmelden

1. Auf Ihrem eigenen Rechner einen Tunnel zu der Maschine öffnen, auf der der Desktop läuft:
   `ssh -L 6080:127.0.0.1:6080 <benutzer>@<host>`
2. Im Browser öffnen: <http://127.0.0.1:6080/vnc.html>
3. Den Benutzer `desktop` und das Passwort aus `DESKTOP_VIEW_PASSWORD` in `.env` eingeben, dann auf **Connect** klicken (es gibt kein zweites Passwort).
4. Im Fenster des Upload-Programms die Meldung „Betriebssystem nicht unterstützt" mit **Ignorieren** schließen.
5. Oben auf **Anmelden** klicken. Firefox öffnet sich mit der Anmeldeseite des Herstellers.
6. **DATEV SmartLogin** wählen und auf **Weiter** klicken.
7. Den angezeigten QR-Code mit der App SmartLogin auf Ihrem Telefon scannen und in der App bestätigen.
8. Wenn Firefox meldet, dass die Anmeldung abgeschlossen ist: Firefox schließen (Kreuz oben rechts).
9. Im Upload-Programm Berater und Mandant wählen.

## Ordner einrichten (nur beim ersten Mal)

1. Im Upload-Programm den Mandantenordner anlegen. Als Basisordner ist `D:\belege` vorgegeben; so lassen.
2. Das Programm legt je Belegtyp einen Unterordner an (zum Beispiel Rechnungseingang). Notieren Sie die genauen Ordnernamen.
3. Falls XML-Pakete hochgeladen werden sollen: einen Ordner „ohne Belegtyp" als XML-Schnittstelle einrichten. Auf einem Bestand mit der neuen Version des Belegspeichers des Herstellers werden XML-Pakete abgewiesen ([Desktop](desktop.md#beobachtet)).
4. **Einstellungen** öffnen. Unter „Umgang mit hochgeladenen Belegen" muss **Ablegen** mit dem Ordner `D:\archiv` gewählt sein. Auf **Speichern** klicken.
5. Dem Connector mitteilen, welches seiner Ziele zu welchem dieser Ordner gehört, je Unternehmen (Mandant) des Upload-Programms, wie seine Seite es beschreibt ([Connector](connector.md)). Die Pfade beginnen bei `belege/`, wie notiert, zum Beispiel `belege/<Mandantenordner>/Rechnungseingang`.
6. Erst wenn alles geprüft ist: oben rechts **Automatisch hochladen** einschalten.

## Prüfen

- Der Gesundheitsstatus des Connectors zeigt, ob das Programm läuft und ob eine Anmeldung gespeichert ist ([Connector](connector.md)).
- Bei der Kanzlei oder im Online-Belegspeicher des Herstellers prüfen, dass hochgeladene Belege angekommen sind.

**Wichtig:** Wer das Volume `kanzleibote-wine` lesen kann, kann die Anmeldung nutzen. Beschränken Sie den Zugang zur Maschine entsprechend ([Desktop](desktop.md#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen)).
