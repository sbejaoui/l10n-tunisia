# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_FISCAL_ACCOUNT_DOMAIN = [
    ("account_type", "in", ("asset_current", "liability_current")),
]


class WithholdingType(models.Model):
    _name = "l10n.tn.withholding.type"
    _description = "Tunisian Withholding Tax Type"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    rate = fields.Float(
        required=True,
        help="Applied to the invoice total, taxes and stamp duty included.",
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    inbound_account_id = fields.Many2one(
        "account.account",
        string="Customer Withholding Account",
        domain=_FISCAL_ACCOUNT_DOMAIN,
        check_company=True,
        help="Leave empty to use the account of the withholding journal's "
        "incoming payment method.",
    )
    outbound_account_id = fields.Many2one(
        "account.account",
        string="Vendor Withholding Account",
        domain=_FISCAL_ACCOUNT_DOMAIN,
        check_company=True,
        help="Leave empty to use the account of the withholding journal's "
        "outgoing payment method.",
    )

    @api.constrains("rate")
    def _check_rate(self):
        for withholding_type in self:
            if not 0 < withholding_type.rate <= 1:
                raise ValidationError(
                    self.env._(
                        "The withholding rate must be greater than 0 "
                        "and at most 1 (1 = 100%)."
                    )
                )

    @api.constrains("inbound_account_id", "outbound_account_id", "company_id")
    def _check_fiscal_accounts(self):
        for withholding_type in self:
            journal = self.env["account.journal"]._get_withholding_journal(
                withholding_type.company_id
            )
            for account in (
                withholding_type.inbound_account_id
                | withholding_type.outbound_account_id
            ):
                # without a journal yet, the account is checked on payment creation
                if journal:
                    journal._check_withholding_account(account)

    def _get_fiscal_account(self, payment_type):
        self.ensure_one()
        if payment_type == "inbound":
            return self.inbound_account_id
        return self.outbound_account_id

    def _get_withholding_amount(self, invoice):
        self.ensure_one()
        return invoice.currency_id.round(invoice.amount_total * self.rate)
