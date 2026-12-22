# Sevens Automotive Trading — Odoo ERP Case Study

An end-to-end Odoo project for a vehicle trading company in Al Madinah: a custom
Odoo application, a market-realistic dataset, a SQL analytics layer, and the
business findings that come out of it.

Built by **Mahmoud Hamdy** — Data Analyst / Odoo.

---

## Why this project exists

A car dealership is a capital business disguised as a sales business. Every unit
on the lot is cash that is not working, and the margin on that unit decays the
longer it sits. Off-the-shelf Odoo Sales models a *quantity of a product*; a
dealership sells *one specific chassis*, each with its own acquisition cost,
reconditioning bill and ageing clock. That mismatch is the reason this module
exists.

The project answers four questions the business actually has:

1. Which models earn money **per riyal of capital tied up**, not just per unit?
2. What does ageing stock cost us, and when should we cut the price?
3. Which acquisition channel buys the cheapest metal?
4. Where are deals lost, and is it price or financing?

---

## What is in the repository

```
addons/sevens_auto/     the Odoo application (Python + XML)
data_generation/        reproducible dataset generator
scripts/                XML-RPC loader that drives the real workflow
sql/                    the analytical layer (10 KPI queries)
market_data/            cleans two open Saudi car datasets into a market benchmark
docs/                   case study (Arabic), install guide, data model
```

---

## The Odoo application

**Models**

| Model | Purpose |
|---|---|
| `sevens.vehicle` | one physical chassis: VIN, specification, acquisition cost, lifecycle, margin |
| `sevens.vehicle.cost` | reconditioning cost lines (mechanical, bodywork, tyres, registration …) |
| `sevens.deal` | one sales attempt — won **or lost** — with discount, payment method and trade-in |
| `sevens.vehicle.make` / `.model` | catalogue, 15 makes and 70 models of the Saudi market |
| `sevens.branch` | showroom structure |
| `sevens.sales.report` | read-only PostgreSQL view powering the pivot / graph reporting |
| `sevens.market.benchmark` / `.price` | Saudi market price and value loss per model, next to our own stock |

**Engineering details worth pointing at**

- A **PostgreSQL view model** (`_auto = False`) for the reporting layer, so analytics
  never drift from the transactional data and cost nothing to maintain.
- **Computed stored fields** for margin, margin %, days-to-sell and a live ageing
  bucket, with correct `@api.depends` so they recompute on cost changes.
- **Python constraints** that encode real rules: a 17-character VIN with no I/O/Q,
  a model that must belong to its make, a cancelled deal that must carry a lost
  reason — otherwise the loss analysis is worthless.
- **Record rules**: a sales agent sees only their own deals; a showroom manager
  sees everything. Plus multi-company isolation on both transactional models.
- A **state machine** on both the vehicle and the deal, with the deal driving the
  vehicle (confirm → reserve, deliver → sold, cancel → back to stock).
- A **QWeb PDF** bilingual sales contract.
- Version-tolerant code: the `group_operator` / `aggregator` rename in Odoo 18 is
  resolved at import time rather than forked into two branches.

---

## The dataset

620 vehicle units and 1,057 deals across 24 months and three showrooms. The data
is **synthetic — no real customer data is used** — but it is not random noise:
every figure is produced by an explicit business rule.

```
market value     = model price band, depreciated by age and mileage
acquisition cost = market value less a channel-dependent buying discount
reconditioning   = condition- and age-dependent repair bill
asking price     = total cost uplifted by a segment target margin
time on lot      = draw from a segment- and price-dependent distribution
realised discount= grows with days on lot (ageing pressure)
win / loss       = logistic on discount, payment method and salesperson
```

Because the rules are explicit and the seed is fixed, the dataset regenerates
identically and the analysis below is reproducible.

---

## What the data says

Period: Jan 2025 – Dec 2026. 538 units sold, **SAR 40.98M revenue**,
**SAR 4.24M gross margin (9.93%)**, average 79 days to sell.

**1 — Ageing eats the margin.**

| Days on lot | Units | Avg margin % | Total margin |
|---|---|---|---|
| 0–30 | 83 | 10.93% | SAR 673,590 |
| 31–60 | 147 | 10.59% | SAR 1,241,980 |
| 61–90 | 130 | 10.00% | SAR 1,197,150 |
| 90+ | 178 | **8.87%** | SAR 1,129,490 |

A third of all units sold sat for more than 90 days. Pulling those back to the
31–60 day band is worth **SAR 214k** on this period's volume — and that is before
counting the SAR 1.59M of capital currently frozen in 24 units that have averaged
205 days on the lot.

**2 — Auctions buy the cheapest metal.**

| Channel | Units | Avg margin | Avg days to sell |
|---|---|---|---|
| Auction | 173 | **12.33%** | 68.6 |
| Fleet | 45 | 9.64% | 88.2 |
| Trade-in | 54 | 9.13% | 80.1 |
| Individual | 111 | 8.91% | 79.5 |
| Dealer | 155 | **8.35%** | 87.2 |

Auction-sourced stock earns 3.98 points more margin *and* turns 19 days faster.
Closing that gap on the dealer-sourced volume alone is **SAR 478k**.

**3 — Turn beats margin.** Ranking models by annualised return on tied-up capital
rather than by headline margin reverses the league table: Hyundai H1 earns a
respectable 9.32% per unit but takes 155 days, which is 21.9% annualised, while
Isuzu D-Max earns 11.84% in 43.6 days — **99.1% annualised**.

