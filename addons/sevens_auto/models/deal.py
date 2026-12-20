# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class SevensDeal(models.Model):
    """A sales transaction for one vehicle unit.

    Kept separate from the vehicle so that a cancelled or lost deal still
    leaves an auditable trail, and so that conversion rate per salesperson
    can be measured.
    """

    _name = "sevens.deal"
    _description = "Vehicle Sales Deal"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "deal_date desc, id desc"

    name = fields.Char(required=True, copy=False, readonly=True, default=lambda self: _("New"), index=True)
    vehicle_id = fields.Many2one(
        "sevens.vehicle", required=True, tracking=True, index=True,
        domain="[('state', 'in', ('in_stock', 'reserved'))]",
    )
    branch_id = fields.Many2one(related="vehicle_id.branch_id", store=True, readonly=True, index=True)
    customer_id = fields.Many2one("res.partner", required=True, tracking=True, index=True)
    salesperson_id = fields.Many2one(
        "res.users", required=True, tracking=True, index=True,
        default=lambda self: self.env.user,
    )
    deal_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True, index=True)

    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)

    list_price = fields.Monetary(string="Asking Price", related="vehicle_id.asking_price", readonly=True)
    discount_amount = fields.Monetary(tracking=True)
    sale_price = fields.Monetary(compute="_compute_sale_price", store=True, readonly=False, tracking=True)

    payment_method = fields.Selection(
        [("cash", "Cash"), ("bank_finance", "Bank Finance"), ("installments", "In-house Installments"),
         ("corporate", "Corporate / Fleet")],
        default="cash", required=True, tracking=True,
    )
    has_trade_in = fields.Boolean(string="Trade-in")
    trade_in_vehicle_id = fields.Many2one("sevens.vehicle", string="Trade-in Unit",
                                          domain="[('state', '=', 'draft')]")
    trade_in_value = fields.Monetary()

    unit_cost = fields.Monetary(related="vehicle_id.total_cost", store=True, readonly=True)
    gross_margin = fields.Monetary(compute="_compute_margin", store=True)
    margin_pct = fields.Float(string="Margin %", compute="_compute_margin", store=True, digits=(16, 2))

    state = fields.Selection(
        [("draft", "Quotation"), ("confirmed", "Confirmed"), ("delivered", "Delivered"),
         ("cancelled", "Cancelled")],
        default="draft", required=True, tracking=True, index=True, group_expand="_group_expand_state",
    )
    lost_reason = fields.Selection(
        [("price", "Price"), ("financing", "Financing Rejected"), ("competitor", "Bought Elsewhere"),
         ("spec", "Specification Mismatch"), ("no_response", "No Response"), ("other", "Other")],
        tracking=True,
    )
    note = fields.Text()

    _deal_name_uniq = models.Constraint(
        'unique(name)',
        "Deal reference must be unique.",
    )
    _sale_price_positive = models.Constraint(
        'CHECK(sale_price >= 0)',
        "Sale price cannot be negative.",
    )

    @api.depends("list_price", "discount_amount")
    def _compute_sale_price(self):
        for deal in self:
            deal.sale_price = max((deal.list_price or 0.0) - (deal.discount_amount or 0.0), 0.0)

    @api.depends("sale_price", "unit_cost")
    def _compute_margin(self):
        for deal in self:
            deal.gross_margin = (deal.sale_price or 0.0) - (deal.unit_cost or 0.0)
            deal.margin_pct = (deal.gross_margin / deal.sale_price * 100.0) if deal.sale_price else 0.0

    @api.constrains("discount_amount", "list_price")
    def _check_discount(self):
        for deal in self:
            if deal.discount_amount < 0:
                raise ValidationError(_("Discount cannot be negative."))
            if deal.list_price and deal.discount_amount > deal.list_price:
                raise ValidationError(_("Discount cannot exceed the asking price."))

    @api.constrains("state", "lost_reason")
    def _check_lost_reason(self):
        for deal in self:
            if deal.state == "cancelled" and not deal.lost_reason:
                raise ValidationError(_("A cancelled deal must carry a lost reason, "
                                        "otherwise the loss analysis is meaningless."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("sevens.deal") or _("New")
        deals = super().create(vals_list)
        deals.filtered(lambda d: d.state == "draft").mapped("vehicle_id").action_reserve()
        return deals

    @api.onchange("has_trade_in")
    def _onchange_has_trade_in(self):
        if not self.has_trade_in:
            self.trade_in_vehicle_id = False
            self.trade_in_value = 0.0

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_confirm(self):
        for deal in self:
            if deal.state != "draft":
                raise UserError(_("Only a quotation can be confirmed."))
            if deal.vehicle_id.state == "sold":
                raise UserError(_("Vehicle %s has already been sold.") % deal.vehicle_id.name)
            deal.state = "confirmed"
            deal.vehicle_id.write({"state": "reserved"})
        return True

    def action_deliver(self):
        for deal in self:
            if deal.state != "confirmed":
                raise UserError(_("Only a confirmed deal can be delivered."))
            deal.state = "delivered"
            deal.vehicle_id.write({
                "state": "sold",
                "sale_date": deal.deal_date,
                "sale_price": deal.sale_price,
                "customer_id": deal.customer_id.id,
                "salesperson_id": deal.salesperson_id.id,
            })
            if deal.trade_in_vehicle_id:
                deal.trade_in_vehicle_id.write({
                    "acquisition_channel": "trade_in",
                    "purchase_cost": deal.trade_in_value,
                })
        return True

    def action_cancel(self):
        for deal in self:
            if deal.state == "delivered":
                raise UserError(_("A delivered deal cannot be cancelled; register a return instead."))
            deal.state = "cancelled"
            if deal.vehicle_id.state == "reserved":
                deal.vehicle_id.action_back_to_stock()
        return True

    def action_draft(self):
        self.write({"state": "draft", "lost_reason": False})
        return True

    @api.model
    def _group_expand_state(self, states, domain):
        return [key for key, _label in self._fields["state"].selection]
