# -*- coding: utf-8 -*-
"""Emit addons/sevens_auto/data/catalog_data.xml from catalog.py."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catalog import BRANCHES, CATALOG  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "addons", "sevens_auto", "data", "catalog_data.xml")


def xmlid(text):
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug


def esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


lines = ['<?xml version="1.0" encoding="utf-8"?>', "<odoo>", '    <data noupdate="1">', ""]
lines.append("        <!-- Showrooms -->")
for name, name_ar, code, city in BRANCHES:
    lines += [
        '        <record id="branch_%s" model="sevens.branch">' % xmlid(code),
        '            <field name="name">%s</field>' % esc(name),
        '            <field name="name_ar">%s</field>' % esc(name_ar),
        '            <field name="code">%s</field>' % esc(code),
        '            <field name="city">%s</field>' % esc(city),
        "        </record>",
    ]
lines.append("")
lines.append("        <!-- Makes -->")
for make, (make_ar, country, models) in CATALOG.items():
    lines += [
        '        <record id="make_%s" model="sevens.vehicle.make">' % xmlid(make),
        '            <field name="name">%s</field>' % esc(make),
        '            <field name="name_ar">%s</field>' % esc(make_ar),
        '            <field name="country_of_origin">%s</field>' % esc(country),
        "        </record>",
    ]
lines.append("")
lines.append("        <!-- Models -->")
for make, (make_ar, country, models) in CATALOG.items():
    for model, model_ar, segment, lo, hi in models:
        lines += [
            '        <record id="model_%s_%s" model="sevens.vehicle.model">' % (xmlid(make), xmlid(model)),
            '            <field name="name">%s</field>' % esc(model),
            '            <field name="name_ar">%s</field>' % esc(model_ar),
            '            <field name="make_id" ref="make_%s"/>' % xmlid(make),
            '            <field name="segment">%s</field>' % segment,
            "        </record>",
        ]
lines += ["", "    </data>", "</odoo>", ""]

with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print("written:", os.path.normpath(OUT))
