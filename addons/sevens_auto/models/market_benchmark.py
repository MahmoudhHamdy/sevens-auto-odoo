# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models, _

AGED_AFTER_DAYS = 60      # the markdown trigger recommended in the case study
HOLDS_WELL_FROM = 50.0    # % of the 1-3 year price still asked at 7-10 years
LOSES_FAST_BELOW = 40.0


class SevensMarketBenchmark(models.Model):
    """How a model holds its value on the open market, next to our own stock.

    The market side is aggregated in BigQuery from real US listings and loaded
    by scripts/load_market_data.py. It describes a pattern of value loss, not
    Saudi prices. Our side is read live from the vehicles and never stored.
    """

    _name = "sevens.market.benchmark"
    _description = "Market Value Benchmark"
    _order = "pct_kept_7_10y desc, id"
    _rec_name = "model_id"

    model_id = fields.Many2one("sevens.vehicle.model", required=True, ondelete="cascade", index=True)
    make_id = fields.Many2one(related="model_id.make_id", store=True, readonly=True, index=True)

    # --- market, from BigQuery -------------------------------------------
    listings = fields.Integer(string="Market Listings")
    usd_1_3y = fields.Integer(string="1-3 Years (USD)", help="Median asking price.")
    usd_4_6y = fields.Integer(string="4-6 Years (USD)", help="Median asking price.")
    usd_7_10y = fields.Integer(string="7-10 Years (USD)", help="Median asking price.")
    usd_11_15y = fields.Integer(string="11-15 Years (USD)", help="Median asking price.")
    pct_kept_4_6y = fields.Float(string="Value Kept 4-6y (%)", digits=(16, 1), aggregator="avg")
    pct_kept_7_10y = fields.Float(
        string="Value Kept 7-10y (%)", digits=(16, 1), aggregator="avg",
        help="Median asking price at 7-10 years as a share of the price at 1-3 years.")
    pct_kept_11_15y = fields.Float(string="Value Kept 11-15y (%)", digits=(16, 1), aggregator="avg")
    value_band = fields.Selection(
        [("high", "Holds value"), ("medium", "Average"), ("low", "Loses value fast")],
        compute="_compute_value_band", store=True,
        help="On the value kept at 7-10 years: 50% and above, 40-50%, below 40%.")
    source = fields.Char()
    data_date = fields.Date(string="Market Data Up To")

    # --- our own business, live -------------------------------------------
    units_in_stock = fields.Integer(string="Our Stock", compute="_compute_own")
    units_aged = fields.Integer(
        string="Over 60 Days", compute="_compute_own",
        help="Our units of this model bought more than 60 days ago and not yet sold.")
    capital_in_stock = fields.Monetary(compute="_compute_own")
    units_sold = fields.Integer(string="Our Sales", compute="_compute_own")
    avg_margin_pct = fields.Float(string="Our Margin (%)", digits=(16, 2), compute="_compute_own")
    avg_days_to_sell = fields.Float(string="Our Days to Sell", digits=(16, 1), compute="_compute_own")
    currency_id = fields.Many2one("res.currency", compute="_compute_currency")
    advice = fields.Selection(
        [("sell_first", "Sell first"), ("watch", "Watch")], compute="_compute_own",
        help="Only for models that lose value fast: 'Sell first' when a unit has been held "
             "over 60 days, 'Watch' when we hold any unit.")

    _model_uniq = models.Constraint("unique(model_id)", "This model already has a market benchmark.")

    @api.depends("pct_kept_7_10y")
    def _compute_value_band(self):
        for rec in self:
            if not rec.pct_kept_7_10y:
                rec.value_band = False
            elif rec.pct_kept_7_10y >= HOLDS_WELL_FROM:
                rec.value_band = "high"
            elif rec.pct_kept_7_10y >= LOSES_FAST_BELOW:
                rec.value_band = "medium"
            else:
                rec.value_band = "low"

    @api.depends_context("company")
    def _compute_currency(self):
        self.currency_id = self.env.company.currency_id

    @api.depends("model_id", "value_band")
    def _compute_own(self):
        Vehicle = self.env["sevens.vehicle"]
        in_models = [("model_id", "in", self.model_id.ids)]
        held = in_models + [("state", "in", ("in_stock", "reserved"))]
        limit = fields.Date.context_today(self) - timedelta(days=AGED_AFTER_DAYS)

        stock = {m.id: (n, cost) for m, n, cost in Vehicle._read_group(
            held, ["model_id"], ["__count", "total_cost:sum"])}
        aged = {m.id: n for m, n in Vehicle._read_group(
            held + [("purchase_date", "<", limit)], ["model_id"], ["__count"])}
        sold = {m.id: (n, margin, days) for m, n, margin, days in Vehicle._read_group(
            in_models + [("state", "=", "sold")], ["model_id"],
            ["__count", "margin_pct:avg", "days_to_sell:avg"])}

        for rec in self:
            key = rec.model_id.id
            rec.units_in_stock, rec.capital_in_stock = stock.get(key, (0, 0.0))
            rec.units_aged = aged.get(key, 0)
            rec.units_sold, rec.avg_margin_pct, rec.avg_days_to_sell = sold.get(key, (0, 0.0, 0.0))
            if rec.value_band != "low" or not rec.units_in_stock:
                rec.advice = False
            else:
                rec.advice = "sell_first" if rec.units_aged else "watch"

    def action_view_vehicles(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Our %s") % self.model_id.display_name,
            "res_model": "sevens.vehicle",
            "view_mode": "list,form",
            "domain": [("model_id", "=", self.model_id.id),
                       ("state", "in", ("in_stock", "reserved"))],
        }
