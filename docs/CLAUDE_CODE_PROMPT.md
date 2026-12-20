# Handoff prompt for Claude Code

Paste everything below the line into Claude Code, started from
`C:\Users\User\GitRepo\sevens-auto-odoo`.

---

You are working in an existing, finished repository at
`C:\Users\User\GitRepo\sevens-auto-odoo`. The code is written and committed. Your
job is to **deploy and verify it on this machine**, not to redesign it.

## Context

The repo is an Odoo portfolio project: a custom Odoo application for a vehicle
trading company (`addons/sevens_auto`), a deterministic dataset generator
(`data_generation/`), an XML-RPC loader (`scripts/load_into_odoo.py`), and an
analytics layer (`sql/kpi_queries.sql`). Read `README.md` and `docs/INSTALL.md`
first — they describe the design and the install steps.

The module has already been verified on a clean Odoo 18.0 Community instance
elsewhere. What has **not** been done is installing it on this machine.

## Environment

- Windows 11, PowerShell. Use PowerShell syntax (backtick for line continuation, not `\`).
- Docker Desktop is running. Containers: `odoo` (web, port 8069) and `odoo-db`
  (PostgreSQL 16), both on the Docker network `odoo-net`.
- Odoo is reachable at `http://localhost:8069`.
- Python 3 is on PATH. The generator and loader need **no third-party packages**.

## Tasks

Work through these in order. Verify each before moving on, and stop and report if
a step fails rather than working around it.

**1. Determine the Odoo version.**

```powershell
docker exec odoo odoo --version
```

If it reports **17.0**, run `python scripts/downgrade_to_odoo17.py` and change
`"version"` in `addons/sevens_auto/__manifest__.py` to `17.0.1.0.0` before
installing. For 18.0 or 19.0, change nothing. If the views later fail to load on
19.0 with a tag or attribute error, fix the specific tag and tell me exactly what
you changed and why — do not rewrite whole view files.

**2. Mount the addons folder into the Odoo container.**

The container must be recreated to add the volume. Preserve the existing
`odoo-data` volume and do not touch `odoo-db` or its `odoo-db-data` volume — the
user's databases live there.

```powershell
docker rm -f odoo
docker run -d --name odoo --network odoo-net -p 8069:8069 `
  -e HOST=odoo-db -e USER=odoo -e PASSWORD=odoo `
  -v odoo-data:/var/lib/odoo `
  -v "C:/Users/User/GitRepo/sevens-auto-odoo/addons:/mnt/extra-addons" `
  odoo
```

Verify with `docker exec odoo ls /mnt/extra-addons` — it must list `sevens_auto`.
If it is empty, the `C:` drive is not shared in Docker Desktop
(Settings → Resources → File sharing); tell me instead of guessing another path.

**3. Find the database name and install the module.**

```powershell
docker exec odoo-db psql -U odoo -l
```

Ask me which database to use if there is more than one. Then:

```powershell
docker exec odoo odoo -d <database> -i sevens_auto --stop-after-init
docker restart odoo
```

Read the install output carefully. A traceback means the install failed even if
the command exits quietly — check `docker logs odoo --tail 80`.

**4. Generate the dataset.**

```powershell
python data_generation\generate_data.py
```

Expected output: 620 vehicles, 1,287 cost lines, 1,057 deals, 293 partners,
8 salespeople. The seed is fixed — if your numbers differ, something is wrong;
stop and report.

**5. Load the data.**

```powershell
python scripts\load_into_odoo.py --db <database> --username admin --password <password>
```

Ask me for the admin password; do not guess it or read it from a file. Add
`--reset` only when re-running after a failure.

**6. Verify.** The loader prints a summary. It must match:

| Check | Expected |
|---|---|
| vehicles sold | 538 |
| vehicles in stock + reserved | 82 |
| deals delivered | 538 |
| deals cancelled | 508 |

Then run the analytics and confirm the headline figures:

```powershell
Get-Content sql\kpi_queries.sql | docker exec -i odoo-db psql -U odoo -d <database>
```

Query 1 must return 538 units, revenue 40,978,960, gross margin 4,242,210,
avg margin 9.93%, avg days to sell 79.0. All ten queries must run without an
error. **If any figure differs from the README, do not edit the README to match —
report the discrepancy to me.**

**7. Report back** with: the Odoo version, the database used, the loader summary,
whether all ten queries ran clean, and anything you had to change.

## Rules

- Do not change business logic, field definitions, the generator's parameters or
  the seed. The numbers in `README.md` and `docs/CASE_STUDY_AR.md` are derived
  from them and are already published in the case study.
- Do not commit `data_generation/out/*.csv` — `.gitignore` already excludes them.
- If you change a source file, commit it with a message saying what broke and how
  you fixed it.
- Do not create, drop or restore any database other than the one I name.
- Do not push to any remote without asking.
