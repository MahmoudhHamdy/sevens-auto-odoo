# -*- coding: utf-8 -*-
{
    "name": "Sevens Automotive Trading",
    "summary": "Vehicle inventory, deal management and sales analytics for automotive trading",
    "description": """
Sevens Automotive Trading
=========================

An Odoo application for a vehicle trading company, where every unit on the lot
is a unique chassis rather than a quantity of a product.

Functional scope
----------------

* Vehicle master data: VIN, make, model, year, trim and specification.
* Acquisition cost and reconditioning cost tracking per vehicle unit.
* Inventory lifecycle: draft, in stock, reserved, sold, returned.
* Deal management with discount, trade-in and payment method.
* Automatic margin, margin percentage, days-in-stock and days-to-sell.
* Multi-showroom structure with record-level access rules.
* Bilingual QWeb PDF sales contract.
* SQL-view analytics model exposed as pivot, graph and list for KPI reporting.
""",
    "author": "Mahmoud Hamdy",
    "website": "https://github.com/",
    "category": "Sales/Automotive",
    "version": "1.4.0",
    "license": "LGPL-3",
    "depends": ["base", "mail", "product"],
    "data": [
        "security/sevens_security.xml",
        "security/ir.access.csv",
        "data/ir_sequence_data.xml",
        "data/catalog_data.xml",
        "data/price_review_data.xml",
        "views/vehicle_views.xml",
        "views/price_review_views.xml",
        "views/deal_views.xml",
        "views/catalog_views.xml",
        "views/sales_report_views.xml",
        "views/market_benchmark_views.xml",
        "views/market_dashboard_views.xml",
        "report/deal_report.xml",
        "report/deal_report_templates.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "sevens_auto/static/src/market_dashboard/**/*",
        ],
    },
    "application": True,
    "installable": True,
}
