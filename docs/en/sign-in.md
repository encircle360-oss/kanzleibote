# Sign-in to the upload program, step by step

[Deutsch](../de/anmeldung.md)

Once after the setup, then about every 30 days, or when the connector reports that no sign-in is stored. The sign-in is always done by hand, by a person of the company with their own personal sign-in to the vendor's services (SmartLogin or SmartCard, with the right "Belege | Standardrechte" for the company's data set). Nothing in Kanzleibote enters, stores on its own behalf or forwards that sign-in. Background on the desktop is on the page [Desktop](desktop.md). This page is for the desktop shape; the mail shape has no desktop and no sign-in ([Deployment](deployment.md#which-shape-to-take)).

One desktop holds the sign-in of one person. After the sign-in, the upload program lists the companies that person may serve; one desktop serves all of them, each allowed in the connector. Companies that need another person's sign-in need a second desktop with its own sign-in ([Deployment](deployment.md#several-companies)).

The steps use the compose file of [Deployment](deployment.md); for the Kubernetes example, the commands differ as noted there. The pictures of the steps inside the upload program are drawn diagrams: the numbers in the pictures are the numbers of the steps, and the labels are those the program shows, in German, with their meaning in brackets.

## Preparation (first time only)

1. In the file `.env` next to `deploy/compose/desktop/compose.yaml`, set `DESKTOP_ACCEPT_VENDOR_TERMS=yes`. This lets the first start download the upload program from DATEV and the Microsoft .NET runtimes from Microsoft and install them. **By setting it you accept DATEV's terms of use ([go.datev.de/agb](https://go.datev.de/agb)) and Microsoft's licence for the .NET runtimes ([license-information.md](https://github.com/dotnet/core/blob/main/license-information.md))**, see [Desktop](desktop.md#first-start-and-the-acceptance-switch).
2. In the folder `deploy/compose/desktop/`, run: `docker compose up -d`
3. Wait about two minutes. `docker compose logs desktop` must show `desktop-setup: done`. Without the switch it shows instead what is missing and waits:

   ![The desktop's message without the acceptance switch](../bilder/desktop-waiting.svg)

## Opening the remote view

1. On your own computer, open a tunnel to the machine that runs the desktop:
   `ssh -L 6080:127.0.0.1:6080 <user>@<host>`
   (for the Kubernetes example: `kubectl port-forward`, see [Deployment](deployment.md#kubernetes)).
2. In the browser, open <http://127.0.0.1:6080/vnc.html>.
3. Enter the user `desktop` (1) and the password from `DESKTOP_VIEW_PASSWORD` in `.env` (2), and confirm (3).

   ![The remote view's password prompt](../bilder/remote-view-password.en.svg)

4. Click **Connect** (1). There is no second password. The clipboard between your computer and the remote view is off.

   ![The remote view's connect page](../bilder/remote-view-connect.en.svg)

## Signing in

1. In the window of the upload program, dismiss the message "Betriebssystem nicht unterstützt" with **Ignorieren** (1). If the program shows its news dialog, read and close it.
2. Click **Anmelden** at the top (2). Firefox opens with the vendor's login page.

   ![Step 1 and 2 in the upload program](../bilder/program-sign-in.en.svg)

3. Choose **DATEV SmartLogin** (1) and click **Weiter** (2).
4. Scan the QR code shown (3) with the SmartLogin app on your phone and confirm in the app.

   ![Step 3 and 4 on the login page](../bilder/program-login.en.svg)

5. When Firefox says that the sign-in is complete, close Firefox (the cross at the top right).

## Setting up the company folder (first time only)

1. In the upload program, choose the adviser and the client (1).
2. Create the company folder and choose the folder naming scheme **adviser number - client number** (2). The connector finds the company's folders by this name, for example `29098-55003`.
3. Leave the base folder at the preset `D:\belege` (3). The program creates one subfolder per document type the company's document store offers, below the company folder.

   ![Steps 1 to 3 for the company folder](../bilder/program-company-folder.en.svg)

4. XML packages need no folder of their own: the program picks them up from the folder "ohne Belegtyp" it creates with the company folder. List the company in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` only if its data set is on the previous version of the vendor's document store; on the new version packages are refused ([Desktop](desktop.md#observed)).
5. Open **Einstellungen** (1). Under "Umgang mit hochgeladenen Belegen", **Ablegen** must be selected (2) with the folder `D:\archiv` (3). Click **Speichern** (4).

   ![Step 5 in the settings](../bilder/program-settings.en.svg)

## Allowing the company in the connector

The connector serves only the companies its configuration names; by default none.

1. Add the company as adviser and client number to `KANZLEIBOTE_COMPANIES_ALLOWED` in `.env`, several separated by commas, for example `KANZLEIBOTE_COMPANIES_ALLOWED=29098-55003` (for the Kubernetes example, in `deployment.yaml`).
2. Start the connector again: `docker compose up -d connector`
3. Check that the connector finds the company and its folders:

   ```sh
   curl -s -H "Authorization: Bearer <KANZLEIBOTE_API_TOKEN from .env>" http://127.0.0.1:8090/v1/companies
   ```

   What the answer holds and how files are handed in is on the page [Connector](connector.md).

## Switching on the automatic upload

Only when everything has been checked: switch it on by hand, **Automatisch hochladen** at the top right (1); nothing in Kanzleibote switches it on. From then on, the program uploads every file the connector places in a watched folder. The switch is set once and stays on across restarts. The notice "Betriebssystem nicht unterstützt" at every start does not block uploads.

![Switching on the automatic upload](../bilder/program-auto-upload.en.svg)

## Checking

- The connector's health shows whether the program runs and whether a sign-in is stored ([Connector](connector.md)).
- Check at the tax office, or in the vendor's online document store, that uploaded documents arrived.

**Important:** whoever can read the volume `kanzleibote-wine` can use the sign-in. Restrict access to the machine accordingly ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)).

## Not verified

Observed with version 5.51: the sign-in by hand, its survival across restarts and the re-creation of the containers, the unattended upload under Wine and the archive layout ([Desktop](desktop.md#observed)). Not verified: how long a sign-in lasts without a new one (the vendor names 30 days), the sign-in with a SmartCard, and these steps on a second desktop.
