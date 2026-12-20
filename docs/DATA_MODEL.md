# Data model

```
sevens.vehicle.make  1──*  sevens.vehicle.model
         │                        │
         └──────────┬─────────────┘
                    *
             sevens.vehicle  *──1  sevens.branch
                 │     │
                 │     └──1 res.partner (supplier)
                 │
                 1
                 *
        sevens.vehicle.cost

             sevens.vehicle  1──*  sevens.deal  *──1  res.partner (customer)
                                        │
                                        └──1  res.users (salesperson)

             sevens.sales.report   (SQL view over sevens_deal ⋈ sevens_vehicle)
```

## sevens.vehicle

One physical chassis. Deliberately not `product.product`: every unit is unique in
VIN, mileage, condition and acquisition cost, and a quantity-based product would
lose the per-unit economics the business reports on.

| Field | Type | Note |
|---|---|---|
| `name` | Char | `VEH/<year>/00001`, from an `ir.sequence` |
| `vin` | Char | unique; 17 characters, no I/O/Q (Python constraint) |
| `make_id`, `model_id` | Many2one | model must belong to the make (constraint) |
| `purchase_cost` | Monetary | acquisition cost |
| `cost_line_ids` | One2many | reconditioning lines |
| `reconditioning_cost` | Monetary | computed, stored — sum of the lines |
| `total_cost` | Monetary | computed, stored — purchase + reconditioning |
| `asking_price` | Monetary | required once the unit is in stock (constraint) |
| `state` | Selection | draft → in_stock → reserved → sold / returned |
| `gross_margin`, `margin_pct` | computed, stored | set only when sold |
| `days_to_sell` | Integer, stored | sale date − purchase date |
| `days_in_stock`, `ageing_bucket` | computed, not stored | live ageing for unsold units |

`days_to_sell` is stored because it is historical and groupable; `days_in_stock`
is not stored because it changes every day and storing it would need a nightly
recompute for no benefit.

## sevens.deal

One sales attempt, won or lost. Kept separate from the vehicle so a lost deal
still leaves an auditable trail and conversion stays measurable.

| Field | Note |
|---|---|
| `sale_price` | computed from asking − discount, stored, user-overridable |
| `unit_cost` | related to the vehicle's total cost, stored for reporting |
| `state` | draft → confirmed → delivered, or cancelled |
| `lost_reason` | **required** when cancelled |

Workflow effects on the vehicle: creating a quotation reserves the unit,
delivering sells it and stamps the sale fields, cancelling returns it to stock.

## sevens.sales.report

A PostgreSQL view, one row per deal, joined to the vehicle and company. Measures
are zeroed for non-delivered deals so that revenue and margin stay correct while
`units` still counts the full funnel — which is what makes win-rate analysis
possible in the same pivot.

## Security

| Group | Vehicles | Deals | Reporting |
|---|---|---|---|
| Sales Agent | read / write / create | own records only | own records only |
| Showroom Manager | full | all | all |

Plus global multi-company rules on `sevens.vehicle` and `sevens.deal`.