**4 — Financing, not price, is the main reason deals die.** 233 deals were lost to
rejected financing, against 147 lost on price. In-house installment deals convert
at 36.7% versus 57.8% for cash.

**5 — One showroom underperforms.** King Abdullah Rd Branch closes 45.5% of its
deals against 56.7% at Sultanah on comparable stock — roughly 29 deals left on the
table over the period.

### Recommendations

1. **Automatic markdown trigger at day 60**, clearance review at day 120. The margin
   curve says waiting costs more than a 3% price cut.
2. **Shift the acquisition mix toward auction and fleet channels** and treat
   dealer-sourced stock as the fallback, not the default.
3. **Rank buying decisions on annualised margin**, not unit margin — the module now
   exposes that figure directly.
4. **Pre-qualify finance before reserving a unit.** A reserved car that dies at the
   bank is two losses: the deal and the days.
5. **Coach the King Abdullah Rd team** on closing; the stock mix does not explain the gap.

---

## Our business vs the Saudi market

The dashboard answers one question: **which cars should we buy, at what price
should we sell them, and which should we sell first?** It compares the company's
sales and stock with real Saudi car ads.

| Source (Kaggle) | Rows | Used for |
|---|---|---|
| [Saudi cars market dataset](https://www.kaggle.com/datasets/mohamedelbaz2010/saudi-cars-market-dataset), Mohamed Ahmed Elbaz, CC BY-SA 4.0 | 3,543 | price today, by model, age and condition |
| [Saudi Arabia Used Cars Dataset](https://www.kaggle.com/datasets/turkibintalib/saudi-arabia-used-cars-dataset), Turki Bintaleb and others, syarah.com 2021 | 8,035 | how fast each model loses value |

The raw files are not in this repository. `market_data/results/` holds only
medians and rates calculated from them; those made from the first file
(`market_prices.csv`) are shared under the same CC BY-SA 4.0 licence.

**How it is built**

- The two files are from different years, so their prices are never mixed.
- Cleaning removes exact copies, ads without a price or under SAR 5,000, and
  models we do not sell. It also repairs names: "Toyota Furniture" is a wrong
  translation of Fortuner.
- A market price needs at least 3 ads. With fewer at one age, ads one year older
  or newer are adjusted and added, and the price is marked as estimated.
- Value loss is a line fitted on log(price) against age, from at least 15 ads. A
  figure less certain than ±10 points gets no "holds value / loses value" label.

**Coverage:** 60 of the 70 models. 453 of 538 sold cars have market data, and 291
have a price for the same model, age and condition.

**From number to action**

- *Suggested price.* Each unsold car shows the market price, our gap to it and a
  suggestion: the market price, 3% lower after 60 days in stock, 6% lower after
  120. It never goes below cost, and never above today's price for a car over 60
  days. A manager applies it with one button; nothing changes by itself.
- *Price review reminder.* A daily job gives the showroom manager one activity per
  car at day 60 and one at day 120. It closes when the price changes or the car is
  reserved.
- The 3% and 6% steps are starting assumptions, set as constants at the top of
  `models/price_review.py`. They should be tuned on real sales.

**Limits:** ads show asking prices, not final prices. Mileage and trim are not
adjusted for. The company's own sales are synthetic, so the gaps show what the
tool can find; they are not findings about a real company.

```bash
python market_data/clean_saudi_market.py --now <new file.csv> --past <2021 file.csv>
python scripts/load_market_data.py --db <database> --username <login>
```

---

## Running it

See [`docs/INSTALL.md`](docs/INSTALL.md). Short version:

```bash
# 1. put addons/ on the Odoo addons path, then install the module
# 2. generate the dataset
python data_generation/generate_data.py
# 3. load it into the running instance
python scripts/load_into_odoo.py --db <database> --username admin --password <password>
# 4. run the analysis
psql -U odoo -d <database> -f sql/kpi_queries.sql
```

---

## Verification

This branch runs on **Odoo 20.0 Community** with PostgreSQL 16. The module was first
verified on a clean Odoo 18.0 instance (the `main` branch), where the checks below
were made. After the port to 20.0 the dataset was loaded again and the published
totals came out the same: 538 delivered, SAR 40,978,960 revenue, 9.93% margin.

| Check | Result |
|---|---|
| Module install | installed, 18 views, catalogue loaded (15 makes / 70 models / 3 showrooms) |
| Data load | 620 vehicles, 1,287 cost lines, 1,057 deals in 8.8 s |
| Workflow | 538 delivered, 508 marked lost, 82 units left in stock — states consistent |
| All views | list, form, kanban, pivot, graph and search load on all three models |
| QWeb contract | renders with vehicle and pricing data |
| Record rules | manager sees 1,057 deals, a sales agent sees only their own 78 |
| Analytics SQL | all 10 queries run clean; figures match the module's own stored fields |

Automated tests cover the price suggestion, the reminders and the access rules:

```bash
odoo -d <database> -u sevens_auto --test-tags /sevens_auto --stop-after-init --http-port 8099
```

### Other Odoo versions

This branch uses Odoo 20 features (`ir.access.csv`, OWL 3) and does not run on older
versions. For Odoo 18.0 use the `main` branch; `scripts/downgrade_to_odoo17.py`
converts that branch to 17.0.

---

## License

LGPL-3, the same licence as Odoo Community.
No real customer, supplier or company data is included in this repository.
