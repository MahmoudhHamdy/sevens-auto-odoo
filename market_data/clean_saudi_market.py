# -*- coding: utf-8 -*-
"""Turn two public Saudi car datasets into the market benchmark used in Odoo.

The files come from different years, so their prices are never mixed:

* "Saudi cars market dataset" (Mohamed Ahmed Elbaz, Kaggle, CC BY-SA 4.0)
  gives TODAY'S PRICES: the median asking price per model, age and condition.
* "Saudi Arabia Used Cars Dataset" (Turki Bintaleb and others, Kaggle, scraped
  from syarah.com in 2021) gives VALUE LOSS: how the price falls with age.

Output, in market_data/results/:
    market_value.csv   one row per model: ads, value kept after 5 years
    market_prices.csv  one row per model, condition and age: price in SAR

    python market_data/clean_saudi_market.py --now <csv> --past <csv>
"""
import argparse
import csv
import importlib.util
import math
import os
import re
from collections import Counter, defaultdict
from statistics import median

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")

NOW_YEAR, PAST_YEAR = 2026, 2021   # the year each file describes
MIN_PRICE = 5000                   # below this the ad shows a deposit or a typo
MIN_ADS = 3                        # ads needed for a market price
MIN_VALUE_ADS = 15                 # ads needed for a value-loss figure
MAX_AGE = 10
OUTLIER = 0.6                      # log distance from the model's own curve

# names the files write differently from the Odoo catalogue
ALIASES = {
    ("toyota", "furniture"): "Fortuner",   # machine translation of the Arabic name
    ("hyundai", "sentafe"): "Santa Fe",
    ("changan", "cs35plus"): "CS35",
    ("changan", "cs75plus"): "CS75",
    ("changan", "eadoplus"): "Eado",
}


def key(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def load_catalogue():
    path = os.path.join(HERE, "..", "data_generation", "catalog.py")
    spec = importlib.util.spec_from_file_location("catalog", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    names = {}
    for make, (_ar, _country, models) in module.CATALOG.items():
        for model in models:
            short = key(model[0])
            names[key(make), short] = (make, model[0])
            # "Mazda 6" and "MG5" are written "6" and "5" under their make
            if short.startswith(key(make)):
                names[key(make), short[len(key(make)):]] = (make, model[0])
    for (make, alias), model in ALIASES.items():
        names[make, alias] = names[make, key(model)]
    return names


def read_unique(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    unique = list({tuple(r.values()): r for r in rows}.values())
    return rows, unique


def fit_loss(points):
    """Yearly price change from log(price) = level + slope * age.

    Returns (slope, standard error, ads used) after dropping ads far from the
    model's own curve, or None when the ages do not spread enough.
    """
    for _ in range(4):
        n = len(points)
        if n < MIN_VALUE_ADS:
            return None
        mean_age = sum(a for a, _ in points) / n
        mean_log = sum(p for _, p in points) / n
        spread = sum((a - mean_age) ** 2 for a, _ in points)
        if spread < n:             # ages within about one year of each other
            return None
        slope = sum((a - mean_age) * (p - mean_log) for a, p in points) / spread
        level = median(p - slope * a for a, p in points)
        kept = [(a, p) for a, p in points if abs(p - level - slope * a) <= OUTLIER]
        if len(kept) == n:
            break
        points = kept
    residual = sum((p - mean_log - slope * (a - mean_age)) ** 2 for a, p in points)
    return slope, math.sqrt(residual / (n - 2) / spread), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", default=r"D:/Saudi cars market dataset/final_cleaned_cars_dataset.csv")
    ap.add_argument("--past", default=r"D:/Saudi Arabia Used Cars/UsedCarsSA_Clean_EN.csv")
    args = ap.parse_args()
    names = load_catalogue()
    skipped = Counter()

    # --- value loss, 2021 file -------------------------------------------
    rows, unique = read_unique(args.past)
    past = defaultdict(list)
    for r in unique:
        model = names.get((key(r["Make"]), key(r["Type"])))
        price, age = float(r["Price"]), PAST_YEAR - int(r["Year"])
        if price < MIN_PRICE:
            skipped["2021: no price" if not price else "2021: price too low"] += 1
        elif not model:
            skipped["2021: model not in our catalogue"] += 1
        elif not 0 <= age <= MAX_AGE:
            skipped["2021: older than %d years" % MAX_AGE] += 1
        else:
            past[model].append((age, math.log(price)))
    print("2021 file: %d rows, %d unique, %d used" % (len(rows), len(unique), sum(map(len, past.values()))))

    # --- today's prices --------------------------------------------------
    rows, unique = read_unique(args.now)
    now = defaultdict(list)
    for r in unique:
        model = names.get((key(r["Brand"]), key(r["Model_Name"])))
        if model:
            now[model].append((r["Condition"], NOW_YEAR - int(float(r["Year"])), float(r["Cash_Price"])))
        else:
            skipped["now: model not in our catalogue"] += 1
    print("new file:  %d rows, %d unique, %d used" % (len(rows), len(unique), sum(map(len, now.values()))))
    for reason, n in sorted(skipped.items()):
        print("  left out  %-34s %d" % (reason, n))

    fits = {m: fit_loss(points) for m, points in past.items()}
    fits = {m: f for m, f in fits.items() if f and f[0] < 0}
    usual = median(f[0] for f in fits.values())

    values, prices = [], []
    for model in sorted(set(now) | set(fits)):
        slope, error, used = fits.get(model, (None, None, 0))
        rate = slope if slope is not None else usual
        kept = 100 * math.exp(5 * slope) if slope is not None else None
        before = len(prices)
        for condition in ("new", "used"):
            ads = [(a, p) for c, a, p in now.get(model, []) if c == condition]
            # a new car is only compared with new cars of the same year
            reach = 0 if condition == "new" else 1
            for age in range(0, MAX_AGE + 1):
                same = [p for a, p in ads if a == age]
                near = [p * math.exp(rate * (age - a)) for a, p in ads if abs(a - age) <= reach]
                pool = same if len(same) >= MIN_ADS else near
                if len(pool) >= MIN_ADS:
                    prices.append({
                        "make": model[0], "model": model[1], "condition": condition, "age": age,
                        "price_sar": round(median(pool)), "ads": len(pool),
                        "estimated": int(pool is near),
                    })
        if slope is None and len(prices) == before:
            continue
        values.append({
            "make": model[0], "model": model[1],
            "ads_now": len(now.get(model, [])), "ads_2021": used,
            "kept_5y": "" if kept is None else round(kept, 1),
            # about 95% of repeats would land within this many points
            "kept_margin": "" if kept is None else round(kept * 5 * error * 1.96, 1),
            "yearly_loss": round(100 * (1 - math.exp(rate)), 1),
            "loss_is_average": int(slope is None),
        })

    os.makedirs(OUT, exist_ok=True)
    for name, data in (("market_value.csv", values), ("market_prices.csv", prices)):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(data[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    print("models: %d, with value loss: %d, usual yearly loss %.1f%%" % (
        len(values), len(fits), 100 * (1 - math.exp(usual))))
    print("prices: %d, from the same age: %d" % (len(prices), sum(not p["estimated"] for p in prices)))


if __name__ == "__main__":
    main()
