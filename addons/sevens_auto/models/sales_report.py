# -*- coding: utf-8 -*-
"""Read-only analytical model.

Implemented as a PostgreSQL view rather than a stored Odoo model so that the
reporting layer never drifts from the transactional data and costs nothing to
maintain. Exposed to the user through pivot / graph / list views, and queried
directly by Power BI through the same view.
"""
import odoo.release
from odoo import api, fields, models, tools

# Odoo 18 renamed the numeric aggregation keyword from ``group_operator`` to
# ``aggregator``. Resolving it at import time keeps this module installable on
# 17.0 as well as 18.0/19.0 without a separate branch.
_AGG = "aggregator" if odoo.release.version_info[0] >= 18 else "group_operator"


class SevensSalesReport(models.Model):
    _name = "sevens.sales.report"
    _description = "Vehicle Sales Analysis"
    _auto = False
    _rec_name = "deal_reference"
    _order = "deal_date desc"

    deal_reference = fields.Char(readonly=True)
    deal_date = fields.Date(readonly=True)
    vehicle_id = fields.Many2one("sevens.vehicle", readonly=True)
    branch_id = fields.Many2one("sevens.branch", readonly=True)
    make_id = fields.Many2one("sevens.vehicle.make", readonly=True)
    model_id = fields.Many2one("sevens.vehicle.model", readonly=True)
    salesperson_id = fields.Many2one("res.users", readonly=True)
    customer_id = fields.Many2one("res.partner", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)

    segment = fields.Selection(
        [("sedan", "Sedan"), ("suv", "SUV"), ("pickup", "Pickup"),
         ("hatchback", "Hatchback"), ("van", "Van"), ("sports", "Sports")],
        readonly=True,
    )
    condition = fields.Selection(
        [("new", "New"), ("certified", "Certified Pre-Owned"), ("used", "Used")], readonly=True)
    payment_method = fields.Selection(
        [("cash", "Cash"), ("bank_finance", "Bank Finance"),
         ("installments", "In-house Installments"), ("corporate", "Corporate / Fleet")], readonly=True)
    acquisition_channel = fields.Selection(
        [("auction", "Auction"), ("trade_in", "Trade-in"), ("dealer", "Dealer"),
         ("individual", "Individual"), ("fleet", "Fleet / Corporate")], readonly=True)
    state = fields.Selection(
        [("draft", "Quotation"), ("confirmed", "Confirmed"),
         ("delivered", "Delivered"), ("cancelled", "Cancelled")], readonly=True)
    lost_reason = fields.Selection(
        [("price", "Price"), ("financing", "Financing Rejected"), ("competitor", "Bought Elsewhere"),
         ("spec", "Specification Mismatch"), ("no_response", "No Response"), ("other", "Other")],
        readonly=True)

    model_year = fields.Integer(readonly=True)
    units = fields.Integer(readonly=True, **{_AGG: "sum"})
    units_delivered = fields.Integer(readonly=True, **{_AGG: "sum"})
    revenue = fields.Monetary(readonly=True)
    unit_cost = fields.Monetary(readonly=True)
    gross_margin = fields.Monetary(readonly=True)
    margin_pct = fields.Float(string="Margin %", readonly=True, digits=(16, 2), **{_AGG: "avg"})
    discount_amount = fields.Monetary(readonly=True)
    days_to_sell = fields.Integer(readonly=True, **{_AGG: "avg"})

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    d.id                                        AS id,
                    d.name                                      AS deal_reference,
                    d.deal_date                                 AS deal_date,
                    d.vehicle_id                                AS vehicle_id,
                    v.branch_id                                 AS branch_id,
                    v.make_id                                   AS make_id,
                    v.model_id                                  AS model_id,
                    v.model_year                                AS model_year,
                    v.segment                                   AS segment,
                    v.condition                                 AS condition,
                    v.acquisition_channel                       AS acquisition_channel,
                    d.salesperson_id                            AS salesperson_id,
                    d.customer_id                               AS customer_id,
                    d.company_id                                AS company_id,
                    c.currency_id                               AS currency_id,
                    d.payment_method                            AS payment_method,
                    d.state                                     AS state,
                    d.lost_reason                               AS lost_reason,
                    1                                           AS units,
                    CASE WHEN d.state = 'delivered' THEN 1 ELSE 0 END          AS units_delivered,
                    CASE WHEN d.state = 'delivered' THEN d.sale_price ELSE 0 END   AS revenue,
                    CASE WHEN d.state = 'delivered' THEN d.unit_cost ELSE 0 END    AS unit_cost,
                    CASE WHEN d.state = 'delivered' THEN d.gross_margin ELSE 0 END AS gross_margin,
                    CASE WHEN d.state = 'delivered' THEN d.margin_pct ELSE 0 END   AS margin_pct,
                    COALESCE(d.discount_amount, 0)              AS discount_amount,
                    CASE
                        WHEN d.state = 'delivered' AND v.purchase_date IS NOT NULL
                        THEN (d.deal_date - v.purchase_date)
                        ELSE NULL
                    END                                         AS days_to_sell
                FROM sevens_deal d
                JOIN sevens_vehicle v ON v.id = d.vehicle_id
                JOIN res_company  c ON c.id = d.company_id
            )
        """ % (self._table,))
