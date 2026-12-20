# -*- coding: utf-8 -*-
"""Load the BigQuery value-by-age results into Odoo's Market Data page.

Input is query 2 of bigquery/market_analysis.sql saved as CSV. Safe to run
again: a model already loaded is updated, never duplicated.

    python scripts/load_market_data.py --db <database> --username <login>

The password is asked for, or read from the ODOO_PASSWORD variable.
"""
import argparse
import csv
import getpass
import os

from load_into_odoo import Odoo

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "..", "bigquery", "results", "value_by_age.csv")
INTS = ("listings", "usd_1_3y", "usd_4_6y", "usd_7_10y", "usd_11_15y")
FLOATS = ("pct_kept_4_6y", "pct_kept_7_10y", "pct_kept_11_15y")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8069")
    ap.add_argument("--db", required=True)
    ap.add_argument("--username", required=True)
    ap.add_argument("--file", default=RESULTS)
    ap.add_argument("--data-date", default="2026-11-02", help="date of the newest listing")
    args = ap.parse_args()
    password = os.environ.get("ODOO_PASSWORD") or getpass.getpass("Odoo password: ")

    with open(args.file, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    o = Odoo(args.url, args.db, args.username, password)

    makes = {m["id"]: m["name"] for m in o.search_read("sevens.vehicle.make", [], ["name"])}
    models = {(makes[m["make_id"][0]], m["name"]): m["id"]
              for m in o.search_read("sevens.vehicle.model", [], ["name", "make_id"])}
    unknown = [r for r in rows if (r["catalog_make"], r["catalog_model"]) not in models]
    if unknown:
        raise SystemExit("Not in the Odoo catalogue, nothing loaded: %s" % ", ".join(
            "%s %s" % (r["catalog_make"], r["catalog_model"]) for r in unknown))

    existing = {b["model_id"][0]: b["id"]
                for b in o.search_read("sevens.market.benchmark", [], ["model_id"])}
    to_create, updated = [], 0
    for r in rows:
        vals = {k: int(r[k] or 0) for k in INTS}
        vals.update({k: float(r[k] or 0) for k in FLOATS})
        vals.update(model_id=models[r["catalog_make"], r["catalog_model"]],
                    source="BigQuery: car_market.listings (Kaggle Craigslist, US)",
                    data_date=args.data_date)
        if vals["model_id"] in existing:
            o.call("sevens.market.benchmark", "write", [existing[vals["model_id"]]], vals)
            updated += 1
        else:
            to_create.append(vals)
    if to_create:
        o.call("sevens.market.benchmark", "create", to_create)
    print("market benchmarks: %d created, %d updated" % (len(to_create), updated))


if __name__ == "__main__":
    main()
