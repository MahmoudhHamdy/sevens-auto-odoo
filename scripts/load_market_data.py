# -*- coding: utf-8 -*-
"""Load the Saudi market results into Odoo's Market Data page and dashboard.

Input is the output of market_data/clean_saudi_market.py. Each run replaces the
old market data completely. Vehicles and deals are not touched.

    python scripts/load_market_data.py --db <database> --username <login>

The password is asked for, or read from the ODOO_PASSWORD variable.
"""
import argparse
import csv
import getpass
import os

from load_into_odoo import Odoo

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "..", "market_data", "results")
SOURCE = ("Kaggle: Saudi cars market dataset (prices today), "
          "Saudi Arabia Used Cars Dataset (value loss, syarah.com 2021)")


def read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8069")
    ap.add_argument("--db", required=True)
    ap.add_argument("--username", required=True)
    ap.add_argument("--folder", default=RESULTS)
    args = ap.parse_args()
    password = os.environ.get("ODOO_PASSWORD") or getpass.getpass("Odoo password: ")

    values = read(args.folder, "market_value.csv")
    prices = read(args.folder, "market_prices.csv")
    o = Odoo(args.url, args.db, args.username, password)
    done = o.call("sevens.market.benchmark", "load_market", values, prices, SOURCE)
    print("market data loaded: %(models)d models, %(prices)d prices" % done)


if __name__ == "__main__":
    main()
