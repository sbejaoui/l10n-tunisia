# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import formatLang


class WithholdingRule(models.Model):
    _name = "l10n.tn.withholding.rule"
    _description = "Tunisian Withholding Tax Rule"

    product_id = fields.Many2many(
        comodel_name="product.product",
        string="Article",
        help="A rule with articles takes priority over rules without articles. "
        "Leave empty to apply the rule to any other invoice meeting "
        "the minimum amount.",
    )
    description = fields.Text(translate=True)
    move_type = fields.Selection(
        [("out_invoice", "Customer Invoice"), ("in_invoice", "Vendor Bill")],
        string="Document Type",
        help="Leave empty to apply to both customer invoices and vendor bills.",
    )
    amount = fields.Float(
        string="Minimum Amount",
        help="Minimum total, taxes included, of the invoices of the same partner "
        "paid together.",
    )
    withholding_type_id = fields.Many2one(
        comodel_name="l10n.tn.withholding.type",
        required=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(related="withholding_type_id.company_id", store=True)

    def _get_applicable_rules(self, invoices):
        return self.browse().union(*self._get_rules_by_invoice(invoices).values())

    def _get_rules_by_invoice(self, invoices):
        """return the rules of each withheld invoice, for invoices paid together

        the minimum amount is compared with the total of the invoices of the same
        partner that the rule covers, not with each invoice
        """
        eligible = invoices._origin.filtered(
            lambda invoice: (
                invoice.move_type in ("out_invoice", "in_invoice")
                and invoice._is_withholding_tax_applicable()
                and not invoice._get_reconciled_withholding_payments()
            )
        )
        result = {}
        for payment_invoices in eligible.grouped(
            lambda invoice: (
                invoice.company_id,
                invoice.commercial_partner_id,
                invoice.move_type,
                invoice.currency_id,
            )
        ).values():
            result.update(self._get_rules_by_payment_invoice(payment_invoices))
        return result

    def _get_rules_by_payment_invoice(self, invoices):
        candidates = self.search(
            [
                ("company_id", "=", invoices.company_id.id),
                ("withholding_type_id.active", "=", True),
                ("move_type", "in", [False, invoices[:1].move_type]),
            ],
            order="amount desc, id",
        )
        result = {}
        for product in invoices.invoice_line_ids.product_id:
            product_invoices = invoices.filtered(
                lambda invoice, product=product: (
                    product in invoice.invoice_line_ids.product_id
                )
            )
            rule = candidates.filtered(
                lambda rule, product=product: product in rule.product_id
            )._filter_reached_minimum(product_invoices)[:1]
            if rule:
                for invoice in product_invoices:
                    result[invoice] = result.get(invoice, self.browse()) | rule
        # a rent above the general threshold is only subject to the rent rate
        other_invoices = invoices.filtered(lambda invoice: invoice not in result)
        general_rule = candidates.filtered(
            lambda rule: not rule.product_id
        )._filter_reached_minimum(other_invoices)[:1]
        if general_rule:
            result.update(dict.fromkeys(other_invoices, general_rule))
        return result

    def _filter_reached_minimum(self, invoices):
        total = sum(invoices.mapped("amount_total"))
        currency = invoices.currency_id
        return self.filtered(
            lambda rule: (
                invoices and currency.compare_amounts(total, rule.amount) >= 0
            )
        )

    def _get_withholding_alert_message(self, amount, currency, invoices):
        self.ensure_one()
        formatted_price = formatLang(self.env, amount, currency_obj=currency)
        matching_products = self.product_id & invoices.invoice_line_ids.product_id
        product_names = ", ".join(matching_products.mapped("display_name"))
        if not self.product_id:
            product_names = self.description or self.env._("All invoices")
        return (
            f"- {product_names}:"
            + f" {self.withholding_type_id.name}"
            + f" ({formatted_price})\n"
        )

    def _get_withholding_amount(self, invoices):
        self.ensure_one()
        return sum(
            self.withholding_type_id._get_withholding_amount(invoice)
            for invoice in invoices
        )

    def _get_net_amount(self, invoices):
        self.ensure_one()
        total = sum(invoice.amount_total for invoice in invoices)
        return total - self._get_withholding_amount(invoices)

    @api.constrains("amount")
    def _check_amount_is_not_negative(self):
        for rule in self:
            if rule.amount < 0:
                raise ValidationError(
                    self.env._("The minimum amount cannot be negative.")
                )
