With the Tunisian chart of accounts (`l10n_tn`), the module creates a default
configuration, when the chart is installed or, for companies already using it,
when the module is installed:

- the **Withholding Tax** journal (code `RS`), with accounts 434100 for customer
  receipts and 432000 for vendor payments;
- the usual withholding types: purchases 0.5%, 1% and 1.5%, rent 10%, fees 10%
  and 3%, public contracts 3%, royalties 15%;
- one general rule: *purchases 1%* from 1,000 TND.

**Have your accountant check the rates and the rule**: they change with the
finance laws. No rule is created for rent or fees, since rules rely on
your own products: create them and select the matching type.

Reloading the chart restores a missing journal or type, and the default rule when
the company has no rule left. It never changes existing ones. If the company
already has a withholding tax journal, no other one is created. If another
journal already uses the code `RS`, it is left as is: set up the withholding tax
journal yourself. Companies on another chart, and branches, are set up manually
as described below.

**Withholding tax journal**

1.  Go to *Accounting \> Configuration \> Journals*.
2.  Create (or open) a journal of type **Bank**. A company has only one
    active withholding tax journal, for all rates, customers and suppliers.
3.  Tick **Withholding tax journal**, next to the journal type.
4.  Configure fiscal accounts on the payment methods in Odoo's standard
    **Incoming Payments** and **Outgoing Payments** tabs. Incoming payments
    use the customer withholding account; outgoing payments use the supplier
    withholding account.

**Withholding types**

1.  Go to *Accounting \> Configuration \> Withholding Types*.
2.  Create one type per withholding, for example *Rent 10%*, and enter the
    rate as a percentage, for example `1.5` for 1.5%.
3.  Optionally set a **Customer Withholding Account** and a **Vendor
    Withholding Account** to follow this type separately. When empty, the
    accounts of the withholding tax journal are used.

**Withholding rules**

1.  Go to *Accounting \> Configuration \> Withholding Rules*.
2.  Create a rule and fill in:
    - **Article**: the products the rule applies to. Leave empty for a
      general rule, applied to any other invoice meeting the minimum amount.
    - **Description**: a short explanation of the rule.
    - **Document Type**: **Customer Invoice** or **Vendor Bill**. Leave empty
      to apply to both.
    - **Minimum Amount**: the minimum **payment** total (taxes included) from
      which the withholding applies. It is compared with the total of the
      invoices of the same partner paid together that the rule covers: two
      bills of 700 paid together reach a minimum of 1,000. The threshold is
      inclusive. Use 0 for no minimum. This amount cannot be negative.
    - **Withholding Type**: the type to apply.

A rule with products **replaces** the general rules: a rent of 1,500 is only
subject to the rent type, even when a general rule applies from 1,000. For each
product, and among general rules, the highest applicable threshold is used (then
the lowest rule ID in case of a tie). If the products of an invoice lead to
several types, the user chooses one when registering the payment.

**Accounting reference**

Use the accounts of the withholding type or, when empty, Odoo's standard
outstanding receipt/payment account on each payment method:

- **Customer invoice** (inbound payment method): example tax account 434100,
  withholding suffered. Entry: debit tax receivable, credit the invoice's
  customer account.
- **Vendor bill** (outbound payment method): example tax account 432000,
  withholding owed to the State. Entry: debit the invoice's supplier account,
  credit tax payable.

Use dedicated tax accounts, separate from the customer/supplier accounts and
bank accounts. Configure account numbers according to the company's chart of
accounts; these examples are not enforced. Odoo's Tunisian chart supplies both
432 and 4341 as Current Liabilities (`liability_current`), without reconciliation
enabled. The module accepts Current Assets (`asset_current`) and Current
Liabilities for either flow, without requiring reconciliation on the fiscal
account. The payment direction determines the debit/credit entry. Invoice
counterpart lines are still reconciled on their customer/supplier account.
Account types still affect financial report classification; accepting an
account does not verify or correct its presentation in those reports.

