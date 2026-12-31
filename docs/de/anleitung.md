<!-- translated from docs/en/user-guide.md sha256 d6bda037a095d48a8997f704f28854f4077c89367b18f3a7c00b4bb3ad549f46 -->
# Anleitung

[English](../en/user-guide.md)

Wie ein Unternehmen mit der Frappe-App einen Zeitraum an seine Kanzlei übergibt: die Einstellungen des Unternehmens, eine Übergabe vom Entwurf bis zum Download, die Freigabe eines Belegs ohne Bild, die Belegkennungen und der Buchungszeitraum, der einen übergebenen Monat schließt. Die Bilder nimmt die CI von den eigenen Formularen der App mit erfundenen Daten auf ([Entwicklung](entwicklung.md#bilder-des-desks)). Was die App liest und die Regel von Hauptbucheinträgen zu Zeilen stehen auf der Seite [ERPNext](erpnext.md).

## Vor der ersten Übergabe

- **Rollen.** Ein *Kanzleibote Manager* pflegt die Einstellungen, erstellt, bucht und storniert Übergaben. Ein *Kanzleibote User* erstellt, bucht und lädt herunter. Beide sind durch User Permission auf Company beschränkt: Eine Person mit einer User Permission für ein Unternehmen sieht und erstellt nur dessen Übergaben, Einstellungen und Belegkennungen.
- **Das unveränderliche Hauptbuch** (Buchhaltungseinstellungen, Enable Immutable Ledger) muss eingeschaltet sein; ohne es wird keine Übergabe erstellt.
- **Das Schema des Herstellers.** Jede `document.xml` wird gegen das Schema des Herstellers geprüft, bevor etwas gespeichert wird. Installation und Migration der App laden es in den Ordner `kanzleibote-xsd` im Ordner sites der Bench (oder in den Ordner, den `KANZLEIBOTE_XSD_DIR` nennt); ein Server, der das Portal des Herstellers nicht erreicht, sagt das, und `bench kanzleibote-fetch-schema` lädt es später. Das Schema ist nie Teil des Repositorys oder eines Images. Ohne es wird eine Erstellung mit dem Ausweg abgewiesen.
- **Die Einstellungen des Unternehmens**, siehe unten.

## Einstellungen

Kanzleibote > Steuerkanzlei: ein Datensatz je Unternehmen, nach ihm benannt. Ein Unternehmen ohne eigene Einstellungen erstellt keine Übergabe; die Einstellungen eines anderen Unternehmens springen nie ein.

![Die Einstellungen eines Unternehmens](../bilder/de/settings.png)

- **Datenbestand:** Berater- und Mandantennummer in der Kanzlei, Sachkontenlänge und Kontenrahmen.
- **Version der Belegablage:** *Bisherige*, oder *Neu* für ein Unternehmen, dessen Belegablage auf der neuen Version des Herstellers läuft, die kein Belegpaket annimmt: Sein Stapel trägt dann keine Beleglinks, seine Belege gehen als einzelne, nach der Rechnungsnummer benannte Dateien hinaus, und es werden keine Belegkennungen vergeben.
- **Buchungsstapel:** ob das Programm der Kanzlei die importierten Buchungen festschreibt, und wo ein gelieferter Beleg landet (Posteingang oder abgelegt).
- **Konten:** die Steuerkonten, die Automatikkonten des Kontenrahmens der Kanzlei, was mit einer Zeile auf einem Automatikkonto geschieht, das Verrechnungskonto, die Konten innergemeinschaftlicher Lieferungen und die Paare der Steuerschuldumkehr (Vorsteuerkonto zu Umsatzsteuerkonto). Jedes ist eine Verknüpfung zu einem Konto des Unternehmens mit Kontonummer; das Formular bietet nur solche an. **Wählen Sie das Verrechnungskonto vor der ersten Übergabe**: Ein Beleg mit zwei Parteien oder mit mehreren Buchungen auf beiden Seiten wird darüber gebucht und ohne es abgewiesen.
- **Kostenstellen:** die Kennung (KOST1) jeder Kostenstelle bei der Kanzlei; ohne Zeilen geht keine Kostenstelle hinaus.
- **Wege:** wie der Stapel, das Belegpaket und die Belege von Ausgangsrechnungen, Eingangsrechnungen und sonstigen Belegen die Kanzlei erreichen. Der Stapel ist ein *Download*. Das Paket und die Belege jeder Art werden *heruntergeladen* oder gehen an den *Connector* ([Lieferung über den Connector](#lieferung-über-den-connector)); die Belege einer Art können auch *Anderweitig geliefert* sein, wenn ein anderes System sie schon in die Belegablage bringt: Kreuzen Sie die Bestätigung an, dann lässt die Übergabe diese Belegbilder aus, vergibt für sie keine Kennung, und ihre Zeilen tragen keinen Link. *Unternehmen beim Connector* zeigt das Unternehmen, wie der Connector es nennt, Berater- und Mandantennummer durch einen Bindestrich verbunden.

## Eine Übergabe Schritt für Schritt

### Den Entwurf anlegen

Kanzleibote > Übergaben > Neu: das Unternehmen, der Zeitraum (Von, Bis) und der Zweck:

- **Regulär:** die Buchungen des Zeitraums. Eine reguläre Übergabe je Unternehmen und Tag; eine zweite für einen überschneidenden Zeitraum wird abgewiesen.
- **Test:** ein Testzeitraum mit eigenen Belegkennungen, dessen Belege mit TEST gekennzeichnet sein müssen, wie es das Formatpaket verlangt.
- **Korrektur:** nennt die gebuchte reguläre Übergabe, die sie korrigiert. Korrektur-Übergaben gibt es noch nicht; eine Erstellung wird mit diesem Satz abgewiesen, und eine Änderung nach einer gebuchten regulären Übergabe wird in der Kanzlei von Hand gebucht.

Der Name kommt aus dem Kürzel des Unternehmens und dem Zeitraum: `KBM-2026-11`, eine Korrektur `KBM-2026-11-C1`, ein Test `KBM-2026-11-T1`. Eine reguläre Übergabe, die nach einer stornierten neu angelegt wird, heißt `KBM-2026-11-2`.

### Erstellen

Die Schaltfläche **Erstellen** liest den Zeitraum in einem Hintergrundjob; ein Fortschrittsbalken zeigt die Schritte, und das Formular lädt neu, wenn er fertig ist. Das Erstellen vergibt keine Belegkennung und speichert keine Datei: Es prüft den Zeitraum und die Dateien, die das Formatpaket bauen würde, und hält das Ergebnis im Entwurf fest.

Eine **abgewiesene Erstellung** zeigt jede Ablehnung und Warnung als Zeile einer Tabelle: den Beleg, Ablehnung oder Warnung, den Satz und den Ausweg.

![Eine abgewiesene Erstellung mit ihren Befunden und der Zeile zur Freigabe einer Rechnung](../bilder/de/handover-refused.png)

### Einen Beleg freigeben

Eine Ein- oder Ausgangsrechnung ohne Bild wird abgewiesen. Lässt sich das Bild nicht anhängen (etwa bei einer Papierrechnung), hat die abgewiesene Erstellung unter **Belege** eine Zeile für sie angelegt: Geben Sie dort den Grund ein, speichern Sie und erstellen Sie erneut. Person und Zeit der Freigabe werden mit dem Grund aufbewahrt. Andere Belege ohne Bild gehen mit einer Warnung hinaus; ihre Zeilen tragen keinen Beleglink.

Ein Beleg, der übergeben und später storniert wurde, braucht nichts davon: Die reguläre Übergabe des Zeitraums, in den seine Stornierung fällt, trägt die Zeilen, die die Kanzlei hat, umgekehrt, mit dem Buchungstext *Storno …*, dem ursprünglichen Belegfeld 1 und dem Link zum ursprünglichen Beleg, so dass die Kanzlei die Umkehrung neben dem Beleg sieht, den sie schon hat (die Zeile sagt *Umkehrung* und nennt die ursprüngliche Übergabe). **Umkehrungen als** in den Einstellungen Steuerkanzlei wählt zwischen den Zeilen mit getauschten Seiten (die Vorgabe) und der Generalumkehr, die die Seiten ebenso tauscht und zusätzlich das Kennzeichen des Stapelformats setzt; lassen Sie die Kanzlei das Ergebnis an einer importierten Umkehrung bestätigen, bevor Sie sie im Ernst nutzen. Eine Umkehrung, die in einem schon übergebenen Zeitraum datiert ist, etwa eine Stornierung nach der Übergabe dieses Zeitraums oder eine, die in ihn zurückgebucht wurde, geht von selbst mit der nächsten regulären Übergabe hinaus, in einem eigenen Stapel für diesen Zeitraum, da das Stapelformat Zeilen außerhalb der Daten eines Stapels abweist (die Zeile sagt *Späte Umkehrung* und nennt den Zeitraum). Ein Zeitraum, der nach der Stornierung seiner Übergabe neu gebaut wird, behält die Zeilen eines Belegs, dessen Umkehrung schon hinausging, so dass die Kanzlei die Umkehrung nie doppelt erhält. Die Zeile zur Freigabe erscheint nur für einen stornierten Beleg, dessen Original und Stornierung in verschiedene Zeiträume fallen, während er nie übergeben wurde, oder dessen Stornierung sich nicht umkehren lässt: Sobald seine Stornierung in der Kanzlei von Hand erledigt ist, gibt der Grund ihn frei, und seine Buchungen werden in dieser Übergabe ausgelassen (die Zeile sagt *Ausgelassen*).

Eine Freigabe, eine Änderung des Zeitraums oder des Unternehmens macht die letzte Erstellung veraltet: Erstellen Sie erneut.

### Buchen

Nach einer Erstellung, die durchgelaufen ist, bietet das Formular **Buchen** an und listet die Belege mit ihren Zeilen, Beträgen und der Belegkennung, die jeder schon hat.

![Ein erstellter Entwurf, der auf das Buchen wartet](../bilder/de/handover-built.png)

Buchen fragt einmal und arbeitet dann in einem Hintergrundjob:

1. Es prüft, dass sich seit der Erstellung nichts geändert hat: kein Beleg im Zeitraum gebucht oder storniert, keine Datei angehängt, keine Freigabe geändert, keine Einstellung geändert. Sonst wird es mit *erneut erstellen* abgewiesen.
2. Es baut die Dateien noch einmal aus der Eingabe, die die Erstellung aufbewahrt hat, und prüft, dass die Dateien jedes Belegs dieselben sind.
3. Es speichert die neuen Belegkennungen im Verzeichnis und schreibt sie dauerhaft fest, bevor irgendeine Datei gespeichert wird.
4. Es speichert den Stapel, die Teile des Pakets und eine Kopie jedes einzelnen Belegs unter seinem neuen Namen als private Dateien der Übergabe und bucht sie. Die Übergabe bewahrt eigene Kopien auf: Was auch später mit dem Anhang eines Belegs geschieht, was hinausging, bleibt bei der Übergabe.

Eine gebuchte Übergabe bewahrt die genaue Eingabe, aus der sie gebaut wurde, die Versionen des Formatpakets und der Buchungsregel, die in ihre Dateien geschriebene Erstellungszeit, die Warnungen und die Freigaben auf. Nach dem Buchen ändern sich nur noch der Lieferstatus ihrer Dateien und die Verknüpfung zu einem Buchungszeitraum. Buchen über die API ohne die Schaltfläche wird abgewiesen.

### Herunterladen

Eine gebuchte Übergabe listet ihre Dateien mit je einer Schaltfläche **Herunterladen**, und **Alle Dateien herunterladen** liefert sie als eine ZIP-Datei. Eine heruntergeladene Datei wird mit der Zeit als *Heruntergeladen* markiert. Jeder Download prüft, dass die Datei noch da ist und den SHA-256 hat, der beim Hinausgehen festgehalten wurde; eine fehlende oder geänderte Datei wird mit einem Satz abgewiesen, der sie nennt. Ein Beleg, den eine gebuchte Übergabe nennt, lässt sich nicht löschen.

![Eine gebuchte Übergabe mit ihren Downloads](../bilder/de/handover-submitted.png)

### Stornieren

Ein Kanzleibote Manager kann eine gebuchte Übergabe stornieren. Ihre Belegkennungen bleiben: Die Belegablage nimmt eine Kennung nur einmal an, darum gibt die nächste Übergabe derselben Belege ihnen dieselben Kennungen (die Änderung sagt *Wiederholt*). Eine stornierte Übergabe bleibt als Nachweis dessen, was hinausging, und lässt sich nicht löschen. Ein Beleg einer gebuchten regulären Übergabe kommt nie in eine andere reguläre.

### Lieferung über den Connector

Kanzleibote > Connector enthält Adresse und Token des Kanzleibote Connectors, einmal je Site; ein Connector bedient jedes Unternehmen ([Kanzleibote Connector](connector.md)). Das Token wird verschlüsselt gespeichert und nirgends angezeigt, weder in einer Zeile noch in einer Meldung oder einem Protokoll. Nur ein System Manager liest oder ändert diesen Datensatz, da ein Token jedem Unternehmen des Connectors dient, und eine neue Adresse löscht das Token, damit es nie an eine Adresse geht, für die es nicht gegeben wurde; geben Sie das Token mit der neuen Adresse erneut ein. Eine Adresse enthält keinen Benutzernamen und kein Passwort (`https://user@host/` wird abgewiesen); das Token gehört in sein eigenes Feld. Einfaches `http` gehört nur auf denselben Rechner oder in ein privates Netz. Die App nutzt keinen Proxy, was immer die Umgebung des Servers nennt (`http_proxy`, `https_proxy`), da ein Proxy das Token einer einfachen `http`-Adresse sähe; ein Connector hinter einem Proxy wird über seine eigene Adresse erreicht. Die App folgt keiner Weiterleitung: Eine Adresse, die mit einer antwortet, erhält nichts, und die Datei bleibt bereit.

- **Bevor etwas hinausgeht**, muss die Beschreibung des Connectors die Schnittstelle 1 nennen und das Unternehmen mit der Art jeder Datei erlauben (das Paket als `package`, einzelne Belege als `invoice-out`, `invoice-in` oder `other`); ein Paket wird nie gemailt, und eine Art, deren Ordner beim Connector keine Datei aufnehmen kann, wird abgewiesen. Sonst wird die Erstellung mit dem Satz abgewiesen, und eine Datei einer gebuchten Übergabe ist damit *Abgelehnt*. Ein nicht erreichbarer Connector hält eine Erstellung nicht auf: Sie geht mit einer Warnung durch, und die Dateien gehen hinaus, sobald der Connector antwortet.
- **Nach dem Buchen** gehen die Dateien, deren Weg *Connector* ist, im Hintergrund an den Connector. Jede Datei geht mit einem Idempotenzschlüssel hinein, der aus der Datei der Übergabe und ihrem Versuch abgeleitet ist, so dass ein wiederholter Aufruf denselben Vorgang zurückgibt und die Datei nie zweimal einreicht.
- **Die Status** kommen vom Connector: Der Lauf alle fünf Minuten und die Schaltfläche **Lieferung prüfen** holen sie für jede Datei, die sich noch ändern kann (*Wird abgelegt*, *Wartet*, *Wird gesendet*, *Verschwunden*), und schreiben sie mit der Zeit der Prüfung an die Datei. Eine Datei endet *Hochgeladen* oder *Angenommen*, oder *Fehlgeschlagen*, *Nicht abgelegt*, *Nicht gesendet* oder *Unterbrochen* mit dem Grund und Code, den der Connector meldet.
- **Was zurückkommt**, steht mit Grund, Code und Ausweg in der Tabelle der Dateien, zusammen mit dem, was der Connector ergänzt: dass er eine abgelehnte Datei wieder aus dem überwachten Ordner genommen hat, und ein weiteres Problem, das das Upload-Programm protokolliert hat.
  - *Nicht abgelegt*: Der Connector konnte die Datei nicht ablegen und hat ihren Schlüssel freigegeben; der Lauf reicht sie mit demselben Schlüssel erneut ein, nach derselben wachsenden Pause wie bei einer vorübergehenden Ablehnung, und hört nach zwei Tagen mit einem Satz auf, der das sagt.
  - *Fehlgeschlagen*, *Nicht gesendet*, *Unterbrochen*: Das Upload-Programm oder der Mailserver hat die Datei abgelehnt, oder der Connector hat beim Senden angehalten; der Connector hält den Schlüssel an diesen Vorgang gebunden. Ist die Ursache behoben, fragt **An den Connector liefern** zuerst den Connector nach dem Vorgang: Ein Vorgang, den sein eigener neuer Versuch seither weitergebracht hat (hochgeladen, angenommen oder noch offen), behält diesen Status und wird nicht erneut eingereicht, und solange der Connector nicht gefragt werden kann, geht nichts hinein; nur ein Vorgang, der weiter ohne Erfolg beendet ist, wird mit einem neuen Schlüssel erneut eingereicht (der Versuch zählt hoch), nie von selbst; der frühere Vorgang und sein Ergebnis bleiben im Verlauf der Datei, der die letzten 20 Zeilen behält und die weggelassenen zählt.
  - Eine Ablehnung des Connectors selbst (*Abgelehnt*), etwa ein Unternehmen oder eine Art, die er nicht bedient, wartet ebenso auf eine Person.
  - Eine vorübergehende Ablehnung (ein Ordner, der keine Datei aufnehmen kann, eine Datei desselben Namens im Ordner, ein Schreibfehler, ein Fehler des Connectors, ein Token, das er nicht annimmt) und ein nicht erreichbarer Connector lassen die Datei *Bereit*: Der Lauf versucht es nach einer Pause erneut, die mit jedem Versuch wächst, und hört nach zwei Tagen mit einem Satz auf, der das sagt. **An den Connector liefern** beginnt die zwei Tage neu.
  - *Verschwunden*, oder ein Vorgang, den der Connector nicht mehr kennt, ohne Ergebnis nach sieben Tagen: Der Lauf fragt nicht mehr nach und sagt das; fragen Sie bei der Kanzlei nach, ob der Beleg angekommen ist.
- **Eine Übergabe, die nach dem Einreichen ihrer Dateien storniert wird**, lässt diese Dateien dort: Beim Connector und in der Belegablage lässt sich nichts zurückziehen.

## Die Belegkennungen

Kanzleibote > Belegkennungen listet das Verzeichnis: eine Zeile je Kennung, benannt nach der Kennung selbst, mit Unternehmen, Beleg, dem SHA-256 seiner Dateien, der Übergabe, die sie vergeben hat, und ihrem Status (*Vergeben*, *Übergeben*, *Ersetzt*). Die Datenbank hält eine gültige Kennung je Unternehmen, Beleg und Zweck, welche Erstellungen auch gleichzeitig laufen. Keine Rolle kann eine Kennung von Hand anlegen, ändern oder löschen, und das Löschen oder Umbenennen wird auch dem Administrator verweigert. Ein Beleg zeigt seine Kennungen im Reiter Verbindungen seines Formulars, unter Steuerkanzlei; dem Beleg wird kein Feld hinzugefügt.

![Das Verzeichnis der Belegkennungen](../bilder/de/document-ids.png)

## Die Seiten für die Kanzlei

Die Personen der Kanzlei sind Website-Benutzer der Site, nie Desk-Benutzer: Sie haben keine Berechtigung auf Handover, File oder einen anderen Datensatz der App, und ein Aufruf von `/api/resource` oder `frappe.client` wird ihnen verweigert.

- **Die Person.** Ein Kanzleibote Manager legt den Website-Benutzer an (User, Typ Website User, ohne Rollen) und schickt ihm den Link, mit dem er sein Passwort setzt (Reset Password am Benutzer). Lassen Sie die Selbstregistrierung ausgeschaltet (Website Settings, Disable Signup), damit niemand selbst einen Website-Benutzer anlegt.
- **Zugang.** Kanzleibote > Zugang Steuerkanzlei enthält eine Zeile je Person und Unternehmen: den Website-Benutzer, das Unternehmen, *Aktiv* und was die Person selbst einstellen darf: das Festschreiben der Stapel des Unternehmens beim Import und die Benachrichtigung bei einer neuen Übergabe. Ein Desk-Benutzer erhält keine Zeile. Ein Kanzleibote Manager pflegt die Zeilen und kann jeden Website-Benutzer der Site zu einem Benutzer der Kanzlei für ein Unternehmen machen, auch den Portalkontakt eines Kunden; vergeben Sie Zugangszeilen daher mit Bedacht. Mit der ersten aktiven Zeile erhält eine Person die Rolle *Kanzleibote Portal User*, die keinen Desk öffnet und die Seite in das Portalmenü der Person stellt; sie geht mit der letzten aktiven Zeile, und ohne sie zeigt die Seite nichts. Geben Sie einem Benutzer der Kanzlei kein Rollenprofil: Ein Rollenprofil setzt die Rollen des Benutzers bei jedem Speichern und kann die Portalrolle wieder entfernen.
- **Die Seite** `/tax-office` listet je Unternehmen einer aktiven Zeile die gebuchten regulären Übergaben, der neueste Zeitraum zuerst, jede mit ihren Dateien zum Herunterladen; eine Test-Übergabe wird nicht gezeigt. Sonst zeigt sie nichts von der Site, und ohne Zeile sieht eine Person kein Unternehmen.

![Die Seite der Kanzlei](../bilder/de/tax-office.png)

- **Downloads** gehen über eine einzige Methode, die die aktive Zeile der Person für das Unternehmen der Übergabe prüft, dass die Datei zu einer gebuchten regulären Übergabe dieses Unternehmens gehört und dass sie noch die Kopie ist, die hinausging, mit derselben Prüfung und demselben Satz wie der Download im Desk; eine geratene Übergabe, Zeile oder Dateiadresse wird gleich abgewiesen. Jeder Versuch wird im Access Log von Frappe mit Person, Übergabe und Datei protokolliert, ein abgewiesener als *Download refused*, eine ersetzte Kopie eingeschlossen, mit Übergabe und Zeile im Referenzfeld des Protokolls, wenn sie die Form eines Namens haben, und sonst als *not a valid name*; die Person erfährt nicht mehr, als dass er abgewiesen ist. Das Access Log hält die Adresse fest, von der die Anfrage kam: Hinter einem Proxy muss der Proxy `X-Forwarded-For` auf die Adresse setzen, die er sieht. Frappe behält das Access Log, bis Access Log in den Log Settings eingetragen wird, die dann Einträge löschen, die älter als die dort gesetzten Tage sind; wenn Sie es eintragen, setzen Sie die Tage so lang, wie die Downloads nachvollziehbar sein müssen. Die Methode ist auf 120 Aufrufe je Minute und angemeldeter Person begrenzt, und eine Datei geht mit `Cache-Control: no-store` hinaus.
- **Einstellungen.** Wo die Zeile es erlaubt, stellt die Person auf der Seite ein, ob die Stapel des Unternehmens beim Import festgeschrieben werden und ob ihr eine neue reguläre Übergabe des Unternehmens gemailt wird. Eine Änderung des Festschreibens geht über die Einstellungen Steuerkanzlei, deren Verlauf die Person nennt, mit einem Kommentar, dass sie über die Seite gesetzt wurde.
- **Anmeldung mit zweitem Faktor.** Diese Benutzer sehen die Bücher eines Unternehmens, erzwingen Sie für sie daher die Anmeldung mit zweitem Faktor: Schalten Sie in den System Settings die Zwei-Faktor-Authentifizierung ein und wählen Sie das Verfahren (eine Authenticator-App, ein Einmalcode per E-Mail oder SMS), öffnen Sie dann die Rolle *Kanzleibote Portal User* (Rollenliste) und haken Sie dort Two Factor Authentication an. Die erste Anmeldung fragt dann nach dem zweiten Faktor, und nur wer ihn bestanden hat, erreicht die Seite.

## Die erste Übergabe nach dem Start der Bücher

Ein Unternehmen, das seine Bücher zum Jahreswechsel in ERPNext beginnt, bucht seine Eröffnung am ersten Tag der Bücher: einen Buchungssatz mit den Eröffnungssalden und eine Eröffnungsrechnung je offenem Posten eines Kunden oder Lieferanten, alle als Eröffnungsbuchung markiert (`is_opening`), etwa mit dem Opening Invoice Creation Tool erstellt. Dieser Tag ist der erste Tag des ersten übergebenen Zeitraums, und die Eröffnung geht mit nichts hinaus:

- **Als Eröffnung markierte Einträge werden nicht übergeben.** Die Kanzlei führt die Eröffnungssalden und die offenen Posten der früheren Jahre in ihren eigenen Büchern; ein erneuter Import würde jeden Saldo und jeden offenen Posten verdoppeln. Die Übergabe lässt sie mit einem Hinweis aus, der nennt, wie viele Belege, führt jeden als *Ausgelassen* und übergibt kein Bild von ihnen. Ein Beleg ist eine Eröffnungsbuchung, wenn ERPNext ihn so markiert, gleich auf welchen Konten, und er wird ausgelassen, wenn er auf dem ersten Tag eines Geschäftsjahres des Unternehmens datiert ist. Eine Eröffnungsbuchung an einem anderen Tag, etwa eine versehentlich mitten im Jahr gesetzte Markierung, wird mit einer Zeile unter Belege abgewiesen: Ist sie wirklich eine Eröffnungsbuchung, lässt ein Grund in dieser Zeile sie aus; sonst entfernen Sie die Markierung in ERPNext.
- **Ein Zeitraum, der nur die Eröffnung enthält** (oder nur ausgelassene Belege), wird trotzdem erstellt und gebucht, ohne jede Datei, mit einem Hinweis, dass es im Zeitraum nichts zu übergeben gibt (und wie viele Belege ausgelassen wurden), und den Zeilen *Ausgelassen*; eine Übergabe, deren eigener Zeitraum leer ist, die aber späte Belege oder Umkehrungen früherer Zeiträume trägt, sagt stattdessen das, so dass der Zeitraum als übergeben zählt; der Download sagt, dass es nichts herunterzuladen gibt, die Seite der Kanzlei zeigt die Übergabe ohne Dateien, und für sie geht keine E-Mail hinaus.
- **Eine spätere Zahlung einer Eröffnungsrechnung geht normal hinaus** und trägt die Nummer der Eröffnungsrechnung in Belegfeld 1, genau wie bei jeder Rechnung: bei einer Kundenrechnung ihren Namen, bei einer Lieferantenrechnung die Rechnungsnummer des Lieferanten, wo sie in das Feld passt, sonst ihren Namen. Das Opening Invoice Creation Tool benennt jede Rechnung nach der Rechnungsnummer, die es erhält; geben Sie ihm daher die Nummer, unter der die Kanzlei den offenen Posten führt. Zwei Parteien mit derselben Rechnungsnummer würden auf diesem Namen zusammenstoßen, daher müssen die Nummern über Kunden und Lieferanten hinweg eindeutig sein.
- **Eine später korrigierte Eröffnung** (eine Eröffnungsbuchung in einem späteren Zeitraum, nach dem Jahresabschluss) wird wie jede Eröffnungsbuchung abgewiesen, die nicht auf dem ersten Tag liegt; mit einem Grund freigegeben wird sie mit einer Zeile *Ausgelassen* ausgelassen und ist nie ein später Beleg. Eine stornierte Eröffnungsbuchung wird mit dem Hinweis *an opening voucher, cancelled; left out* ausgelassen.

## Späte Belege und späte Stornierungen

Ein Beleg, der in einem Zeitraum datiert ist, den eine gebuchte reguläre Übergabe abdeckt, den keine gebuchte Übergabe trägt, den keine Person freigegeben hat und der nicht storniert ist, ist ein *später Beleg*, wann immer er gebucht wurde; eine Stornierung, deren Umkehrung in einem solchen Zeitraum datiert ist, eine *späte Stornierung*. Keiner geht verloren, und keiner braucht eine Person:

- **Sie reisen mit der nächsten regulären Übergabe** des Unternehmens, für welchen Zeitraum sie auch ist, jeder in einem eigenen Stapel für den früheren Zeitraum, zu dem er gehört, mit seinem wahren Datum. Ein später Beleg geht genau wie in einer normalen Übergabe hinaus, mit seinem Belegbild und einer eigenen Beleg-ID: `EXTF_Buchungsstapel_<Zeitraum>-Nachtrag.csv` mit seinem Paket `package-<Zeitraum>-Nachtrag.zip` (oder seinen einfachen Belegen auf der neuen Version der Belegablage, nach der Rechnungsnummer benannt und um Zeitraum und Kennzeichen ergänzt, etwa `RE-1001_2026-09-Nachtrag.pdf`, damit sie nie auf einen Beleg des eigenen Zeitraums der Übergabe treffen). Eine späte Stornierung geht als ihre aufbewahrten Zeilen umgekehrt hinaus: `EXTF_Buchungsstapel_<Zeitraum>-Storno.csv`. Späte Belege und späte Stornierungen eines Zeitraums haben je eine Datei, damit die Namen sagen, was die Kanzlei importiert: neue Belege mit ihren Verknüpfungen oder Umkehrungen von Belegen, die sie schon hat. Alles steht in der Eingabe der Übergabe, und das Buchen erstellt daraus dieselben Dateien erneut.
- **Die Übergabe führt sie** unter Belege als *Später Beleg* oder *Späte Umkehrung* mit dem Zeitraum, zu dem sie gehören, und ein Hinweis nennt, wie viele späte Belege für welche Zeiträume hinausgehen. Ein später Stapel für ein Geschäftsjahr, das ein Period Closing Voucher abgeschlossen hat, wird mit einer Warnung erstellt, die das sagt; sprechen Sie mit der Kanzlei, bevor diese Übergabe hinausgeht.
- **Der Jahresabschluss ist nie spät**: Ein Period Closing Voucher wird nicht übergeben, die Kanzlei schließt das Jahr in ihrem eigenen Programm; im zu bauenden Zeitraum werden seine Einträge mit Hinweis ausgelassen, so dass das Jahr in ERPNext vor oder nach der Erstellung der Übergabe für Dezember abgeschlossen werden kann. Ein später Beleg einer Art, die die App nicht übergibt (etwa ein Lagerbeleg), weist die Erstellung mit demselben Satz ab, den er in seinem eigenen Zeitraum erhält, und der Ausweg ist derselbe: ihn stornieren oder als Belegart buchen, die die App übergibt; die Liste dessen, was wartet, zeigt ihn mit diesem Satz. Ein Beleg, den die normale Erstellung ohne Zeile auslässt, etwa einer, dessen Einträge sich zu null saldieren, bleibt still aus dem späten Stapel.
- **Nur Zeiträume, die eine gebuchte reguläre Übergabe oder Korrektur abdeckt, zählen.** Die Monate vor der ersten Übergabe gehören dem, der die Bücher damals führte, und ein Monat, den noch keine Übergabe abdeckt, geht mit seiner eigenen regulären Übergabe hinaus.
- **Nie doppelt.** Ein Beleg oder eine Umkehrung, die eine gebuchte Übergabe trägt, wird nie erneut genommen: Zwei gleichzeitig offene Entwürfe tragen ihn beide, aber das zweite Buchen wird mit dem Satz abgewiesen, erneut zu erstellen; eine tragende Übergabe, die storniert wird, gibt ihn für die nächste Erstellung frei; und wenn der frühere Zeitraum selbst neu erstellt wird, nimmt der neu erstellte Zeitraum einen späten Beleg, der noch wartet, und lässt einen mit Hinweis aus, den eine spätere Übergabe schon getragen hat. Ein später Beleg, der storniert wird, bevor er hinausging, geht gar nicht hinaus; einer, der danach storniert wird, wird wie jeder Beleg umgekehrt.
- **Was wartet**, zeigt sich ohne Erstellen: **Wartet auf die nächste Übergabe** in den Einstellungen Steuerkanzlei des Unternehmens listet die späten Belege und späten Stornierungen mit ihren Zeiträumen und der Übergabe, die jeden Zeitraum abgedeckt hat.
- **Eine Korrekturübergabe**, die eine Person für einen früheren Zeitraum erstellt, ist für Belege gedacht, die an Ort und Stelle geändert wurden; Korrekturübergaben werden noch nicht erstellt. Späte Belege und späte Stornierungen brauchen nie eine.
- **Um späte Buchungen ganz zu verhindern**, legen Sie nach einer Übergabe einen Buchungszeitraum an (**Buchungszeitraum anlegen**, siehe Den Zeitraum schließen): ERPNext weist dann neue oder geänderte Belege in diesem Zeitraum ab, für alle, denen das lieber ist als späte Belege.

## Den Zeitraum schließen

Eine gebuchte reguläre Übergabe bietet **Buchungszeitraum anlegen** an. Nach einer Rückfrage legt sie einen Accounting Period von ERPNext für Unternehmen und Zeitraum der Übergabe an, mit den Belegarten, die ERPNext schließt, und verknüpft ihn in der Übergabe: Neue oder geänderte Belege in einem übergebenen Monat weist ERPNext dann ab. Von selbst legt die App keinen an. Ein Buchungszeitraum kann nicht in der Zukunft enden, und er bleibt, wenn die App entfernt wird.

## Was abgewiesen wird, und wie es weitergeht

| Was das Formular sagt | Ausweg |
|---|---|
| has no document image | das Bild anhängen oder die Rechnung in ihrer Zeile unter Belege mit einem Grund freigeben |
| was handed over in period … and is cancelled since | die Stornierung in der Kanzlei von Hand buchen, dann den Beleg mit einem Grund freigeben |
| is cancelled and only part of it … falls into this period | den Beleg mit einem Grund freigeben, um ihn und seine Stornierung auszulassen |
| the immutable ledger is off | in den Buchhaltungseinstellungen Enable Immutable Ledger einschalten |
| cannot be checked against the vendor's schema | `bench kanzleibote-fetch-schema` auf dem Server ausführen |
| is in the submitted regular hand-over … | eine spätere Änderung geht als Korrektur-Übergabe hinaus |
| … changed since the last build | erneut erstellen |
| correction hand-overs are not built yet | die Änderung in der Kanzlei von Hand buchen |
| settings: … | die Einstellungen Steuerkanzlei des Unternehmens korrigieren |
| has no centre, or two parties | in den Einstellungen ein Verrechnungskonto wählen |

Die Sätze der Leseseite sind Englisch, wie in der Dokumentation; der Ausweg daneben steht in der Sprache des Desks. Die übrigen Ablehnungen der Leseseite stehen auf der Seite [ERPNext](erpnext.md#was-abgewiesen-wird); jede nennt ihren Beleg und ihren Ausweg. Eine Abweisung, die keine Zeile oben nennt, zeigt den allgemeinen Ausweg: den Satz lesen, der den Beleg und die Ursache nennt, und den Beleg oder den Kontenplan in ERPNext oder die Einstellungen Steuerkanzlei ändern.

**Lohn und Gehalt.** Ein Mitarbeiter, ein Gesellschafter oder jede andere Partei als ein Kunde oder Lieferant hat kein Personenkonto bei der Kanzlei: Ein Eintrag mit einer solchen Partei, auch auf einem Forderungs- oder Verbindlichkeitskonto, ist ein Eintrag auf diesem Konto selbst, je Konto und Kostenstelle saldiert, und die Partei wird nicht geschrieben. Eine Gehaltszahlung ist eine Zeile; eine Gehaltsabgrenzung hat mehrere Konten auf beiden Seiten und geht über das Verrechnungskonto, das daher vor der ersten Übergabe gesetzt sein sollte. In erfundenen Zahlen:

| Einträge | Zeilen |
|---|---|
| Zahlung: 1740 Soll 2.500,00 (Anna) und 1.500,00 (Ben), 1200 Haben 4.000,00 | 4.000,00 Soll 1740 gegen 1200 |
| Abgrenzung: 4120 Soll 10.000,00, 4130 Soll 2.000,00; 1740 Haben 4.000,00 (Anna) und 3.000,00 (Ben), 1741 Haben 2.500,00, 1742 Haben 2.500,00 | mit Verrechnungskonto 1360: 10.000,00 Soll 4120, 2.000,00 Soll 4130, 7.000,00 Haben 1740, 2.500,00 Haben 1741 und 2.500,00 Haben 1742, je gegen 1360; ohne es abgewiesen mit dem Ausweg, eines zu wählen |

Eine Zahlung an einen Mitarbeiter (ein Vorschuss, eine Erstattung) geht ebenso hindurch, wie ein Buchungssatz. Ein solcher Eintrag muss auf einem eigenen Konto liegen (Verbindlichkeiten aus Lohn und Gehalt, Forderungen gegen Personal): Auf dem Forderungs- oder Verbindlichkeitskonto, das Kunden oder Lieferanten nutzen und das bei der Kanzlei das Sammelkonto ist, das nur über ihre Personenkonten bebucht wird, wird er mit diesem Ausweg abgewiesen. Als ein solches Konto zählt die App das Standard-Forderungs- und -Verbindlichkeitskonto des Unternehmens, die Konten, die Kunden, Lieferanten und ihre Gruppen für das Unternehmen nennen, und jedes Forderungs- oder Verbindlichkeitskonto, auf dem ein Beleg einen Kunden oder Lieferanten bewegt, ohne sich innerhalb dieses Belegs zu null zu saldieren: Eine bezahlte Rechnung zählt weiter, ein inzwischen stornierter Fehler nicht. Machen Sie einen versehentlich auf einem Lohnkonto gebuchten Kunden oder Lieferanten rückgängig, indem Sie diesen Beleg stornieren: Ein umkehrender Buchungssatz ist ein eigener Beleg und lässt das Konto weiter zählen; die Abweisung sagt, welcher dieser Gründe das Konto zählen lässt.

## Die App entfernen

Das Entfernen der App wird abgewiesen, solange es Übergaben gibt, außer die Site-Konfiguration setzt `kanzleibote_remove_handovers`: Eine Übergabe und ihre Belegkennungen können Unterlagen sein, die ein Unternehmen aufbewahren muss. Das Entfernen nimmt ihre DocTypes mit ihren Datensätzen, die in Übergaben gespeicherten Dateien, deren Verlauf, die beiden Rollen mit ihren Zuweisungen und Berechtigungen, den Arbeitsbereich und den Eintrag in der Leiste weg. Mit dieser Erlaubnis geht auch das Verzeichnis der Belegkennungen: Die Belegablage behält die Belege, die sie erhalten hat, und eine spätere Installation der App würde für dieselben Belege neue Kennungen vergeben, so dass ihre Belege ein zweites Mal ankämen. Die Buchungszeiträume, die eine Person angelegt hat, bleiben als Datensätze von ERPNext. Der Ordner mit dem Schema des Herstellers dient jeder Site der Bench und bleibt; löschen Sie ihn von Hand, sobald keine Site die App mehr hat.
