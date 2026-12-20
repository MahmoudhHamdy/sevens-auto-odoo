# -*- coding: utf-8 -*-
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError

from .market_benchmark import AGED_AFTER_DAYS

MIN_PRICED = 5            # sold units needed before a model's price gap is shown
MIN_SOLD = 5              # sold units needed before we advise buying more
PRICE_GAP = 5.0           # % away from market that counts as a real gap
SLOWER = 1.1              # at least 10% more days before we call a group slower


class SevensMarketDashboard(models.AbstractModel):
    """Our sales and stock against the Saudi market benchmark.

    Only models that have a benchmark are compared; the coverage is returned so
    the page can say so. A car is priced against ads of the same model, age and
    condition (new or used). Value loss is an estimate: the model's yearly fall
    in price, spread evenly over the days we hold a car.
    """

    _name = "sevens.market.dashboard"
    _description = "Business vs Market Dashboard"

    @api.model
    def get_data(self, period="all", branch_id=False):
        if not self.env.user.has_group("sevens_auto.group_sevens_manager"):
            raise AccessError(_("Only showroom managers can open this dashboard."))
        today = fields.Date.context_today(self)
        Vehicle = self.env["sevens.vehicle"]
        base = [("company_id", "in", self.env.companies.ids)]
        if branch_id:
            base.append(("branch_id", "=", int(branch_id)))
        sold_domain = base + [("state", "=", "sold")]
        if period == "12m":
            sold_domain.append(("sale_date", ">", today - relativedelta(months=12)))
        elif period == "year":
            sold_domain.append(("sale_date", ">=", today.replace(month=1, day=1)))
        stock_domain = base + [("state", "in", ("in_stock", "reserved"))]

        benchmarks = {b.model_id.id: b for b in self.env["sevens.market.benchmark"].search([])}
        covered = [("model_id", "in", list(benchmarks))]
        sold = Vehicle.search(sold_domain + covered)
        stock = Vehicle.search(stock_domain + covered)

        rows = self._model_rows(benchmarks, sold, stock, today)
        cars = self._stock_rows(benchmarks, stock, today)
        kpis = self._kpis(benchmarks, rows, sold, cars)
        self._set_advice(rows, kpis)
        currency = self.env.company.currency_id
        return {
            "currency": currency.symbol or currency.name,
            "branches": self.env["sevens.branch"].search_read([], ["name"]),
            "coverage": {
                "sold": len(sold), "sold_all": Vehicle.search_count(sold_domain),
                "stock": len(stock), "stock_all": Vehicle.search_count(stock_domain),
            },
            "aged_after": AGED_AFTER_DAYS,
            "min_priced": MIN_PRICED,
            "kpis": kpis,
            "models": rows,
            "cars": cars,
            "insights": self._insights(rows, kpis, cars),
        }

    # ------------------------------------------------------------------
    @api.model
    def _market_prices(self, benchmarks):
        """{(model id, condition, age): market price}"""
        return {(model_id, line.condition, line.age): line.price
                for model_id, b in benchmarks.items() for line in b.price_ids}

    @api.model
    def _price_key(self, vehicle, year):
        # a certified car is a used car that we checked
        condition = "new" if vehicle.condition == "new" else "used"
        return vehicle.model_id.id, condition, year - vehicle.model_year

    @api.model
    def _model_rows(self, benchmarks, sold, stock, today):
        sold_by, stock_by = defaultdict(list), defaultdict(list)
        for v in sold:
            sold_by[v.model_id.id].append(v)
        for v in stock:
            stock_by[v.model_id.id].append(v)
        prices = self._market_prices(benchmarks)
        rows = []
        for model_id, b in benchmarks.items():
            units, held = sold_by[model_id], stock_by[model_id]
            if not units and not held:
                continue
            ours = market = 0.0
            priced = 0
            for v in units:
                ref = prices.get(self._price_key(v, v.sale_date.year))
                if ref:
                    ours, market, priced = ours + v.sale_price, market + ref, priced + 1
            n = len(units)
            days = sum(v.days_to_sell for v in units) / n if n else 0.0
            rows.append({
                "id": model_id,
                "name": b.model_id.display_name,
                "band": b.value_band,
                "kept": b.kept_5y or False,
                "sold": n,
                "days": round(days, 1),
                "margin": round(sum(v.margin_pct for v in units) / n, 2) if n else 0.0,
                "loss": round(b.yearly_loss * days / 365.0, 2),
                "usual_loss": b.loss_is_average,
                "priced": priced,
                "ours": ours,
                "market": market,
                "gap": round(100 * (ours / market - 1), 1) if market else False,
                "stock": len(held),
                "aged": sum((today - v.purchase_date).days > AGED_AFTER_DAYS for v in held),
                "advice": False,
            })
        return sorted(rows, key=lambda r: (-r["kept"], r["name"]))

    @api.model
    def _stock_rows(self, benchmarks, stock, today):
        prices = self._market_prices(benchmarks)
        cars = []
        for v in stock:
            b = benchmarks[v.model_id.id]
            days = (today - v.purchase_date).days
            yearly = v.total_cost * b.yearly_loss / 100.0
            ref = prices.get(self._price_key(v, today.year))
            cars.append({
                "id": v.id,
                "ref": v.name,
                "name": "%s %s" % (v.model_year, v.model_id.display_name),
                "branch": v.branch_id.name,
                "segment": v.segment,
                "band": b.value_band,
                "days": days,
                "cost": v.total_cost,
                "asking": v.asking_price,
                "gap": round(100 * (v.asking_price / ref - 1), 1) if ref and v.asking_price else False,
                "lost": round(yearly * days / 365.0),
                "monthly": round(yearly / 12.0),
                "aged": days > AGED_AFTER_DAYS,
            })
        return sorted(cars, key=lambda c: (-c["monthly"], c["id"]))

    @api.model
    def _kpis(self, benchmarks, rows, sold, cars):
        def avg(values):
            values = list(values)
            return sum(values) / len(values) if values else False

        market = sum(r["market"] for r in rows)
        low = [v for v in sold if benchmarks[v.model_id.id].value_band == "low"]
        rest = [v for v in sold if benchmarks[v.model_id.id].value_band in ("medium", "high")]
        aged = [c for c in cars if c["aged"]]
        return {
            "gap": round(100 * (sum(r["ours"] for r in rows) / market - 1), 1) if market else False,
            "priced": sum(r["priced"] for r in rows),
            "days": avg(v.days_to_sell for v in sold),
            "days_low": avg(v.days_to_sell for v in low),
            "days_rest": avg(v.days_to_sell for v in rest),
            "sold_low": len(low),
            "margin": avg(v.margin_pct for v in sold),
            "loss": avg(benchmarks[v.model_id.id].yearly_loss * v.days_to_sell / 365.0
                        for v in sold),
            "aged": len(aged),
            "stock": len(cars),
            "aged_cost": sum(c["cost"] for c in aged),
            "aged_monthly": sum(c["monthly"] for c in aged),
        }

    @api.model
    def _set_advice(self, rows, kpis):
        """One action per model. The first rule that fits wins."""
        for r in rows:
            underpriced = r["priced"] >= MIN_PRICED and r["gap"] <= -PRICE_GAP
            if r["band"] == "low" and r["aged"]:
                r["advice"] = "sell_first"
            elif r["band"] == "high" and underpriced:
                r["advice"] = "raise_price"
            elif r["band"] == "high" and r["sold"] >= MIN_SOLD and r["days"] <= kpis["days"]:
                r["advice"] = "buy_more"
            elif r["band"] == "low":
                r["advice"] = "keep_few"

    @api.model
    def _insights(self, rows, kpis, cars):
        def names(items):
            return ", ".join(r["name"] for r in items[:3])

        out = []
        cheap = sorted((r for r in rows if r["advice"] == "raise_price"), key=lambda r: r["gap"])
        if cheap:
            out.append({
                "kind": "price", "title": _("Some strong cars are priced too low"),
                "figure": "%.0f%%" % cheap[0]["gap"], "caption": cheap[0]["name"],
                "text": _("These hold their value well, but we sell them below the market price: %s.",
                          ", ".join("%s (%.0f%%)" % (r["name"], r["gap"]) for r in cheap[:3])),
                "action": _("Review these prices before the next sale."),
            })
        if (kpis["sold_low"] >= MIN_SOLD and kpis["days_rest"]
                and kpis["days_low"] >= SLOWER * kpis["days_rest"]):
            out.append({
                "kind": "speed", "title": _("The riskiest cars sell slowest"),
                "figure": _("+%.0f days", round(kpis["days_low"]) - round(kpis["days_rest"])),
                "caption": _("slower than the others"),
                "text": _("Cars that lose value fast take %(low).0f days to sell. Others take %(rest).0f.",
                          low=kpis["days_low"], rest=kpis["days_rest"]),
                "action": _("Discount these models earlier than the others."),
            })
        aged = [c for c in cars if c["aged"]]
        if aged:
            # the costliest old car that is also asked above the market, if any
            over = next((c for c in aged if c["gap"] is not False and c["gap"] >= PRICE_GAP), None)
            first = over or aged[0]
            out.append({
                "kind": "stock", "title": _("Old stock costs money every month"),
                "figure": "-{:,.0f} {}".format(kpis["aged_monthly"], self.env.company.currency_id.symbol or ""),
                "caption": _("every month (estimate)"),
                "text": _("Cars in stock for over %(days)s days: %(n)s. The market takes about "
                          "%(cost)s %(cur)s of their value each month.", n=len(aged), days=AGED_AFTER_DAYS,
                          cost="{:,.0f}".format(kpis["aged_monthly"]),
                          cur=self.env.company.currency_id.symbol or ""),
                "action": (
                    _("Start with the %(car)s (%(ref)s). We ask %(gap).0f%% more than the market.",
                      car=first["name"], ref=first["ref"], gap=first["gap"]) if over else
                    _("Start with the %(car)s (%(ref)s).", car=first["name"], ref=first["ref"])),
            })
        good = sorted((r for r in rows if r["band"] == "high" and r["sold"] >= MIN_SOLD
                       and r["days"] <= kpis["days"]), key=lambda r: r["days"])
        if good:
            out.append({
                "kind": "buy", "title": _("Safe models to buy more of"),
                "figure": _("%.0f days", good[0]["days"]), "caption": _("to sell a %s", good[0]["name"]),
                "text": _("These hold their value and sell faster than our average of %(days).0f days: "
                          "%(names)s.", names=names(good), days=kpis["days"]),
                "action": _("Put them first on the buying list."),
            })
        return out
