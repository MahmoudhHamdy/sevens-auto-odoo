# -*- coding: utf-8 -*-
from odoo import fields, models


class SevensVehicleMake(models.Model):
    _name = "sevens.vehicle.make"
    _description = "Vehicle Make"
    _order = "name"

    name = fields.Char(string="Make", required=True, index=True)
    name_ar = fields.Char(string="Make (Arabic)")
    country_of_origin = fields.Char()
    active = fields.Boolean(default=True)
    model_ids = fields.One2many("sevens.vehicle.model", "make_id", string="Models")
    model_count = fields.Integer(compute="_compute_model_count")

    _make_name_uniq = models.Constraint(
        'unique(name)',
        "This make already exists.",
    )

    def _compute_model_count(self):
        for make in self:
            make.model_count = len(make.model_ids)


class SevensVehicleModel(models.Model):
    _name = "sevens.vehicle.model"
    _description = "Vehicle Model"
    _order = "make_id, name"
    _rec_names_search = ("name", "make_id.name")

    name = fields.Char(string="Model", required=True, index=True)
    name_ar = fields.Char(string="Model (Arabic)")
    make_id = fields.Many2one("sevens.vehicle.make", required=True, ondelete="cascade", index=True)
    segment = fields.Selection(
        [
            ("sedan", "Sedan"),
            ("suv", "SUV"),
            ("pickup", "Pickup"),
            ("hatchback", "Hatchback"),
            ("van", "Van"),
            ("sports", "Sports"),
        ],
        default="sedan",
        required=True,
    )
    active = fields.Boolean(default=True)

    _model_uniq = models.Constraint(
        'unique(make_id, name)',
        "This model already exists for that make.",
    )

    def _compute_display_name(self):
        for rec in self:
            rec.display_name = "%s %s" % (rec.make_id.name or "", rec.name or "")


class SevensBranch(models.Model):
    _name = "sevens.branch"
    _description = "Showroom / Branch"
    _order = "name"

    name = fields.Char(required=True)
    name_ar = fields.Char(string="Branch (Arabic)")
    code = fields.Char(required=True)
    city = fields.Char()
    manager_id = fields.Many2one("res.users", string="Branch Manager")
    active = fields.Boolean(default=True)

    _branch_code_uniq = models.Constraint(
        'unique(code)',
        "Branch code must be unique.",
    )
