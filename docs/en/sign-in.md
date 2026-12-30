# Sign-in to the upload program, step by step

[Deutsch](../de/anmeldung.md)

Once after the setup, then about every 30 days, or when the connector reports that no sign-in is stored. The sign-in is always done by hand, by a person of the company with their own personal sign-in to the vendor's services (SmartLogin or SmartCard, with the right "Belege | Standardrechte" for the company's data set). Nothing in Kanzleibote enters, stores on its own behalf or forwards that sign-in. Background on the desktop is on the page [Desktop](desktop.md).

The steps use the compose file of [Deployment](deployment.md); for the Kubernetes example, the commands differ as noted there.

## Preparation (first time only)

1. In the file `.env` next to `deploy/compose/compose.yaml`, set `DESKTOP_ACCEPT_VENDOR_TERMS=yes`. This lets the first start download the upload program from DATEV and the Microsoft .NET runtimes from Microsoft and install them. **By setting it you accept DATEV's terms of use ([go.datev.de/agb](https://go.datev.de/agb)) and Microsoft's licence for the .NET runtimes ([license-information.md](https://github.com/dotnet/core/blob/main/license-information.md))**, see [Desktop](desktop.md#first-start-and-the-acceptance-switch).
2. In the folder `deploy/compose/`, run: `docker compose up -d`
3. Wait about two minutes. `docker compose logs desktop` must show `desktop-setup: done`.

## Signing in

1. On your own computer, open a tunnel to the machine that runs the desktop:
   `ssh -L 6080:127.0.0.1:6080 <user>@<host>`
2. In the browser, open <http://127.0.0.1:6080/vnc.html>.
3. Enter the user `desktop` and the password from `DESKTOP_VIEW_PASSWORD` in `.env`, then click **Connect** (there is no second password).
4. In the window of the upload program, dismiss the message "Betriebssystem nicht unterstützt" with **Ignorieren**.
5. Click **Anmelden** at the top. Firefox opens with the vendor's login page.
6. Choose **DATEV SmartLogin** and click **Weiter**.
7. Scan the QR code shown with the SmartLogin app on your phone and confirm in the app.
8. When Firefox says that the sign-in is complete, close Firefox (the cross at the top right).
9. In the upload program, choose the adviser and the client.

## Setting up the folders (first time only)

1. In the upload program, create the client folder. The base folder is preset to `D:\belege`; leave it.
2. The program creates one subfolder per document type (for example Rechnungseingang). Note the exact folder names.
3. If XML packages are to be uploaded: set up a folder "ohne Belegtyp" as XML interface. On a data set of the new version of the vendor's document store, XML packages are refused ([Desktop](desktop.md#observed)).
4. Open **Einstellungen**. Under "Umgang mit hochgeladenen Belegen", **Ablegen** must be selected with the folder `D:\archiv`. Click **Speichern**.
5. Tell the connector which of its targets belongs to which of these folders, per company (client) of the upload program, as its page describes ([Connector](connector.md)). The paths start at `belege/`, as noted, for example `belege/<client folder>/Rechnungseingang`.
6. Only when everything has been checked: switch on **Automatisch hochladen** at the top right.

## Checking

- The connector's health shows whether the program runs and whether a sign-in is stored ([Connector](connector.md)).
- Check at the tax office, or in the vendor's online document store, that uploaded documents arrived.

**Important:** whoever can read the volume `kanzleibote-wine` can use the sign-in. Restrict access to the machine accordingly ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)).
