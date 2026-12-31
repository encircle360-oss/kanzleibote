# User guide

[Deutsch](../de/anleitung.md)

How a company hands a period to its tax office with the Frappe app: the settings of the company, a hand-over from its draft to the download, the release of a voucher without image, the document ids and the Accounting Period that closes a handed-over month. The pictures are taken by the CI from the app's own forms with invented data ([Development](development.md#pictures-of-the-desk)). What the app reads and the rule from ledger entries to rows are on the page [ERPNext](erpnext.md).

## Before the first hand-over

- **Roles.** A *Kanzleibote Manager* keeps the settings, builds, submits and cancels hand-overs. A *Kanzleibote User* builds, submits and downloads. Both are limited by User Permission on Company: a person with a User Permission for one company sees and builds only that company's hand-overs, settings and document ids.
- **The immutable ledger** (Accounts Settings, Enable Immutable Ledger) must be on; without it no hand-over is built.
- **The vendor's schema.** Every `document.xml` is checked against the vendor's schema before anything is stored. Installing and migrating the app fetch it into the folder `kanzleibote-xsd` of the bench's sites folder (or the folder `KANZLEIBOTE_XSD_DIR` names); a server that cannot reach the vendor's portal says so, and `bench kanzleibote-fetch-schema` fetches it later. The schema is never part of the repository or of an image. Without it a build is refused with the way out.
- **The settings of the company**, see below.

## Settings

Kanzleibote > Tax Adviser: one record per company, named after it. A company without its own settings builds no hand-over; the settings of another company never stand in.

![The settings of a company](../bilder/en/settings.png)

