# -*- coding: utf-8 -*-
import math
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

from .market_benchmark import AGED_AFTER_DAYS

CLEARANCE_AFTER_DAYS = 120   # second review, from the case study
MARKDOWN = 0.03              # below the market once a car is over 60 days
CLEARANCE = 0.06             # below the market once a car is over 120 days
FINE_WITHIN = 0.02           # closer than this to the suggestion needs no change
BIG_GAP = 25.0               # % away from the market that needs a human look first
ROUND_TO = 100
UNSOLD = ("draft", "in_stock", "reserved")
REVIEW_ACTIVITY = "sevens_auto.activity_type_price_review"


class SevensVehicle(models.Model):
    """What the market asks for this car, and what we should ask.

    Market prices are matched on model, condition and age. Nothing here changes
    a price by itself: a manager applies the suggestion or ignores it.
    """

    _inherit = "sevens.vehicle"

    market_price = fields.Monetary(
        compute="_compute_price_check",
        help="Median asking price in Saudi ads for the same model, age and condition.")
    market_ads = fields.Integer(string="Based on Ads", compute="_compute_price_check")
    market_estimated = fields.Boolean(string="From Nearby Years", compute="_compute_price_check")
    market_gap_pct = fields.Float(
        string="Price vs Market (%)", digits=(16, 1), compute="_compute_price_check",
        help="Above zero: we ask more than the market.")
    suggested_price = fields.Monetary(
        compute="_compute_price_check",
        help="The market price. 3% lower after 60 days in stock, 6% lower after 120 days. "
             "Never below our cost, and never higher than today's price for a car over 60 days.")
    price_advice = fields.Selection(
        [("lower", "Lower the price"), ("raise", "Raise the price"), ("fine", "Price is fine"),
         ("cost", "Market is below our cost"), ("none", "No market price")],
        compute="_compute_price_check")
    price_big_gap = fields.Boolean(compute="_compute_price_check")
    price_review_level = fields.Integer(
        readonly=True, copy=False, help="The last day limit (60 or 120) this car was reported for.")

    def _market_key(self, year):
        """How this car is looked up in the market prices in a given year."""
        self.ensure_one()
        # a certified car is a used car that we checked
        condition = "new" if self.condition == "new" else "used"
        return self.model_id.id, condition, year - self.model_year

    @api.depends("model_id", "model_year", "condition", "asking_price", "total_cost", "purchase_date", "state")
    def _compute_price_check(self):
        today = fields.Date.context_today(self)
        lines = {
            (line.benchmark_id.model_id.id, line.condition, line.age): line
            for line in self.env["sevens.market.price"].search(
                [("benchmark_id.model_id", "in", self.model_id.ids)])
        }
        for car in self:
            line = lines.get(car._market_key(today.year)) if car.state in UNSOLD else None
            market = line.price if line else 0.0
            asking = car.asking_price
            car.market_price = market
            car.market_ads = line.ads if line else 0
            car.market_estimated = bool(line and line.estimated)
            car.market_gap_pct = 100.0 * (asking / market - 1) if market and asking else 0.0
            car.price_big_gap = abs(car.market_gap_pct) > BIG_GAP
            if not market:
                car.suggested_price = 0.0
                car.price_advice = "none" if car.state in UNSOLD else False
                continue

            days = (today - car.purchase_date).days if car.purchase_date and car.state != "draft" else 0
            target = market
            if days > AGED_AFTER_DAYS:
                target *= 1 - (CLEARANCE if days > CLEARANCE_AFTER_DAYS else MARKDOWN)
            target = math.floor(target / ROUND_TO + 0.5) * ROUND_TO
            if days > AGED_AFTER_DAYS and asking:
                # it did not sell at this price, so a higher one makes no sense
                target = min(target, asking)
            below_cost = target < car.total_cost
            if below_cost:
                target = math.ceil(car.total_cost / ROUND_TO) * ROUND_TO
            car.suggested_price = target
            if below_cost:
                car.price_advice = "cost"
            elif asking and abs(asking / target - 1) <= FINE_WITHIN:
                car.price_advice = "fine"
            else:
                car.price_advice = "lower" if asking > target else "raise"

    def action_apply_suggested_price(self):
        if not self.env.user.has_group("sevens_auto.group_sevens_manager"):
            raise AccessError(_("Only showroom managers can apply a suggested price."))
        for car in self:
            if car.state not in ("draft", "in_stock"):
                raise UserError(_("The price of a reserved or sold car cannot be changed here."))
            if not car.suggested_price:
                raise UserError(_("There is no market price for %s.", car.display_name))
            car.asking_price = car.suggested_price
        return True

    def write(self, vals):
        res = super().write(vals)
        if vals.get("state", "in_stock") != "in_stock":
            # reserved, sold or returned: the question is closed, and starts again if it comes back
            open_reviews = self.filtered("price_review_level")
            if open_reviews:
                open_reviews.sudo().activity_unlink([REVIEW_ACTIVITY])
                super(SevensVehicle, open_reviews).write({"price_review_level": 0})
        elif "asking_price" in vals and self.env.user.has_group("sevens_auto.group_sevens_manager"):
            self.filtered("price_review_level").sudo().activity_feedback(
                [REVIEW_ACTIVITY], feedback=_("The asking price was changed."))
        return res

    # ------------------------------------------------------------------
    # Daily reminder
    # ------------------------------------------------------------------
    @api.model
    def _cron_price_review(self):
        """Ask the showroom manager to review a car once at 60 and once at 120 days."""
        today = fields.Date.context_today(self)
        cars = self.search([
            ("state", "=", "in_stock"), ("price_review_level", "<", CLEARANCE_AFTER_DAYS),
            ("purchase_date", "<", today - timedelta(days=AGED_AFTER_DAYS)),
        ])
        managers = self.env["res.users"].search(
            [("all_group_ids", "in", self.env.ref("sevens_auto.group_sevens_manager").ids)], order="id")
        done = 0
        for car in cars:
            days = (today - car.purchase_date).days
            level = CLEARANCE_AFTER_DAYS if days > CLEARANCE_AFTER_DAYS else AGED_AFTER_DAYS
            allowed = managers.filtered(lambda u: car.company_id in u.company_ids)
            # the showroom's own manager, or the first manager when none is set
            user = allowed & car.branch_id.manager_id or allowed[:1]
            if car.price_review_level >= level or not user:
                continue
            car.activity_unlink([REVIEW_ACTIVITY])
            car.with_context(mail_activity_quick_update=True).activity_schedule(
                REVIEW_ACTIVITY, today, user_id=user.id,
                summary=_("Review the price: %s days in stock", days), note=car._price_review_note())
            car.price_review_level = level
            done += 1
        return done

    def _price_review_note(self):
        self.ensure_one()

        def money(value):
            return "{:,.0f} {}".format(value, self.currency_id.symbol or "")

        rows = [(_("Our price"), money(self.asking_price)), (_("Our cost"), money(self.total_cost))]
        if self.market_price:
            rows += [
                (_("Market price"), "%s (%+.0f%%)" % (money(self.market_price), self.market_gap_pct)),
                (_("Lowest price without a loss") if self.price_advice == "cost" else _("Suggested price"),
                 money(self.suggested_price)),
            ]
        else:
            rows.append((_("Market price"), _("not enough ads, please check it yourself")))
        note = Markup("<ul>%s</ul>") % Markup("").join(Markup("<li>%s: <b>%s</b></li>") % r for r in rows)
        if self.price_big_gap:
            note += Markup("<p>%s</p>") % _("Big difference from the market: check the trim and mileage first.")
        return note
