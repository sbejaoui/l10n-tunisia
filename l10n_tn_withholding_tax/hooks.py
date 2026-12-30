# Copyright 2026 Sobware
# License AGPL-3.0 or later (https://www.gnu.org/licenses/AGPL-3.0).


def post_init_hook(env):
    companies = env["res.company"].search(
        [("chart_template", "=", "tn"), ("parent_id", "=", False)]
    )
    for company in companies:
        chart_template = env["account.chart.template"].with_company(company)
        data = {
            "account.journal": chart_template._get_tn_withholding_journal(),
            "l10n.tn.withholding.type": chart_template._get_tn_withholding_type(),
            "l10n.tn.withholding.rule": chart_template._get_tn_withholding_rule(),
        }
        chart_template._pre_reload_data(company, {}, data)
        chart_template._load_data(data)
        chart_template._load_translations(companies=company)
