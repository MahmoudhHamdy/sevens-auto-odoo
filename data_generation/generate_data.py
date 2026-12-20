# -*- coding: utf-8 -*-
"""Generate a market-realistic dataset for the Sevens Automotive Trading demo.

No real customer data is used. The dataset is synthetic, but every number is
produced by an explicit business rule rather than drawn at random, so the
analysis that follows is reproducible and defensible:

  * market value       = model base band, depreciated by age and mileage
  * acquisition cost   = market value less a channel-dependent buying discount
  * reconditioning     = condition- and age-dependent repair bill
  * asking price       = total cost uplifted by a segment target margin
  * time on lot        = draw from a segment/price dependent distribution
  * realised discount  = grows with days on lot (ageing pressure)
  * win / loss         = logistic on price gap, payment method and ageing

Run:  python generate_data.py   ->  writes CSVs to ./out
"""
import csv
import os
import random
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catalog import BRANCHES, CATALOG, COLORS, COLORS_WEIGHTS  # noqa: E402

SEED = 20261220
random.seed(SEED)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

TODAY = date(2026, 12, 20)
START = date(2025, 1, 1)          # first acquisition
N_VEHICLES = 620
CURRENT_YEAR = TODAY.year

# ----------------------------------------------------------------------
# Reference data
# ----------------------------------------------------------------------
FIRST_NAMES_M = [
    "Abdullah", "Mohammed", "Ahmed", "Khalid", "Saud", "Faisal", "Omar", "Ali",
    "Yousef", "Ibrahim", "Sultan", "Turki", "Bandar", "Nasser", "Majed", "Fahad",
    "Rayan", "Salman", "Hamad", "Waleed", "Tariq", "Mishal", "Anas", "Ziyad",
]
FIRST_NAMES_F = [
    "Nouf", "Sara", "Reem", "Lama", "Hind", "Maha", "Amal", "Dana",
    "Jawaher", "Raghad", "Shahad", "Wejdan", "Afnan", "Rawan",
]
FAMILY = [
    "Al Harbi", "Al Qahtani", "Al Ghamdi", "Al Shehri", "Al Otaibi", "Al Zahrani",
    "Al Dossari", "Al Maliki", "Al Juhani", "Al Ahmadi", "Al Balawi", "Al Rashidi",
    "Al Sulami", "Al Subaie", "Al Anazi", "Al Mutairi", "Al Shammari", "Al Amri",
    "Al Bishi", "Al Thubaiti", "Al Nemer", "Al Yami", "Al Saeed", "Al Masoudi",
]
DISTRICTS = [
    "Al Aziziyah", "Quba", "Al Khalidiyah", "Sultanah", "Al Rawabi", "Shuran",
    "Bani Harithah", "Al Difa", "Al Jamiah", "King Fahd District", "Al Iskan",
]
COMPANY_SUPPLIERS = [
    "Riyadh Auto Auction", "Jeddah Car Auction", "Dammam Vehicle Exchange",
    "Al Madinah Motors Trading", "National Fleet Disposals", "Gulf Lease Returns",
    "Makkah Used Cars Market", "Yanbu Auto Traders",
]

SALESPEOPLE = [
    # (name, login, branch_index, skill 0..1 -> affects win rate & discount discipline)
    ("Abdulrahman Al Juhani", "a.juhani",  0, 0.78),
    ("Mohammed Al Harbi",     "m.harbi",   0, 0.70),
    ("Faisal Al Ahmadi",      "f.ahmadi",  0, 0.55),
    ("Nawaf Al Balawi",       "n.balawi",  1, 0.66),
    ("Sultan Al Rashidi",     "s.rashidi", 1, 0.49),
    ("Ziyad Al Sulami",       "z.sulami",  2, 0.72),
    ("Turki Al Shehri",       "t.shehri",  2, 0.58),
    ("Majed Al Otaibi",       "m.otaibi",  2, 0.44),
]

