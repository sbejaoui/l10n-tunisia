# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import WithholdingTaxTestCommon


@tagged("post_install", "-at_install")
class TestWithholdingPaymentThreshold(WithholdingTaxTestCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.unruled_product.write({"taxes_id": False, "supplier_taxes_id": False})
        cls.product_a.write({"taxes_id": False, "supplier_taxes_id": False})
        cls.general_rule = cls.env["l10n.tn.withholding.rule"].create(
            {"amount": 1000, "withholding_type_id": cls.withholding_type.id}
        )

    def _create_bills(self, *amounts, product=None, move_type="in_invoice"):
        return self.env["account.move"].union(
            *(
                self._create_move(product or self.unruled_product, amount, move_type)
                for amount in amounts
            )
        )

    def test_minimum_is_checked_on_the_invoices_paid_together(self):
        bills = self._create_bills(700, 700)
        for bill in bills:
            self.assertFalse(
                self._create_payment_wizard(bill).available_withholding_type_ids
            )
        wizard = self._create_payment_wizard(bills)
        self.assertEqual(wizard.available_withholding_type_ids, self.withholding_type)
        self.assertEqual(
            self.general_rule._get_rules_by_invoice(bills),
            dict.fromkeys(bills, self.general_rule),
        )

    def test_minimum_is_inclusive_on_the_payment_total(self):
        self.assertTrue(
            self.general_rule._get_applicable_rules(self._create_bills(400, 600))
        )
        self.assertFalse(
            self.general_rule._get_applicable_rules(self._create_bills(400, 599.99))
        )

    def test_each_partner_is_a_separate_payment(self):
        bills = self._create_bills(700, 700)
        bills[1].button_draft()
        bills[1].partner_id = self.partner_b
        bills[1].action_post()
        self.partner_b.country_id = self.env.ref("base.tn")
        self.assertFalse(self.general_rule._get_applicable_rules(bills))

    def test_only_covered_invoices_count_for_the_minimum(self):
        goods = self._create_bills(700)
        rent = self._create_bills(700, product=self.product_a)
        self.assertEqual(
            self.general_rule._get_rules_by_invoice(goods | rent),
            {rent: self.withholding_rule},
        )

    def test_withholding_journal_registers_every_invoice(self):
        bills = self._create_bills(700, 700)
        wizard = self._create_payment_wizard(bills)
        wizard.journal_id = self.withholding_journal
        wizard._calculate_withholding_amount()
        self.assertAlmostEqual(wizard.amount, 21)
        payments = wizard._create_payments()
        self.assertEqual(payments.mapped("amount"), [10.5, 10.5])
        self.assertEqual(payments.withholding_type_id, self.withholding_type)
        self.assertEqual(bills.mapped("amount_residual"), [689.5, 689.5])

    def test_net_payment_and_withholding_of_every_invoice(self):
        for move_type in ("in_invoice", "out_invoice"):
            with self.subTest(move_type=move_type):
                bills = self._create_bills(700, 700, move_type=move_type)
                wizard = self._create_payment_wizard(bills)
                wizard.withholding_tax_applicable = True
                wizard.withholding_handling = "pay"
                wizard._onchange_withholding_allocation()
                self.assertAlmostEqual(wizard.amount, 1379)
                wizard._create_payments()
                self.assertEqual(bills.mapped("amount_residual"), [0, 0])
                for bill in bills:
                    withholding = bill._get_reconciled_withholding_payments()
                    self.assertAlmostEqual(withholding.amount, 10.5)

    def test_invoice_below_the_minimum_is_refused_alone(self):
        wizard = self._create_payment_wizard(self._create_bills(700))
        wizard.journal_id = self.withholding_journal
        with self.assertRaisesRegex(UserError, "No withholding type applies"):
            wizard._create_payments()
