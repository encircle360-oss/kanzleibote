# ERPNext

[Deutsch](../de/erpnext.md)

How the Frappe app builds the input of a hand-over from ERPNext's own records: what it reads, the rule that turns general ledger entries into rows of the booking batch, what it refuses, and where the company numbers it needs are proposed to live. The app is one client of the format package ([Input format](input-format.md)); it makes no DocType and no custom field. The functions are `kanzleibote.reading.read` (the input and notes) and `kanzleibote.reading.build` (the hand-over itself); there is no screen for them yet.

## How a hand-over is built

1. The read side checks the settings, finds the fiscal year and reads the general ledger entries of the period with their vouchers, account numbers, parties and document images ([What is read](#what-is-read)).
2. It turns the entries of each voucher into rows ([From ledger entries to rows](#from-ledger-entries-to-rows)) and assembles the neutral input `kanzleibote-handover/1`; every problem of every voucher is collected, and any problem refuses the whole hand-over ([What is refused](#what-is-refused)).
3. The format package reads that input, checks it again and builds the files: the document package with a document id per voucher and the booking batch, or for a data set on the new store version the batch without document links and the plain document files named by invoice number ([The format package](format-package.md)).
4. The caller delivers the files and keeps the new state of the document ids afterwards.

Until there is a screen, a hand-over can be built in `bench --site <site> console`, with invented numbers here:

```python
from kanzleibote import reading

settings = {
	"adviser_number": 1001,
	"client_number": 1,
	"account_length": 4,
	"chart": "SKR03",
	"automatic_accounts": ["8400"],
	"tax_accounts": ["1571", "1576", "1771", "1776"],
}
result = reading.read("Muster GmbH", "2026-11-01", "2026-11-30", settings)  # the input and the notes
handover = reading.build("Muster GmbH", "2026-11-01", "2026-11-30", settings, document_ids=None)
handover.names(), handover.warnings, handover.document_ids.to_state()
```

`kanzleibote_format.handover.write(handover, folder)` writes the files into a folder; keep `handover.document_ids.to_state()` and pass it as `document_ids` to the next hand-over of the same data set.

## What is read

For a company and a period (by default a calendar month):

- **the general ledger entries** of the period with `is_cancelled = 0`, grouped by voucher; their amount is debit minus credit in the company's currency, which must be EUR;
- **the voucher of each group**, submitted: Sales Invoice (kind outgoing invoice), Purchase Invoice (incoming invoice), Journal Entry and Payment Entry (other);
- **the fiscal year** of the first day of the period (`Fiscal Year`), whose start goes into header field 13;
- **the account number** of each account (`Account.account_number`) and the name of each party;
- **the document images**: for a Sales Invoice its stored PDF, which the apps of the family keep at submit in the attach field `invoice_pdf` (the file named in the field and attached to the invoice; Versandbote's preset makes that field, and an app that stores the hybrid PDF fills it); without the field or a stored file the invoice is handed over without image, with a note. For the other vouchers the files attached to them (`File` with `attached_to_doctype` and `attached_to_name`), oldest first: the first is the document image, the others are stapled to it.

Per voucher the input carries:

| Input | Sales Invoice | Purchase Invoice | Payment Entry | Journal Entry |
|---|---|---|---|---|
| `number` | name | name | name | name |
| Belegfeld 1 | name | `bill_no` where it fits the field, else name | name | name |
| `partner_account` | customer (its name) | supplier (its name) | party, for a Customer or Supplier | none |
| `partner_name` | `customer_name` | `supplier_name` | `party_name` | none (`user_remark` or `title` as designation) |
| `gross_amount` | base grand total (rounded total where rounding is on) | the same | allocated plus unallocated amount | sum of the debit entries |
| `net_amount`, `tax_amount` | base net total and taxes, where they add up to the gross amount | the same | none | none |
| booking text | customer name | supplier name | party name, else remarks | `user_remark`, else `title`, else name |

The booking text is cut to the 60 characters the batch allows.

## From ledger entries to rows

ERPNext books tax explicitly on tax accounts. The rows of the batch therefore carry no tax key, every row is on an account without an automatic tax function, and a tax entry is a row of its own; otherwise the import would compute the tax a second time ([Hand-over](handover.md#accounting-checks)). The rule, in `kanzleibote/ledger_rows.py`:

1. **Ledger number.** A party entry of a Customer or Supplier carries the party's name, which in this family of apps is its debtor or creditor number: digits, account length + 1 of them, not starting with 0. Any other entry carries its account's number: digits, at most the account length.
2. **Sides.** The amount of each entry is debit minus credit; entries of zero are left out. The debit side and the credit side must be equal.
3. **One entry on one side.** When one side has exactly one entry, it is the contra account (Gegenkonto) of every row, one row per entry of the other side; a row on a debit entry has side S, on a credit entry H. When both sides have one entry each, the party entry is the contra account, else the credit entry.
4. **Pairing.** Otherwise both sides are put in order (party entries first, then entries on accounts that are no tax accounts, then tax accounts; within each by ledger number, then by the entry's name) and paired: each row takes the smaller of the open amounts of the first debit and the first credit entry. No row has more than one entry on each side, and there are at most n + m − 1 rows.
5. **Automatic accounts.** An entry on an account the settings list as automatic is refused; with `automatic_accounts_mode: key_40` the rows that touch it carry tax key 40, which lifts the automatic function.

Each row carries the voucher's document id, Belegfeld 1 and booking text; every voucher balances, and for an invoice the net movement on the partner account equals its gross amount, which the format package checks again.

Examples with the numbers of the tests (SKR03, account length 4):

| Voucher | Ledger entries (debit + / credit −) | Rows (amount, S/H, Konto, Gegenkonto) |
|---|---|---|
| Sales invoice | 10001 +119.00, 8401 −100.00, 1776 −19.00 | 100.00 H 8401 10001; 19.00 H 1776 10001 |
| Split sales invoice | 10001 +172.50, 8401 −100.00, 8300 −50.00, 1776 −19.00, 1771 −3.50 | one H row per income and tax account against 10001 |
| Sales credit note | 10001 −119.00, 8401 +100.00, 1776 +19.00 | 100.00 S 8401 10001; 19.00 S 1776 10001 |
| Purchase invoice | 4930 +100.00, 1576 +19.00, 70001 −119.00 | 100.00 S 4930 70001; 19.00 S 1576 70001 |
| Reverse charge purchase | 4930 +100.00, 1577 +19.00, 70001 −100.00, 1787 −19.00 | 100.00 S 4930 70001; 19.00 S 1577 1787 |
| Payment with early payment discount | 1200 +116.62, 8730 +2.00, 1776 +0.38, 10001 −119.00 | 116.62 S 1200 10001; 2.00 S 8730 10001; 0.38 S 1776 10001 |
| Journal entry, several lines | 4930 +50, 4970 +70, 1200 −100, 1000 −20 | 20 S 4930 1000; 30 S 4930 1200; 70 S 4970 1200 |
| Journal entry, one line each | 4970 +12.50, 1200 −12.50 | 12.50 S 4970 1200 |

A reverse charge purchase in ERPNext 16 is a Purchase Invoice whose taxes add input tax and deduct output tax on the net total (`add_deduct_tax: Deduct`), so that the grand total is the net amount; the rule pairs expense with creditor and input with output tax. The early payment discount is the Payment Entry's deductions: the discount on its account and, where the tax is corrected, the share of output tax on the tax account.

## What is refused

The read side collects every problem and refuses the whole hand-over, naming each of them:

- an entry on an account without account number, or with more digits than the account length;
- a party whose name is no debtor or creditor number of account length + 1 digits, or a party of another type than Customer or Supplier;
- a voucher whose debit and credit sides differ;
- an automatic account, unless the settings allow tax key 40;
- ledger entries of a voucher type other than the four (for example Stock Entry, Purchase Receipt, Period Closing Voucher);
- a cancelled voucher whose entries stay in the ledger, as ERPNext books cancellations with the immutable ledger (Accounts Settings `enable_immutable_ledger`): the original entries and their reversal both count, often in different periods;
- a voucher that is in the given state of document ids, so it was handed over, and is cancelled since;
- a company whose currency is not EUR;
- whatever the format package refuses in the assembled input.

A voucher cancelled within the period without the immutable ledger has both its entries and their reversal flagged `is_cancelled`; it is left out with a note. A cancellation after a hand-over needs a later entry at the tax office, which the proposed data model is to record; until then it is refused, not guessed. A voucher without document image has no document id, so its cancellation after a hand-over cannot be detected from the state.

## Company numbers

The hand-over needs numbers ERPNext does not keep. They belong to one ERPNext Company each, and so does a hand-over: `read` and `build` take the company and its settings, every query filters by that company, and nothing site-wide applies to a second company. The read side takes the numbers as an explicit argument, a mapping checked by `kanzleibote.settings.read`:

| Setting | Meaning |
|---|---|
| `adviser_number`, `client_number` | the tax adviser's number and the client number at the tax office |
| `account_length` | the length of the general ledger accounts, 4 to 8 |
| `chart` | `SKR03` or `SKR04` |
| `automatic_accounts`, `tax_accounts` | account numbers of the adviser's chart, as strings |
| `automatic_accounts_mode` | `refuse` (default) or `key_40` |
| `store_version` | `previous` (default) or `new`; with `new`, `build` gives the batch without document links and the plain files named by invoice number, and no document ids |
| `batch_lock`, `document_state`, `purpose` | header field 21, how a document is filed, `real` or `test` |

**Proposed, not built:** a settings record per company (one row per company in a single settings page of the app, or a DocType "Kanzleibote Company Settings" named by the company) holding these values, a child table for the automatic and tax accounts with a link to `Account` each, and the state of the document ids per data set as its own record with one row per document id, so that the issued ids live in the database with the company. They need the maintainer's approval as new DocTypes; until then the caller passes the values and keeps the state.

## Not verified

- The rows were checked on a site in the CI against the vouchers above. A batch of the format package with links was imported at a tax office and opened its documents ([Hand-over](handover.md#observed-with-the-vendors-document-store-december-2026)); a batch built from ERPNext's ledger has not been imported yet, and neither have tax keys.
- Payment entries in another currency, POS invoices, invoices with write-off or advance allocation, and deferred revenue are not covered by the tests; where their ledger entries do not balance against the gross amount, they are refused.
