# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

_WITHHOLDING_RULE_DEPENDS = (
    "line_ids",
    "line_ids.move_id.l10n_tn_is_domestic_transaction",
    "line_ids.move_id.line_ids.matched_debit_ids",
    "line_ids.move_id.line_ids.matched_credit_ids",
    "line_ids.move_id.move_type",
    "line_ids.move_id.company_id",
    "line_ids.move_id.amount_total",
    "line_ids.move_id.invoice_line_ids.product_id",
    "line_ids.move_id.matched_payment_ids.state",
    "line_ids.move_id.currency_id",
)


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    withholding_tax_alert = fields.Text(compute="_compute_withholding_tax_alert")
    has_multiple_bills = fields.Boolean(compute="_compute_has_multiple_bills")
    multiple_bills_alert = fields.Text(compute="_compute_multiple_bills_alert")
    withholding_journal_selected = fields.Boolean()
    available_withholding_type_ids = fields.Many2many(
        "l10n.tn.withholding.type",
        compute="_compute_available_withholding_type_ids",
    )
    withholding_type_id = fields.Many2one(
        "l10n.tn.withholding.type",
        compute="_compute_withholding_type_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', available_withholding_type_ids)]",
        help="If the expected rate is not listed, review the withholding types "
        "and rules in the configuration.",
    )
    withholding_type_ambiguous = fields.Boolean(
        compute="_compute_withholding_config_message",
    )
    withholding_config_message = fields.Text(
        compute="_compute_withholding_config_message",
    )
    show_withholding_tax_applicable = fields.Boolean(
        compute="_compute_show_withholding_tax_applicable",
    )
    withholding_tax_applicable = fields.Boolean()
    withholding_handling = fields.Selection(
        [("keep_unpaid", "Keep Unpaid"), ("pay", "Register Withholding Payment")],
        default="keep_unpaid",
    )
    withholding_allocation_line_ids = fields.One2many(
        "l10n_tn.payment.register.withholding.line",
        "wizard_id",
        compute="_compute_withholding_allocation_line_ids",
        store=True,
        readonly=False,
        copy=False,
    )
    withholding_allocation_warning = fields.Text(
        compute="_compute_withholding_allocation_warning",
    )

    @api.depends(*_WITHHOLDING_RULE_DEPENDS)
    def _compute_available_withholding_type_ids(self):
        for wizard in self:
            wizard.available_withholding_type_ids = (
                self.env["l10n.tn.withholding.type"]
                .browse()
                .union(*wizard._get_withholding_types_by_bill().values())
            )

    def _get_withholding_types_by_bill(self):
        self.ensure_one()
        bills = self.line_ids.move_id
        # the minimum amount was already checked on all the invoices paid together
        forced_type_id = self.env.context.get("l10n_tn_withholding_type_id")
        if forced_type_id:
            forced_type = self.env["l10n.tn.withholding.type"].browse(forced_type_id)
            return dict.fromkeys(bills._origin, forced_type)
        rules_by_bill = self.env["l10n.tn.withholding.rule"]._get_rules_by_invoice(
            bills
        )
        return {
            bill: rules.withholding_type_id for bill, rules in rules_by_bill.items()
        }

    @api.depends("journal_id", "available_withholding_type_ids")
    def _compute_withholding_type_id(self):
        for wizard in self:
            types = wizard.available_withholding_type_ids._origin
            wizard.withholding_type_id = (
                types
                if wizard.journal_id.is_withholding_tax_journal
                and len(wizard.line_ids.move_id) == 1
                and len(types) == 1
                else False
            )

    @api.depends(*_WITHHOLDING_RULE_DEPENDS)
    def _compute_withholding_config_message(self):
        for wizard in self:
            bills = wizard.line_ids.move_id
            ambiguous_bills = wizard._get_ambiguous_withholding_bills()
            wizard.withholding_type_ambiguous = bool(ambiguous_bills)
            wizard.withholding_config_message = False
            if ambiguous_bills:
                wizard.withholding_config_message = (
                    wizard._get_ambiguous_withholding_message(ambiguous_bills)
                )
            elif (
                not wizard.available_withholding_type_ids
                and any(
                    bill.move_type in ("out_invoice", "in_invoice")
                    and bill._is_withholding_tax_applicable()
                    and not bill._get_reconciled_withholding_payments()
                    for bill in bills
                )
                and self.env["account.journal"]._get_withholding_journal(
                    bills.company_id[:1]
                )
            ):
                wizard.withholding_config_message = self.env._(
                    "No withholding rate applies. If you expected one, review "
                    "the withholding types and rules in the configuration."
                )

    def _get_ambiguous_withholding_bills(self):
        self.ensure_one()
        types_by_bill = self._get_withholding_types_by_bill()
        return self.env["account.move"].union(
            *(bill for bill, types in types_by_bill.items() if len(types) > 1)
        )

    def _get_ambiguous_withholding_message(self, bills):
        return self.env._(
            "Several withholding types match %(invoices)s. Choose only one per "
            "invoice. If the expected rate is not listed, review the withholding "
            "types and rules in the configuration.",
            invoices=", ".join(bills.mapped("display_name")),
        )

    def _get_withholding_by_bill(self):
        """return the type to register per eligible bill, empty when ambiguous"""
        self.ensure_one()
        bills = self.line_ids.move_id
        result = {}
        for bill, types in self._get_withholding_types_by_bill().items():
            if len(bills) == 1:
                result[bill] = self.withholding_type_id._origin & types
            else:
                result[bill] = types if len(types) == 1 else types.browse()
        return result

    @api.onchange("journal_id", "withholding_type_id")
    def _calculate_withholding_amount(self):
        if self.journal_id.is_withholding_tax_journal:
            self.amount = sum(
                withholding_type._get_withholding_amount(bill)
                for bill, withholding_type in self._get_withholding_by_bill().items()
                if withholding_type
            )
            self.withholding_journal_selected = True
        elif self.journal_id and self.withholding_journal_selected:
            self.withholding_journal_selected = False
            self.custom_user_amount = False
            self.custom_user_currency_id = False
            self._compute_amount()

    @api.depends(*_WITHHOLDING_RULE_DEPENDS)
    def _compute_withholding_tax_alert(self):
        for record in self:
            invoices = record.line_ids.move_id
            currency = invoices.currency_id
            if len(currency) > 1:
                record.withholding_tax_alert = self.env._(
                    "Register withholding separately for invoices "
                    "in different currencies."
                )
                continue
            Rule = self.env["l10n.tn.withholding.rule"]
            rules_by_bill = Rule._get_rules_by_invoice(invoices)
            rules = Rule.union(*rules_by_bill.values())

            if rules:
                message = self.env._("Applicable withholding rules:\n")
                for rule in rules:
                    eligible_bills = self.env["account.move"].union(
                        *(
                            bill
                            for bill, bill_rules in rules_by_bill.items()
                            if rule in bill_rules
                        )
                    )

                    amount = rule._get_withholding_amount(eligible_bills)
                    net_amount = rule._get_net_amount(eligible_bills)
                    formatted_net = formatLang(
                        self.env, net_amount, currency_obj=currency
                    )
                    message += rule._get_withholding_alert_message(
                        amount, currency, eligible_bills
                    )
                    message += self.env._(
                        "  Amount after withholding: %(amount)s\n",
                        amount=formatted_net,
                    )
                record.withholding_tax_alert = message
            else:
                record.withholding_tax_alert = False

    @api.depends("line_ids")
    def _compute_has_multiple_bills(self):
        for record in self:
            record.has_multiple_bills = len(record.line_ids.move_id) > 1

    @api.depends("journal_id", "has_multiple_bills")
    def _compute_multiple_bills_alert(self):
        for record in self:
            if (
                record.journal_id.is_withholding_tax_journal
                and record.has_multiple_bills
            ):
                record.multiple_bills_alert = self.env._(
                    "You are about to pay the withholding tax of multiple bills."
                )
            else:
                record.multiple_bills_alert = False

    @api.onchange("journal_id")
    def _check_withholding_tax_already_paid(self):
        if not self.journal_id.is_withholding_tax_journal:
            return

        bills = self.line_ids.move_id
        if bills and all(bill._get_reconciled_withholding_payments() for bill in bills):
            raise UserError(self.env._("This withholding tax has already been paid."))

    def _create_payments(self):
        self.ensure_one()

        if self.withholding_tax_applicable:
            return self._create_allocated_payments()

        if not self.journal_id.is_withholding_tax_journal:
            return super()._create_payments()

        if len(self.line_ids.move_id.currency_id) > 1:
            raise UserError(
                self.env._(
                    "Register withholding separately for invoices "
                    "in different currencies."
                )
            )

        self._check_withholding_tax_already_paid()
        withholding_by_bill = self._get_withholding_by_bill()
        if not withholding_by_bill:
            raise UserError(
                self.env._(
                    "No withholding type applies to the selected invoices. "
                    "Review the withholding types and rules in the configuration."
                )
            )
        missing = self.env["account.move"].union(
            *(bill for bill, wh_type in withholding_by_bill.items() if not wh_type)
        )
        if missing:
            raise UserError(self._get_ambiguous_withholding_message(missing))

        if not self.has_multiple_bills:
            self._check_withholding_residual(self.line_ids.move_id)
            return super()._create_payments()

        payments = self.env["account.payment"]
        for bill, withholding_type in withholding_by_bill.items():
            payments |= self._register_withholding_payment(
                bill,
                withholding_type,
                self.journal_id,
                payment_method_line=self.payment_method_line_id,
            )
        return payments

    def _check_withholding_residual(self, bill):
        self.ensure_one()
        residual = bill.currency_id._convert(
            bill.amount_residual,
            self.currency_id,
            self.company_id,
            self.payment_date,
        )
        if self.currency_id.compare_amounts(self.amount, residual) > 0:
            raise UserError(
                self.env._(
                    "The withholding amount (%(amount)s) exceeds the remaining "
                    "balance of %(invoice)s (%(residual)s).",
                    amount=formatLang(
                        self.env, self.amount, currency_obj=self.currency_id
                    ),
                    invoice=bill.display_name,
                    residual=formatLang(
                        self.env, residual, currency_obj=self.currency_id
                    ),
                )
            )

    def _register_withholding_payment(
        self, bill, withholding_type, journal, payment_method_line=None
    ):
        wizard = (
            self.env["account.payment.register"]
            .with_context(
                active_model="account.move",
                active_ids=bill.ids,
                l10n_tn_withholding_type_id=withholding_type.id,
            )
            .create({})
        )
        amount = withholding_type._get_withholding_amount(bill)
        wizard.journal_id = journal
        wizard.withholding_type_id = withholding_type
        wizard.payment_date = self.payment_date
        if payment_method_line:
            wizard.payment_method_line_id = payment_method_line
        wizard.custom_user_amount = amount
        wizard.custom_user_currency_id = bill.currency_id
        wizard.amount = amount
        wizard.payment_difference_handling = "open"
        return wizard._create_payments()

    def _get_withholding_payment_vals(self):
        self.ensure_one()
        if not self.journal_id.is_withholding_tax_journal:
            return {}
        return {
            "withholding_type_id": self.withholding_type_id.id,
            "withholding_base": self.line_ids.move_id.amount_total,
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        return {
            **super()._create_payment_vals_from_wizard(batch_result),
            **self._get_withholding_payment_vals(),
        }

    def _create_payment_vals_from_batch(self, batch_result):
        return {
            **super()._create_payment_vals_from_batch(batch_result),
            **self._get_withholding_payment_vals(),
        }

    @api.depends(
        "payment_type",
        "company_id",
        "can_edit_wizard",
        "withholding_tax_applicable",
        *_WITHHOLDING_RULE_DEPENDS,
    )
    def _compute_available_journal_ids(self):
        res = super()._compute_available_journal_ids()
        for wizard in self:
            invoices = wizard.line_ids.move_id
            journals = wizard.available_journal_ids.filtered(
                lambda journal: not journal.is_withholding_tax_journal
            )
            if (
                wizard.available_withholding_type_ids
                and not wizard.withholding_tax_applicable
                and len(invoices.currency_id) == 1
            ):
                journals |= self.env["account.journal"]._get_withholding_journal(
                    wizard.company_id
                )
            wizard.available_journal_ids = journals
        return res

    @api.depends(*_WITHHOLDING_RULE_DEPENDS)
    def _compute_show_withholding_tax_applicable(self):
        for wizard in self:
            wizard.show_withholding_tax_applicable = (
                wizard.line_ids.move_id.currency_id == wizard.company_currency_id
                and bool(wizard.available_withholding_type_ids)
            )

    @api.depends(
        "line_ids",
        "line_ids.move_id.move_type",
        "line_ids.move_id.company_id",
        "line_ids.move_id.amount_total",
        "line_ids.move_id.invoice_line_ids.product_id",
        "line_ids.move_id.l10n_tn_is_domestic_transaction",
        "line_ids.move_id.line_ids.matched_debit_ids",
        "line_ids.move_id.line_ids.matched_credit_ids",
        "withholding_tax_applicable",
    )
    def _compute_withholding_allocation_line_ids(self):
        for wizard in self:
            commands = [Command.clear()]
            if wizard.withholding_tax_applicable:
                types_by_bill = wizard._get_withholding_types_by_bill()
                for invoice in wizard.line_ids.move_id.sorted("id"):
                    types = types_by_bill.get(
                        invoice._origin, self.env["l10n.tn.withholding.type"]
                    )
                    commands.append(
                        Command.create(
                            {
                                "invoice_id": invoice.id,
                                "invoice_balance": invoice.amount_residual,
                                "withholding_type_id": (
                                    types.id if len(types) == 1 else False
                                ),
                            }
                        )
                    )
            wizard.withholding_allocation_line_ids = commands

    @api.onchange("withholding_tax_applicable", "withholding_allocation_line_ids")
    def _onchange_withholding_allocation(self):
        if self.withholding_tax_applicable:
            amount = sum(self.withholding_allocation_line_ids.mapped("cash_amount"))
            self.custom_user_amount = amount
            self.custom_user_currency_id = self.currency_id
            self.group_payment = True
            self.installments_mode = "full"
            self.payment_difference_handling = "open"
            self.amount = amount
        else:
            self.custom_user_amount = False
            self.custom_user_currency_id = False
            self._compute_amount()

    @api.depends("withholding_tax_applicable")
    def _compute_amount(self):
        allocated = self.filtered("withholding_tax_applicable")
        result = super(AccountPaymentRegister, self - allocated)._compute_amount()
        for wizard in allocated:
            # changing journals or installments must not restore the gross amount
            wizard.amount = wizard.amount
        return result

    @api.onchange("amount")
    def _onchange_amount(self):
        result = super()._onchange_amount()
        if (
            not self.withholding_tax_applicable
            or not self.currency_id
            or self.currency_id != self.company_currency_id
        ):
            return result
        lines = self.withholding_allocation_line_ids
        currency = self.currency_id
        # a table edit already defines its own distribution, do not replace it
        if currency.is_zero(self.amount - sum(lines.mapped("cash_amount"))):
            return result
        remaining_net = sum(
            max(line.invoice_balance - line.withholding_amount, 0) for line in lines
        )
        if (
            currency.compare_amounts(self.amount, 0) < 0
            or currency.compare_amounts(self.amount, remaining_net) > 0
        ):
            return result
        remaining = currency.round(self.amount)
        for line in lines:
            capacity = max(line.invoice_balance - line.withholding_amount, 0)
            allocation = min(capacity, remaining)
            line.cash_amount = allocation
            remaining = currency.round(remaining - allocation)
        return result

    @api.depends("withholding_tax_applicable")
    def _compute_payment_difference_handling(self):
        result = super()._compute_payment_difference_handling()
        self.filtered("withholding_tax_applicable").payment_difference_handling = "open"
        return result

    def _is_withholding_only(self):
        """the net is already paid, only the withholding remains to be registered"""
        self.ensure_one()
        currency = self.currency_id
        lines = self.withholding_allocation_line_ids
        return (
            self.withholding_handling == "pay"
            and currency.is_zero(self.amount)
            and all(currency.is_zero(line.cash_amount) for line in lines)
            and any(not currency.is_zero(line.withholding_amount) for line in lines)
        )

    def _get_withholding_allocation_errors(self):
        self.ensure_one()
        errors = []
        invoices = self.line_ids.move_id
        allocations = self.withholding_allocation_line_ids
        currency = self.currency_id
        if (
            not invoices
            or len(self.batches) != 1
            or len(invoices.company_id) != 1
            or invoices.company_id != self.company_id
            or len(self.line_ids.account_id) != 1
            or len(set(invoices.mapped("move_type"))) != 1
            or any(
                move.move_type not in ("out_invoice", "in_invoice") for move in invoices
            )
        ):
            errors.append(
                self.env._(
                    "Select invoices for one partner, company and "
                    "receivable/payable account, without mixing invoices and refunds."
                )
            )
        if (
            currency != self.company_currency_id
            or invoices.currency_id != self.company_currency_id
        ):
            errors.append(
                self.env._("Invoice allocations require the company currency.")
            )
        if (
            self.journal_id.type not in ("bank", "cash")
            or self.journal_id.is_withholding_tax_journal
        ):
            errors.append(self.env._("Select a regular bank or cash journal."))
        if self.withholding_handling not in ("pay", "keep_unpaid"):
            errors.append(self.env._("Choose how to handle withholding."))
        if set(allocations.invoice_id.ids) != set(invoices.ids) or len(
            allocations
        ) != len(invoices):
            errors.append(self.env._("Provide exactly one allocation per invoice."))
        if (
            currency.compare_amounts(self.amount, 0) <= 0
            and not self._is_withholding_only()
        ):
            errors.append(
                self.env._("The bank/cash payment must be greater than zero.")
            )
        if not currency.is_zero(self.amount - sum(allocations.mapped("cash_amount"))):
            errors.append(
                self.env._("Cash allocations must total the bank/cash payment amount.")
            )
        if (
            self.withholding_handling == "pay"
            and allocations.withholding_type_id
            and not self.env["account.journal"]._get_withholding_journal(
                self.company_id
            )
        ):
            errors.append(
                self.env._("Configure a withholding tax journal for the company.")
            )
        types_by_bill = self._get_withholding_types_by_bill()
        for line in allocations:
            invoice = line.invoice_id
            types = types_by_bill.get(
                invoice._origin, self.env["l10n.tn.withholding.type"]
            )
            if not line.withholding_type_id and len(types) > 1:
                errors.append(self._get_ambiguous_withholding_message(invoice))
            elif line.withholding_type_id._origin - types:
                errors.append(
                    self.env._(
                        "The withholding type of %(invoice)s "
                        "does not match its applicable rules.",
                        invoice=invoice.display_name,
                    )
                )
            if invoice.state != "posted" or not currency.is_zero(
                invoice.amount_residual - line.invoice_balance
            ):
                errors.append(
                    self.env._(
                        "The balance of %(invoice)s changed. "
                        "Reopen the payment wizard.",
                        invoice=invoice.display_name,
                    )
                )
            if (
                currency.compare_amounts(line.cash_amount, 0) < 0
                or currency.compare_amounts(line.withholding_amount, 0) < 0
                or currency.compare_amounts(
                    line.cash_amount + line.withholding_amount, line.invoice_balance
                )
                > 0
            ):
                errors.append(
                    self.env._(
                        "Cash plus withholding cannot exceed the balance of "
                        "%(invoice)s, and amounts cannot be negative.",
                        invoice=invoice.display_name,
                    )
                )
        return errors

    @api.depends(
        "withholding_tax_applicable",
        "withholding_handling",
        "amount",
        "currency_id",
        "journal_id",
        "withholding_allocation_line_ids.cash_amount",
        "withholding_allocation_line_ids.withholding_type_id",
        "withholding_allocation_line_ids.withholding_amount",
        "withholding_allocation_line_ids.invoice_id.amount_residual",
    )
    def _compute_withholding_allocation_warning(self):
        for wizard in self:
            messages = []
            if wizard.withholding_tax_applicable:
                messages = wizard._get_withholding_allocation_errors()
                if not wizard.withholding_allocation_line_ids.withholding_type_id:
                    messages.append(
                        self.env._(
                            "No withholding type is selected. "
                            "No withholding will be reserved or registered."
                        )
                    )
                net = sum(
                    line.invoice_balance - line.withholding_amount
                    for line in wizard.withholding_allocation_line_ids
                )
                if not wizard.currency_id.is_zero(wizard.amount - net):
                    messages.append(
                        self.env._(
                            "The suggested net payment is %(net)s. A partial payment "
                            "is allowed if its cash allocations match "
                            "the amount received.",
                            net=formatLang(
                                self.env, net, currency_obj=wizard.currency_id
                            ),
                        )
                    )
            wizard.withholding_allocation_warning = "\n".join(messages) or False

    def _create_allocated_payments(self):
        self.ensure_one()
        self.custom_user_amount = self.amount
        self.custom_user_currency_id = self.currency_id
        errors = self._get_withholding_allocation_errors()
        if errors:
            raise UserError("\n".join(errors))
        self.group_payment = True
        self.installments_mode = "full"
        self.payment_difference_handling = "open"
        # the first reconciled withholding would change the total of the others
        withholdings = [
            (line.invoice_id, line.withholding_type_id)
            for line in self.withholding_allocation_line_ids
            if not self.currency_id.is_zero(line.withholding_amount)
        ]
        payments = self.env["account.payment"]
        withholding_only = self._is_withholding_only()
        if not withholding_only:
            payments = super()._create_payments()
            if len(payments) != 1:
                raise UserError(
                    self.env._("Invoice allocations require one bank/cash payment.")
                )
        if self.withholding_handling == "pay":
            journal = self.env["account.journal"]._get_withholding_journal(
                self.company_id
            )
            for invoice, withholding_type in withholdings:
                withholding = self._register_withholding_payment(
                    invoice, withholding_type, journal
                )
                if withholding_only:
                    payments |= withholding
        return payments

    def _init_payments(self, to_process, edit_mode=False):
        payments = super()._init_payments(to_process, edit_mode=edit_mode)
        if (
            self.withholding_tax_applicable
            or self.journal_id.is_withholding_tax_journal
        ):
            for payment in payments.filtered(lambda payment: not payment.move_id):
                if not payment.outstanding_account_id:
                    payment.outstanding_account_id = payment._get_outstanding_account(
                        payment.payment_type
                    )
                payment._generate_journal_entry()
        return payments

    def _reconcile_payments(self, to_process, edit_mode=False):
        if not self.withholding_tax_applicable:
            return super()._reconcile_payments(to_process, edit_mode=edit_mode)
        for values in to_process:
            payment = values["payment"]
            _liquidity, counterpart, _writeoff = payment._seek_for_lines()
            if len(counterpart) != 1:
                raise UserError(
                    self.env._("Expected one payment counterpart journal item.")
                )
            for allocation in self.withholding_allocation_line_ids:
                if self.currency_id.is_zero(allocation.cash_amount):
                    continue
                invoice_lines = values["to_reconcile"].filtered(
                    lambda aml, a=allocation: (
                        aml.move_id == a.invoice_id and not aml.reconciled
                    )
                )
                (counterpart + invoice_lines).with_context(
                    l10n_tn_payment_allocation=(counterpart.id, allocation.cash_amount)
                ).reconcile()
                allocation.invoice_id.matched_payment_ids += payment
            if not counterpart.reconciled:
                raise UserError(
                    self.env._(
                        "The payment could not be allocated in full. Reopen the wizard."
                    )
                )
        return None
