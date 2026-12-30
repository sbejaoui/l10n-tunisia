# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class L10nTnPaymentRegisterWithholdingLine(models.TransientModel):
    _name = "l10n_tn.payment.register.withholding.line"
    _description = "Invoice Payment and Withholding Allocation"
    _order = "id"

    wizard_id = fields.Many2one(
        "account.payment.register",
        required=True,
        ondelete="cascade",
    )
    invoice_id = fields.Many2one("account.move", required=True, readonly=True)
    currency_id = fields.Many2one(related="invoice_id.currency_id")
    invoice_balance = fields.Monetary(string="Remaining Balance", readonly=True)
    available_withholding_type_ids = fields.Many2many(
        "l10n.tn.withholding.type",
        compute="_compute_available_withholding_type_ids",
    )
    withholding_type_id = fields.Many2one(
        "l10n.tn.withholding.type",
        domain="[('id', 'in', available_withholding_type_ids)]",
        help="If the expected rate is not listed, review the withholding types "
        "and rules in the configuration.",
    )
    withholding_amount = fields.Monetary(compute="_compute_withholding_amount")
    cash_amount = fields.Monetary(
        string="Cash Allocation",
        compute="_compute_cash_amount",
        store=True,
        readonly=False,
    )

    @api.depends(
        "wizard_id.line_ids",
        "invoice_id",
        "invoice_id.l10n_tn_is_domestic_transaction",
        "invoice_id.line_ids.matched_debit_ids",
        "invoice_id.line_ids.matched_credit_ids",
        "invoice_id.move_type",
        "invoice_id.company_id",
        "invoice_id.amount_total",
        "invoice_id.invoice_line_ids.product_id",
        "invoice_id.matched_payment_ids.state",
    )
    def _compute_available_withholding_type_ids(self):
        for wizard, lines in self.grouped("wizard_id").items():
            types_by_bill = wizard._get_withholding_types_by_bill() if wizard else {}
            for line in lines:
                line.available_withholding_type_ids = types_by_bill.get(
                    line.invoice_id._origin, False
                )

    @api.depends(
        "withholding_type_id.rate",
        "invoice_id.amount_total",
        "currency_id",
    )
    def _compute_withholding_amount(self):
        for line in self:
            line.withholding_amount = (
                line.withholding_type_id._get_withholding_amount(line.invoice_id)
                if line.withholding_type_id
                else 0
            )

    @api.depends("invoice_balance", "withholding_amount")
    def _compute_cash_amount(self):
        for line in self:
            line.cash_amount = max(line.invoice_balance - line.withholding_amount, 0)
