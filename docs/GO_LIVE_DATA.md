# Go-live data: what to prepare and in what order

For the Renata staff who prepare the day-one data, and for whoever loads it. The system starts empty (no demo data). Everything is entered on a few screens, then loaded from Excel or CSV files on **Master Data → Data Import**.

**Ready-made workbook:** `docs/templates/renata-go-live-data.xlsx` has a sheet per import (columns in the order the importer expects, one example row to delete), a "Read me" sheet with the order, and a "Column guide" sheet with every column's meaning. Fill the sheets and upload the **whole workbook** at each import step: the importer reads the sheet that matches the import type. Regenerate it after a column change: `python -m db.golive_workbook docs/templates/renata-go-live-data.xlsx`.

This order was rehearsed on an empty production-style database (2026-12-07). After loading, one order ran through the whole cycle without problems: order, memo, loading, app delivery, cash, credit, deposit and reconciliation.

## Order of loading
| Step | Where | What |
|---|---|---|
| 1 | Server (IT) | First administrator: `python -m db.create_admin` (`DEPLOYMENT.md` §4) |
| 2 | Master Data → Company | Renata Limited |
| 3 | Master Data → Depot | Every depot, each with a **depot code** (required, e.g. `DEPOT-0001`): the import files refer to it |
| 4 | Transport → Vehicles, Drivers | Delivery vans and drivers, per depot |
| 5 | Data Import → Products and prices | **Administrator (head office) only**: products, prices, units, packaging, companies and vendors are company-wide |
| 6 | Data Import → Customers / chemists | |
| 7 | Data Import → Routes | Needs the depot codes |
| 8 | Data Import → Route stops | Needs routes and customers |
| 9 | Data Import → Users and staff | Depot staff and delivery persons. Administrators are made on screen only |
| 10 | Data Import → Opening stock, **or** Stock Receive → Opening Stock | Needs depots and products. Count the stock on the cut-over day. Either way works; a depot/product can only get one opening (the other path refuses it). The screens route the count through an administrator's approval |

Each import is **Download template → fill → Preview → Commit**. Preview shows every problem row by row and changes nothing. Commit loads the whole file or nothing. Loading a file again updates the rows that already exist (matched by code), except opening stock, which loads once per batch.

## Rules for the files
- **Format:** `.xlsx` or `.csv`, first row = the template's column names, at most 20,000 rows and 10 MB per file.
- **Dates:** `YYYY-MM-DD` is safest (e.g. `2027-06-30`). `30/06/2027` also works; an ambiguous date like `05/06/2027` is read as **5 June**.
- **Yes/no columns:** `yes` / `no`.
- **Money:** taka, plain number, no commas or ৳ sign (e.g. `950.00`).
- **Phone numbers:** Bangladesh mobile, any of `01712345678`, `+8801712345678`. Delivery persons log in to the app with this number, so it must be their own and unique.

## Per file
**Products and prices**
- `product_code` is **Renata's own product code**. Staff see and choose this code on orders. The system also gives each product an internal number (`PRD-0001`…); that is normal.
- `trade_price` is the price per unit on memos, without VAT.
- `cold_chain` = `yes` for products that must be kept cold (the app warns the delivery person).

**Customers / chemists**
- Leave `customer_code` blank to have codes made, or give Renata's existing codes (better: orders and reports then match the old records).
- `credit_limit` 0 means no limit check. `payment_days` = days allowed to pay after delivery. `credit_allowed` = `no` for cash-only shops.

**Routes and route stops**
- Each route belongs to one depot (`depot_code` from step 3).
- Route stops give the visit order (`sequence` 1, 2, 3…) of customers on each route. Latitude/longitude are optional; with them the app shows distances.

**Users and staff**
- `role` is one of: `manager`, `user` (order entry), `warehouse`, `transport`, `billing`, `finance`, `delivery`.
- Every person except head-office administrators needs a `depot_code`.
- `password`: a first password of at least 8 characters, or blank to set it on the Employees screen later. Ask everyone to change it after the first sign-in.

**Opening stock**
- One row per depot + product + batch, with expiry date and quantity on hand.
- **Batch numbers are digits only** (e.g. `24019`), the same rule as receipts and orders. A batch with letters is refused at preview. If Renata's batch numbers contain letters, tell the developer **before** go-live: the rule must change in the whole system, not only here.
- Expired batches are refused. A batch that already has stock is refused (no double loading).
- After loading, Inventory → Stock Management shows the stock. `GET /api/stock/maintenance/consistency-check` must report 0 issues.

## Before staff start
- Sign in once as each kind of user (manager, billing, a delivery person in the app) and check they see only their depot.
- Enter one real order end to end with a small quantity, or let the developer run the lifecycle check against a copy of the data, never against production.
- Take a backup (`RUNBOOK.md`): this is the clean day-one state.
