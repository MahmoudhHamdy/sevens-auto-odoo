# -*- coding: utf-8 -*-
from datetime import date

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

VIN_LENGTH = 17


class SevensVehicle(models.Model):
    """A single physical vehicle unit held for trading.

    One record == one chassis. This is deliberately NOT product.product:
    every unit is unique (VIN, mileage, condition, acquisition cost), so a
    quantity-based product model would lose the per-unit economics that the
    business reports on.
    """

    _name = "sevens.vehicle"
    _description = "Vehicle Unit"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "purchase_date desc, id desc"
    _rec_names_search = ("name", "vin", "plate_number")

    name = fields.Char(
        string="Reference", required=True, copy=False, readonly=True,
        default=lambda self: _("New"), index=True,
    )
    vin = fields.Char(string="VIN / Chassis", required=True, tracking=True, index=True)
    plate_number = fields.Char(string="Plate Number", tracking=True)

    # --- specification -------------------------------------------------
    make_id = fields.Many2one("sevens.vehicle.make", required=True, tracking=True, index=True)
    model_id = fields.Many2one(
        "sevens.vehicle.model", required=True, tracking=True, index=True,
        domain="[('make_id', '=', make_id)]",
    )
    segment = fields.Selection(related="model_id.segment", store=True, readonly=True)
    model_year = fields.Integer(string="Model Year", required=True, tracking=True)
    trim = fields.Char(string="Trim / Grade")
    exterior_color = fields.Char()
    mileage_km = fields.Integer(string="Mileage (km)", default=0)
    transmission = fields.Selection(
        [("automatic", "Automatic"), ("manual", "Manual"), ("cvt", "CVT")],
        default="automatic", required=True,
    )
    fuel_type = fields.Selection(
        [("petrol", "Petrol"), ("diesel", "Diesel"), ("hybrid", "Hybrid"), ("electric", "Electric")],
        default="petrol", required=True,
    )
    condition = fields.Selection(
        [("new", "New"), ("certified", "Certified Pre-Owned"), ("used", "Used")],
        default="used", required=True, tracking=True,
    )
    origin = fields.Selection(
        [("gcc", "GCC Specs"), ("us", "US Specs"), ("other", "Other")],
        default="gcc", string="Specification",
    )

    # --- commercial ----------------------------------------------------
    branch_id = fields.Many2one("sevens.branch", string="Showroom", required=True, tracking=True, index=True)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one("res.currency", related="company_id.currency_id", readonly=True)

    supplier_id = fields.Many2one("res.partner", string="Acquired From", domain=[("is_company", "=", True)])
    acquisition_channel = fields.Selection(
        [("auction", "Auction"), ("trade_in", "Trade-in"), ("dealer", "Dealer"), ("individual", "Individual"),
         ("fleet", "Fleet / Corporate")],
        default="dealer", required=True, tracking=True,
    )
    purchase_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True, index=True)
    purchase_cost = fields.Monetary(required=True, tracking=True)
    cost_line_ids = fields.One2many("sevens.vehicle.cost", "vehicle_id", string="Reconditioning Costs")
    reconditioning_cost = fields.Monetary(compute="_compute_costs", store=True)
    total_cost = fields.Monetary(compute="_compute_costs", store=True,
                                 help="Acquisition cost plus all reconditioning cost lines.")
    asking_price = fields.Monetary(tracking=True)

    # --- lifecycle -----------------------------------------------------
    state = fields.Selection(
        [("draft", "Draft"), ("in_stock", "In Stock"), ("reserved", "Reserved"),
         ("sold", "Sold"), ("returned", "Returned")],
        default="draft", required=True, tracking=True, index=True, group_expand="_group_expand_state",
    )
    listed_date = fields.Date(string="Listed On", tracking=True)
    sale_date = fields.Date(readonly=True, tracking=True, index=True)
    sale_price = fields.Monetary(readonly=True, tracking=True)
    customer_id = fields.Many2one("res.partner", readonly=True)
    salesperson_id = fields.Many2one("res.users", readonly=True, index=True)
    deal_ids = fields.One2many("sevens.deal", "vehicle_id", string="Deals")

    # --- analytics -------------------------------------------------------
    gross_margin = fields.Monetary(compute="_compute_margin", store=True)
    margin_pct = fields.Float(string="Margin %", compute="_compute_margin", store=True, digits=(16, 2))
    days_to_sell = fields.Integer(compute="_compute_days", store=True,
                                  help="Calendar days between acquisition and sale. Set only once sold.")
    days_in_stock = fields.Integer(compute="_compute_days_in_stock",
                                   help="Live ageing for units not yet sold.")
    ageing_bucket = fields.Selection(
        [("a", "0-30 days"), ("b", "31-60 days"), ("c", "61-90 days"), ("d", "90+ days")],
        compute="_compute_days_in_stock", string="Ageing",
    )
    active = fields.Boolean(default=True)

    _vin_uniq = models.Constraint(
        'unique(vin)',
        "A vehicle with this VIN already exists in the system.",
    )
    _purchase_cost_positive = models.Constraint(
        'CHECK(purchase_cost >= 0)',
        "Purchase cost cannot be negative.",
    )

    # ------------------------------------------------------------------
    # Compute
    # ------------------------------------------------------------------
    @api.depends("purchase_cost", "cost_line_ids.amount")
    def _compute_costs(self):
        for vehicle in self:
            recon = sum(vehicle.cost_line_ids.mapped("amount"))
            vehicle.reconditioning_cost = recon
            vehicle.total_cost = vehicle.purchase_cost + recon

    @api.depends("sale_price", "total_cost", "state")
    def _compute_margin(self):
        for vehicle in self:
            if vehicle.state == "sold" and vehicle.sale_price:
                vehicle.gross_margin = vehicle.sale_price - vehicle.total_cost
                vehicle.margin_pct = (vehicle.gross_margin / vehicle.sale_price) * 100.0
            else:
                vehicle.gross_margin = 0.0
                vehicle.margin_pct = 0.0

    @api.depends("purchase_date", "sale_date", "state")
    def _compute_days(self):
        for vehicle in self:
            if vehicle.state == "sold" and vehicle.sale_date and vehicle.purchase_date:
                vehicle.days_to_sell = (vehicle.sale_date - vehicle.purchase_date).days
            else:
                vehicle.days_to_sell = 0

    def _compute_days_in_stock(self):
        today = fields.Date.context_today(self)
        for vehicle in self:
            if vehicle.state in ("in_stock", "reserved") and vehicle.purchase_date:
                days = (today - vehicle.purchase_date).days
            else:
                days = 0
            vehicle.days_in_stock = days
            if not days:
                vehicle.ageing_bucket = False
            elif days <= 30:
                vehicle.ageing_bucket = "a"
            elif days <= 60:
                vehicle.ageing_bucket = "b"
            elif days <= 90:
                vehicle.ageing_bucket = "c"
            else:
                vehicle.ageing_bucket = "d"

    @api.model
    def _group_expand_state(self, states, domain):
        return [key for key, _label in self._fields["state"].selection]

    def _compute_display_name(self):
        for vehicle in self:
            parts = [
                str(vehicle.model_year or ""),
                vehicle.make_id.name or "",
                vehicle.model_id.name or "",
            ]
            label = " ".join(p for p in parts if p)
            vehicle.display_name = "[%s] %s" % (vehicle.name, label) if label else vehicle.name

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains("vin")
    def _check_vin(self):
        for vehicle in self:
            vin = (vehicle.vin or "").strip()
            if len(vin) != VIN_LENGTH:
                raise ValidationError(_("VIN must be exactly %s characters. Got %s.") % (VIN_LENGTH, len(vin)))
            if any(ch in vin.upper() for ch in ("I", "O", "Q")):
                raise ValidationError(_("A VIN never contains the letters I, O or Q."))

    @api.constrains("model_year")
    def _check_model_year(self):
        max_year = date.today().year + 2
        for vehicle in self:
            if not (1980 <= vehicle.model_year <= max_year):
                raise ValidationError(_("Model year must be between 1980 and %s.") % max_year)

    @api.constrains("make_id", "model_id")
    def _check_model_belongs_to_make(self):
        for vehicle in self:
            if vehicle.model_id.make_id != vehicle.make_id:
                raise ValidationError(_("%s is not a model of %s.")
                                      % (vehicle.model_id.name, vehicle.make_id.name))

    @api.constrains("asking_price", "total_cost", "state")
    def _check_asking_price(self):
        for vehicle in self:
            if vehicle.state in ("in_stock", "reserved") and vehicle.asking_price <= 0:
                raise ValidationError(_("A vehicle offered for sale needs an asking price."))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("sevens.vehicle") or _("New")
            if vals.get("vin"):
                vals["vin"] = vals["vin"].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("vin"):
            vals["vin"] = vals["vin"].strip().upper()
        return super().write(vals)

    @api.onchange("make_id")
    def _onchange_make_id(self):
        if self.model_id.make_id != self.make_id:
            self.model_id = False

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_list_for_sale(self):
        for vehicle in self:
            if vehicle.state != "draft":
                raise UserError(_("Only a draft vehicle can be listed."))
            vehicle.write({"state": "in_stock", "listed_date": fields.Date.context_today(vehicle)})
        return True

    def action_reserve(self):
        self.filtered(lambda v: v.state == "in_stock").write({"state": "reserved"})
        return True

    def action_back_to_stock(self):
        self.filtered(lambda v: v.state == "reserved").write({"state": "in_stock"})
        return True

    def action_return(self):
        for vehicle in self:
            if vehicle.state != "sold":
                raise UserError(_("Only a sold vehicle can be returned."))
            vehicle.write({
                "state": "returned",
                "sale_date": False,
                "sale_price": 0.0,
                "customer_id": False,
            })
        return True

    def action_view_deals(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Deals"),
            "res_model": "sevens.deal",
            "view_mode": "list,form",
            "domain": [("vehicle_id", "=", self.id)],
            "context": {"default_vehicle_id": self.id},
        }
