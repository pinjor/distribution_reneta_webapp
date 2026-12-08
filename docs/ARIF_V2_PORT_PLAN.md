# arif-v2: the v1 release work rebuilt on the manager's `new-version`

## Why
The v1 release work (branch `arif`, Phases 0–9) was started from `main` (19 Nov) by mistake. The manager's `new-version` branch is the real base: it has his UI (theme, layout, login, dashboard, components) and his modules. On 2026-12-08 a merge of `arif` into `new-version` overwrote his work. It was undone: `new-version` is back at the manager's version (cdf20ad), and so is the staging database.

`arif-v2` starts from `new-version` and brings the `arif` work in **without changing his design**.

## Rules for this port
1. **His UI wins.** Theme, colours, layout and components stay exactly as he made them. From `arif`, only behaviour comes across: real API calls instead of mock data, approve/validate actions, permission checks, validation and error states. New screens are built from his components.
2. **Our business rules win** where both sides implement the same logic: pricing, FEFO, the stock ledger, statuses, collections and deposits, permissions, numbering. These are the money and stock fixes tested in Phases 2–9.
3. **His modules stay** where they don't clash with those rules: opening stock, the LogiCollect field API, the Sample/Gift and Export drafts, the isolated warehouse workflow. Where a module writes stock or money, it is routed through our services.
4. **One migration chain:** his `d4 → f2 → f3`, then ours, `0001_baseline … 0008`. `0001_baseline` only adds missing tables and columns, so the staging database (at `f3_export_draft`) upgrades in place.
5. Staging is not deployed until `arif-v2` is complete and the user has tested it locally. Then `arif-v2` is merged into `new-version`.

## Steps
| # | Step | Done when |
|---|---|---|
| 1 | **Backend:** bring `arif`'s routers, services, models and core in; keep his extra modules working on top; chain the migrations after `f3_export_draft` | Our test suite and his remaining tests pass; the app starts |
| 2 | **Database:** rehearse the upgrade on a copy of the staging schema (his `f3` database) | `alembic upgrade head` succeeds; his data is still there |
| 3 | **Web infrastructure:** `api.ts`, `AuthContext`, permissions-filtered menu, routes. His look stays | `tsc` 0 errors; the app runs |
| 4 | **Web screens:** for each of the 52 screens both of us changed, port our functional changes into his version | Each screen works against the new backend, in his design |
| 5 | **New screens from `arif`** (Data Import, Receivables, stock-out approvals, users, …), built with his components | Same look as his screens |
| 6 | **Checks:** pytest, vitest, `npm run build`, lifecycle check, consistency check; the mobile app against the local stack | All green |
| 7 | **User manual testing** on the local stack (`docs/MANUAL_TESTING_GUIDE.md`) | User signs off |
| 8 | Merge `arif-v2` into `new-version` (deploys staging) | Staging live on the rebuilt version |

`arif` stays as the reference copy of the v1 work. `main` is never touched.
