# POS payments against supplier invoices

POS Next can post an ERPNext `Payment Entry` against a submitted `Purchase Invoice` while a POS shift is open. This records the actual cash disbursement and reduces Accounts Payable; it is not a POS expense and does not change the invoice's item or tax amounts. It does not receive goods or create the supplier bill: record the stock receipt and purchase invoice through ERPNext first.

## Accounting behavior

- The payment uses ERPNext's standard Payment Entry flow with `payment_type = Pay` and a reference to the selected Purchase Invoice.
- The selected POS Mode of Payment must resolve to an active Cash account belonging to the shift's company. The invoice, cash account, and payment amount must be in company currency; foreign-currency invoices are not offered by this workflow.
- ERPNext applies the payment to the invoice outstanding balance. Partial payments are supported; no amount is fabricated for the unpaid balance.
- POS Next does not create a Journal Entry or a second payment for the same disbursement. The Payment Entry is the sole accounting transaction for this payment.
- The POS Opening Shift and POS Profile are retained on the Payment Entry for reporting and idempotent retries. Only submitted payments are included in closing reconciliation; cancelled entries are excluded.
- In the closing dialog, supplier payments appear separately from POS expenses and reduce expected cash under the selected Mode of Payment. The invoiced sales total and the collected-sales total are not modified.

## Enable and use

1. In `POS Settings` for the profile, enable **Allow Supplier Payments**. It is off by default.
2. Configure a Mode of Payment on the POS Profile whose company account is an active Cash ledger account in company currency.
3. Give the cashier the ERPNext permissions required to read the Purchase Invoice and create/submit Payment Entries. POS Next does not bypass Purchase Invoice or Payment Entry permissions.
4. With an open shift, open **POS Expense** and choose **Pay Supplier Invoice** (also available from the POS actions menu). Select a submitted invoice with a positive outstanding balance, choose a cash method, enter the amount and post it.
5. Review the Payment Entry's **POS Next Audit Trail** section for its POS marker, profile, opening shift and Purchase Invoice reference. Its Remarks field also contains a stable `POS NEXT SUPPLIER PAYMENT` audit marker. The supplier-payment section of the shift closing reconciliation lists the cash outflow separately from POS expenses.

## Correcting payments

- Only the `Administrator` account or a user with the `System Manager` role can edit or cancel POS expenses and POS Next supplier payments. The server enforces this for every request; hiding buttons in the interface is not the security boundary.
- Editing does not overwrite a submitted accounting document. POS Next cancels the original entry and posts a replacement linked to the same shift and (for supplier payments) Purchase Invoice. The cancelled document, references and audit remarks remain available in ERPNext.
- POS expense corrections require the profile's **Allow Cancel POS Expense** setting and any configured authorization gate. Corrections are online-only and are available only while the original POS shift is open.
- Supplier-payment cancellation/editing applies only to submitted Payment Entries marked as POS Next supplier payments for the specified profile and shift. ERPNext performs the standard cancellation/reversal; no direct database deletion or update is used.

The dialog is online-only. The server verifies the active shift, company, invoice status, outstanding amount, account, profile setting and request ID before posting. Repeating the same request after a lost response returns the existing Payment Entry rather than posting a duplicate.

Run `bench --site <site> migrate` after deploying this feature so the POS Settings field, closing-shift table and Payment Entry traceability fields are installed. Rebuild POS Next assets with `bench build --app pos_next` to deploy the dialog. No e-CF sequence is used by this flow.

## Important distinction

Paying a supplier is not the same as recording a cost. The Purchase Invoice already records the expense/asset and its taxes; the Payment Entry settles its payable and credits cash. For a cash withdrawal that is not payment of a supplier invoice, use the existing POS Expense workflow and its expense account instead.