The journal's default bank account is not the tax account: withholding must use
the fiscal account of its type or payment method, for the actual payment
direction.

A withholding journal must have type **Bank**. A configured
fiscal account must be active, available to the journal's company and
of type Current Assets or Current Liabilities. It must differ from the journal's default bank account and the company's transfer
account. A forced account currency must also match the payment currency.

The rate is stored as a fraction: `0 < rate <= 1`, where `0.015` means 1.5%
and `1` means 100%. The type form displays and accepts percentages.

You may save a journal while its payment method account is still empty, to
finish configuration afterward. Creating or posting a withholding payment
requires an explicit fiscal account on the type or the selected method. Direct ORM calls
and forced journal entry generation follow the same rule; the payment's actual
account and generated entry must match that configured account. Withholding
payments cannot fall back to a normal outstanding or transfer account. Regular
bank/cash payments keep Odoo's standard behavior.

Each withholding payment stores its type, its rate and its base. Changing the
rate or the accounts of a type affects future payments only, without rewriting
existing payments or journal entries. A journal that already has withholding
payments must remain a withholding tax journal.

For a gross invoice of 2,000 and a withholding of 30, register a withholding
payment of 30 and a bank payment of 1,970. Reconcile both payment counterpart
lines with the invoice. The invoice total stays 2,000 and its residual becomes
zero; only the net payment affects the bank or its normal outstanding account.

Certificate confirmation changes the workflow and records the user and date.
It must not change accounts, debit/credit amounts, residuals or reconciliations,
or create another journal entry. The tax receivable/payable balance remains
after confirmation; its subsequent tax settlement is a separate operation.
On a non-reconcilable fiscal account, follow this balance in the general ledger,
rather than using the line's residual amount.

Use the payment's reset, cancel or reject actions to clear certificate
confirmation and its audit fields. Direct ORM state changes that leave
confirmation on a draft, canceled or rejected withholding payment are refused.

New withholding payments are supported only for customer receipts and supplier
payments. Customer refunds and supplier reimbursements use regular bank/cash
payments, without new withholding. This also applies to direct ORM creation or
updates, including a refund document linked to an otherwise normal payment.
Reversing or settling the tax balance of an earlier withholding is a separate
operation, outside this workflow.

The certificate confirmation action is available to accounting users with write
access to the payment and a posted journal entry. It records the current user
and server date, and checks every payment in a batch before updating any
certificate. Direct ORM updates are allowed under standard access rights when
the certificate, date and user are consistent and the withholding payment has
a posted journal entry. Clear all three fields together when resetting through
the ORM; the standard reset, cancel and reject actions do this automatically.

A withholding payment stays **In Process** until its certificate is confirmed
and its journal entry is posted. If the entry is reset directly to draft, the
payment returns to **In Process** and is no longer matched; the certificate
metadata remains recorded. Posting that entry again restores **Paid** when the
certificate is still confirmed. Resetting the payment itself, canceling it or
rejecting it clears the confirmation and preserves the selected lifecycle state.
Regular payments retain Odoo's standard state computation.

Invoice withholding status and duplicate-rule checks follow the current
reconciliations on the customer/supplier journal items. A historical payment
association alone does not count. Unreconciling a withholding makes its rule
available again for the remaining balance. Reassigning the payment to another
invoice transfers certificate tracking to that invoice. A fully settled invoice
stays **In Payment** while any currently reconciled withholding is awaiting its
certificate; confirming one withholding does not confirm the others. The same
withholding payment may be partially reconciled to several invoices.

The withholding-specific `is_matched` behavior is retained: the certificate
controls matching for withholding payments only. Standard Odoo matching would
otherwise consider a non-reconcilable fiscal account matched before certificate
confirmation. Normal bank/cash payments retain standard matching and state
computation. No change to this behavior is required for invoice tracking, which
uses current reconciliations and the certificate confirmation flag directly.