# Branch strength: branch 2 is the weak performer the analysis should surface.
BRANCH_STRENGTH = [1.00, 0.93, 0.82]
# Share of acquisitions handled by each branch.
BRANCH_SHARE = [0.45, 0.32, 0.23]

CHANNELS = ["auction", "dealer", "individual", "trade_in", "fleet"]
CHANNEL_WEIGHTS = [0.30, 0.31, 0.22, 0.09, 0.08]
# Buying discount vs. market value: auctions buy cheapest, hence best margin.
CHANNEL_DISCOUNT = {
    "auction":    (0.16, 0.26),
    "fleet":      (0.13, 0.22),
    "individual": (0.08, 0.16),
    "dealer":     (0.05, 0.11),
    "trade_in":   (0.10, 0.20),
}

SEGMENT_TARGET_MARGIN = {
    "sedan": 0.115, "hatchback": 0.12, "suv": 0.135,
    "pickup": 0.125, "van": 0.11, "sports": 0.17,
}
# Expected days on lot by segment (mean of a lognormal-ish draw).
SEGMENT_SPEED = {
    "sedan": 34, "hatchback": 31, "suv": 48,
    "pickup": 42, "van": 55, "sports": 85,
}

PAYMENT_METHODS = ["cash", "bank_finance", "installments", "corporate"]
PAYMENT_WEIGHTS = [0.34, 0.41, 0.17, 0.08]

LOST_REASONS = ["price", "financing", "competitor", "spec", "no_response", "other"]

# Seasonality of demand in Al Madinah: Umrah/Hajj traffic and salary cycles.
MONTH_FACTOR = {
    1: 1.05, 2: 0.98, 3: 1.12, 4: 1.18, 5: 1.02, 6: 0.88,
    7: 0.82, 8: 0.95, 9: 1.10, 10: 1.08, 11: 1.00, 12: 1.06,
}

VIN_ALPHABET = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"   # no I, O, Q


def make_vin(used):
    while True:
        vin = "".join(random.choice(VIN_ALPHABET) for _ in range(17))
        if vin not in used:
            used.add(vin)
            return vin


def weighted(seq, weights):
    return random.choices(seq, weights=weights, k=1)[0]


def rand_date(start, end):
    return start + timedelta(days=random.randint(0, (end - start).days))


# Flatten the catalogue, weighting mass-market models higher than premium ones.
MODEL_POOL = []
for make, (make_ar, country, models) in CATALOG.items():
    for model, model_ar, segment, lo, hi in models:
        mid = (lo + hi) / 2
        weight = 10.0 if mid < 70000 else 6.0 if mid < 140000 else 2.5
        MODEL_POOL.append((make, model, segment, lo, hi, weight))
MODEL_WEIGHTS = [m[5] for m in MODEL_POOL]


def market_value(lo, hi, model_year, mileage, condition):
    """Value a unit from its model band, age and mileage."""
    age = max(CURRENT_YEAR - model_year, 0)
    base = hi if age == 0 else lo + (hi - lo) * max(0.0, 1 - age / 12.0)
    base *= 0.955 ** age                       # annual depreciation
    base *= max(0.70, 1 - (mileage / 1000.0) * 0.0011)   # mileage penalty
    if condition == "new":
        base *= 1.10
    elif condition == "certified":
        base *= 1.04
    return round(base * random.uniform(0.95, 1.05), -2)


