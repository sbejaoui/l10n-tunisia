# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests.common import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from ..hooks import post_init_hook


@tagged("post_install", "-at_install")
class TestWithholdingChartTemplate(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("tn")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.chart = cls.env["account.chart.template"].with_company(cls.company)
        cls.journal = cls.chart.ref("l10n_tn_withholding_journal")
        cls.purchase_type = cls.chart.ref("l10n_tn_withholding_type_purchase_1")
        cls.purchase_rule = cls.chart.ref("l10n_tn_withholding_rule_purchase")

    def _get_configuration(self):
        domain = [("company_id", "=", self.company.id)]
        return (
            self.env["account.journal"].search(
                [*domain, ("is_withholding_tax_journal", "=", True)]
            ),
            self.env["l10n.tn.withholding.type"].search(domain),
            self.env["l10n.tn.withholding.rule"].search(domain),
        )

    def test_chart_creates_withholding_configuration(self):
        journals, types, rules = self._get_configuration()
        self.assertEqual(journals, self.journal)
        self.assertEqual(self.journal.type, "bank")
        self.assertEqual(
            self.journal.inbound_payment_method_line_ids.payment_account_id,
            self.chart.ref("l10n_tn_4341"),
        )
        self.assertEqual(
            self.journal.outbound_payment_method_line_ids.payment_account_id,
            self.chart.ref("l10n_tn_432"),
        )
        self.assertEqual(len(self.journal.inbound_payment_method_line_ids), 1)
        self.assertEqual(len(self.journal.outbound_payment_method_line_ids), 1)
        self.assertIn(self.purchase_type, types)
        self.assertEqual(rules, self.purchase_rule)
        self.assertEqual(self.purchase_rule.withholding_type_id, self.purchase_type)
        self.assertEqual(self.purchase_rule.amount, 1000)

    def test_reload_and_hook_keep_the_accountant_configuration(self):
        configuration = self._get_configuration()
        self.purchase_type.rate = 0.02
        self.purchase_rule.amount = 5000
        self.chart.try_loading("tn", self.company)
        post_init_hook(self.env(su=True))
        self.assertEqual(self._get_configuration(), configuration)
        self.assertEqual(self.purchase_type.rate, 0.02)
        self.assertEqual(self.purchase_rule.amount, 5000)

    def test_hook_completes_an_existing_company(self):
        _journals, types, rules = self._get_configuration()
        rules.unlink()
        types.unlink()
        self.journal.unlink()
        self.assertFalse(any(self._get_configuration()))
        post_init_hook(self.env(su=True))
        self.assertTrue(all(self._get_configuration()))

    def test_hook_keeps_an_existing_withholding_journal(self):
        self.journal.unlink()
        journal = self.env["account.journal"].create(
            {
                "name": "Configured withholding",
                "code": "WHT",
                "type": "bank",
                "company_id": self.company.id,
                "is_withholding_tax_journal": True,
            }
        )
        post_init_hook(self.env(su=True))
        self.chart.try_loading("tn", self.company)
        self.assertEqual(self._get_configuration()[0], journal)

    def test_default_configuration_withholds_a_bill(self):
        self.company.country_id = self.env.ref("base.tn")
        self.partner_a.country_id = self.env.ref("base.tn")
        bill = self.init_invoice(
            "in_invoice", partner=self.partner_a, amounts=[2000], post=True
        )
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=bill.ids)
            .create({"journal_id": self.journal.id})
        )
        wizard._calculate_withholding_amount()
        payment = wizard._create_payments()
        self.assertEqual(payment.withholding_type_id, self.purchase_type)
        self.assertEqual(payment.outstanding_account_id, self.chart.ref("l10n_tn_432"))
        self.assertAlmostEqual(payment.amount, bill.amount_total * 0.01, places=3)
