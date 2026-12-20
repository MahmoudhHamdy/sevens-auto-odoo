# -*- coding: utf-8 -*-
from odoo import api, fields, models


class SevensVehicleCost(models.Model):
    _name = "sevens.vehicle.cost"
    _description = "Vehicle Reconditioning Cost"
    _order = "date desc, id desc"

    vehicle_id = fields.Many2one("sevens.vehicle", required=True, ondelete="cascade", index=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    cost_type = fields.Selection(
        [
            ("transport", "Transport & Shipping"),
            ("inspection", "Inspection / Periodic Check"),
            ("mechanical", "Mechanical Repair"),
            ("bodywork", "Bodywork & Paint"),
            ("detailing", "Detailing & Polishing"),
            ("tyres", "Tyres"),
            ("registration", "Registration & Istimara"),
            ("insurance", "Insurance"),
            ("other", "Other"),
        ],
        required=True, default="mechanical",
    )
    description = fields.Char()
    vendor_id = fields.Many2one("res.partner", string="Vendor")
    amount = fields.Monetary(required=True)
    currency_id = fields.Many2one(related="vehicle_id.currency_id", readonly=True)
    company_id = fields.Many2one(related="vehicle_id.company_id", store=True, readonly=True)

    _amount_positive = models.Constraint(
        'CHECK(amount >= 0)',
        "A cost line cannot be negative.",
    )