def main():
    used_vins = set()

    # ---------------- customers -------------------------------------
    customers = []
    for i in range(1, 281):
        if random.random() < 0.82:
            first = random.choice(FIRST_NAMES_M)
        else:
            first = random.choice(FIRST_NAMES_F)
        name = "%s %s" % (first, random.choice(FAMILY))
        customers.append({
            "ref": "CUST%04d" % i,
            "name": name,
            "is_company": "0",
            "street": random.choice(DISTRICTS),
            "city": "Al Madinah",
            "phone": "05%d" % random.randint(10000000, 59999999),
            "country_code": "SA",
        })
    # a handful of corporate buyers
    for i, cname in enumerate(
        ["Al Madinah Transport Co.", "Haramain Logistics", "Taibah Rent a Car",
         "Al Nour Contracting", "Madinah Dates Factory"], start=281):
        customers.append({
            "ref": "CUST%04d" % i,
            "name": cname,
            "is_company": "1",
            "street": random.choice(DISTRICTS),
            "city": "Al Madinah",
            "phone": "014%d" % random.randint(1000000, 9999999),
            "country_code": "SA",
        })

    suppliers = [{
        "ref": "SUPP%03d" % (i + 1),
        "name": nm,
        "is_company": "1",
        "street": "",
        "city": "",
        "phone": "",
        "country_code": "SA",
    } for i, nm in enumerate(COMPANY_SUPPLIERS)]

    # ---------------- vehicles & deals ------------------------------
    vehicles, cost_lines, deals = [], [], []
    deal_seq = 0

    for n in range(1, N_VEHICLES + 1):
        make, model, segment, lo, hi, _w = weighted(
            [(m[0], m[1], m[2], m[3], m[4], m[5]) for m in MODEL_POOL], MODEL_WEIGHTS)

        # age profile of the stock: mostly 1-6 year old units
        age = random.choices([0, 1, 2, 3, 4, 5, 6, 7, 8],
                             weights=[4, 12, 17, 18, 15, 12, 9, 8, 5])[0]
        model_year = CURRENT_YEAR - age
        if age == 0:
            condition = "new"
            mileage = random.randint(0, 900)
        elif age <= 2 and random.random() < 0.35:
            condition = "certified"
            mileage = int(random.gauss(18000, 6000) * max(age, 1))
        else:
            condition = "used"
            mileage = int(random.gauss(21000, 7000) * max(age, 1))
        mileage = max(0, min(mileage, 320000))

        branch_idx = random.choices([0, 1, 2], weights=BRANCH_SHARE)[0]
        channel = weighted(CHANNELS, CHANNEL_WEIGHTS)

        purchase_date = rand_date(START, TODAY - timedelta(days=5))
        mv = market_value(lo, hi, model_year, mileage, condition)
        dlo, dhi = CHANNEL_DISCOUNT[channel]
        purchase_cost = round(mv * (1 - random.uniform(dlo, dhi)), -2)

        vin = make_vin(used_vins)
        ref = "VEH-%05d" % n
        vehicles.append({
            "ref": ref,
            "vin": vin,
            "plate_number": "%s %s %d" % (
                random.choice("ABDEGHJKLNRSTUVXZ"),
                random.choice("ABDEGHJKLNRSTUVXZ"),
                random.randint(1000, 9999)),
            "make": make,
            "model": model,
            "segment": segment,
            "model_year": model_year,
            "trim": random.choice(["Standard", "Comfort", "Full Option", "GLX", "LE", "XLE", "Sport"]),
            "exterior_color": random.choices(COLORS, weights=COLORS_WEIGHTS)[0],
            "mileage_km": mileage,
            "transmission": "automatic" if random.random() < 0.94 else "manual",
            "fuel_type": random.choices(["petrol", "hybrid", "diesel"], weights=[92, 5, 3])[0],
            "condition": condition,
            "origin": random.choices(["gcc", "us", "other"], weights=[84, 12, 4])[0],
            "branch_code": BRANCHES[branch_idx][2],
            "acquisition_channel": channel,
            "supplier": random.choice(COMPANY_SUPPLIERS) if channel in ("auction", "dealer", "fleet") else "",
            "purchase_date": purchase_date.isoformat(),
            "purchase_cost": purchase_cost,
            "market_value": mv,
        })

        # ---- reconditioning cost lines ----
        recon_total = 0.0
        n_lines = random.choices([0, 1, 2, 3, 4], weights=[6, 22, 34, 26, 12])[0]
        if condition == "new":
            n_lines = min(n_lines, 1)
        pool = ["transport", "inspection", "mechanical", "bodywork", "detailing",
                "tyres", "registration", "insurance"]
        chosen = random.sample(pool, k=min(n_lines, len(pool)))
        for ct in chosen:
            if ct in ("mechanical", "bodywork"):
                amt = round(random.uniform(700, 6500) * (1 + age * 0.08), -1)
            elif ct == "tyres":
                amt = round(random.uniform(900, 3200), -1)
            elif ct == "transport":
                amt = round(random.uniform(400, 1800), -1)
            else:
                amt = round(random.uniform(150, 1200), -1)
            recon_total += amt
            cost_lines.append({
                "vehicle_ref": ref,
                "date": (purchase_date + timedelta(days=random.randint(1, 20))).isoformat(),
                "cost_type": ct,
                "description": ct.replace("_", " ").title(),
                "amount": amt,
            })

        total_cost = purchase_cost + recon_total
        target = SEGMENT_TARGET_MARGIN[segment] * random.uniform(0.85, 1.2)
        asking = round(max(total_cost * (1 + target), mv * 0.98), -2)
        vehicles[-1]["reconditioning_cost"] = round(recon_total, 2)
        vehicles[-1]["total_cost"] = round(total_cost, 2)
        vehicles[-1]["asking_price"] = asking

        # ---- time on lot ----
        base_days = SEGMENT_SPEED[segment]
        price_pressure = asking / max(mv, 1.0)          # over-priced units sit longer
        mu = base_days * (price_pressure ** 2.1) / MONTH_FACTOR[purchase_date.month]
        mu /= BRANCH_STRENGTH[branch_idx]
        days_on_lot = max(3, int(random.lognormvariate(0, 0.55) * mu))

        # ---- sales attempts on this unit -------------------------------
        # A unit is re-marketed after every lost deal, with a bigger discount
        # each round. This is what produces the ageing / discount relationship
        # the analysis later measures.
        sp_pool = [s for s in SALESPEOPLE if s[2] == branch_idx]
        cursor = purchase_date + timedelta(days=days_on_lot)
        sold = False
        attempt = 0

        while cursor <= TODAY and attempt < 7 and not sold:
            attempt += 1
            sp = random.choice(sp_pool)
            skill = sp[3]
            payment = weighted(PAYMENT_METHODS, PAYMENT_WEIGHTS)
            customer = (random.choice(customers[:280]) if payment != "corporate"
                        else random.choice(customers[280:]))

            days_held = (cursor - purchase_date).days
            ageing_factor = min(days_held / 90.0, 2.2)
            disc_pct = random.uniform(0.005, 0.030) + ageing_factor * random.uniform(0.006, 0.024)
            disc_pct *= (1.25 - 0.45 * skill)
            if payment == "bank_finance":
                disc_pct *= 0.80
            elif payment == "cash":
                disc_pct *= 1.15
            disc_pct = min(disc_pct, 0.19)
            discount = round(asking * disc_pct, -1)
            sale_price = round(asking - discount, -1)

            win_p = 0.52 + 0.30 * (skill - 0.5) + 2.2 * (disc_pct - 0.03)
            if payment == "cash":
                win_p += 0.08
            elif payment == "installments":
                win_p -= 0.17
            win_p *= BRANCH_STRENGTH[branch_idx]
            win_p = min(max(win_p, 0.18), 0.94)
            won = random.random() < win_p

            deal_seq += 1
            deal = {
                "ref": "DEAL-%05d" % deal_seq,
                "vehicle_ref": ref,
                "customer_ref": customer["ref"],
                "salesperson_login": sp[1],
                "deal_date": cursor.isoformat(),
                "payment_method": payment,
                "discount_amount": discount,
                "sale_price": sale_price,
                "has_trade_in": "1" if (payment != "corporate" and random.random() < 0.14) else "0",
                "trade_in_value": 0,
                "lost_reason": "",
                "state": "delivered" if won else "cancelled",
            }
            if deal["has_trade_in"] == "1":
                deal["trade_in_value"] = round(random.uniform(15000, 70000), -2)

            if won:
                sold = True
                vehicles[-1]["state"] = "sold"
                vehicles[-1]["sale_date"] = cursor.isoformat()
                vehicles[-1]["sale_price"] = sale_price
                vehicles[-1]["customer_ref"] = customer["ref"]
                vehicles[-1]["salesperson_login"] = sp[1]
            else:
                if payment in ("installments", "bank_finance") and random.random() < 0.55:
                    deal["lost_reason"] = "financing"
                elif disc_pct < 0.025 and random.random() < 0.6:
                    deal["lost_reason"] = "price"
                else:
                    deal["lost_reason"] = random.choices(
                        LOST_REASONS, weights=[26, 18, 22, 12, 15, 7])[0]
                cursor = cursor + timedelta(days=random.randint(9, 45))

            deals.append(deal)

        if not sold:
            vehicles[-1]["state"] = "in_stock"
            vehicles[-1]["listed_date"] = (
                purchase_date + timedelta(days=random.randint(1, 10))).isoformat()
            # live pipeline on roughly a fifth of the standing stock
            if random.random() < 0.20:
                deal_seq += 1
                sp2 = random.choice(sp_pool)
                cust2 = random.choice(customers[:280])
                d2 = TODAY - timedelta(days=random.randint(1, 25))
                deals.append({
                    "ref": "DEAL-%05d" % deal_seq,
                    "vehicle_ref": ref,
                    "customer_ref": cust2["ref"],
                    "salesperson_login": sp2[1],
                    "deal_date": d2.isoformat(),
                    "payment_method": weighted(PAYMENT_METHODS, PAYMENT_WEIGHTS),
                    "discount_amount": 0,
                    "sale_price": asking,
                    "has_trade_in": "0",
                    "trade_in_value": 0,
                    "lost_reason": "",
                    "state": random.choice(["draft", "confirmed"]),
                })

    # ---------------- write ------------------------------------------
    def dump(filename, rows, fields):
        path = os.path.join(OUT, filename)
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        print("%-22s %5d rows" % (filename, len(rows)))

    dump("customers.csv", customers + suppliers,
         ["ref", "name", "is_company", "street", "city", "phone", "country_code"])
    dump("salespeople.csv",
         [{"name": n, "login": lg, "branch_code": BRANCHES[b][2]} for n, lg, b, _s in SALESPEOPLE],
         ["name", "login", "branch_code"])
    dump("vehicles.csv", vehicles,
         ["ref", "vin", "plate_number", "make", "model", "segment", "model_year", "trim",
          "exterior_color", "mileage_km", "transmission", "fuel_type", "condition", "origin",
          "branch_code", "acquisition_channel", "supplier", "purchase_date", "purchase_cost",
          "reconditioning_cost", "total_cost", "market_value", "asking_price", "listed_date",
          "state", "sale_date", "sale_price", "customer_ref", "salesperson_login"])
    dump("vehicle_costs.csv", cost_lines,
         ["vehicle_ref", "date", "cost_type", "description", "amount"])
    dump("deals.csv", deals,
         ["ref", "vehicle_ref", "customer_ref", "salesperson_login", "deal_date",
          "payment_method", "discount_amount", "sale_price", "has_trade_in",
          "trade_in_value", "lost_reason", "state"])

    sold = [v for v in vehicles if v["state"] == "sold"]
    stock = [v for v in vehicles if v["state"] == "in_stock"]
    rev = sum(v["sale_price"] for v in sold)
    cost = sum(v["total_cost"] for v in sold)
    print("-" * 46)
    print("sold units            %5d" % len(sold))
    print("units in stock        %5d" % len(stock))
    print("revenue           %11.0f SAR" % rev)
    print("gross margin      %11.0f SAR (%.1f%%)" % (rev - cost, (rev - cost) / rev * 100))
    print("capital in stock  %11.0f SAR" % sum(v["total_cost"] for v in stock))
    print("deals                 %5d  (won %d / lost %d / open %d)" % (
        len(deals),
        sum(1 for d in deals if d["state"] == "delivered"),
        sum(1 for d in deals if d["state"] == "cancelled"),
        sum(1 for d in deals if d["state"] in ("draft", "confirmed"))))


if __name__ == "__main__":
    main()
