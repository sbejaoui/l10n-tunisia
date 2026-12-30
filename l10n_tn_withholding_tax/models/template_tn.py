# Copyright 2026 Sobware
# License AGPL-3.0 or later (https://www.gnu.org/licenses/AGPL-3.0).

from odoo import Command, models

from odoo.addons.account.models.chart_template import template


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template("tn", "account.journal")
    def _get_tn_withholding_journal(self):
        journal = self.env["account.journal"]._get_withholding_journal(self.env.company)
        # a company has a single withholding journal, keep the configured one
        if journal and journal != self.ref(
            "l10n_tn_withholding_journal", raise_if_not_found=False
        ):
            return {}
        return {
            "l10n_tn_withholding_journal": {
                "name": self.env._("Withholding Tax"),
                "code": "RS",
                "type": "bank",
                "is_withholding_tax_journal": True,
                "show_on_dashboard": False,
                "inbound_payment_method_line_ids": [
                    Command.clear(),
                    Command.create(
                        {
                            "payment_method_id": (
                                "account.account_payment_method_manual_in"
                            ),
                            "payment_account_id": "l10n_tn_4341",
                        }
                    ),
                ],
                "outbound_payment_method_line_ids": [
                    Command.clear(),
                    Command.create(
                        {
                            "payment_method_id": (
                                "account.account_payment_method_manual_out"
                            ),
                            "payment_account_id": "l10n_tn_432",
                        }
                    ),
                ],
            },
        }

    @template("tn", "l10n.tn.withholding.type")
    def _get_tn_withholding_type(self):
        return self._parse_csv(
            "tn", "l10n.tn.withholding.type", module="l10n_tn_withholding_tax"
        )

    @template("tn", "l10n.tn.withholding.rule")
    def _get_tn_withholding_rule(self):
        return self._parse_csv(
            "tn", "l10n.tn.withholding.rule", module="l10n_tn_withholding_tax"
        )

    def _pre_load_data(self, template_code, company, template_data, data):
        data = super()._pre_load_data(template_code, company, template_data, data)
        # the required type of a rule must exist first
        rules = data.pop("l10n.tn.withholding.rule", None)
        if rules:
            data["l10n.tn.withholding.rule"] = rules
        return data

    def _pre_reload_data(self, company, template_data, data, force_create=True):
        # rates and rules belong to the accountant once created
        types = data.get("l10n.tn.withholding.type", {})
        for xmlid in list(types):
            if not force_create or self.ref(xmlid, raise_if_not_found=False):
                del types[xmlid]
        if not force_create or self.env["l10n.tn.withholding.rule"].search_count(
            [("company_id", "=", company.id)], limit=1
        ):
            data.pop("l10n.tn.withholding.rule", None)
        return super()._pre_reload_data(
            company, template_data, data, force_create=force_create
        )
