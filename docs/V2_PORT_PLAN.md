# develop: the v1 release work rebuilt on the manager's `new-version`

## Why
The v1 release work (branch `archive/v1`, Phases 0–9) was started from `main` (19 Nov) by mistake. The manager's `new-version` branch is the real base: it has his UI (theme, layout, login, dashboard, components) and his modules. On 2026-12-08 a merge of `archive/v1` into `new-version` overwrote his work. It was undone: `new-version` is back at the manager's version (cdf20ad), and so is the staging database.

`develop` starts from `new-version` and brings the `archive/v1` work in **without changing his design**.

## Rules for this port
1. **His UI wins.** Theme, colours, layout and components stay exactly as he made them. From `archive/v1`, only behaviour comes across: real API calls instead of placeholders, approve/delete actions, validation. New screens from `archive/v1` keep working inside his layout.
2. **Our business rules win** where both sides implement the same logic: pricing, FEFO, the stock ledger, statuses, collections and deposits, permissions, numbering. These are the money and stock fixes tested in Phases 2–9.
3. **His modules stay**: opening stock, the Sample/Gift and Export drafts, the isolated warehouse workflow (development entry point only). None of them moves stock in production.
4. **One migration chain:** his `d4 → f2 → f3`, then ours, `0001_baseline … 0008`. `0001_baseline` only adds missing tables and columns, and skips his opening-stock tables, which keep their own chain (`alembic_opening_stock`), as he designed.
5. Staging is not deployed until `develop` is complete and the user has tested it locally. Then `develop` is merged into `new-version`.

## Status (2026-12-09)
| # | Step | State |
|---|---|---|
| 1 | Backend merged | Done. His app factory (`api_app.py`) now carries our routers, the central permission table (`route_policies.py`, with entries added for his modules), error handling that hides internals, and the health check. Our order, delivery, collection, deposit, stock and mobile logic kept; his depot-scoping helpers kept and used. |
| 2 | Database upgrade rehearsed | Done. A copy of his `f3` schema with his demo data was upgraded to `0008`. His data is intact (users, products, 84 orders). The API starts, his schema check passes, and the lifecycle check passed **49/49** on it. |
| 3 | Web infrastructure | Done. His router, layout, sidebar, header, login and dashboard. Our pages added to his routes and menu (Receivables, Data Import, Delivery Returns, Delivery Tracking, Delivery Targets) with permissions. |
| 4 | Web screens | Done. His screens kept; our behaviour ported where his screen lacked it (see below). |
| 5 | Checks | Backend pytest, `tsc` 0 errors, vitest 69/69, `npm run build` OK. |
| 6 | User manual testing on the local stack | **Next** |
| 7 | Merge into `new-version` (deploys staging) | After sign-off |

### Behaviour ported into his screens
- **Receive form:** quantity must be above 0; batch and expiry are required; at least one item is required; the screen is saved before approval so approval posts what the user sees; no double submit; the "Generate Invoice" button, which had no action, is removed.
- **Adjust Stock Entry:** quantities get the right sign (Found adds stock; Write off, Damaged and Expired remove it; a Correction keeps the sign typed). There is one adjustment type per chalan.
- **Stock Adjustment Work List:** Approve (posts through the stock ledger) and Delete (pending only) now call the API, with a confirmation.
- **Stock Management:** a cycle count with a difference creates a pending Correction adjustment for approval, instead of only showing a message.
- **Assigned Order List:** group status shows Rejected or Delivered from the server's flags.
- **Customers:** a customer with orders is deactivated, not deleted, so its memos and dues stay readable.

### Rule changes the manager should know
- **Depot managers can edit master data** (depots, routes, vendors, companies). This follows his routers; they already keep a manager to their own depot.
- **Production secrets must be at least 32 characters.** The API refuses to start in production otherwise.
- **Error messages:** unexpected server errors show a reference number instead of internal details. His deliberate messages (503 "module not available", "The document could not be saved") are shown as written.
- **Picking orders need the warehouse role** (order entry users can no longer create them).
- His tests were updated where they depended on rules that changed (listed in the commit).

## Decisions for the manager
_Resolved by the user on 2026-12-09: card design everywhere (1 → Phase D); Sample/Gift and Export issue stock on approval (done); opening stock both ways with posting (done); header notifications are live (done). See `docs/RELEASE_PLAN.md`._

1. **Sample/Gift and Export.** His screens save drafts (no stock movement; his approval step is development-only). The `archive/v1` stock-out flow (approve, then stock leaves the depot earliest expiry first) exists in the API (`/api/stock-out`) but is not on the menu. Should his screens get an Approve step that issues stock through this flow?
2. **Stock screens' design.** The `main` branch received "ui update" commits on 17–19 Nov (Stock Adjustment, Adjust Stock Entry, Stock Management and others) that are not in `new-version`. `develop` uses the `new-version` design. Confirm that is the design he wants.
3. **Header notifications.** His header shows two fixed example notifications ("Expiry Alert", "Low Stock Warning"). The `archive/v1` header loaded real alerts from the API. Keep his, or switch to real alerts in his design?
4. **Opening stock.** His opening-stock module stays review-only (posting disabled, tables in their own migration chain). Opening stock for go-live can be loaded with Data Import, which posts through the stock ledger.

`archive/v1` stays as the reference copy of the v1 work. `main` is never touched.
