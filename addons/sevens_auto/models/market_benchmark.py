# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError

AGED_AFTER_DAYS = 60      # the markdown trigger recommended in the case study
HOLDS_WELL_FROM = 55.0    # % of its price a model keeps after 5 years
LOSES_FAST_BELOW = 48.0
MAX_MARGIN = 10.0         # a figure less certain than this gets no value band


class SevensMarketBenchmark(models.Model):
    """What the Saudi market asks for a model, next to our own stock.

    The market side comes from real Saudi car ads, cleaned by
    market_data/clean_saudi_market.py and loaded by scripts/load_market_data.py.
    Our side is read live from the vehicles and never stored.
    """

    _name = "sevens.market.benchmark"
    _description = "Market Value Benchmark"
    _order = "kept_5y desc, id"
    _rec_name = "model_id"

    model_id = fields.Many2one("sevens.vehicle.model", required=True, ondelete="cascade", index=True)
    make_id = fields.Many2one(related="model_id.make_id", store=True, readonly=True, index=True)

    # --- market, from Saudi ads -------------------------------------------
    ads_now = fields.Integer(string="Ads Today", help="Ads of this model in the newest file.")
    ads_2021 = fields.Integer(string="Ads Used for Value Loss", help="Priced 2021 ads, up to 10 years old.")
    kept_5y = fields.Float(
        string="Value Kept After 5 Years (%)", digits=(16, 1), aggregator="avg",
        help="Share of its price a model keeps after five years. Empty when there are too few ads.")
    kept_margin = fields.Float(
        string="Accuracy (+/-)", digits=(16, 1), aggregator=False,
        help="The real figure is probably within this many points.")
    yearly_loss = fields.Float(string="Value Lost per Year (%)", digits=(16, 1), aggregator="avg")
    loss_is_average = fields.Boolean(
        string="Uses the Market Average", help="Too few ads for this model, so the yearly loss is the usual one.")
    value_band = fields.Selection(
        [("high", "Holds value"), ("medium", "Average"), ("low", "Loses value fast")],
        compute="_compute_value_band", store=True,
        help="On the value kept after 5 years: 55% and above, 48-55%, below 48%. "
             "Empty when the figure is missing or not accurate enough.")
    price_ids = fields.One2many("sevens.market.price", "benchmark_id", string="Market Prices")
    source = fields.Char()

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

    @api.depends("kept_5y", "kept_margin")
    def _compute_value_band(self):
        for rec in self:
            if not rec.kept_5y or rec.kept_margin > MAX_MARGIN:
                rec.value_band = False
            elif rec.kept_5y >= HOLDS_WELL_FROM:
                rec.value_band = "high"
            elif rec.kept_5y >= LOSES_FAST_BELOW:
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

    @api.model
    def load_market(self, values, prices, source):
        """Replace the whole benchmark with the rows of the two result files."""
        models = {(m.make_id.name, m.name): m.id for m in self.env["sevens.vehicle.model"].search([])}
        unknown = sorted({(r["make"], r["model"]) for r in values + prices} - set(models))
        if unknown:
            raise UserError(_("Not in the catalogue, nothing loaded: %s",
                              ", ".join(" ".join(pair) for pair in unknown)))
        lines = defaultdict(list)
        for r in prices:
            lines[r["make"], r["model"]].append(fields.Command.create({
                "condition": r["condition"], "age": int(r["age"]), "price": float(r["price_sar"]),
                "ads": int(r["ads"]), "estimated": bool(int(r["estimated"])),
            }))
        self.search([]).unlink()
        self.create([{
            "model_id": models[r["make"], r["model"]],
            "ads_now": int(r["ads_now"]), "ads_2021": int(r["ads_2021"]),
            "kept_5y": float(r["kept_5y"] or 0), "kept_margin": float(r["kept_margin"] or 0),
            "yearly_loss": float(r["yearly_loss"]), "loss_is_average": bool(int(r["loss_is_average"])),
            "price_ids": lines[r["make"], r["model"]], "source": source,
        } for r in values])
        return {"models": len(values), "prices": len(prices)}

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


class SevensMarketPrice(models.Model):
    """The usual asking price of a model at one age, in SAR."""

    _name = "sevens.market.price"
    _description = "Market Price"
    _order = "benchmark_id, condition, age"

    benchmark_id = fields.Many2one("sevens.market.benchmark", required=True, ondelete="cascade", index=True)
    condition = fields.Selection([("new", "New"), ("used", "Used")], required=True)
    age = fields.Integer(string="Age (Years)", aggregator=False)
    currency_id = fields.Many2one("res.currency", compute="_compute_currency")
    price = fields.Monetary(string="Market Price", aggregator="avg", help="Median asking price.")
    ads = fields.Integer(string="Ads")
    estimated = fields.Boolean(
        string="From Nearby Years",
        help="Fewer than 3 ads at this age, so ads one year older or newer were adjusted and added.")

    _line_uniq = models.Constraint(
        "unique(benchmark_id, condition, age)", "This age already has a market price.")

    def _compute_currency(self):
        # the ads are in riyals, whatever currency the company uses
        self.currency_id = self.env.ref("base.SAR")
