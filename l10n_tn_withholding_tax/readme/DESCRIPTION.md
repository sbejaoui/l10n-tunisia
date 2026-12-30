This module adds Tunisian withholding tax (*retenue à la source*)
handling on invoice and bill payments. Withholding is a means of payment,
not a tax line: the invoice total never changes.

It does **not** create any journal, type or rule of its own. You define:

- one **withholding tax journal** per company;
- **withholding types**, each with its rate and, optionally, its own
  accounts;
- **withholding rules**, which select a type from the invoice products or
  from a minimum payment total.

When you register a payment on an invoice with an applicable rule, the
payment wizard:

- shows the applicable withholding type and the amount to withhold;
- registers the net payment and the withholding payment together, or the
  withholding payment alone;
- points to the configuration when no rate, or several rates, are found.

The withholding amount is computed on the invoice total, taxes and stamp
duty included, even after a partial payment or a credit note. An invoice
carries at most one active withholding: once registered, none is proposed
any longer.
