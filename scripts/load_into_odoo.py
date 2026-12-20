# -*- coding: utf-8 -*-
"""Load the generated dataset into a running Odoo instance over XML-RPC.

The loader drives the module's real workflow (list for sale -> quote ->
confirm -> deliver / mark lost) instead of writing end states directly, so the
resulting database is one a user could have produced by hand.

Usage:
    python load_into_odoo.py --db sevens --username admin --password admin
    python load_into_odoo.py --db sevens --username admin --password admin --reset
"""
import argparse
import csv
import os
import sys
import time
import xmlrpc.client
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data_generation", "out")
CHUNK = 200


def read_csv(name):
    path = os.path.join(DATA, name)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


class Odoo:
    def __init__(self, url, db, username, password):
        self.url, self.db, self.password = url.rstrip("/"), db, password
        common = xmlrpc.client.ServerProxy("%s/xmlrpc/2/common" % self.url, allow_none=True)
        self.uid = common.authenticate(db, username, password, {})
        if not self.uid:
            raise SystemExit("Authentication failed. Check --db / --username / --password.")
        self.models = xmlrpc.client.ServerProxy("%s/xmlrpc/2/object" % self.url, allow_none=True)
        print("connected to %s db=%s as uid=%s" % (self.url, db, self.uid))

    def call(self, model, method, *args, **kwargs):
        return self.models.execute_kw(self.db, self.uid, self.password,
                                      model, method, list(args), kwargs or {})

    def search_read(self, model, domain, fields, **kw):
        return self.call(model, "search_read", domain, fields, **kw)

    def create_many(self, model, vals_list, label=""):
        ids = []
        total = len(vals_list)
        for i in range(0, total, CHUNK):
            batch = vals_list[i:i + CHUNK]
            ids += self.call(model, "create", batch)
            print("  %-22s %d/%d" % (label or model, min(i + CHUNK, total), total), end="\r")
        print("  %-22s %d/%d  done" % (label or model, total, total))
        return ids

    def act(self, model, method, ids, label=""):
        total = len(ids)
        for i in range(0, total, CHUNK):
            self.call(model, method, ids[i:i + CHUNK])
            print("  %-22s %d/%d" % (label or method, min(i + CHUNK, total), total), end="\r")
        print("  %-22s %d/%d  done" % (label or method, total, total))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8069")
    ap.add_argument("--db", required=True)
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password", required=True)
    ap.add_argument("--reset", action="store_true",
                    help="delete existing demo records before loading")
    args = ap.parse_args()

    t0 = time.time()
    o = Odoo(args.url, args.db, args.username, args.password)

    if not o.call("ir.module.module", "search_count",
                  [("name", "=", "sevens_auto"), ("state", "=", "installed")]):
        raise SystemExit("The sevens_auto module is not installed in this database.")

    if args.reset:
        print("resetting existing data...")
        for model in ("sevens.deal", "sevens.vehicle.cost", "sevens.vehicle"):
            ids = o.call(model, "search", [])
            if ids:
                o.call(model, "unlink", ids)
                print("  removed %d %s" % (len(ids), model))

    # ------------------------------------------------------------------
    # reference maps
    # ------------------------------------------------------------------
    branches = {b["code"]: b["id"] for b in o.search_read("sevens.branch", [], ["code"])}
    makes = {m["name"]: m["id"] for m in o.search_read("sevens.vehicle.make", [], ["name"])}
    models_rows = o.search_read("sevens.vehicle.model", [], ["name", "make_id"])
    vmodels = {(r["make_id"][1], r["name"]): r["id"] for r in models_rows}
    if not branches or not makes:
        raise SystemExit("Catalogue data missing. Reinstall/upgrade the sevens_auto module.")

    country_sa = o.call("res.country", "search", [("code", "=", "SA")], limit=1)
    country_sa = country_sa[0] if country_sa else False

    # ------------------------------------------------------------------
    # salespeople
    # ------------------------------------------------------------------
    print("salespeople...")
    group_agent = o.call("ir.model.data", "check_object_reference",
                         "sevens_auto", "group_sevens_agent")[1]
    group_user = o.call("ir.model.data", "check_object_reference", "base", "group_user")[1]
    sp_rows = read_csv("salespeople.csv")
    login_to_uid = {}
    for row in sp_rows:
        existing = o.call("res.users", "search", [("login", "=", row["login"])], limit=1)
        if existing:
            login_to_uid[row["login"]] = existing[0]
            continue
        uid = o.call("res.users", "create", {
            "name": row["name"],
            "login": row["login"],
            "password": "sevens-demo-2026",
            "group_ids": [(6, 0, [group_user, group_agent])],
        })
        login_to_uid[row["login"]] = uid
    print("  %d salespeople ready" % len(login_to_uid))

    # ------------------------------------------------------------------
    # partners
    # ------------------------------------------------------------------
    print("partners...")
    partner_rows = read_csv("customers.csv")
    existing = {p["ref"]: p["id"] for p in o.search_read(
        "res.partner", [("ref", "like", "CUST")], ["ref"])}
    existing.update({p["ref"]: p["id"] for p in o.search_read(
        "res.partner", [("ref", "like", "SUPP")], ["ref"])})
    to_create = [r for r in partner_rows if r["ref"] not in existing]
    vals = [{
        "ref": r["ref"],
        "name": r["name"],
        "is_company": r["is_company"] == "1",
        "street": r["street"] or False,
        "city": r["city"] or False,
        "phone": r["phone"] or False,
        "country_id": country_sa,
    } for r in to_create]
    new_ids = o.create_many("res.partner", vals, "partners") if vals else []
    for r, pid in zip(to_create, new_ids):
        existing[r["ref"]] = pid
    # Odoo 20 computes is_company from the VAT number and overrides the value
    # passed to create(), so set it once the partners exist.
    company_ids = [existing[r["ref"]] for r in partner_rows if r["is_company"] == "1"]
    if company_ids:
        o.call("res.partner", "write", company_ids, {"is_company": True})
    partner_by_ref = existing
    partner_by_name = {r["name"]: partner_by_ref[r["ref"]] for r in partner_rows}

    # ------------------------------------------------------------------
    # vehicles
    # ------------------------------------------------------------------
    print("vehicles...")
    veh_rows = read_csv("vehicles.csv")
    veh_vals, veh_refs = [], []
    for r in veh_rows:
        make_id = makes.get(r["make"])
        model_id = vmodels.get((r["make"], r["model"]))
        if not make_id or not model_id:
            raise SystemExit("Unknown make/model: %s %s" % (r["make"], r["model"]))
        veh_vals.append({
            "vin": r["vin"],
            "plate_number": r["plate_number"],
            "make_id": make_id,
            "model_id": model_id,
            "model_year": int(r["model_year"]),
            "trim": r["trim"],
            "exterior_color": r["exterior_color"],
            "mileage_km": int(r["mileage_km"]),
            "transmission": r["transmission"],
            "fuel_type": r["fuel_type"],
            "condition": r["condition"],
            "origin": r["origin"],
            "branch_id": branches[r["branch_code"]],
            "acquisition_channel": r["acquisition_channel"],
            "supplier_id": partner_by_name.get(r["supplier"], False),
            "purchase_date": r["purchase_date"],
            "purchase_cost": float(r["purchase_cost"]),
            "asking_price": float(r["asking_price"]),
            "state": "draft",
        })
        veh_refs.append(r["ref"])
    veh_ids = o.create_many("sevens.vehicle", veh_vals, "vehicles")
    veh_id_by_ref = dict(zip(veh_refs, veh_ids))

    # ------------------------------------------------------------------
    # reconditioning costs
    # ------------------------------------------------------------------
    print("reconditioning costs...")
    cost_rows = read_csv("vehicle_costs.csv")
    cost_vals = [{
        "vehicle_id": veh_id_by_ref[r["vehicle_ref"]],
        "date": r["date"],
        "cost_type": r["cost_type"],
        "description": r["description"],
        "amount": float(r["amount"]),
    } for r in cost_rows]
    o.create_many("sevens.vehicle.cost", cost_vals, "cost lines")

    # every unit goes on sale through the module's own action
    print("listing vehicles for sale...")
    o.act("sevens.vehicle", "action_list_for_sale", veh_ids, "list for sale")

    # ------------------------------------------------------------------
    # deals
    # ------------------------------------------------------------------
    print("deals...")
    deal_rows = read_csv("deals.csv")
    deal_rows.sort(key=lambda r: r["deal_date"])
    deal_vals, deal_meta = [], []
    for r in deal_rows:
        deal_vals.append({
            "vehicle_id": veh_id_by_ref[r["vehicle_ref"]],
            "customer_id": partner_by_ref[r["customer_ref"]],
            "salesperson_id": login_to_uid[r["salesperson_login"]],
            "deal_date": r["deal_date"],
            "payment_method": r["payment_method"],
            "discount_amount": float(r["discount_amount"]),
            "sale_price": float(r["sale_price"]),
            "has_trade_in": r["has_trade_in"] == "1",
            "trade_in_value": float(r["trade_in_value"] or 0),
            "lost_reason": r["lost_reason"] or False,
            "state": "draft",
        })
        deal_meta.append(r["state"])
    deal_ids = o.create_many("sevens.deal", deal_vals, "deals")

    won = [i for i, st in zip(deal_ids, deal_meta) if st == "delivered"]
    lost = [i for i, st in zip(deal_ids, deal_meta) if st == "cancelled"]
    confirmed = [i for i, st in zip(deal_ids, deal_meta) if st == "confirmed"]

    print("running the sales workflow...")
    if won:
        o.act("sevens.deal", "action_confirm", won, "confirm won")
        o.act("sevens.deal", "action_deliver", won, "deliver")
    if lost:
        o.act("sevens.deal", "action_cancel", lost, "mark lost")
    if confirmed:
        o.act("sevens.deal", "action_confirm", confirmed, "confirm open")

    # ------------------------------------------------------------------
    # summary
    # ------------------------------------------------------------------
    print("-" * 52)
    for state in ("draft", "in_stock", "reserved", "sold"):
        print("  vehicles %-10s %4d" % (
            state, o.call("sevens.vehicle", "search_count", [("state", "=", state)])))
    for state in ("draft", "confirmed", "delivered", "cancelled"):
        print("  deals    %-10s %4d" % (
            state, o.call("sevens.deal", "search_count", [("state", "=", state)])))
    print("  elapsed %.1fs" % (time.time() - t0))
    print("done.")


if __name__ == "__main__":
    main()
