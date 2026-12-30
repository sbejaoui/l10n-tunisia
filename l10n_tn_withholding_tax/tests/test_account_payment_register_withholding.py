# Copyright 2026 Sobware
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form
from odoo.tests.common import tagged
from odoo.tools.misc import formatLang

from .common import WithholdingTaxTestCommon


@tagged("post_install", "-at_install")
class TestAccountPaymentRegisterWithholding(WithholdingTaxTestCommon):
    def test_foreign_or_missing_partner_country_disables_withholding(self):
        for country in (self.env.ref("base.fr"), False):
            with self.subTest(country=country):
                self.partner_a.country_id = country
                bill = self._create_move(self.product_a, 2000)
                wizard = self._create_payment_wizard(bill)
                self.assertFalse(self.withholding_rule._get_applicable_rules(bill))
                self.assertFalse(wizard.withholding_tax_alert)
                self.assertNotIn(self.withholding_journal, wizard.available_journal_ids)
                wizard.journal_id = self.withholding_journal
                with self.assertRaises(UserError):
                    wizard._create_payments()

    def test_foreign_company_disables_withholding(self):
        self.company_data["company"].country_id = self.env.ref("base.fr")
        bill = self._create_move(self.product_a, 2000)
        self.assertFalse(self.withholding_rule._get_applicable_rules(bill))
        wizard = self._create_payment_wizard(bill)
        self.assertNotIn(self.withholding_journal, wizard.available_journal_ids)
        wizard.journal_id = self.withholding_journal
        with self.assertRaises(UserError):
            wizard._create_payments()

    def test_mixed_countries_register_withholding_only_for_domestic_bill(self):
        domestic_bill = self._create_move(self.product_a, 2000)
        foreign_partner = self.partner_a.copy(
            {"country_id": self.env.ref("base.fr").id}
        )
        foreign_bill = domestic_bill.copy(
            {
                "partner_id": foreign_partner.id,
                "invoice_date": domestic_bill.invoice_date,
            }
        )
        foreign_bill.action_post()
        wizard = self._create_payment_wizard(domestic_bill | foreign_bill)
        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
        payment = wizard._create_payments()
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.partner_id, domestic_bill.partner_id)
        self.assertEqual(foreign_bill.amount_residual, foreign_bill.amount_total)

    # Purpose: only withholding journals linked to an applicable rule are selectable.
    def test_available_journals_follow_applicable_rules(self):
        eligible_bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)

        eligible_wizard = self._create_payment_wizard(eligible_bill)
        unruled_wizard = self._create_payment_wizard(unruled_bill)

        self.assertIn(self.withholding_journal, eligible_wizard.available_journal_ids)
        self.assertEqual(
            eligible_wizard.available_withholding_type_ids, self.withholding_type
        )
        self.assertNotIn(self.withholding_journal, unruled_wizard.available_journal_ids)
        self.assertIn(
            self.company_data["default_journal_bank"],
            eligible_wizard.available_journal_ids,
        )

    # Purpose: the alert must show the rule and amount only for eligible bills.
    def test_alert_uses_only_eligible_bills(self):
        eligible_bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)
        wizard = self._create_payment_wizard(eligible_bill | unruled_bill)
        expected_amount = eligible_bill.amount_total * self.withholding_type.rate

        self.assertIn(self.withholding_type.name, wizard.withholding_tax_alert)
        amount = formatLang(
            self.env, expected_amount, currency_obj=eligible_bill.currency_id
        )
        doubled_amount = formatLang(
            self.env, expected_amount * 2, currency_obj=eligible_bill.currency_id
        )
        withholding_line = next(
            line
            for line in wizard.withholding_tax_alert.splitlines()
            if f": {self.withholding_type.name} (" in line
        )
        self.assertIn(f"({amount})", withholding_line)
        self.assertNotIn(f"({doubled_amount})", withholding_line)

    # Purpose: selecting a withholding journal must calculate from eligible bills only.
    def test_withholding_journal_amount_and_eligible_bills(self):
        eligible_bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)
        wizard = self._create_payment_wizard(eligible_bill | unruled_bill)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
            self.assertAlmostEqual(
                form.amount,
                eligible_bill.amount_total * self.withholding_type.rate,
            )

        self.assertEqual(
            wizard._get_withholding_by_bill(), {eligible_bill: self.withholding_type}
        )

    # Purpose: a multi-bill withholding payment must be created only for eligible bills.
    def test_multiple_bills_create_payment_only_for_eligible_bill(self):
        eligible_bill = self._create_move(self.product_a, 2000)
        unruled_bill = self._create_move(self.unruled_product, 2000)
        wizard = self._create_payment_wizard(eligible_bill | unruled_bill)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal

        payments = wizard._create_payments()

        self.assertEqual(len(payments), 1)
        self.assertEqual(payments.journal_id, self.withholding_journal)
        self.assertAlmostEqual(
            payments.amount,
            eligible_bill.amount_total * self.withholding_type.rate,
        )
        self.assertAlmostEqual(
            eligible_bill.amount_residual,
            eligible_bill.amount_total - payments.amount,
        )
        self.assertEqual(unruled_bill.amount_residual, unruled_bill.amount_total)

    def test_amount_only_rule_withholds_every_bill_paid_together(self):
        main_bill = self._create_move(self.unruled_product, 2000)
        small_bill = self._create_move(self.unruled_product, 500)
        bills = main_bill | small_bill
        self.withholding_rule.write(
            {
                "product_id": [Command.clear()],
                "amount": main_bill.amount_total,
                "description": "General withholding",
            }
        )
        wizard = self._create_payment_wizard(bills)

        self.assertIn(self.withholding_journal, wizard.available_journal_ids)
        self.assertIn("General withholding", wizard.withholding_tax_alert)
        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
            self.assertAlmostEqual(
                form.amount, sum(bills.mapped("amount_total")) * 0.015
            )

        payments = wizard._create_payments()

        self.assertEqual(len(payments), 2)
        for bill in bills:
            withholding = bill._get_reconciled_withholding_payments()
            self.assertAlmostEqual(withholding.amount, bill.amount_total * 0.015)
            self.assertAlmostEqual(
                bill.amount_residual, bill.amount_total - withholding.amount
            )
        next_wizard = self._create_payment_wizard(bills)
        self.assertFalse(next_wizard.withholding_tax_alert)
        self.assertNotIn(self.withholding_journal, next_wizard.available_journal_ids)

    # Purpose: a multi-bill withholding payment with no eligible bill must fail clearly.
    def test_multiple_bills_without_eligible_bill_raise_error(self):
        first_bill = self._create_move(self.unruled_product, 1000)
        second_bill = self._create_move(self.unruled_product, 2000)
        wizard = self._create_payment_wizard(first_bill | second_bill)
        wizard.journal_id = self.withholding_journal

        with self.assertRaises(UserError):
            wizard._create_payments()

    # Purpose: the multi-bill warning appears only for a withholding journal.
    def test_multiple_bills_warning_depends_on_selected_journal(self):
        first_bill = self._create_move(self.product_a, 1000)
        second_bill = self._create_move(self.product_a, 2000)
        wizard = self._create_payment_wizard(first_bill | second_bill)

        self.assertTrue(wizard.has_multiple_bills)
        self.assertFalse(wizard.multiple_bills_alert)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
            self.assertTrue(form.multiple_bills_alert)

    # Purpose: a withholding payment marks the move and rule as paid.
    def test_withholding_payment_marks_rule_as_paid(self):
        bill = self._create_move(self.product_a, 2000)
        wizard = self._create_payment_wizard(bill)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal

        payments = wizard._create_payments()
        next_wizard = self._create_payment_wizard(bill)

        self.assertTrue(bill.is_rs_paid)
        self.assertFalse(bill._get_applicable_withholding_types())
        self.assertEqual(payments.withholding_type_id, self.withholding_type)
        self.assertEqual(payments.withholding_rate, 0.015)
        self.assertEqual(payments.withholding_base, bill.amount_total)
        self.assertEqual(payments.journal_id, self.withholding_journal)
        self.assertFalse(next_wizard.withholding_tax_alert)
        self.assertNotIn(self.withholding_journal, next_wizard.available_journal_ids)

    # Purpose: withholding must create an inbound payment for a customer invoice.
    def test_customer_invoice_withholding_payment(self):
        invoice = self._create_move(self.product_a, 2000, move_type="out_invoice")
        wizard = self._create_payment_wizard(invoice)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal

        payment = wizard._create_payments()

        self.assertEqual(payment.payment_type, "inbound")
        self.assertEqual(payment.journal_id, self.withholding_journal)
        self.assertAlmostEqual(
            invoice.amount_residual, invoice.amount_total - payment.amount
        )

    # Purpose: selecting a journal already used for withholding must raise an error.
    def test_selecting_already_paid_withholding_journal_raises_error(self):
        bill = self._create_move(self.product_a, 2000)
        first_wizard = self._create_payment_wizard(bill)

        with Form(first_wizard) as form:
            form.journal_id = self.withholding_journal
        first_wizard._create_payments()

        second_wizard = self._create_payment_wizard(bill)
        second_wizard.journal_id = self.withholding_journal
        with self.assertRaises(UserError):
            second_wizard._check_withholding_tax_already_paid()

    def test_cancelled_withholding_payment_makes_rule_available_again(self):
        bill = self._create_move(self.product_a, 2000)
        wizard = self._create_payment_wizard(bill)

        with Form(wizard) as form:
            form.journal_id = self.withholding_journal

        payment = wizard._create_payments()
        payment.action_cancel()
        next_wizard = self._create_payment_wizard(bill)

        self.assertFalse(bill.is_rs_paid)
        self.assertIn(
            self.withholding_rule,
            self.withholding_rule._get_applicable_rules(bill),
        )
        self.assertIn(
            self.withholding_journal,
            next_wizard.available_journal_ids,
        )

    def test_mixed_currency_bills_hide_withholding_journals(self):
        invoice = self._create_move(self.product_a, 2000, move_type="out_invoice")
        foreign_currency = (
            self.env.ref("base.USD")
            if invoice.currency_id != self.env.ref("base.USD")
            else self.env.ref("base.EUR")
        )
        foreign_currency.active = True
        foreign_invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner_a.id,
                "invoice_date": "2024-01-01",
                "currency_id": foreign_currency.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "product_id": self.product_a.id,
                            "quantity": 1,
                            "price_unit": 2000,
                        }
                    )
                ],
            }
        )
        foreign_invoice.action_post()
        self.assertNotEqual(invoice.currency_id, foreign_invoice.currency_id)
        wizard = self._create_payment_wizard(invoice | foreign_invoice)

        with Form(wizard) as form:
            self.assertNotIn(self.withholding_journal, form.available_journal_ids)
            self.assertIn("separately", form.withholding_tax_alert)
            self.assertFalse(form.show_withholding_tax_applicable)

        wizard.journal_id = self.withholding_journal
        with self.assertRaisesRegex(UserError, "separately"):
            wizard._create_payments()
        self.assertFalse((invoice | foreign_invoice).matched_payment_ids)

    def _add_second_product_rule(self):
        """make the bills containing both products match two types"""
        self.env["l10n.tn.withholding.rule"].create(
            {
                "product_id": [Command.set(self.unruled_product.ids)],
                "withholding_type_id": self.other_withholding_type.id,
            }
        )
        bill = self._create_move(self.product_a, 1000)
        bill.button_draft()
        bill.invoice_line_ids = [
            Command.create({"product_id": self.unruled_product.id, "price_unit": 1000})
        ]
        bill.action_post()
        return bill

    def test_ambiguous_types_require_a_choice(self):
        bill = self._add_second_product_rule()
        wizard = self._create_payment_wizard(bill)
        self.assertTrue(wizard.withholding_type_ambiguous)
        self.assertIn("Several withholding types", wizard.withholding_config_message)
        self.assertIn("configuration", wizard.withholding_config_message)

        wizard.journal_id = self.withholding_journal
        self.assertFalse(wizard.withholding_type_id)
        with self.assertRaisesRegex(UserError, "Several withholding types"):
            wizard._create_payments()

        wizard = self._create_payment_wizard(bill)
        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
            self.assertFalse(form.withholding_type_id)
            form.withholding_type_id = self.other_withholding_type
            self.assertAlmostEqual(form.amount, bill.amount_total * 0.05)
        payment = wizard._create_payments()
        self.assertEqual(payment.withholding_type_id, self.other_withholding_type)
        self.assertFalse(bill._get_applicable_withholding_types())

    def test_ambiguous_bill_blocks_multiple_withholding(self):
        bills = self._add_second_product_rule() | self._create_move(
            self.product_a, 2000
        )
        wizard = self._create_payment_wizard(bills)
        wizard.journal_id = self.withholding_journal
        with self.assertRaisesRegex(UserError, "Several withholding types"):
            wizard._create_payments()
        self.assertFalse(bills.matched_payment_ids)

    def test_missing_rate_message_points_to_configuration(self):
        unruled = self._create_move(self.unruled_product, 2000)
        wizard = self._create_payment_wizard(unruled)
        self.assertFalse(wizard.withholding_type_ambiguous)
        self.assertIn("No withholding rate", wizard.withholding_config_message)

        ruled = self._create_move(self.product_a, 2000)
        self.assertFalse(self._create_payment_wizard(ruled).withholding_config_message)
        self.partner_a.country_id = self.env.ref("base.fr")
        self.assertFalse(
            self._create_payment_wizard(unruled).withholding_config_message
        )

    def test_withholding_cannot_exceed_remaining_balance(self):
        bill = self._create_move(self.product_a, 2000)
        bank_wizard = self._create_payment_wizard(bill)
        with Form(bank_wizard) as form:
            form.journal_id = self.company_data["default_journal_bank"]
            form.amount = bill.amount_total - 10
        bank_wizard._create_payments()
        wizard = self._create_payment_wizard(bill)
        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
        with self.assertRaisesRegex(UserError, "exceeds the remaining balance"):
            wizard._create_payments()
        self.assertAlmostEqual(bill.amount_residual, 10)

    def test_withholding_uses_original_total_after_partial_refund(self):
        bill = self._create_move(self.product_a, 2000)
        refund = self._create_move(self.product_a, 500, move_type="in_refund")
        (bill | refund).line_ids.filtered(
            lambda line: line.account_type == "liability_payable"
        ).reconcile()
        wizard = self._create_payment_wizard(bill)
        with Form(wizard) as form:
            form.journal_id = self.withholding_journal
            self.assertAlmostEqual(form.amount, bill.amount_total * 0.015)
