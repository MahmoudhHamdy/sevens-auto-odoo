# -*- coding: utf-8 -*-
"""Clean the Kaggle Craigslist listings into a compact file for BigQuery.

Source: https://www.kaggle.com/datasets/austinreese/craigslist-carstrucks-data
(CC0). The raw file is read only and never modified. The free-text ad, image
links, street address, coordinates and VIN are not written to the output.

    python bigquery/clean_listings.py --input "D:/Cars Dataset/vehicles.csv"
"""
import argparse
import csv
import gzip
import io
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "data_generation"))
from catalog import CATALOG  # noqa: E402

KM_PER_MILE = 1.609344
PRICE_RANGE = (500, 250000)        # USD; below is a placeholder or down payment
YEAR_RANGE = (1990, 2027)
MAX_MILES = 500000

# Different vehicles whose name starts with a catalogue model's name.
NOT_THE_SAME = ("corollacross", "camrysolara", "accordcrosstour", "explorersport",
                "landcruiserprado", "hiluxsurf")

FIELDS = ["listing_id", "posting_date", "state", "region", "manufacturer", "model",
          "catalog_make", "catalog_model", "model_year", "age_years", "odometer_km",
          "price_usd", "condition", "title_status", "fuel", "transmission", "drive",
          "body_type", "color", "seller_type"]


def norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


MODELS = {}
for _make, (_ar, _country, _models) in CATALOG.items():
    # longest name first, so the most specific model wins
    # A name ending in a digit must not run on: "CX-50" is not a "CX-5",
    # while "RX350" is still an "RX".
    MODELS[norm(_make)] = (_make, [
        (re.compile(r"[^a-z0-9]*".join(norm(m[0]))
                    + (r"(?!\d)" if m[0][-1].isdigit() else "")), m[0])
        for m in sorted(_models, key=lambda m: -len(norm(m[0])))])


def match_catalog(manufacturer, model):
    """Return the (make, model) of our own catalogue, or two empty strings."""
    entry = MODELS.get(norm(manufacturer))
    if not entry:
        return "", ""
    make, models = entry
    name = model.lower().strip()
    if make == "Mazda" and re.match(r"[36](?!\d)", name):   # listed as "3" or "6"
        name = "mazda" + name
    if not norm(name).startswith(NOT_THE_SAME):
        for pattern, label in models:
            if pattern.match(name):
                return make, label
    return make, ""


def number(text):
    try:
        return float(text)
    except ValueError:
        return None


def rejection(r, price, year, miles):
    if not r["manufacturer"] or not r["model"]:
        return "missing make or model"
    if price is None or not PRICE_RANGE[0] <= price <= PRICE_RANGE[1]:
        return "price missing or unrealistic"
    if year is None or not YEAR_RANGE[0] <= year <= YEAR_RANGE[1]:
        return "year missing or before %d" % YEAR_RANGE[0]
    if miles is None or not 0 <= miles <= MAX_MILES:
        return "mileage missing or unrealistic"
    if r["title_status"] == "parts only":
        return "sold for parts"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", default=os.path.join(HERE, "..", "data_external",
                                                     "market_listings.csv.gz"))
    args = ap.parse_args()
    csv.field_size_limit(10 ** 9)

    read, rejected, best = 0, Counter(), {}
    with open(args.input, encoding="utf-8", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh):
            read += 1
            price, year, miles = number(r["price"]), number(r["year"]), number(r["odometer"])
            reason = rejection(r, price, year, miles)
            if reason:
                rejected[reason] += 1
                continue
            posted = r["posting_date"][:10]
            make, model = match_catalog(r["manufacturer"], r["model"])
            row = [r["id"], posted, r["state"].upper(), r["region"], r["manufacturer"],
                   " ".join(r["model"].lower().split()), make if model else "", model, int(year),
                   max(int(posted[:4]) - int(year), 0), round(miles * KM_PER_MILE),
                   round(price), r["condition"], r["title_status"], r["fuel"],
                   r["transmission"], r["drive"], r["type"], r["paint_color"], r["seller_type"]]
            # The same car is often advertised in several cities: keep the latest ad.
            key = r["VIN"].strip().upper() or (r["manufacturer"], norm(r["model"]), year, price, miles)
            rank = (r["posting_date"], r["id"])
            if key not in best or rank > best[key][0]:
                best[key] = (rank, row)

    rows = sorted((row for _rank, row in best.values()), key=lambda x: int(x[0]))
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    # fixed mtime and no file name: identical input gives an identical file
    with open(args.output, "wb") as raw, \
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with io.TextIOWrapper(gz, encoding="utf-8", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(FIELDS)
            writer.writerows(rows)

    print("rows read            %8d" % read)
    for reason, count in rejected.most_common():
        print("  - %-32s %8d" % (reason, count))
    print("  - %-32s %8d" % ("repeated ads", read - sum(rejected.values()) - len(rows)))
    print("rows written         %8d" % len(rows))
    print("matched to catalogue %8d" % sum(1 for x in rows if x[7]))
    print("sum of price_usd     %8d" % sum(x[11] for x in rows))
    print("file size            %8.1f MB" % (os.path.getsize(args.output) / 1e6))


if __name__ == "__main__":
    main()
