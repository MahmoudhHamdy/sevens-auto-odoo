# Install & run

Tested on Odoo 18/19 Community in Docker, PostgreSQL 16, Windows 11.

---

## 1. Mount the addons folder into the Odoo container

The official `odoo` image already has `/mnt/extra-addons` on its addons path, so
the custom module only needs to be mounted there. Recreate the container once:

```powershell
docker rm -f odoo

docker run -d --name odoo --network odoo-net -p 8069:8069 `
  -e HOST=odoo-db -e USER=odoo -e PASSWORD=odoo `
  -v odoo-data:/var/lib/odoo `
  -v "C:/Users/User/GitRepo/sevens-auto-odoo/addons:/mnt/extra-addons" `
  odoo
```

> The database volume `odoo-db-data` is untouched, so existing databases survive.
> Docker Desktop must have file sharing enabled for the `C:` drive
> (Settings → Resources → File sharing).

Check the module is visible to Odoo:

```powershell
docker exec odoo ls /mnt/extra-addons
# expected: sevens_auto
```

### Without Docker

Add the folder to `addons_path` in `odoo.conf` and restart the service:

```
addons_path = /usr/lib/python3/dist-packages/odoo/addons,C:\Users\User\GitRepo\sevens-auto-odoo\addons
```

---

## 2. Install the module

1. Open `http://localhost:8069` and log in.
2. Turn on developer mode: **Settings → General Settings → Developer Tools →
   Activate the developer mode**.
3. **Apps → Update Apps List** (confirm).
4. Clear the default `Apps` filter, search for **Sevens Automotive Trading**, press **Activate**.

An **Automotive** menu appears in the main menu bar.

Command-line alternative:

```powershell
docker exec odoo odoo -d <database> -i sevens_auto --stop-after-init
docker restart odoo
```

---

## 3. Generate the dataset

Needs Python 3.8+ only — no third-party packages.

```powershell
cd C:\Users\User\GitRepo\sevens-auto-odoo\data_generation
python generate_data.py
```

Writes five CSV files to `data_generation/out/`. The seed is fixed, so the output
is identical on every run.

---

## 4. Load the data into Odoo

```powershell
cd C:\Users\User\GitRepo\sevens-auto-odoo\scripts
python load_into_odoo.py --db <database> --username admin --password <your-password>
```

The loader drives the module's real workflow — it lists every unit for sale,
raises each quotation, confirms and delivers the won deals, and marks the lost
ones with a reason — so the finished database looks like one a team produced by
hand. It takes roughly two to four minutes.

`--reset` wipes the vehicles, cost lines and deals first and reloads from scratch.
The eight demo users are created with the password `sevens-demo-2026`.

---

## 5. Run the analysis

```powershell
docker exec -i odoo-db psql -U odoo -d <database> < ..\sql\kpi_queries.sql
```

Or from inside Odoo: **Automotive → Reporting → Sales Analysis** for the pivot and
graph views of the same figures.

---

## 6. Connect Power BI (optional)

The Odoo container publishes only port 8069; PostgreSQL stays on the internal
Docker network. Publish the database port once to let Power BI read it:

```powershell
docker rm -f odoo-db
docker run -d --name odoo-db --network odoo-net -p 5432:5432 `
  -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres `
  -v odoo-db-data:/var/lib/postgresql/data postgres:16
```

In Power BI: **Get Data → PostgreSQL database**, server `localhost:5432`, database
`<database>`. Use the `sevens_sales_report` view as the fact table, and
`sevens_vehicle`, `sevens_vehicle_model`, `sevens_vehicle_make`, `sevens_branch`
and `res_users` as dimensions.

> Publishing 5432 exposes the database to the local machine. Keep it closed on any
> shared or production host.

---

## Troubleshooting

| Symptom | Cause |
|---|---|
| Module not in the Apps list | Apps list not updated, or developer mode off |
| `ls /mnt/extra-addons` empty | Drive not shared in Docker Desktop, or wrong host path |
| Loader: *module is not installed* | Installed into a different database than `--db` |
| Loader: authentication failed | Wrong master/admin password, or wrong `--db` |
| Views fail to load after an upgrade | Odoo 17 — see the compatibility note in the README |
