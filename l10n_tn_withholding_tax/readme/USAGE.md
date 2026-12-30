Once the journals and rules are configured (see *Configuration*), withholding
tax is handled from the payment wizard.

Withholding applies only when both the invoice company and invoice partner have
Tunisia as their country. A missing country makes the document ineligible.
Withholding journals and alerts are not offered for ineligible documents.
Direct payment creation and confirmation enforce the same country restriction.

## Net payment and withholding together

Open an invoice, or select several invoices for the same partner, and click
**Pay**. Enable
**Withholding Tax Applicable**, then choose **Keep Unpaid** or **Register
Withholding Payment**.

The checkbox is shown only when at least one invoice has an applicable
withholding rule. It is hidden when none of the selected
invoices meets the Tunisia country restriction or matches a withholding rule.

The allocation table shows each invoice's remaining balance, applicable
withholding type, calculated withholding amount, and cash allocation.
Different invoices can use different types, with one type per invoice. Edit the
selected types and cash allocations as needed; withholding amounts are
calculated from the type's rate and the invoice's original total, rounded
in the invoice currency.

Changing the bank/cash amount fills each invoice's balance after withholding in
allocation order before moving to the next invoice. Once the cash is exhausted,
later invoices receive no cash allocation. Each invoice's withholding stays
reserved. Editing cash allocations directly updates the bank/cash total while
preserving the manual distribution. An amount above the total net balance keeps
the existing allocations and displays a warning; it cannot consume withholding.

Exactly one bank/cash payment is created for the amount received. Its
reconciliation follows the cash allocation of each invoice:

- **Keep Unpaid** leaves the withholding amount outstanding on each invoice.
  No withholding payment is created.
- **Register Withholding Payment** additionally creates one pending withholding
  payment per invoice. Certificate confirmation remains a separate step. When
  the net is already paid and only the withholding remains, the bank/cash amount
  is 0 and only the withholding payments are created.

A warning shows differences from the suggested net total. Partial payments are
allowed when the edited cash allocations add up to the bank/cash amount.
Confirmation is blocked for incompatible types, stale balances, negative or
excess allocations, or cash totals that do not match the payment. Differences
are never written off automatically.

Allocation mode supports posted customer invoices or vendor bills in the company
currency, for one partner, company and receivable/payable account. Credit notes
and foreign currencies use the standard payment flow. Existing withholding
payments are excluded from the suggested withholding types to avoid duplicates.

## Individual withholding payments

1.  Open a posted customer invoice or vendor bill that meets a withholding
    rule's conditions,
    and click **Pay**.
2.  At the top of the wizard, a message lists the applicable withholding
    taxes, with the type and the amount to withhold.
3.  In **Journal**, select the withholding tax journal. The **Withholding
    Type** and the **Amount** are filled in automatically.
4.  Click **Create Payment**.
5.  Pay the rest of the bill as usual with your bank journal.

A rule applies when the payment total is equal to or higher than the rule's
**Minimum Amount** and, if products are selected, the bill contains one of them.
The payment total is the sum of the full totals of the selected invoices of the
same partner that the rule covers, even when you pay only a part of them. Select
these invoices together: a bill of 700 registered alone does not reach a minimum
of 1,000.
Rules without products also apply to invoice lines without a product, but only
when no product rule matches.

A withholding cannot exceed the remaining balance of the invoice. Once a
withholding is reconciled with the invoice, no other one is proposed.
Unreconciling it makes the rule available again for the remaining balance.

## When the expected rate is missing

The payment wizard tells you to review the withholding types and rules when no
rate applies to a Tunisian invoice, or when several types match it. In the second
case, choose one type: the payment is blocked until you do.

## Invoice report with payments

When printing an invoice with payments, withholding payments appear first,
labelled with their withholding type (for example **RS 1.5%**), with the reconciled
amount in the invoice currency. Other payments keep their usual labels, dates
and relative order. The invoice balance
and accounting entries are unchanged.

## Certificate confirmation

Withholding payments remain **In Process** until the certificate is confirmed.
The invoice or bill balance is reduced immediately, but a fully settled invoice
or bill remains **In Payment** while its withholding certificate is pending.

- Open **Customers > Incoming Withholding Payments** to track received
  withholding. Open a payment and click **Validate Reception** after receiving
  and checking its certificate on TEJ.
- Open **Vendors > Outgoing Withholding Payments** to track issued withholding.
  Open a payment and click **Confirm Certificate Delivery** after delivering
  its certificate.

Both menus offer kanban and list views, with filters by state, partner, withholding type,
date and company. Confirmation records the accounting user and date, marks the
payment **Paid**, and updates the invoice or bill when all payments are matched.
Confirmation does not create another journal entry. Resetting, canceling or
rejecting a payment clears its confirmation. Pending withholding payments still
prevent duplicate registration; canceled payments no longer block the rule.

## Tracking certificates from an invoice

A **Withholding certificate pending** message appears while at least one
currently reconciled withholding is unconfirmed. Use the **Withholding Taxes**
button to open its withholding payments, including confirmed payments. The count
includes each payment once per invoice. When several invoices share a payment,
opening their payments together lists that payment once.

Confirming one certificate leaves the message visible if another withholding
still awaits confirmation. After unreconciliation, an old payment association
does not keep the message or block the rule. Reassigning a withholding transfers
tracking to its currently reconciled invoice. A partially paid invoice keeps its
normal residual and payment state while showing any pending certificate.

Confirmation requires a posted payment entry. The action records the current
accounting user and server date. Coherent ORM updates remain supported under
standard access rights, with a complete certificate/date/user and posted entry.
Resetting the payment, canceling it or rejecting it clears the confirmation.
New withholding on customer or supplier refunds is not supported; use normal
bank/cash reimbursement. Fiscal reversal of an earlier withholding is outside
this workflow.

The module is under development; no migration or historical certificate recovery
is provided. Banking integrations beyond the verified invoice/payment workflow
remain outside the validated scope. Check the dashboards and financial reports
used in the target installation separately.
