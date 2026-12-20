# -*- coding: utf-8 -*-
"""Convert the module's XML from Odoo 18/19 syntax back to Odoo 17.

Odoo 18 renamed the list view tag and replaced the chatter boilerplate with a
single tag. Running this makes the same module installable on 17.0.

    python downgrade_to_odoo17.py            # convert
    python downgrade_to_odoo17.py --check    # report only, change nothing
"""
import argparse
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "..", "addons", "sevens_auto")

CHATTER_17 = """<div class="oe_chatter">
                    <field name="message_follower_ids"/>
                    <field name="activity_ids"/>
                    <field name="message_ids"/>
                </div>"""

RULES = [
    (re.compile(r"<list\b"), "<tree"),
    (re.compile(r"</list>"), "</tree>"),
    (re.compile(r'view_mode">list'), 'view_mode">tree'),
    (re.compile(r"column_invisible="), "invisible="),
    (re.compile(r'<t t-name="card">'), '<t t-name="kanban-box"><div class="oe_kanban_global_click">'),
    (re.compile(r"</t>\s*</templates>"), "</div></t>\n                </templates>"),
    (re.compile(r"<chatter\s*/>"), CHATTER_17),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    touched = 0
    for root, _dirs, files in os.walk(ADDON):
        for fn in files:
            if not fn.endswith(".xml"):
                continue
            path = os.path.join(root, fn)
            original = open(path, encoding="utf-8").read()
            text = original
            for pattern, replacement in RULES:
                text = pattern.sub(replacement, text)
            if text != original:
                touched += 1
                rel = os.path.relpath(path, ADDON)
                if args.check:
                    print("would change: %s" % rel)
                else:
                    open(path, "w", encoding="utf-8").write(text)
                    print("converted: %s" % rel)
    print("%d file(s)%s" % (touched, " would change" if args.check else " converted"))
    if not args.check and touched:
        print("Remember to set the manifest version to 17.0.1.0.0 before installing.")


if __name__ == "__main__":
    main()