- **Data Set:** adviser and client number at the tax office, account length and chart.
- **Document Store Version:** *Previous*, or *New* for a company whose document store is on the vendor's new version, which takes no document package: its batch then carries no document links, its documents go as plain files named by invoice number, and no document ids are issued.
- **Batch:** whether the tax office's program locks the imported bookings, and where a delivered document lands (inbox or filed).
- **Accounts:** the tax accounts, the automatic accounts of the adviser's chart, what happens with a row on an automatic account, the clearing account, the intra-community supply accounts and the reverse charge pairs (input tax account to output tax account). Each is a link to an account of the company with an account number; the form offers only those. **Choose the clearing account before the first hand-over**: a voucher with two parties or with several entries on both sides is booked through it, and refused without it.
- **Cost Centres:** the code (KOST1) of each cost centre at the tax office; without rows no cost centre goes out.
- **Routes:** how the batch, the document package and the documents of outgoing invoices, incoming invoices and other vouchers reach the tax office. The batch is a *Download*. The package and the documents of each kind are a *Download* or go to the *Connector* ([Delivery through the connector](#delivery-through-the-connector)); the documents of a kind can also be *Delivered Elsewhere*, when another system already brings them to the document store: tick the confirmation, and the hand-over leaves those documents out, issues no id for them and their rows carry no link. *Company at the Connector* shows the company as the connector names it, adviser and client number joined by a hyphen.

## A hand-over step by step

### Create the draft

Kanzleibote > Handovers > New: the company, the period (From, To) and the purpose:

- **Regular:** the bookings of the period. One regular hand-over per company and day; a second one for an overlapping period is refused.
- **Test:** a test period with document ids of its own, whose vouchers must be marked TEST as the format package demands.
- **Correction:** names the submitted regular hand-over it corrects. Correction hand-overs are not built yet; a build is refused with that sentence, and a change after a submitted regular hand-over is booked at the tax office by hand.

The name comes from the company's abbreviation and the period: `KBM-2026-11`, a correction `KBM-2026-11-C1`, a test `KBM-2026-11-T1`. A regular hand-over made again after a cancelled one is `KBM-2026-11-2`.

### Build

The button **Build** reads the period in a background job; a progress bar shows its steps, and the form reloads when it is done. Building issues no document id and stores no file: it checks the period and the files the format package would build, and stores the result on the draft.

A **refused build** shows every refusal and warning as a row of a table: the voucher, refusal or warning, the sentence, and the way out.

![A refused build with its findings and the row to release an invoice](../bilder/en/handover-refused.png)

### Release a voucher

An incoming or outgoing invoice without an image is refused. If the image cannot be attached (a paper invoice, say), the refused build has added a row for it under **Vouchers**: enter the reason in that row, save, and build again. The person and the time of the release are stored with the reason. Other vouchers without image go out with a warning; their rows carry no document link.

A voucher that was handed over and is cancelled later needs nothing of this: the regular hand-over of the period its cancellation falls into carries the rows the tax office has, turned around, with the booking text *Storno …*, the original Belegfeld 1 and the link to the original document, so that the tax office sees the reversal next to the document it already has (the row says *Reversal* and names the original hand-over). **Reversals As** in the Tax Adviser Settings chooses between the rows with swapped sides (the default) and the general reversal, which swaps the sides the same way and also sets the batch format's marker; have the tax office confirm the result with one imported reversal before using it for real. A reversal dated in a period that was already handed over, such as a cancellation after that period's hand-over or one booked back into it, goes out by itself with the next regular hand-over, in a batch of its own for that period, since the batch format refuses rows outside a batch's dates (the row says *Late Reversal* and names the period). A period built again after its hand-over was cancelled keeps the rows of a voucher whose reversal already went out, so that the tax office never gets the reversal twice. The release row appears only for a cancelled voucher whose original and reversal fall into different periods while it was never handed over, or whose cancellation cannot be turned around: once its cancellation is settled at the tax office by hand, the reason releases it, and its entries are left out of this hand-over (the row says *Left Out*).

A release, a change of the period or of the company makes the last build stale: build again.

### Submit

After a build that went through, the form offers **Submit** and lists the vouchers with their rows, amounts and the document id each already has.

![A built draft that waits for its submit](../bilder/en/handover-built.png)

Submit asks once, then works in a background job:

1. It checks that nothing changed since the build: no voucher booked or cancelled in the period, no file attached, no release changed, no setting changed. Otherwise it is refused with *build again*.
2. It builds the files again from the input stored by the build and checks that every voucher's files are still the same.
3. It stores the new document ids in the registry and commits them, before any file is stored.
4. It stores the batch, the package parts and a copy of each plain document under its new name as private files of the hand-over and submits it. The hand-over keeps its own copies: whatever happens later to a voucher's attachment, what went out stays with the hand-over.

A submitted hand-over keeps the exact input it was built from, the version of the format package and of the ledger rule, the creation time written into its files, the warnings and the releases. After submit only the delivery state of its files and the link to an Accounting Period change. Submitting through the API without the button is refused.

### Download

A submitted hand-over lists its files with a button **Download** each, and **Download All Files** gives them as one ZIP file. A downloaded file is marked *Downloaded* with the time. Every download checks that the file is still there and has the SHA-256 recorded when it went out; a file that is missing or changed is refused with a sentence that names it. A voucher that a submitted hand-over names cannot be deleted.

![A submitted hand-over with its downloads](../bilder/en/handover-submitted.png)

### Cancel

A Kanzleibote Manager can cancel a submitted hand-over. Its document ids stay: the document store accepts an id only once, so the next hand-over of the same vouchers gives them the same ids (the change says *Repeated*). A cancelled hand-over stays as the record of what went out and cannot be deleted. A voucher of a submitted regular hand-over never goes into another regular one.

### Delivery through the connector

Kanzleibote > Connector holds the address and the token of the Kanzleibote Connector, once per site; one connector serves every company ([Kanzleibote Connector](connector.md)). The token is stored encrypted and shown nowhere, not in a row, a message or a log. Only a System Manager reads or changes this record, since one token serves every company of the connector, and a new address clears the token, so that it never goes to an address it was not given for; enter the token again with the new address. An address carries no user name or password (`https://user@host/` is refused); the token goes in its own field. Plain `http` belongs on the same machine or a private network only. The app uses no proxy, whatever the environment of the server names (`http_proxy`, `https_proxy`), since a proxy would see the token of a plain `http` address; a connector behind a proxy is reached by its own address. The app follows no redirect: an address that answers with one gets nothing, and the file stays ready.

- **Before anything goes out**, the connector's description must name interface 1 and allow the company with the kind of each file (the package as `package`, plain documents as `invoice-out`, `invoice-in` or `other`); a package is never mailed, and a kind whose folder at the connector cannot take a file is refused. Otherwise the build is refused with the sentence, and a file of a submitted hand-over is *Refused* with it. A connector that cannot be reached does not stop a build: it passes with a warning, and the files go out once the connector answers.
- **After Submit** the files whose route is *Connector* go to the connector in the background. Each file goes in with an idempotency key derived from the hand-over file and its attempt, so that a repeated call returns the same item and never hands the file in twice.
- **The states** come from the connector: the sweep every five minutes and the button **Check Delivery** fetch them for every file that may still change (*Placing*, *Waiting*, *Sending*, *Gone*) and write them to the file with the time of the check. A file ends *Uploaded* or *Accepted*, or *Failed*, *Not Placed*, *Not Sent* or *Interrupted* with the reason and code the connector reports.
- **What comes back** shows with its reason, code and way out in the table of files, together with what the connector adds: that it took a refused file back out of the watched folder, and a further problem the upload program logged.
  - *Not Placed*: the connector could not place the file and has freed its key; the sweep hands it in again with the same key, after the same growing pause as a temporary refusal, and stops after two days with a sentence that says so.
  - *Failed*, *Not Sent*, *Interrupted*: the upload program or the mail server refused the file, or the connector stopped while sending; the connector keeps the key bound to that item. Once the cause is removed, **Deliver to the Connector** first asks the connector for the item: an item its own retry took further since (uploaded, accepted or still open) keeps that state and is not handed in again, and nothing goes in while the connector cannot be asked; only an item still ended without success is handed in again with a new key (the attempt counts up), never by itself; the earlier item and its outcome stay in the file's history, which keeps the last 20 lines and counts the ones it dropped.
  - A refusal of the connector itself (*Refused*), such as a company or kind it does not serve, waits for a person the same way.
  - A temporary refusal (a folder that cannot take a file, a file of the same name in the folder, a write error, an error of the connector, a token it does not take) and a connector that cannot be reached leave the file *Ready*: the sweep tries again after a pause that grows with each try, and stops after two days with a sentence that says so. **Deliver to the Connector** starts the two days again.
  - *Gone*, or an item the connector no longer knows, without a result after seven days: the sweep stops asking and says so; check at the tax office whether the document arrived.
- **A hand-over cancelled after its files went to the connector** leaves those files there: nothing can be withdrawn from the connector or the document store.

## The document ids

Kanzleibote > Document IDs lists the registry: one row per id, named by the id itself, with company, voucher, the SHA-256 of its files, the hand-over that issued it and its state (*Issued*, *Handed Over*, *Superseded*). The database keeps one live id per company, voucher and purpose, whatever builds run at the same time. No role can create, change or delete an id by hand, and deleting or renaming one is refused for the Administrator too. A voucher shows its ids on the tab Connections of its form, under Tax Office; no field is added to the voucher.

![The registry of document ids](../bilder/en/document-ids.png)

## The pages for the tax office

The people of the tax office are website users of the site, never desk users: they have no permission on Handover, File or any other record of the app, and a call of `/api/resource` or `frappe.client` for them is refused.

- **The person.** A Kanzleibote Manager creates the website user (User, type Website User, without roles) and sends it the link to set its password (the user's Reset Password). Keep self sign-up off (Website Settings, Disable Signup), so that nobody makes a website user of their own.
- **Access.** Kanzleibote > Tax Adviser Access holds one row per person and company: the website user, the company, *Enabled*, and what the person may set: the lock on import of the company's batches and the notification on a new hand-over. A desk user takes no row. A Kanzleibote Manager keeps the rows and can make any website user of the site a tax-office user of a company, a customer's portal contact too, so give access rows with care. With the first enabled row a person gets the role *Kanzleibote Portal User*, which opens no desk and puts the page into the person's portal menu; it goes with the last enabled row, and without it the page shows nothing. Give a tax-office user no role profile: a role profile sets the user's roles on every save and can drop the portal role again.
- **The page** `/tax-office` lists, per company of an enabled row, the submitted regular hand-overs, newest period first, each with its files to download; a test hand-over is not shown. Nothing else of the site is shown, and a person sees no company without a row.

![The page of the tax office](../bilder/en/tax-office.png)

- **Downloads** go through one method, which checks the person's enabled row for the hand-over's company, that the file belongs to a submitted regular hand-over of that company and that it is still the copy that went out, with the same check and sentence as the download on the desk; a guessed hand-over, row or file address is refused alike. Every attempt is logged in Frappe's Access Log with the person, the hand-over and the file, a refused one as *Download refused*, a replaced copy included, with the hand-over and row in the log's reference field when they have the form of a name and as *not a valid name* otherwise; the person learns no more than that it is refused. The Access Log records the address the request came from: behind a proxy, the proxy must set `X-Forwarded-For` to the address it sees. Frappe keeps the Access Log until Access Log is added in Log Settings, which then deletes entries older than the days set there; when you add it, set the days to as long as the downloads must be traceable. The method is limited to 120 calls a minute per signed-in person, and a file goes out with `Cache-Control: no-store`.
- **Preferences.** Where the row allows it, the person sets on the page whether the company's batches are locked on import and whether a new regular hand-over of the company is mailed to them. A change of the lock goes through the Tax Adviser Settings, whose history names the person, with a comment that it was set through the page.
- **Two-factor sign-in.** These users see a company's books, so enforce two-factor sign-in for them: in System Settings turn on Two Factor Authentication and choose the method (an authenticator app, a one-time code by e-mail or SMS), then open the role *Kanzleibote Portal User* (Role list) and tick Two Factor Authentication there. The first sign-in then asks for the second factor, and only a person who passed it reaches the page.

## The first hand-over after starting the books

A company that starts its books in ERPNext at the turn of a year books its opening on the first day of the books: one journal entry with the opening balances and one opening invoice per open customer and supplier item, all marked as opening entries (`is_opening`), for example made with the Opening Invoice Creation Tool. That day is the first day of the first period handed over, and the opening goes out with nothing:

- **Entries marked as opening are not handed over.** The tax office carries the opening balances and the open items of the earlier years in its own books; importing them again would double every balance and every open item. The hand-over leaves them out with one note that names how many vouchers, records each as *Left Out*, and hands over no image of them. A voucher is an opening entry when ERPNext marks it so, whatever its accounts, and it is left out when it is dated on the first day of a fiscal year of the company. An opening voucher dated on any other day, a mark set by mistake in the middle of a year, say, is refused with a row under Vouchers: if it really is an opening voucher, a reason in that row leaves it out; otherwise remove the mark in ERPNext.
- **A period that holds only the opening** (or only vouchers left out) is built and submitted all the same, without any file, with a note that says there is nothing to hand over in the period (and how many vouchers were left out) and the rows *Left Out*; a hand-over whose own period is empty but which carries late vouchers or reversals of earlier periods says that instead, so that the period counts as handed over; the download says that there is nothing to download, the page for the tax office shows the hand-over without files, and no mail goes out for it.
- **A later payment of an opening invoice goes out normally** and carries the opening invoice's number in Belegfeld 1, exactly as for any invoice: a customer invoice's name, a supplier invoice's bill number where it fits the field and its name otherwise. The Opening Invoice Creation Tool names each invoice by the invoice number it is given, so give it the number under which the tax office holds the open item. Two parties with the same invoice number would collide on that name, so the numbers must be unique across customers and suppliers.
- **An opening corrected later** (an opening entry dated in a later period, after the annual accounts) is refused like any opening voucher not on the first day; released with a reason it is left out with a row *Left Out* and is never a late voucher. A cancelled opening voucher is left out with the note *an opening voucher, cancelled; left out*.

## Late vouchers and late cancellations

A voucher dated in a period that a submitted regular hand-over covers, which no submitted hand-over carries, which no person released and which is not cancelled, is a *late voucher*, whenever it was posted; a cancellation whose reversal is dated in such a period is a *late cancellation*. Neither is lost and neither needs a person:

- **They travel with the next regular hand-over** of the company, whatever period it is for, each in a batch of its own for the earlier period it belongs to, with its true date. A late voucher goes out exactly as in a normal hand-over, with its document image and a document id of its own: `EXTF_Buchungsstapel_<period>-Nachtrag.csv` with its package `package-<period>-Nachtrag.zip` (or its plain documents on the new store version, named by invoice number with the period and the mark added, such as `RE-1001_2026-09-Nachtrag.pdf`, so that they never meet a document of the hand-over's own period). A late cancellation goes out as its stored rows turned around: `EXTF_Buchungsstapel_<period>-Storno.csv`. Late vouchers and late cancellations of one period have one file each, so that the names say what the tax office imports: new documents with their links, or reversals of documents it already has. All of it is stored in the hand-over's input, and the submit builds the same files again from it.
- **The hand-over lists them** under Vouchers as *Late Voucher* or *Late Reversal* with the period they belong to, and a note names how many late vouchers go out and for which periods. A late batch for a fiscal year a Period Closing Voucher has closed is built with a warning that says so; check with the tax office before that hand-over goes out.
- **The year-end closing is never late**: a Period Closing Voucher is not handed over, the tax office closes the year in its own program; inside the period being built its entries are left out with a note, so the year can be closed in ERPNext before or after December's hand-over is built. A late voucher of a type the app does not hand over (a stock voucher, for example) refuses the build with the same sentence it gets in its own period, and the way out is the same: cancel it or book it as a voucher type the app hands over; the list of what waits shows it with that sentence. A voucher the normal build leaves out without a row, such as one whose entries net to zero, stays out of the late batch quietly.
- **Only periods a submitted regular or correction hand-over covers count.** The months before the first hand-over belong to whoever kept the books then, and a month no hand-over covers yet goes out with its own regular hand-over.
- **Never twice.** A voucher or reversal that a submitted hand-over carries is never taken again: two drafts open at once carry it both, but the second submit is refused with the sentence to build again; a carrying hand-over that is cancelled frees it for the next build; and when the earlier period itself is built again, the rebuilt period takes a late voucher that is still waiting, and leaves out with a note one that a later hand-over already carried. A late voucher cancelled before it went out goes out not at all; one cancelled after it went out is reversed like any voucher.
- **What waits** shows without building: **Waiting for the Next Hand-over** on the company's Tax Adviser Settings lists the late vouchers and late cancellations with their periods and the hand-over that covered each period.
- **A correction hand-over** a person builds for an earlier period is meant for vouchers changed in place; correction hand-overs are not built yet. Late vouchers and late cancellations never need one.
- **To stop late postings altogether**, create an Accounting Period after a hand-over (**Create Accounting Period**, see Close the period): ERPNext then refuses new or changed vouchers in that period, for those who prefer that to late vouchers.

## Close the period

A submitted regular hand-over offers **Create Accounting Period**. After a question it creates an ERPNext Accounting Period for the hand-over's company and period, with the voucher types ERPNext closes, and links it on the hand-over: new or changed vouchers in a handed-over month are then refused by ERPNext. The app never creates one by itself. An Accounting Period cannot end in the future, and it stays when the app is removed.

## What is refused, and how to go on

| What the form says | Way out |
|---|---|
| has no document image | attach the image, or release the invoice with a reason in its row under Vouchers |
| was handed over in period … and is cancelled since | book the reversal at the tax office by hand, then release the voucher with a reason |
| is cancelled and only part of it … falls into this period | release the voucher with a reason to leave out the voucher and its reversal |
| the immutable ledger is off | turn on Enable Immutable Ledger in Accounts Settings |
| cannot be checked against the vendor's schema | run `bench kanzleibote-fetch-schema` on the server |
| is in the submitted regular hand-over … | a later change goes out as a correction hand-over |
| … changed since the last build | build again |
| correction hand-overs are not built yet | book the change at the tax office by hand |
| settings: … | correct the Tax Adviser Settings of the company |
| has no centre, or two parties | choose a clearing account in the settings |

The sentences of the read side are English, as in the documentation; the way out next to them is in the language of the desk. The other refusals of the read side are listed on the page [ERPNext](erpnext.md#what-is-refused); each names its voucher and its way out. A refusal no line above names shows the general way out: read the sentence, which names the voucher and the cause, and change the voucher or the chart of accounts in ERPNext or the Tax Adviser Settings.

**Payroll.** An employee, a shareholder or any party other than a customer or supplier has no personal account at the tax office: an entry with such a party, also on a receivable or payable account, is an entry on that account itself, netted per account and cost centre, and the party is not written. A salary payment is one row; a salary accrual has several accounts on both sides and goes through the clearing account, so set it before the first hand-over. In invented figures:

| Entries | Rows |
|---|---|
| Payment: 1740 debit 2,500.00 (Anna) and 1,500.00 (Ben), 1200 credit 4,000.00 | 4,000.00 debit 1740 against 1200 |
| Accrual: 4120 debit 10,000.00, 4130 debit 2,000.00; 1740 credit 4,000.00 (Anna) and 3,000.00 (Ben), 1741 credit 2,500.00, 1742 credit 2,500.00 | with clearing account 1360: 10,000.00 debit 4120, 2,000.00 debit 4130, 7,000.00 credit 1740, 2,500.00 credit 1741 and 2,500.00 credit 1742, each against 1360; without it refused with the way out to choose one |

A payment entry to an employee (an advance, a refund) goes through the same way, like a journal entry. Such an entry must lie on an account of its own (wages payable, advances to staff): on the receivables or payables account that customers or suppliers use, which at the tax office is the collective account fed only through their personal accounts, it is refused with that way out. The app counts as such an account the company's default receivable and payable account, the accounts named for the company on customers, suppliers and their groups, and every receivable or payable account on which a voucher moves a customer or supplier without netting to zero within that voucher: a paid invoice keeps counting, a mistake cancelled since does not. Undo a customer or supplier booked by mistake on a wages account by cancelling that voucher: a reversing journal entry is a voucher of its own and keeps the account counting; the refusal says which of these makes the account count.

## Removing the app

Removing the app is refused while hand-overs exist, unless the site configuration sets `kanzleibote_remove_handovers`: a hand-over and its document ids may be records a company has to keep. Removing it takes away its DocTypes with their records, the files stored on hand-overs, their history, the two roles with their assignments and permissions, the workspace and the rail entry. With the allowance the registry of document ids goes too: the document store keeps the documents it received, and a later install of the app would issue new ids for the same vouchers, so their documents would arrive a second time. The Accounting Periods a person created stay, as ERPNext records. The folder of the vendor's schema serves every site of the bench and stays; delete it by hand once no site has the app.
