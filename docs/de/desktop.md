<!-- translated from docs/en/desktop.md sha256 2aa11e28126de6e1eb29fa0ca5f6a65f44fd178f994244762d26c21239ceb7d6 -->
# Desktop

[English](../en/desktop.md)

Der Desktop in `desktop/` ist der Container, in dem ein Unternehmen das kostenlose Windows-Upload-Programm des Herstellers, DATEV Belegtransfer, unter Wine betreibt. Er hat einen virtuellen Bildschirm, eine Fernansicht im Browser für die Person, die sich anmeldet, und Firefox für die Browser-Anmeldung des Herstellers. Neben ihm läuft Kanzleibote Connector, der Belege in einen Ordner legt, den die eigene Installation des Upload-Programms des Nutzers überwacht. Diese Seite ist die Anleitung zum Desktop: was er ist, was er braucht, wie er startet, wie er geschützt, aktualisiert und repariert wird. Wie Desktop und Connector zusammen installiert werden, mit Compose oder mit Kubernetes, steht auf der Seite [Bereitstellung](bereitstellung.md); die Anmeldung selbst, Schritt für Schritt, auf der Seite [Anmeldung](anmeldung.md).

## Was das ist und was nicht

- **Es ist** ein Container-Aufbau, in dem ein Unternehmen seine eigene Installation des Upload-Programms betreibt, mit seinem eigenen Vertrag und der persönlichen Anmeldung einer seiner Personen. Desktop und Connector stehen für sich: Jedes System liefert Dateien über die schlichte HTTP-Schnittstelle des Connectors ein ([Connector](connector.md)), und der Connector bedient nur die Unternehmen (Berater- und Mandantennummer) des Upload-Programms, die seine Konfiguration erlaubt. Den Desktop braucht nur der Ordner-Modus des Connectors; sein Mail-Modus braucht keinen Desktop ([Bereitstellung](bereitstellung.md#welche-form-passt)).
- **Ein Desktop, die Anmeldung einer Person, mehrere Unternehmen.** Das Upload-Programm listet die Unternehmen, die die angemeldete Person betreuen darf, und ein Desktop bedient sie alle. Unternehmen, die die Anmeldung einer anderen Person brauchen, brauchen einen zweiten Desktop mit eigenen Volumes ([Bereitstellung](bereitstellung.md#mehrere-unternehmen)).
- **Es ist keine** Schnittstelle der Online-Dienste des Herstellers oder zu ihnen, kein Produkt des Herstellers und kein Dienst für andere: Jeder Nutzer betreibt es für sein eigenes Unternehmen. Nichts darin gibt die Anmeldung ein, speichert sie in eigenem Namen oder gibt sie weiter, und nichts klickt oder tippt im Fenster des Programms.
- **Es enthält keine Datei des Herstellers.** Das Programm und die Laufzeiten von Microsoft werden beim ersten Start heruntergeladen, und nur nach dem ausdrücklichen Annahmeschalter.
- Das Upload-Programm wird von seinem Hersteller unter Wine oder Linux nicht unterstützt, und der Hersteller kann es jederzeit so ändern, dass der Desktop nicht mehr funktioniert. Prüfen Sie bei der Kanzlei, dass jede Übergabe angekommen ist, bevor Sie sich darauf verlassen.

## Voraussetzungen

- **Eine amd64-Maschine (x86-64) oder ein amd64-Node.** Das Upload-Programm ist ein Windows-x64-Programm, und das Desktop-Image gibt es nur für amd64; es läuft nicht auf arm64, und Emulation wird nicht unterstützt. Der Connector wird für amd64 und arm64 gebaut, läuft neben dem Desktop aber dort, wo der Desktop läuft.
- Eine Container-Laufzeit mit Compose oder ein Kubernetes-Cluster mit einem amd64-Node ([Bereitstellung](bereitstellung.md)).
- Etwa 500 MB Arbeitsspeicher im Leerlauf und bis zu 3 GB, während das Programm arbeitet; etwa 5 GB Platte für das Wine-Volume und 4,8 GB für das Image.
- Der Vertrag des Unternehmens für den Online-Belegspeicher des Herstellers und eine persönliche Anmeldung einer seiner Personen (SmartLogin mit der App auf einem Telefon oder SmartCard), mit dem Recht „Belege | Standardrechte" für den Bestand des Unternehmens.
- Zugang vom Desktop ins Internet über HTTPS, für die Downloads beim ersten Start, die Anmeldung und die Uploads, und über HTTP (Port 80) für die Sperrlisten der Zertifizierungsstellen: Der erste Start prüft die Zertifikate des Installationsprogramms gegen sie, und sie werden über einfaches HTTP geholt, was üblich ist, weil sie selbst signiert sind.

## Sicherheit: Wer das Wine-Volume lesen kann, kann die Anmeldung nutzen

**Nach der Anmeldung hält das Programm seine Tokens, auch das Refresh-Token, über den Windows-Anmeldeinformationsspeicher. Wine legt sie in `user.reg` im Wine-Präfix auf dem Volume `kanzleibote-wine` ab, geschützt nur durch einen Schlüssel, der in jeder Wine-Installation derselbe ist. Wer dieses Volume, einen Snapshot oder eine Sicherung davon lesen kann, kann die Anmeldung nutzen, bis sie abläuft oder widerrufen wird.** Behandeln Sie das Volume wie ein Passwort:

- Das Wine-Präfix hat den Modus `700`, seine Registry-Dateien den Modus `600`, Eigentümer ist der Benutzer des Desktops (uid 1000); der Desktop setzt das bei jedem Start.
- Legen Sie das Volume auf verschlüsselten Speicher, halten Sie es aus geteilten oder unverschlüsselten Sicherungen heraus, und beschränken Sie den Zugang zum Host (root, die Gruppe `docker`) oder zum Namespace und seinen Nodes auf die Personen, die die Anmeldung nutzen dürfen.
- Der Connector bindet das Wine-Volume nie ein. Der Desktop schreibt, was der Connector wissen darf, in ein eigenes Volume, `kanzleibote-status`: den Stand der Einrichtung, Anzahl und Schreibzeit der Anmeldeeinträge (nie ihre Werte) und Kopien der final- und state-Protokolle des Programms der letzten drei Tage.
- Der Connector teilt den Prozess-Namespace des Desktops, damit er sieht, ob das Programm läuft, aber er läuft unter seiner eigenen Benutzer-ID (uid 1001) in der Gruppe des Desktops (gid 1000). Er kann daher die Dateien und die Umgebung der Prozesse des Desktops über `/proc/<pid>/` nicht öffnen. Was der geteilte Namespace ihm noch zeigt, ist, was jede Prozessliste zeigt: Prozess-IDs, Benutzer-IDs, Namen und Befehlszeilen der Prozesse des Desktops. Die Befehlszeilen enthalten kein Geheimnis; das Passwort der Fernansicht wird nur in der Umgebung übergeben.
- Der Connector erreicht die Dokumente und den Status über die Gruppe: Der Desktop hält die Ordner des Dokumenten-Volumes mit dem setgid-Bit für die Gruppe beschreibbar (Modus `2770`, kein Sticky-Bit, damit das Programm die Dateien, die der Connector abgelegt hat, verschieben und löschen darf), und schreibt die Statusdateien und die kopierten Protokolle nur für die Gruppe lesbar (`0640`, Ordner `2750`).
- **Bildschirm und VNC sind für den Rest des Pods geschlossen.** In Kubernetes teilt der Connector den Netzwerk-Namespace des Desktops. Der X-Server lauscht daher auf keinem TCP-Port und keinem abstrakten Socket, nur auf seinem Datei-Socket im Desktop-Container, und verlangt ein Cookie, das nur der Benutzer des Desktops lesen kann; x11vnc lauscht auf einem Unix-Socket in einem Ordner, den nur dieser Benutzer öffnen kann. Ein Prozess mit einer anderen Benutzer-ID im Netzwerk- oder PID-Namespace erreicht keinen von beiden; die CI prüft das.
- Um die Anmeldung endgültig zu beenden: im Programm abmelden oder die Sitzung in den Kontoeinstellungen des Herstellers widerrufen, dann das Volume löschen.

## Was im Image ist

Debian trixie (per Digest festgelegt), Wine von WineHQ auf einen Build festgelegt, Xvfb, openbox, x11vnc, noVNC mit websockify, Firefox ESR, freie Schriften, supervisord, `osslsigncode` zum Prüfen von Signaturen und die Skripte aus `desktop/rootfs`. **Das Image enthält keine Datei des Herstellers und keine von Microsoft**: weder das Upload-Programm noch die .NET-Laufzeiten, die es braucht. Veröffentlichen Sie nie ein Volume oder ein Image, in das das Programm installiert wurde.

| Skript | Was es tut |
|---|---|
| `desktop-entrypoint` | prüft den Annahmeschalter, führt die Einrichtung beim ersten Start einmal aus und startet dann supervisord |
| `desktop-setup` | lädt die Laufzeiten und das Programm herunter, prüft sie und installiert sie in das Wine-Präfix |
| `setup-fonts.sh` | kopiert freie Schriften nach `C:\windows\Fonts` (siehe [Bekannte Fehler unter Wine](#bekannte-fehler-unter-wine)) |
| `desktop-configure-app` | schreibt die Ordnereinstellungen des Programms vor seinem ersten Start |
| `desktop-run-app` | startet das Programm auf dem virtuellen Bildschirm |
| `desktop-browser` | der Browser von Wine: öffnet die Anmeldeseite in Firefox und vermerkt, wo sie begann, ohne Abfragewerte |
| `write-status.py` | schreibt alle 30 Sekunden den Status für den Connector |
| `view_auth.py` | die Passwortprüfung der Fernansicht |

## Bauen

```sh
docker build -f desktop/Containerfile -t kanzleibote-desktop:local desktop
```

Das Image ist etwa 4,8 GB groß und für amd64 gebaut. Wine ist auf den Build festgelegt, mit dem der Desktop betrieben wurde, siehe [Aktualisierungen](#aktualisierungen).

## Erster Start und der Annahmeschalter

Ohne `DESKTOP_ACCEPT_VENDOR_TERMS=yes` lädt der Desktop nichts herunter. Er gibt aus, was fehlt, woher er es laden würde und welche Bedingungen gelten, schreibt `{"state": "not-accepted"}` in `setup.json` im Status-Volume und wartet; sein Status-Schreiber läuft weiter, damit der Connector den Stand melden kann.

![Die Meldung des Desktops ohne den Annahmeschalter](../bilder/desktop-waiting.svg)

**Mit `DESKTOP_ACCEPT_VENDOR_TERMS=yes` nehmen Sie die Bedingungen des Herstellers und von Microsoft an.** Der erste Start lädt dann das Upload-Programm von `download.datev.de` und die Microsoft-.NET-Laufzeiten von `builds.dotnet.microsoft.com` herunter und installiert sie still in das Wine-Volume. Die stille Installation überspringt den Zustimmungsschritt des Installationsprogramms; mit dem Schalter nehmen Sie deshalb an:

- die Nutzungsbedingungen der DATEV, [go.datev.de/agb](https://go.datev.de/agb) (allgemeine Bedingungen einschließlich der besonderen Bedingungen für Software);
- die Lizenz von Microsoft für die .NET-Laufzeiten unter Windows, [dotnet/core license-information.md](https://github.com/dotnet/core/blob/main/license-information.md).

Sie brauchen Ihren eigenen Vertrag mit dem Hersteller und Ihre eigene persönliche Anmeldung. Die .NET-Laufzeiten sind ebenfalls nicht im Image, weil Microsoft ihre Windows-Builds unter der ".NET Library License" lizenziert, nicht unter MIT; sie werden wie das Programm beim ersten Start geholt.

Mit gesetztem Schalter läuft `desktop-setup` einmal, auf dem Volume:

| Schritt | Quelle (Vorgabe) | Prüfung |
|---|---|---|
| .NET Desktop Runtime 10.0.16 | `builds.dotnet.microsoft.com` | signierter Digest und Signierer `O=Microsoft Corporation`, festgelegter SHA-512 aus den Release-Metadaten von Microsoft (Pflicht); die Code-Signing-Wurzeln von Microsoft sind nicht im CA-Speicher von Debian, daher wird die Kette nicht geprüft |
| ASP.NET Core Runtime 10.0.16 | `builds.dotnet.microsoft.com` | ebenso |
| DATEV Belegtransfer 5.51 (`belegtransfer551.exe`) | `download.datev.de/download/bedi/belegtransfer551.exe` | vollständige Authenticode-Kette und Signierer `CN=DATEV eG`, festgelegter SHA-256 |

Danach legt es ein 64-Bit-Wine-Präfix an, installiert beide Laufzeiten mit `/install /quiet /norestart`, kopiert die Schriften, installiert das Programm mit `/quiet /norestart`, trägt Firefox als Browser von Wine ein und schreibt `desktop-setup.json` in das Präfix. Scheitert ein Download, eine Signatur- oder eine Hash-Prüfung, beendet sich der Container mit dem Grund, und nichts wird installiert. Der erste Start dauert etwa zwei Minuten.

Jede URL und jeder Hash lässt sich in der Umgebung setzen: `APP_INSTALLER_URL`, `APP_INSTALLER_SHA256` (leer heißt: nur die Signiererprüfung), `APP_INSTALLER_SIGNER`, `DOTNET_DESKTOP_URL`, `DOTNET_DESKTOP_SHA512`, `DOTNET_ASPNET_URL`, `DOTNET_ASPNET_SHA512`. Eine neuere Version des Programms braucht eine neue URL und einen neuen Hash.

## Ordnereinstellungen per Skript

Das Programm hält seine Konfiguration als JSON in seinem Einstellungsordner im Präfix (`APP_DATA_DIRECTORY`). Vor dem ersten Start des Programms schreibt `desktop-configure-app` die Schlüssel, die ihm gehören, und lässt jeden anderen Schlüssel so, wie das Programm ihn geschrieben hat:

| Datei | Vom Skript geschrieben | Dem Programm überlassen |
|---|---|---|
| `settings.json` | Basisordner `D:\belege`, Ablageordner `D:\archiv`, was nach einem Upload geschieht | alles andere |
| `DirListWinProps.json` | automatisches Hochladen bei der Anmeldung aus (`turnOnAutomaticUploadOnLogin`; der Nutzer schaltet es einmal im Fenster des Programms ein, und es bleibt an), Fenster maximiert | alles andere, darunter der Neuigkeiten-Dialog des Programms: Die Person liest und schließt ihn |
| `repo.json` | nichts | die Mandantenordner und ihre Unterordner je Belegtyp, im Programm nach der Anmeldung angelegt |

`D:` ist das Dokumenten-Volume (`/data/docs`). Umgebung: `APP_AFTER_UPLOAD` = `archive` (Vorgabe) | `delete` | `delete-after-days`, `APP_DELETE_DAYS` (14). Das automatische Hochladen hat keine Einstellung: Das Skript schreibt es immer aus, und die Person schaltet es nach der Prüfung von Hand im Fenster des Programms ein. Das Programm schreibt diese Dateien neu, während es läuft; um sie später zu ändern, es zuerst anhalten (`supervisorctl -c /etc/desktop/supervisord.conf stop app` im Container), `desktop-configure-app` ausführen und `app` wieder starten; das automatische Hochladen ist dann wieder aus und wird von Hand wieder eingeschaltet.

## Die Fernansicht

noVNC auf Port 6080, hinter HTTP-Basic-Authentifizierung: Benutzer `desktop` (oder `DESKTOP_VIEW_USER`) und ein Passwort mit mindestens 12 Zeichen, in konstanter Zeit verglichen und nie auf einer Befehlszeile. Das Passwort kommt aus der Datei `DESKTOP_VIEW_PASSWORD_FILE` oder aus `DESKTOP_VIEW_PASSWORD`; der Desktop gibt es der Fernansicht als Datei und entfernt die Variable, damit weder der Browser noch das Programm es erben. noVNC erreicht x11vnc über dessen Unix-Socket; weder x11vnc noch der X-Server lauschen auf einem Netzwerk-Port, siehe [Sicherheit](#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen). Die Zwischenablage zwischen Ihrem Rechner und der Fernansicht ist aus. noVNC lauscht auf `DESKTOP_VIEW_ADDRESS`: `0.0.0.0` bei Compose, das Port 6080 nur auf dem Loopback des Hosts veröffentlicht, und `127.0.0.1` im Kubernetes-Beispiel, das `kubectl port-forward` erreicht und andere Pods nicht ([Bereitstellung](bereitstellung.md)). Erreichen Sie sie über einen SSH-Tunnel oder `kubectl port-forward`, nie über eine öffentliche Adresse.

Der Browser fragt zuerst nach Benutzer und Passwort (1, 2, 3), dann zeigt noVNC seine eigene Seite mit **Verbinden** (1); ein zweites Passwort gibt es nicht.

![Die Passwortabfrage der Fernansicht](../bilder/remote-view-password.de.svg)

![Die Verbindungsseite der Fernansicht](../bilder/remote-view-connect.de.svg)

## Was einen Neustart überdauert

- **Wine-Volume** (`/data/wine`): das Präfix mit den Laufzeiten, dem Programm, seinen Einstellungen und Protokollen und seiner gespeicherten Anmeldung. Ein Neustart installiert nichts erneut.
- **Dokumenten-Volume** (`/data/docs`): die überwachten Ordner, die Ablage und der Staging-Ordner des Connectors in `.kanzleibote/`.
- **Das Volume der Aufzeichnungen des Connectors** (`/data/records`): seine Aufzeichnungen, Schlüssel und Indizes, nur für den Connector lesbar und nie im Desktop eingebunden.
- **Status-Volume** (`/data/status`): vom Desktop bei jedem Start und alle 30 Sekunden neu geschrieben; nichts darin muss aufbewahrt werden.
- Nicht aufbewahrt, wenn der Container neu angelegt wird: das Profil von Firefox, das nach der Anmeldung nicht gebraucht wird, und `/tmp` des Containers.

Wenn der Container anhält, hat das Programm 30 Sekunden: Wine wird über wineserver beendet, der die Registry mit der gespeicherten Anmeldung schreibt. Die Beispiele geben dem Container 60 Sekunden, bevor er beendet wird (`stop_grace_period`, `terminationGracePeriodSeconds`).

Das Programm lädt nur hoch, solange es läuft; supervisord startet es wieder, wenn es sich beendet. Es sucht bei jedem Start nach neuen Versionen.

## Status für den Connector

Der Desktop schreibt in das Status-Volume, lesbar für den Connector:

| Datei | Inhalt |
|---|---|
| `setup.json` | der Stand der Einrichtung beim ersten Start: `not-accepted`, `installing`, `installed` oder `failed`, mit einer Meldung |
| `session.json` | `credentialEntries` und `credentialWrittenAt` der gespeicherten Anmeldung des Programms, nie ein Wert, und `updatedAt` |
| `log/` | Kopien von `final<jjjjmmtt>.log` und `state<jjjjmmtt>.log` des Programms der letzten drei Tage, aus denen der Connector erkennt, ob eine Datei hochgeladen oder abgewiesen wurde |

## Zeitzone

Das Programm schreibt die Zeiten in sein Protokoll ohne Versatz, in der Zeitzone des Desktops (`TZ`, Vorgabe `Europe/Berlin`). Der Connector liest diese Zeiten in der Zone, die `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` nennt. Beide Beispiele setzen `TZ` beider Container und diese Einstellung auf einen Wert, in Compose über `KANZLEIBOTE_TIME_ZONE` ([Bereitstellung](bereitstellung.md#zeitzone)). Weichen sie voneinander ab, ordnet der Connector Protokollzeilen den falschen Dateien zu.

## Aktualisierungen

- **Wine.** Der Bau prüft den Fingerabdruck des Signaturschlüssels von WineHQ (`WINEHQ_FINGERPRINT`), bevor er den Schlüssel nutzt; wechselt WineHQ seinen Schlüssel, den neuen Fingerabdruck mit der Veröffentlichung von WineHQ vergleichen und setzen. Wine ist auf `WINE_VERSION=11.0.0.0~trixie-1` festgelegt (Pakete `winehq-stable`, `wine-stable`, `wine-stable-amd64`, `wine-stable-i386`). Um es zu wechseln, die Versionen auflisten und mit einer anderen bauen:

  ```sh
  docker run --rm --user 0 --entrypoint bash kanzleibote-desktop:local -c 'apt-get update -qq; apt-cache madison winehq-stable'
  docker build --build-arg WINE_VERSION=<version> -f desktop/Containerfile -t kanzleibote-desktop:local desktop
  ```

  Danach den ersten Start mit einem frischen Wine-Volume wiederholen und die Fenster des Programms ansehen, bevor Sie sich auf den neuen Build verlassen.
- **Debian-Pakete** folgen dem Basis-Image, das per Digest festgelegt ist; ein neuer Digest in `desktop/Containerfile` und ein Neubau bringen die Aktualisierungen von Debian.
- **Das Programm.** Das Image nennt als Vorgabe Version 5.51: `APP_INSTALLER_URL` und `APP_INSTALLER_SHA256`. Das Programm sucht außerdem bei jedem Start nach neuen Versionen und kann sich im Wine-Volume selbst aktualisieren. Für eine frische Installation einer neueren Version die neue URL und den SHA-256 setzen, den Sie mit der Veröffentlichung des Herstellers verglichen haben, `APP_INSTALLER_SIGNER` beibehalten und mit einem frischen Wine-Volume starten; die Einrichtung weist ein Installationsprogramm ab, dessen Signatur oder Hash nicht passt. Ein frisches Volume braucht eine neue Anmeldung.
- **Die .NET-Laufzeiten.** `DOTNET_DESKTOP_URL`, `DOTNET_DESKTOP_SHA512`, `DOTNET_ASPNET_URL` und `DOTNET_ASPNET_SHA512` nennen die Laufzeiten; URL und SHA-512 zusammen aus den Release-Metadaten von Microsoft nehmen. Sie werden nur beim ersten Start installiert.
- **Das Image selbst** wird neu gebaut und der Container neu angelegt; das Wine-Volume und mit ihm das installierte Programm und die Anmeldung bleiben.

## Fehlersuche

| Was Sie sehen | Warum | Was zu tun ist |
|---|---|---|
| Das Protokoll sagt „nothing will be downloaded", der Container wartet | der Annahmeschalter ist nicht gesetzt | die Bedingungen lesen und `DESKTOP_ACCEPT_VENDOR_TERMS=yes` setzen ([Erster Start](#erster-start-und-der-annahmeschalter)) |
| `desktop-setup: FAILED: … does not match the pinned value` | der Herausgeber liefert eine andere Datei als die festgelegte, meist eine neuere Version | die neue Version prüfen und URL und Hash setzen ([Aktualisierungen](#aktualisierungen)) |
| `HTTP failure: Failed to get data from http://…crl` (von osslsigncode), danach `desktop-setup: FAILED: … the revocation list could not be fetched: check firewall or proxy for HTTP (port 80)` | die Einrichtung hat die Sperrliste einer Zertifizierungsstelle nicht erreicht, kann daher nicht feststellen, ob das Zertifikat des Installationsprogramms gesperrt ist, und weist es ab | HTTP (Port 80) aus dem Desktop heraus erlauben oder den Proxy dafür einrichten und neu starten |
| `desktop-setup: FAILED: download failed` | kein HTTPS-Zugang zum Herausgeber, oder der Hersteller hat diese Version des Programms zurückgezogen | HTTPS aus dem Desktop heraus erlauben; die aktuelle Version des Herstellers prüfen und URL und Hash setzen ([Aktualisierungen](#aktualisierungen)) |
| Die Einrichtung ist gescheitert und scheitert nach einer Korrektur an anderer Stelle | ein halb gebautes Wine-Präfix aus dem gescheiterten Versuch wird weiterverwendet | mit einem frischen Wine-Volume neu beginnen |
| Der Browser fragt immer wieder nach dem Passwort | falscher Benutzer oder falsches Passwort | Benutzer `desktop` (oder `DESKTOP_VIEW_USER`) und das Passwort aus `DESKTOP_VIEW_PASSWORD` oder `DESKTOP_VIEW_PASSWORD_FILE` |
| Die Fernansicht bleibt schwarz oder noVNC verbindet nicht | Programm oder Bildschirm starten noch | eine Minute warten; `supervisorctl -c /etc/desktop/supervisord.conf status` im Container zeigt jeden Teil |
| Das Fenster des Programms erscheint nicht | ein Fehler unter Wine | siehe [Bekannte Fehler unter Wine](#bekannte-fehler-unter-wine) und `desktop-logs/app-stdout.log` im Präfix |
| Der Connector meldet keine gespeicherte Anmeldung | die Sitzung ist abgelaufen oder wurde widerrufen | neu anmelden ([Anmeldung](anmeldung.md)) |
| Das Programm zeigt für ein XML-Paket einen Fehlerdialog mit `DCO01301`, und der Connector meldet die Datei `removed_from_folder` | der Bestand des Unternehmens nutzt die neue Version des Belegspeichers des Herstellers; der Connector hat die abgewiesene Datei wieder aus dem Ordner genommen | einfache Belegdateien hochladen und das Unternehmen nicht in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` führen ([Beobachtet](#beobachtet)) |
| Dateien bleiben im überwachten Ordner liegen | das automatische Hochladen ist aus, oder das Programm ist nicht angemeldet | nach der Prüfung **Automatisch hochladen** einschalten ([Anmeldung](anmeldung.md)) |

## Bekannte Fehler unter Wine

- **WPF braucht Schriften in `C:\windows\Fonts`.** In einem frischen Präfix ist dieser Ordner leer, und das Programm bricht an seinem ersten Fenster ab (`FontFamily.get_FirstFontFamily`). `setup-fonts.sh` kopiert Tahoma von Wine und die Schriften Liberation und DejaVu von Debian dorthin und trägt sie ein.
- Nach dem ersten Start und nach einem Update zeigt das Programm seinen Neuigkeiten-Dialog; lesen und schließen.
- Das Programm zeigt bei jedem Start die Meldung „Betriebssystem nicht unterstützt", mit Wine auf Windows 10 wie auf Windows 11. Sie lässt sich schließen und hält Uploads nicht auf.
- Das Programm protokolliert eine `ActiveDirectoryOperationException` (`0x8007232b`, keine Domäne) und arbeitet weiter.
- Das eigene Fenster des Installationsprogramms braucht eine Person; `/quiet` installiert sein Paket für den Benutzer ohne es und protokolliert harmlose `0x80070006`-Pipe-Fehler für seinen erhöhten Teil.
- Wine hält Anmeldeinformationen mit einem festen Schlüssel statt mit DPAPI, siehe [Sicherheit](#sicherheit-wer-das-wine-volume-lesen-kann-kann-die-anmeldung-nutzen).

## Ausweg: ein Windows-Gast

Hört das Programm unter Wine auf zu funktionieren (ein erzwungenes Update, ein Fehler bei Anmeldung oder Upload), kann der Connector unverändert neben einer virtuellen Windows-Maschine bleiben:

- ein Windows-11-Gast (KVM/libvirt) mit dem auf unterstützte Weise installierten Programm und einem Benutzer, der es bei der Anmeldung startet;
- der Dokumentenordner in den Gast freigegeben (virtiofs oder SMB vom Host) unter einem festen Laufwerksbuchstaben und als Basis- und Ablageordner des Programms gewählt, während der Connector weiter in denselben Ordner des Hosts schreibt;
- statt des geteilten Prozess-Namespace eine geplante Aufgabe im Gast, die eine Lebenszeichen-Datei in die Freigabe schreibt, und das Protokoll des Programms über die Freigabe gelesen;
- die Anmeldung über die Konsole des Gasts (SPICE oder VNC auf Loopback) statt über noVNC.

Das braucht eine Windows-Lizenz und mehr Ressourcen, etwa 4 GB Arbeitsspeicher und 40 GB Platte. Es ist nicht gebaut worden.

## Beobachtet

Beobachtet mit Version 5.51 des Programms und Wine 11.0 (Dezember 2026), mit von Hand vorgenommener Anmeldung:

- **Anmeldung:** Die Anmeldung mit der Telefon-App des Herstellers wird in Firefox im Container abgeschlossen. Sie überstand einen Neustart und ein vollständiges Neuanlegen beider Container bei erhaltenen Volumes.
- **Automatisches Hochladen** ist ein Schalter, den der Nutzer einmal im Fenster des Programms setzt; er bleibt über Neustarts erhalten. `desktop-configure-app` schreibt ihn vor dem ersten Start aus und schaltet ihn nie ein.
- **Die Meldung „Betriebssystem nicht unterstützt"** erscheint bei jedem Start und hält Uploads nicht auf.
- **Unternehmensordner** werden nach der Anmeldung im Fenster des Programms angelegt, mit dem dort gewählten Namensschema Beraternummer - Mandantennummer; jedes Unternehmen bekommt einen Ordner je Belegtyp, den sein Belegspeicher anbietet.
- **Einfache Belegdateien** werden unbeaufsichtigt hochgeladen: 5 bis 11 Sekunden vom Aufruf des Connectors bis zur Datei in der Ablage.
- **XML-Pakete** werden ohne weitere Ordnereinrichtung aus dem Ordner „ohne Belegtyp" abgeholt und auf einem Bestand mit der vorigen Version des Belegspeichers des Herstellers in etwa 10 Sekunden hochgeladen, einmal in 33 Sekunden.
- **Auf einem Bestand mit der neuen Version des Belegspeichers** wird das Paket abgewiesen (Fehler `DCO01301`): Die Datei bleibt im Ordner, und das Programm zeigt einen Fehlerdialog; einfache Dateien werden angenommen. Der Connector nimmt eine abgewiesene Datei, die er abgelegt hat, inzwischen wieder aus dem Ordner (Zustand `removed_from_folder`), damit das Programm sie nicht weiter versucht; niemand muss sie von Hand entfernen. Die Umstellung auf die neue Version nimmt die Kanzlei vor, und sie lässt sich nicht rückgängig machen. Nach der Hilfe des Herstellers wird die XML-Schnittstelle für die neue Version „voraussichtlich ab Q4/2027" erwartet.
- **Aufbau der Ablage:** Das Programm verschiebt jede hochgeladene Datei nach `<ablage>/<berater>-<mandant>-Archiv/<belegtyp>-Archiv/<name>-<jjmmtt>-<hhmmss>.<endung>`.
- **Protokolle:** Das Programm schreibt drei Protokolle je Tag, `final<jjjjmmtt>.log` mit den Ergebnissen, `state<jjjjmmtt>.log` und `details<jjjjmmtt>.log`. Der Status-Schreiber kopiert die final- und state-Protokolle der letzten drei Tage.

## Nicht geprüft

Die strenge Signaturprüfung des ersten Starts ist mit dem echten Installationsprogramm der Version 5.51 geprüft, mit Netzzugang: Signatur und Sperrlisten werden bestätigt. Ohne HTTP zu den Sperrlisten weist sie ab, wie beabsichtigt.

- **Kubernetes** in einem echten Cluster; die Manifeste sind nur gegen die Kubernetes-Schemata geprüft.
- **Das Programm ohne Capabilities und ohne neue Rechte**, wie beide Beispiele den Desktop starten: Virtueller Bildschirm, Fernansicht und Status-Schreiber laufen so, das Programm selbst ist so nicht gelaufen.
- **Ein zweiter Desktop** für die Anmeldung einer zweiten Person ([Bereitstellung](bereitstellung.md#mehrere-unternehmen)).
- **Erzwungene Updates** des Programms unter Wine.
- **Wie lange die Anmeldung** ohne neue hält; der Hersteller nennt 30 Tage.
- **Welche Netzziele das Programm** außer HTTPS und den Sperrlisten über HTTP braucht.
- **Ein anderer Wine-Build** als der festgelegte.
- **Der oben beschriebene Windows-Gast.**
- **Die Bedingungen des Herstellers** für den Betrieb des Programms in einem Container unter Wine; siehe [Haftungsausschluss](haftungsausschluss.md).

## Bilder

Die Bilder der Seiten Desktop, Anmeldung und Bereitstellung macht `scripts/desktop_pictures.py` (`python3 scripts/desktop_pictures.py` in der Wurzel des Repositorys), mit `scripts/render_terminal.py` für die Terminal-Bilder. Die Meldung des Desktops stammt aus seinem Entrypoint; die Ausgaben von Compose und kubectl sind Beispiele, gemacht aus den Dateien in `deploy/compose/desktop/` und `deploy/kubernetes/desktop/`. Jeder Schritt im Programm des Herstellers ist als gezeichnetes Schema mit nummerierten Markierungen und den Beschriftungen des Programms dargestellt, nie als Aufnahme des Programms oder der Seiten des Herstellers.
