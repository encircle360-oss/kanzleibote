# ERPNext

[Deutsch](../de/erpnext.md)

How the Frappe app builds the input of a hand-over from ERPNext's own records: what it reads, the rule that turns general ledger entries into rows of the booking batch, what the batch carries and what it does not, what the app refuses, and where the company numbers it needs live. The app is one client of the format package ([Input format](input-format.md)); it makes no custom field. The forms on the desk are described in the [User guide](user-guide.md); underneath them are `kanzleibote.reading.read` (the input and notes) and `kanzleibote.reading.assemble` (the hand-over built from an input), which the background jobs of `kanzleibote.building` call.

## How a hand-over is built

1. The read side checks the settings, requires the immutable ledger, finds the fiscal year and reads the general ledger entries of the period with their vouchers, accounts, parties, cost centres and document images ([What is read](#what-is-read)).
2. It turns the entries of each voucher into rows ([From ledger entries to rows](#from-ledger-entries-to-rows)) and assembles the neutral input `kanzleibote-handover/1`; every problem of every voucher is collected, each named with its voucher and the way out, and any problem refuses the whole hand-over ([What is refused](#what-is-refused)).
3. The format package reads that input, checks it again and builds the files: the document package with a document id per voucher and the booking batch, or for a data set on the new store version the batch without document links and the plain document files named by invoice number ([The format package](format-package.md)). The `document.xml` must pass the vendor's schema; a build without the schema in the cache is refused.
4. The app takes the document ids of the period's vouchers from its registry (`Document Store ID`), never from a state file, and what earlier hand-overs handed over from their records (`Handover Voucher`). On submit it commits the new ids before it stores any file ([User guide](user-guide.md#submit)).

`reading.read` takes, besides the company, the period and the settings, a lookup of what earlier hand-overs handed over: a function that gets the period's vouchers as (voucher type, name) and returns, by `"<voucher type> <name>"`, the period, the hand-over, the SHA-256 of each file and the document id. A voucher handed over keeps the files it went out with, and its cancellation is refused instead of left out; the app always passes its records, so that "handed over and cancelled since" never turns into a silent omission. `reading.assemble` returns the hand-over with the exact input it was built from, the version of the format package, the File record of each document image and the notes and warnings as rows of voucher, code and sentence.

## What is read

For a company and a period (by default a calendar month):

- **the immutable ledger** (Accounts Settings, `enable_immutable_ledger`) must be on: with it ERPNext books a cancellation as a reversal on the day of the cancellation and never removes the entries of a voucher, so a voucher the tax office already has stays as it was handed over. Without it no hand-over is built;
- **the general ledger entries** of the period with `is_cancelled = 0`, grouped by voucher; their amount is debit minus credit in the company's currency, which must be EUR;
- **the voucher of each group**: Sales Invoice (kind outgoing invoice), Purchase Invoice (incoming invoice), Journal Entry and Payment Entry (other);
- **the fiscal year** of the first day of the period (`Fiscal Year`), whose start goes into header field 13;
- **of each account** its number, account type and root type (`Account.account_number`, `account_type`, `root_type`);
- **the document images**: for a Sales Invoice its stored PDF, which the apps of the family keep at submit in the attach field `invoice_pdf` (the file named in the field and attached to the invoice; Versandbote's preset makes that field, and an app that stores the hybrid PDF fills it). For the other vouchers the files attached to them (`File` with `attached_to_doctype` and `attached_to_name`), oldest first: the first is the document image, the others are stapled to it. Only files of the types every version of the document store takes (PDF, GIF, JPG, JPEG, TIF, TIFF, PNG, XML) are taken; others are left out with a note. Once a voucher was handed over with a document id, its image set is fixed: the files are found again by the SHA-256 the state of the document ids holds, and a file attached later is left out with a note, so that a later attachment does not make the voucher "changed".

Each kind of record is read with one query for the whole period (entries, accounts, the vouchers of each type, their files, the bill numbers of settled purchase invoices), not one per voucher.

## What is exported and what is not

Per voucher the input carries:

| Input | Sales Invoice | Purchase Invoice | Payment Entry | Journal Entry |
|---|---|---|---|---|
| `number`, `source` | name; `Sales Invoice <name>` | name; `Purchase Invoice <name>` | name; `Payment Entry <name>` | name; `Journal Entry <name>` |
| Belegfeld 1 | name | `bill_no` where it fits the field, else name with a note | the Belegfeld 1 of the invoice each row settles, else its own name | name |
| `partner_account` | customer (its name) | supplier (its name) | party, where its rows touch the debtor or creditor | none |
| `partner_name` | `customer_name` | `supplier_name` | `party_name` | none (`user_remark` or `title` as designation) |
| `gross_amount` | base grand total (rounded total where rounding is on) | the same | allocated plus unallocated amount, where the party is in the rows; else the sum of the rows | sum of the rows |
| `net_amount`, `tax_amount` | base net total and taxes, where they add up to the gross amount | the same | none | none |
| booking text | customer name | supplier name | party name and the payment's number; else remarks | `user_remark`, else `title`, else name |
| date on the document (in the note) | posting date | `bill_date` | posting date | posting date |

Per row:

- **Belegfeld 1 for open items**: a row that settles an invoice (a payment, or a credit note against its invoice) carries the invoice's Belegfeld 1 (its name, or a purchase invoice's `bill_no` where it fits), so that the tax office's open-item list matches payment and invoice; the payment's own number is in the booking text.
- **KOST1** (field 37): the cost centre of an entry on an income or expense account, mapped by the settings' `cost_centers` to a code of 1 to 8 letters and digits; without that mapping no cost centre is written, and an unmapped cost centre is refused.
- **Due date** (field 117): the invoice's `due_date` on each row of an invoice.
- **EU country and VAT id** (field 40): on the rows of a Sales Invoice that book on an account the settings list under `intra_community_accounts`, the invoice's `tax_id`, cleaned (spaces, dots and hyphens out, `GR` as `EL`); refused when it is no VAT id of another EU member state. ERPNext itself does not mark a supply as intra-community; the list of accounts in the settings does. Acquisitions are not marked, since what field 40 holds for them is not established.

Not exported: the service date (field 115), since ERPNext holds no service date on an invoice (the item dates of deferred revenue are no service date); tax keys and the other tax fields (see below); cost centres of balance sheet accounts; the payment terms beyond the due date.

## Tax and the VAT return

ERPNext books tax explicitly on tax accounts, so the batch carries the tax as rows of its own on the tax accounts and **no tax key**; an automatic account is refused, or written with key 40, which lifts its automatic function. The tax office's accounting program therefore books the amounts, but it gets no tax base and no tax rate per booking from such a batch: it cannot derive the lines of the VAT return from it, cannot reconcile tax against revenue, and cannot fill the recapitulative statement from it. Which return lines it fills from explicit tax rows is not verified. **A company that hands over such batches agrees with its tax office who prepares and files the VAT return, and from which figures** (for example from ERPNext's own VAT report).

## From ledger entries to rows

The rule, in `kanzleibote/ledger_rows.py`, writes the rows as a tax office reads a voucher: each account of the voucher against the voucher's party.

1. **Ledger number.** An entry with a Customer or Supplier on a receivable account among the assets or a payable account among the liabilities carries the party's name, which in this family of apps is its debtor or creditor number: digits, account length + 1 of them, debtors from 10000 to 69999 and creditors from 70000 to 99999 at account length 4 (in both charts). A Supplier with a debtor number or a Customer with a creditor number is refused. Any other entry carries its account's number, also an entry with a party of another type than Customer or Supplier (an Employee, a Shareholder), which has no personal account at the tax office, even on a receivable or payable account, and an entry with a party on another account: an advance received in a separate party account (a receivable account among the liabilities) stays on that account, and the debtor is not touched.
2. **Netting.** The amount of each entry is debit minus credit; entries are netted per ledger number (and cost centre), so that no row moves an account against itself. A party keeps its amounts per invoice it refers to (`against_voucher`).
3. **The centre.** One ledger number is the centre, and every other one gets one row against it: the voucher's one party; without a party a ledger number that alone forms one side, a bank or cash account first; without that the `clearing_account` of the settings. A voucher with two parties takes the clearing account, or a bank or cash account alone on its side; otherwise it is refused, also with `pairing_fallback: greedy`, since one party as the centre of the other would lose that party's own invoice reference. A bank account that shares its side with other entries is no centre: a payroll entry (wages and social costs in debit; bank, wage tax and social security in credit) would otherwise book wage tax against the bank. A voucher without a centre is refused, unless the settings say `pairing_fallback: greedy`: then both sides are paired in order, with a warning. **Set a clearing account before the first hand-over:** without it, compound journal entries with several entries on both sides (a salary accrual, say) and vouchers of two parties without a bank account alone on its side are refused.
4. **Parties that are not the centre.** Where the centre is a bank account or the clearing account, each party gets one row per invoice it settles, each with that invoice's reference: a journal entry paying invoices of two customers, or offsetting a debtor against a creditor, keeps every reference.
5. **Reverse charge.** Input and output tax of the same amount on two accounts the settings name in `reverse_charge_pairs` (input tax account to output tax account, such as `{"1577": "1787"}`) form one row of their own instead of two rows against the centre. Other tax entries that offset each other are not paired: they go against the centre, with a note that names the setting, so that ordinary input tax of the same amount is never paired with reverse charge tax.
6. **Several invoices.** When the party refers to several invoices (a payment of several invoices, or of an invoice and a credit note), its rows are split per invoice, so that each row carries the invoice it settles: the largest other entry (the bank) takes each invoice's amount, and every further entry, such as an early payment discount, goes **wholly to the first invoice**, not in shares to each.
7. **Automatic accounts.** An entry on an account the settings list as automatic is refused; with `automatic_accounts_mode: key_40` the rows that touch it carry tax key 40.

Each row carries the voucher's document id; every voucher balances, and for an invoice the net movement on the partner account equals its gross amount (zero for an invoice paid in its own voucher), which the format package checks again.

Examples with the numbers of the tests (SKR03, account length 4):

| Voucher | Ledger entries (debit + / credit −) | Rows (amount, S/H, Konto, Gegenkonto) |
|---|---|---|
| Sales invoice | 10001 +119.00, 8401 −100.00, 1776 −19.00 | 100.00 H 8401 10001; 19.00 H 1776 10001 |
| Sales invoice with a discount account | 10001 +1130.50, 8730 +50.00, 8401 −1000.00, 1776 −180.50 | 1000.00 H 8401 10001; 50.00 S 8730 10001; 180.50 H 1776 10001 |
| Sales credit note | 10001 −119.00, 8401 +100.00, 1776 +19.00 | 100.00 S 8401 10001; 19.00 S 1776 10001, Belegfeld 1 the invoice |
| Purchase invoice | 4930 +100.00, 1576 +19.00, 70001 −119.00 | 100.00 S 4930 70001; 19.00 S 1576 70001 |
| Reverse charge purchase (with `reverse_charge_pairs` 1577 → 1787) | 4930 +100.00, 1577 +19.00, 70001 −100.00, 1787 −19.00 | 100.00 S 4930 70001; 19.00 S 1577 1787 |
| Purchase invoice paid in cash at once | 4930 +100.00, 1576 +19.00, 70001 −119.00 and +119.00, 1000 −119.00 | 100.00 S 4930 1000; 19.00 S 1576 1000 |
| Payment with early payment discount | 1200 +116.62, 8730 +2.00, 1776 +0.38, 10001 −119.00 | 116.62 S 1200 10001; 2.00 S 8730 10001; 0.38 S 1776 10001 |
| Payment of two invoices | 1200 +357.00, 10001 −119.00 (invoice 1), −238.00 (invoice 2) | 119.00 S 1200 10001 (invoice 1); 238.00 S 1200 10001 (invoice 2) |
| Payment of an invoice and a credit note | 1200 +119.00, 10001 −238.00 (invoice), +119.00 (credit note) | 238.00 S 1200 10001 (invoice); 119.00 H 1200 10001 (credit note) |
| Advance received in a separate party account | 1200 +119.00, 1710 −119.00 (with the customer) | 119.00 H 1710 1200 |
| Journal entry, one line each | 4970 +12.50, 1200 −12.50 | 12.50 S 4970 1200 |
| Payroll entry | 4120 +2000, 4130 +400, 1200 −1500, 1741 −500, 1742 −400 | refused; with clearing account 1360: one row per entry against 1360 |
| Journal entry, bank and cash | 4930 +50, 4970 +70, 1200 −100, 1000 −20 | refused; with clearing account 1360: 20 H 1000 1360; 100 H 1200 1360; 50 S 4930 1360; 70 S 4970 1360 |

A reverse charge purchase in ERPNext 16 is a Purchase Invoice whose taxes add input tax and deduct output tax on the net total (`add_deduct_tax: Deduct`), so that the grand total is the net amount. The early payment discount is the Payment Entry's deductions: the discount on its account and, where the tax is corrected, the share of output tax on the tax account.

An unallocated payment that ERPNext reconciles later with an invoice in the same receivable account gives a voucher whose entries on the debtor net to zero: it has no row, a warning says so, and the match is never made at the tax office, where the payment stays an open item against the invoice's.

## Tax keys: design, not built

**Not available.** A mode that writes the gross amount with a tax key (BU-Schlüssel) instead of explicit tax rows is designed, not built. A voucher would use it only when it maps cleanly: every tax entry maps to exactly one key through a key table per chart and per year of validity (for example output tax 19 % on 1776, input tax 19 % on 1576 in SKR03); each net amount belongs to one income or expense account by the rate of its tax row; and the tax the import computes from the gross amount equals ERPNext's tax to the cent. The mode would apply to a whole period or not at all: a fall-back to explicit tax rows per voucher would leave the tax office's program with a tax base for some bookings of the period only, which defeats it. A tax key on an automatic account stays refused. Open questions: the current numbering of the keys and the keys of reverse charge and intra-community supplies and acquisitions; the import's rounding per row; invoices with several rates, discounts and early payment discounts with a tax correction; whether field 40 and the recapitulative statement need the keys; whether the tax office wants such batches at all. It would have to be confirmed by an import at a tax office before it is built.

## What is refused

The read side collects every problem and refuses the whole hand-over, naming each voucher with the reason:

- the immutable ledger is off;
- an entry on an account without account number, or with more digits than the account length;
- a party whose name is no debtor or creditor number of account length + 1 digits, or whose number lies in the range of the other party type;
- a voucher whose debit and credit sides differ, or that has no centre while the settings neither give a clearing account nor allow the pairing in order, or that has two parties without a clearing account or a bank account alone on its side;
- an automatic account, unless the settings allow tax key 40;
- a cost centre without code, when the settings map cost centres;
- an intra-community supply whose invoice has no VAT id of another EU member state;
- an invoice without document image, unless the caller releases it with a reason (`releases`, by `"<doctype> <name>"`); the reason goes into the warnings of the hand-over. Other vouchers without image go out with a warning;
- ledger entries of a voucher type other than the four ([What the app does not support](#what-the-app-does-not-support));
- a cancelled voucher that cannot simply be left out ([Cancellations](#cancellations));
- a company whose currency is not EUR;
- whatever the format package refuses in the assembled input.

Each refusal shows a code and a way out on the hand-over; a refusal without a code of its own shows the general way out (`refused`).

## What the app does not support

- **Perpetual inventory**: stock vouchers (Stock Entry, Purchase Receipt, Delivery Note, Stock Reconciliation, Landed Cost Voucher and the like) are refused, each with that reason. The app is for bookkeeping without perpetual inventory.
- **Expense claims**: refused; book the claim as a Journal Entry or Purchase Invoice.
- **Period Closing Voucher**: its entries are left out with a note, in every period and never as a late voucher; the tax office closes the year in its own program, so closing the year in ERPNext before December's hand-over is built stops nothing.
- **Opening entries**, **party types other than Customer and Supplier** on receivable or payable accounts, **companies in another currency** than EUR.
- Not covered by the tests: payment entries in another currency, POS invoices of a POS profile, write-offs, deferred revenue and the allocation of advances to invoices; where their entries do not balance, they are refused.

## Opening entries

A voucher marked as opening (`is_opening`, the voucher or any of its entries) and dated on the first day of a fiscal year is left out of every hand-over and recorded as *Left Out*, with one note per hand-over that names how many; on any other day it is refused until a person releases it with a reason (release *Opening Entry*). A period with nothing else is built and submitted without files. The reason: the tax office carries the opening balances and the open items of the earlier years in its own books. No other check is made on it, and no image of it goes out. A payment of an opening invoice goes out normally with the invoice's Belegfeld 1. ([The first hand-over after starting the books](user-guide.md#the-first-hand-over-after-starting-the-books))

## Cancellations

With the immutable ledger a cancellation leaves the voucher's entries as they are and books their reversal on the day of the cancellation. Every voucher handed over is recorded in the state of the document ids, with or without an id. A cancelled voucher whose entries fall into the period is

- **left out with a note** when it was never handed over and its entries and their reversal both fall into the period, so that they net to zero;
- **handed over reversed** when it was handed over before and only its reversal falls into this period: the hand-over carries the rows the tax office has from the original hand-over, turned around (debit and credit swapped), dated on the day of the cancellation, with the original's Belegfeld 1 and a booking text that starts with *Storno*, and the original's document id in the Beleglink, so that the reversal opens the same document in the tax office's program. No new id is issued and no image goes out again; the voucher is recorded in this hand-over as a *Reversal*. The rows are those stored with the original hand-over, not a fresh pairing of the reversal's ledger entries, so they reverse exactly what the tax office booked. With **Reversals As** set to *General Reversal* in the Tax Adviser Settings the rows are written the same way, with their sides swapped and the tax key as it was, and also carry the batch format's general-reversal marker (field 118 *Generalumkehr (GU)*, value `1`), with which the import posts each row as a negative amount on the side of the row it reverses; *Swapped Sides* is the default. Have the tax office confirm the result with one imported reversal before the general reversal is used for real. A reversal is refused, with a release row, when the stored input of the original hand-over does not hold the voucher, or when its rows went out with another account length than the batch they would go into, since they could not be turned around as the tax office has them; the version of the ledger rule does not matter, since the rows are the stored ones. The row of the reversal names the original hand-over. An amended voucher is a voucher of its own and goes out with an id of its own;
- **handed over late, reversed,** when it was handed over before and its reversal is dated in a period that a submitted regular hand-over already covered, for example a voucher cancelled on the 22nd of a month handed over on the 20th, or a cancellation booked back into a handed-over period. The next regular hand-over of the company takes every such reversal that no submitted hand-over carries yet, whatever period it is dated in, and lists it as *Late Reversal* with the period it belongs to and the original hand-over. Its rows keep the true day of the cancellation; the batch format refuses a row outside the batch's dates, so these rows go out in a batch of their own for that earlier period inside the same hand-over (`EXTF_Buchungsstapel_<period>-Storno.csv`), turned around or as general reversal like any reversal, with the account length the rows went out with (one late batch takes rows of one account length only). A late batch for a fiscal year a Period Closing Voucher has closed is built with a warning. A test hand-over never carries one, and a released voucher is left out. A hand-over is refused at submit, with the sentence to build it again, when a submitted hand-over carries one of its reversals by then, ordinary or late, so that two open drafts never send the same reversal twice; a period built again leaves out a reversal that a submitted hand-over carries by then, with a note that names that hand-over;
- **kept with its rows** when a period is built again after its hand-over was cancelled, the voucher was cancelled meanwhile and a submitted hand-over already carries its reversal: the period keeps the rows the cancelled hand-over handed over, the ones that reversal turned around, linked to its document id and without its image, so that the tax office's ledger holds the original and its reversal once each;
- **refused, for this voucher alone,** when only its original or only its reversal falls into the period and it was never handed over, or when the period being built holds its original entries although it was handed over and no submitted hand-over carries its reversal, or when the site's ledger was not immutable when it was cancelled. The way out until correction hand-overs exist: book the reversal at the tax office by hand (or settle the voucher otherwise) and release the voucher on the hand-over with a reason (the row the refused build adds under Vouchers; the read side's argument `settled_cancellations`); its entries are then left out of that hand-over, with a note, and the release is stored with the person and the time.

Other vouchers and later periods are not blocked: the check looks only at the cancelled vouchers whose entries are in the period being built.

**Late vouchers.** The read takes the ledger entries dated in the period being built. A voucher dated in a period a submitted regular or correction hand-over covers, carried by no submitted hand-over, released by no person and not cancelled, whenever it was posted, and not a Period Closing Voucher, is read for its own period and goes out with the next regular hand-over in a batch of its own for that period (`<period>-Nachtrag`), with its image and a document id of its own, stored in the input under `late_vouchers`; the hand-over records it as *Late Voucher* with the period it belongs to. A period no submitted hand-over covers is not swept in. When the earlier period is built again, a late voucher a later hand-over already carried is left out with a note; a late voucher cancelled before it went out is left out together with its reversal. A voucher whose entries net to zero is recorded on the hand-over of its period as *Left Out* with a note, so that no later build takes it as late; one from a hand-over made before that is left out of the late read quietly, before any other check. A late voucher of a type the app does not hand over is refused with the sentence of its own period, which names that period.

**Planned, not built.** A correction hand-over proper is meant only for vouchers changed in place (their images, the settings or the version of the ledger rule): it compares each voucher's stored input with a fresh read, reverses the rows the tax office has, dated within the correction's own period, adds the new rows, issues a new id only for a changed image through the guarded path that supersedes the old one, and tells the tax office to delete the old document; a voucher is in at most one open correction.

To protect a handed-over month in ERPNext, an Accounting Period (Accounting > Accounting Period) for the company and the month, with the voucher types closed, stops new or changed entries in it. A submitted regular hand-over offers the button Create Accounting Period, which asks first and then creates it for the hand-over's company and period; the app never creates one by itself ([User guide](user-guide.md#close-the-period)).

## Permissions and performance

Every method behind a button of a hand-over (`kanzleibote.api`) checks the role (Kanzleibote Manager or Kanzleibote User), that the person may act for the hand-over's company (User Permission on Company, through `frappe.has_permission("Company", "select", doc=company)`: select is the right every desk user has on Company, and a User Permission narrows it to the companies it names) and the permission on the hand-over itself. Build and submit run as background jobs with progress, since a month with many vouchers reads and hashes many files; each job locks the company's Tax Adviser Settings row before it reads, so that the builds of one company run one after the other. The read side reads each kind of record with one query per period and only the period itself, not the whole history, and the registry and the records of earlier hand-overs only for the period's vouchers.

## Company numbers

The hand-over needs numbers ERPNext does not keep. They belong to one ERPNext Company each, in its record `Tax Adviser Settings`, and so does a hand-over: every query filters by that company, and a company without its own settings builds nothing; no other company's settings stand in. Accounts and cost centres are links to the company's records; the numbers the read side takes come from those records (`kanzleibote.settings.from_record`), so that nobody types an account number a second time. The read side checks them as a mapping (`kanzleibote.settings.read`):

| Field of the form | Setting of the read side | Meaning |
|---|---|---|
| Adviser Number, Client Number | `adviser_number`, `client_number` | the tax adviser's number and the client number at the tax office |
| Account Length | `account_length` | the length of the general ledger accounts, 4 to 8 |
| Chart | `chart` | SKR03 or SKR04 |
| Automatic Accounts, Tax Accounts | `automatic_accounts`, `tax_accounts` | the numbers of the linked accounts |
| Rows on Automatic Accounts | `automatic_accounts_mode` | Refuse (default) or Tax Key 40 |
| Clearing Account | `clearing_account` | the number of the linked account a voucher without centre is booked through; a voucher with two parties or several entries on both sides is refused without it, so choose it before the first hand-over |
| Voucher Without Centre | `pairing_fallback` | Refuse (default) or In Order: pair a voucher without centre in order, with a warning |
| Cost Centres | `cost_centers` | ERPNext cost centre → KOST1 code (1 to 8 letters and digits); no rows: no cost centres |
| Intra-Community Supply Accounts | `intra_community_accounts` | the accounts of intra-community supplies, whose rows carry the customer's VAT id |
| Reverse Charge Pairs | `reverse_charge_pairs` | input tax account → output tax account of reverse charge, whose entries of the same amount form one row |
| Document Store Version | `store_version` | Previous (default) or New; with New the batch carries no document links, the documents go as plain files named by invoice number, and no document ids are issued |
| Lock the Batch on Import, State of Delivered Documents | `batch_lock`, `document_state` | header field 21, and how a document is filed |
| Purpose of the hand-over | `purpose` | Regular and Correction are `real`, Test is `test` |

The fiscal-year start comes from ERPNext's Fiscal Year. The routes of the batch, the package and the documents of each kind of voucher are described in the [User guide](user-guide.md#settings).

## Not verified

- The rows were checked on a site in the CI against the vouchers above. A batch of the format package with links was imported at a tax office and opened its documents ([Hand-over](handover.md#observed-with-the-vendors-document-store-december-2026)); a batch built from ERPNext's ledger has not been imported yet, and neither have tax keys.
- How the tax office's program treats the explicit tax rows in its VAT reconciliation and return ([Tax and the VAT return](#tax-and-the-vat-return)).
- Whether field 40 has an effect without a tax key, and what it should hold for an intra-community acquisition.
- The shape of ERPNext's entries when an unallocated payment is reconciled with an invoice later, under the immutable ledger.
