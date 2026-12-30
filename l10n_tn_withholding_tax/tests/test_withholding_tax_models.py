# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests.common import tagged
from odoo.tools.misc import formatLang

from .common import WithholdingTaxTestCommon


@tagged("post_install", "-at_install")
class TestWithholdingTaxModels(WithholdingTaxTestCommon):
    def test_rule_document_type_for_product_and_amount_only_rules(self):
        invoice = self._create_move(self.unruled_product, 2000, move_type="out_invoice")
        bill = self._create_move(self.unruled_product, 2000, move_type="in_invoice")
        for products in (self.unruled_product, self.env["product.product"]):
            self.withholding_rule.product_id = [Command.set(products.ids)]
            for move_type, on_invoice, on_bill in (
                (False, True, True),
                ("out_invoice", True, False),
                ("in_invoice", False, True),
            ):
                with self.subTest(products=products.ids, move_type=move_type):
                    self.withholding_rule.move_type = move_type
                    self.assertEqual(
                        self.withholding_rule
                        in self.withholding_rule._get_applicable_rules(invoice),
                        on_invoice,
                    )
                    self.assertEqual(
                        self.withholding_rule
                        in self.withholding_rule._get_applicable_rules(bill),
                        on_bill,
                    )
                    invoice_wizard = self._create_payment_wizard(invoice)
                    bill_wizard = self._create_payment_wizard(bill)
                    self.assertEqual(
                        self.withholding_journal
                        in invoice_wizard.available_journal_ids,
                        on_invoice,
                    )
                    self.assertEqual(
                        self.withholding_journal in bill_wizard.available_journal_ids,
                        on_bill,
                    )

    def test_product_rule_lookup_skips_other_document_types(self):
        invoice_rule = self.inbound_withholding_rule
        invoice = self._create_move(self.product_a, 2000, move_type="out_invoice")
        incompatible = self.withholding_rule.copy({"amount": 1000})
        applicable = self.withholding_rule._get_applicable_rules(invoice)
        self.assertIn(invoice_rule, applicable)
        self.assertNotIn(self.withholding_rule, applicable)
        self.assertNotIn(incompatible, applicable)

    def test_rules_and_available_journals_are_scoped_to_invoice_company(self):
        company = self.company_data["company"]
        other_company = self.setup_other_company()["company"]
        other_journal = (
            self.env["account.journal"]
            .with_company(other_company)
            .create(
                {
                    "name": "Other company withholding",
                    "code": "OTHRS",
                    "type": "bank",
                    "company_id": other_company.id,
                    "is_withholding_tax_journal": True,
                }
            )
        )
        other_type = self.env["l10n.tn.withholding.type"].create(
            {"name": "Other RS", "rate": 0.01, "company_id": other_company.id}
        )
        self.env["l10n.tn.withholding.rule"].with_company(other_company).create(
            [
                {"withholding_type_id": other_type.id},
                {
                    "product_id": [Command.set(self.product_a.ids)],
                    "withholding_type_id": other_type.id,
                },
            ]
        )
        bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)
        rules = self.env["l10n.tn.withholding.rule"].with_context(
            allowed_company_ids=company.ids
        )

        self.assertEqual(rules._get_applicable_rules(bill), self.withholding_rule)
        self.assertFalse(rules._get_applicable_rules(unruled_bill))
        wizard = self._create_payment_wizard(bill).with_context(
            allowed_company_ids=company.ids
        )
        self.assertIn(self.withholding_journal, wizard.available_journal_ids)
        self.assertNotIn(other_journal, wizard.available_journal_ids)

    def test_only_one_active_withholding_journal_per_company(self):
        values = {
            "name": "Second RS",
            "code": "RS2",
            "type": "bank",
            "is_withholding_tax_journal": True,
        }
        with (
            self.assertRaisesRegex(ValidationError, "Only one active"),
            self.cr.savepoint(),
        ):
            self.env["account.journal"].create({**values})
        archived = self.env["account.journal"].create({**values, "active": False})
        with self.assertRaisesRegex(ValidationError, "Only one active"):
            archived.active = True

    # Purpose: a negative minimum amount must be rejected when a rule is saved.
    def test_rule_rejects_negative_minimum_amount(self):
        with self.assertRaises(ValidationError):
            self.withholding_rule.amount = -1

    # Purpose: a rule applies when its product is present and its threshold is met.
    def test_rule_matches_product_and_minimum_amount(self):
        matching_bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)

        self.withholding_rule.amount = matching_bill.amount_total + 1
        self.assertNotIn(
            self.withholding_rule,
            self.withholding_rule._get_applicable_rules(matching_bill),
        )

        self.withholding_rule.amount = matching_bill.amount_total
        self.assertIn(
            self.withholding_rule,
            self.withholding_rule._get_applicable_rules(matching_bill),
        )
        self.assertFalse(self.withholding_rule._get_applicable_rules(unruled_bill))

    def test_rule_without_products_matches_minimum_amount(self):
        bill = self._create_move(self.unruled_product, 2000)
        self.withholding_rule.product_id = [Command.clear()]

        for minimum, expected in (
            (bill.amount_total + 1, False),
            (bill.amount_total, True),
            (bill.amount_total - 1, True),
            (0, True),
        ):
            with self.subTest(minimum=minimum):
                self.withholding_rule.amount = minimum
                self.assertEqual(
                    self.withholding_rule
                    in self.withholding_rule._get_applicable_rules(bill),
                    expected,
                )

    def test_rule_without_products_matches_productless_invoice_line(self):
        bill = self._create_move(self.unruled_product, 2000)
        bill.button_draft()
        bill.invoice_line_ids.product_id = False
        bill.action_post()
        self.withholding_rule.product_id = [Command.clear()]
        self.withholding_rule.amount = bill.amount_total

        self.assertIn(
            self.withholding_rule,
            self.withholding_rule._get_applicable_rules(bill),
        )

    # Purpose: withholding, net amount, and alert text use the full bill total.
    def test_rule_calculates_amount_net_amount_and_alert_message(self):
        bill = self._create_move(self.product_a, 2000)
        amount = self.withholding_rule._get_withholding_amount(bill)
        net_amount = self.withholding_rule._get_net_amount(bill)
        message = self.withholding_rule._get_withholding_alert_message(
            amount, bill.currency_id, bill
        )

        self.assertAlmostEqual(
            amount,
            bill.amount_total * self.withholding_type.rate,
        )
        self.assertAlmostEqual(net_amount, bill.amount_total - amount)
        self.assertIn(self.product_a.display_name, message)
        self.assertIn(self.withholding_type.name, message)
        self.assertIn(
            formatLang(self.env, amount, currency_obj=bill.currency_id), message
        )

    # Purpose: RS eligibility is false below 1,000 and true from 1,000.
    def test_move_computes_rs_eligibility_from_total(self):
        below_threshold_bill = self._create_move(self.product_a, 800)
        at_threshold_bill = self._create_move(self.product_a, 1000)

        self.assertFalse(below_threshold_bill.is_rs_eligible)
        self.assertTrue(at_threshold_bill.is_rs_eligible)

    def test_product_uses_highest_applicable_rule_threshold(self):
        higher_threshold_rule = self.env["l10n.tn.withholding.rule"].create(
            {
                "product_id": [Command.set(self.product_a.ids)],
                "description": "RS 5% above 1,000 TND",
                "amount": 1000,
                "move_type": "in_invoice",
                "withholding_type_id": self.other_withholding_type.id,
            }
        )
        bill = self._create_move(self.product_a, 2000)

        applicable_rules = self.withholding_rule._get_applicable_rules(bill)

        self.assertEqual(applicable_rules, higher_threshold_rule)

    def test_product_ignores_rule_above_invoice_total(self):
        self.withholding_rule.amount = 10000
        lower_threshold_rule = self.withholding_rule.copy(
            {
                "amount": 0,
                "withholding_type_id": self.other_withholding_type.id,
            }
        )
        bill = self._create_move(self.product_a, 2000)

        self.assertEqual(
            self.withholding_rule._get_applicable_rules(bill), lower_threshold_rule
        )

    def test_equal_threshold_product_rules_keep_id_priority(self):
        later = self.withholding_rule.copy(
            {"withholding_type_id": self.other_withholding_type.id}
        )
        bill = self._create_move(self.product_a, 2000)
        self.assertGreater(later.id, self.withholding_rule.id)
        self.assertEqual(
            self.withholding_rule._get_applicable_rules(bill), self.withholding_rule
        )

    def test_product_rule_replaces_general_rule(self):
        general = self.env["l10n.tn.withholding.rule"].create(
            {"amount": 1000, "withholding_type_id": self.other_withholding_type.id}
        )
        rent = self._create_move(self.product_a, 1500)
        goods = self._create_move(self.unruled_product, 1500)
        mixed = self._create_move(self.product_a, 1500)
        mixed.button_draft()
        mixed.invoice_line_ids = [
            Command.create({"product_id": self.unruled_product.id, "price_unit": 1500})
        ]
        mixed.action_post()

        self.assertEqual(general._get_applicable_rules(rent), self.withholding_rule)
        self.assertEqual(general._get_applicable_rules(goods), general)
        self.assertEqual(general._get_applicable_rules(mixed), self.withholding_rule)

    def test_general_rule_uses_highest_applicable_threshold(self):
        low, high = self.env["l10n.tn.withholding.rule"].create(
            [
                {"amount": 0, "withholding_type_id": self.withholding_type.id},
                {"amount": 1000, "withholding_type_id": self.other_withholding_type.id},
            ]
        )
        self.assertEqual(
            low._get_applicable_rules(self._create_move(self.unruled_product, 100)), low
        )
        self.assertEqual(
            low._get_applicable_rules(self._create_move(self.unruled_product, 2000)),
            high,
        )

    def test_archived_type_is_not_applicable(self):
        bill = self._create_move(self.product_a, 2000)
        self.withholding_type.active = False
        self.assertFalse(bill._get_applicable_withholding_types())

    def test_type_rate_is_checked(self):
        for rate in (-0.01, 0, 1.01):
            with (
                self.subTest(rate=rate),
                self.assertRaisesRegex(ValidationError, "greater than 0"),
                self.cr.savepoint(),
            ):
                self.withholding_type.rate = rate
        self.withholding_type.rate = 1

    def test_type_accounts_must_be_fiscal_accounts(self):
        for account in (
            self.partner_a.property_account_receivable_id,
            self.company_data["default_account_expense"],
            self.env.company.transfer_account_id,
        ):
            with (
                self.subTest(account=account.name),
                self.assertRaisesRegex(ValidationError, "fiscal account"),
                self.cr.savepoint(),
            ):
                self.withholding_type.inbound_account_id = account
