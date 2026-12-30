# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = "account.journal"

    is_withholding_tax_journal = fields.Boolean(
        string="Journal includes Withholding Tax",
    )

    @api.model
    def _get_withholding_journal(self, company):
        return self.search(
            [
                ("company_id", "=", company.id),
                ("is_withholding_tax_journal", "=", True),
            ],
            limit=1,
        )

    @api.constrains("is_withholding_tax_journal", "type", "active", "company_id")
    def _check_withholding_configuration(self):
        for journal in self.filtered("is_withholding_tax_journal"):
            if journal.type != "bank":
                raise ValidationError(
                    self.env._("A withholding tax journal must be a bank journal.")
                )
            if journal.active and self.search_count(
                [
                    ("id", "!=", journal.id),
                    ("company_id", "=", journal.company_id.id),
                    ("is_withholding_tax_journal", "=", True),
                ],
                limit=1,
            ):
                raise ValidationError(
                    self.env._(
                        "Only one active withholding tax journal is allowed per "
                        "company. Define the rates on the withholding types."
                    )
                )

    @api.constrains("is_withholding_tax_journal")
    def _check_withholding_journal_in_use(self):
        journals = self.filtered(lambda journal: not journal.is_withholding_tax_journal)
        if journals and self.env["account.payment"].sudo().search_count(
            [
                ("journal_id", "in", journals.ids),
                ("withholding_type_id", "!=", False),
            ],
            limit=1,
        ):
            raise ValidationError(
                self.env._(
                    "This journal already has withholding payments "
                    "and must remain a withholding tax journal."
                )
            )

    def _check_withholding_account(self, account):
        self.ensure_one()
        if (
            not account
            or not account.active
            or account.account_type not in ("asset_current", "liability_current")
            or account
            in (self.default_account_id | self.company_id.transfer_account_id)
            or not account.filtered_domain(
                account._check_company_domain(self.company_id)
            )
        ):
            raise ValidationError(
                self.env._(
                    "Configure an active fiscal account for journal %(journal)s "
                    "of type Current Assets or Current Liabilities. "
                    "It must belong to the journal company and differ "
                    "from the bank and transfer accounts.",
                    journal=self.display_name,
                )
            )

    @api.constrains(
        "is_withholding_tax_journal",
        "company_id",
        "default_account_id",
        "inbound_payment_method_line_ids",
        "outbound_payment_method_line_ids",
    )
    def _check_withholding_method_accounts(self):
        for journal in self.filtered("is_withholding_tax_journal"):
            methods = (
                journal.inbound_payment_method_line_ids
                | journal.outbound_payment_method_line_ids
            )
            for method in methods.filtered("payment_account_id"):
                journal._check_withholding_account(method.payment_account_id)
