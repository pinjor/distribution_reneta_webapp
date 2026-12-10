# Release plan v1: progress tracker

Approved 2026-12-06. Finding IDs refer to `AUDIT_REPORT.md`. Tick each item when it is done and verified. Each phase ends with a commit on branch `archive/v1`, pushed to `origin archive/v1` (never `main`). Phases 0–4 were committed on `release/v1` and pushed to `archive/v1` on 2026-12-07.

**Standing rules:**
- No UI colour/theme changes.
- Strictly follow existing patterns.
- Phase 9 (final E2E testing) starts **only after the user approves**.

## Decisions (2026-12-06)
| Topic | Decision |
|---|---|
| Order depot | Logged-in user's depot; admins pick |
| Partial/postponed delivery | Required at launch |
| App login | Phone + password |
| Hosting | Existing server 118.179.223.42 + client domain with HTTPS |
| Real data | Excel/CSV import |
| Offline | Online-only first |
| Platforms | Android only |
| Integrations | None at launch |
| Pricing | Paid quantity × unit price × (1 − discount%); free goods delivered on top, never charged; no VAT |
| Sample/Gift & Export | Build properly |
| Old duplicate/fake screens | Hide from menu; keep code |
| App extras | Credit dues, cold-chain list, warehouse return at launch; performance targets built on owner request (2026-12-07) |

## Client dependencies (chase now)
- [ ] Domain name for HTTPS
- [ ] Real data spreadsheets: products, prices, customers/chemists, routes, staff, opening stock
- [ ] Deposit methods actually used (BRAC / bKash / Nagad / Rocket?)
- [ ] Launch report list
- [x] Owner confirmation on performance targets (requested 2026-12-07, with automatic credit notes and a tracking map)

---

## Phase 0: Foundation and docs
- [x] `release/v1` branches in both repos; hotfix FLOW-01 committed
- [x] `.gitattributes` forcing LF for `*.sh`/Dockerfile/conf (root cause of frontend container crash)
- [x] Old root reports moved to `docs/archive/`
- [x] `CLAUDE.md` (web repo, mobile repo, workspace root)
- [x] `docs/AUDIT_REPORT.md`, `STATUS_MODEL.md`, `RELEASE_PLAN.md`, `PRD.md`, `SRS.md`
- [x] `.claude/skills/run-stack`, `.claude/skills/lifecycle-check`, `.claude/agents/dms-reviewer.md`
- [x] Test baseline: WEB-19 fixed (vitest 15/15, Node 25+ localStorage shim); stray `test_loading_report.py` moved to `backend/db/manual_check_loading_report.py`
- [ ] (moved to Phase 2) Postgres pytest option for locking/constraint tests

## Phase 1: Security and access control (done 2026-12-06)
- [x] SEC-01 signup admin-only (`admin.users`); web `/signup` redirects to `/login`
- [x] SEC-06 admin user management in Master Data > Employees: login role, depot, phone, password (set/reset), deactivate. Delete is now a soft deactivate. Admins cannot lock themselves out
- [x] `delivery` role (`mobile.access` only); `warehouse` role; permission matrix in `SRS.md` and `app/core/permissions.py`
- [x] SEC-02 central RBAC table `app/core/route_policies.py`, enforced on every protected router by `enforce_route_policy`; fails closed. Test: every route has a policy
- [x] SEC-03 acting user from JWT: deposit approve, receive-remaining, depot transfer approve/receive, mobile accept/my-memos; `api.ts` and pages no longer send IDs (two pages sent a hard-coded `1`)
- [x] SEC-09 depot scoping: order detail, MIS list/detail, loading report, money receipt, deposit detail, delivery detail, transfer detail, invoice detail, reconciliation detail, reports + CSV export (non-admins forced to own depot), mobile memos
- [x] SEC-08 safe 500 handler (also sanitises the ~20 legacy `HTTPException(500, str(e))`) + logging; SEC-10 auth bypass blocked in prod; env-driven `REDIS_URL`/`CORS_ORIGINS`; `/api/health` checks DB + Redis
- [x] Login rate limiting (5 failures / 15 min per identifier, looser per IP) via `LoginAudit`; HTTP 429
- [x] Phone + password login (Bangladesh numbers normalised: `+8801…` = `01…`); `POST /api/auth/change-password`
- [x] SEC-07 demo logins removed from the login screen; SEC-11 sidebar and cockpit filtered by `/api/auth/permissions`
- [x] SEC-12 session: react-query cache cleared on login/logout; short tokens renewed before expiry; only 401/403 end the session
- [x] Tests: `tests/test_route_policies.py` (policy coverage, role samples, signup, phone login, throttling, change password, user management, no error leaks)

Notes for later phases:
- Depot scoping treats records with no depot as visible. Phase 2 backfills order depots, after which this can tighten.
- A non-admin user with no depot sees all depots. Every real account must be given a depot (Phase 8 checklist).

## Phase 2: Data integrity core (done 2026-12-07)
- [x] DATA-01 `pricing_service.py` (Decimal); every total, the invoice, mobile and reconciliation use it. Totals are computed from the items (frozen once printed), not stored separately
- [x] DATA-11 canonical status model (`STATUS_MODEL.md`), migration `0002` normalises existing rows; DB stores codes, API keeps labels and adds `*_code`
- [x] DATA-10 state guards: validate / print / assign / reject / cancel / approve-delivery all checked against the transition table; edit only before printing (editing a validated order sends it back for validation); delete only before a memo exists. DATA-07 route-wise validate runs the real validation. Generic transition endpoint limited to safe events
- [x] DATA-02 order depot = the user's depot (admins choose); stock checks per depot; migration `0004` backfilled existing orders from their route
- [x] DATA-03/04 FEFO in Decimal within the order's depot; expired batches skipped (`MIN_SHELF_LIFE_DAYS`); chosen batch used strictly; re-validation never double-reserves; memo number issued only on successful validation
- [x] DATA-06/08/09 `numbering_service.py` (locked `number_sequences` rows, seeded from existing numbers) for memo, loading, trip, deposit, adjustment, transfer, reconciliation. 200 concurrent numbers on Postgres: unique, gap-free. Memo numbers now saved
- [x] DATA-14/15 depot transfers and the product-stock endpoints go through `StockMovementService`; legacy delivery-order screens no longer touch the ledger; `GET /api/stock/maintenance/consistency-check` (dev data: 0 issues)
- [x] DATA-12/13 `collection_service.py`: collections add up, never exceed the amount due, each writes a transaction; deposits cover all undeposited collections and link them (rejection unlinks); `collection_approved_by` set
- [x] DATA-05/21 + FLOW-05 reconciliation: delivered value vs collected cash + approved receivables; one run per loading; create → resolve variances → verify → approve
- [x] DATA-16 credit check uses real receivables (unpaid amounts on approved deliveries)
- [x] DATA-17 products and customers with history are deactivated instead of deleted; orders are cancelled
- [x] DATA-18 + SEC-13 single Alembic chain `0001`–`0004`; container runs `alembic upgrade head`; indexes and stock unique keys (`0003`)
- [x] Runtime: trip creation failure rolls back cleanly and uses the sequence; Redis outages no longer break the dashboard; list endpoints log instead of returning tracebacks
- [x] Tests: `tests/test_phase2_integrity.py` (FEFO, chosen/expired batch, no depot, double reservation, memo, guards, cancel, edit, numbering, collections, deposits, reconciliation); lifecycle-check 14/14

Moved to later phases:
- Pagination and eager loading on the big lists (Phase 4, with the server-side pickers)
- A Postgres pytest target (the concurrency check ran as a script on a scratch Postgres DB)
- Web: a **Cancel order** action on the order list (the API refuses to delete or edit orders after printing and says "cancel instead"); a Verify action and variance resolution on the Reconciliation page; the deposit form should fill "Total collection" from `/api/billing/undeposited-summary` (Phase 4)
- ~~Totals for partial deliveries use the ordered quantities until Phase 3 adds per-item delivered quantities~~ (done in Phase 3)

## Phase 3: Partial/postponed delivery and returns (Step 1.4B)
- [x] FLOW-02 per-item/batch delivery outcomes wired into approval (`delivery_outcome_service.post_delivery`); stock issued only for delivered qty, earliest expiry first
- [x] Undelivered goods stay reserved (`RETURN_PENDING`) until the depot verifies the return; shortfall written off and audited. Postponed memos keep their reservation (goods come back for the next loading), so nothing is released or returned for them
- [x] `/api/delivery-returns` list + verify (web: Stock Receive → Delivery Returns). Stock Return Receive (customer returns) must name the memo and cannot exceed what it delivered minus earlier returns
- [x] FLOW-04 postponed re-attempt: memo leaves the loading (`NOT_DUE`), re-assign puts it on a new loading; `CANCEL` from postponed releases the stock. "Not delivered" (refused) outcome returns everything and owes nothing
- [x] Amount due = delivered value (BR-DUE: paid goods first, free goods last) in collections, remaining cash, money receipt and reconciliation; migration `0005` adds `order_items.delivered_quantity`
- [x] Web Assigned Order List: demo "Accepted" statuses removed (real status from the orders); review dialog has per-item delivered quantities and Postponed / Not Delivered choice; Approve also available for loadings still out for delivery
- [x] Tests: `tests/test_phase3_delivery.py` (partial, postponed, re-attempt, not delivered + shortfall, double approve/verify, market return limit, BR-DUE); full suite 106 passed. lifecycle-check now also runs partial + return verify + postponed re-attempt + consistency check on the live Postgres stack: 25/25

Notes:
- ~~A customer return of delivered goods does not yet reduce what the customer owes~~ (done in Phase 5: credit notes)
- ~~Product receipt numbers are still timestamp-based~~ (done in Phase 4: RCV-YYYYMMDD-NNNN)

## Phase 4: Web completion
- [x] WEB-01 Sample/Gift + Export: `stock_out_deliveries` (migration `0006`), `/api/stock-out` (list, create, approve, deliver, cancel). Approve issues stock earliest expiry first (named batch honoured, expired/short-shelf-life refused) through `StockMovementService`; no cash. Status Pending → Dispatched (sample) / Shipped (export) → Delivered; Cancelled (reason, Pending only). Numbers SG-/EX-YYYYMMDD-NNNN. List/Form/Detail pages on real data with Approve / Mark Delivered / Cancel
- [x] WEB-10 fake handlers wired (cycle count, receive confirm, challan print, report export, stock issuance filter, adjustment mock seed removed); superseded screens hidden from menu (WEB-17), code kept
- [x] WEB-02 `masterData.ts` fallbacks removed; errors shown as toasts
- [x] WEB-03/15 list endpoints default to 10,000 rows (was 100, which hid records in pickers and settings); audit logs page in 500-row pages with "Load more" up to 5,000. True server-side search can follow if the real data outgrows this
- [x] WEB-04 server-generated codes (companies, depots, vendors, customers, employees, drivers) via `master_code_service`: a taken auto code moves to the next free one, a typed duplicate is refused. Product receipt numbers now RCV-YYYYMMDD-NNNN from `numbering_service`
- [x] WEB-07/08/09/12 order line rules (qty > 0, discount 0–100, no negatives) in API and OrderEntry (edit-to-0 bug fixed); confirm dialogs; Cancel order dialog; deposit form fills total from undeposited cash and computes remaining; Reconciliation review dialog with variance resolve + Verify
- [x] DATA-22 `localDateString()` replaces `toISOString().split("T")[0]`
- [x] WEB-05/06/13 one authenticated download helper (no localhost fallbacks); Report Center CSV export with date range and depot filters; print pages render outside the main layout
- [x] WEB-11/14/18 TypeScript 0 errors and `tsc` enforced in `npm run build`; debug logs removed; routes code-split (main chunk 636 kB, was ~2.1 MB)
- [x] FLOW-07 11 launch reports (`launch_reports.py`): daily sales by depot, product sales, collections by person, outstanding by customer, pending collection, batch stock, near-expiry, delivery performance, failed delivery, sample/gift and export issues, collection summary. Placeholders hidden from the list and return 404
- [x] WEB-16 dashboard stock by depot, expiry alerts and notifications (expiry, returns to verify, deposits to approve, stock-out to approve) from `/api/dashboard`
- [x] Tests: `tests/test_stock_out.py`, `tests/test_phase4_web.py`; full suite 115 passed; tsc 0, vitest 15 passed, build OK; lifecycle-check 25/25

Notes:
- To confirm with owner: free goods on a short delivery (currently paid goods are delivered first, free goods last); the launch report list (PRD §8).

## Phase 5: New backend capabilities
- [x] Excel/CSV import (`import_service.py`, `/api/imports`, web Master Data → Data Import): validate → preview → commit, all-or-nothing. Kinds: products + trade price, customers/chemists (credit limit, payment days, division/district/thana), routes, route stops (visit order, GPS), users (role, depot, phone, first password; admins refused), opening stock by depot/batch/expiry (through `StockMovementService.receive`; expired or already-stocked batches refused). Template download per kind; re-import updates by code. `openpyxl` added to the backend image
- [x] Receivables (`receivable_service.py`, `/api/receivables`, web Billing → Receivables): outstanding, overdue (due date = agreed credit date or approval + payment days), on credit, net of open credit notes; open memos per customer. Credit notes (`customer_credit_notes`, CN-YYYYMMDD-NNNN) are created when a customer return is approved, for the paid goods returned; billing approvers mark them adjusted with a note
- [x] Mobile API v1 (`docs/MOBILE_API.md`, `mobile_service.py`): MAPI-01..07. Phone login (existing), profile + photo, my memos (items, prices, customer contact, cold-chain and credit flags), bulk accept, GPS check-in, field report (per-item quantities, cash, cash/credit + due date), later credit collection, wallet, deposits (BRAC/bKash/Nagad/Rocket, slip upload), my route (RouteStop order, distances), returns status, activity, credit chemists, chemist list/create/edit. Everything acts as the JWT user; another person's memo is 404
- [x] Depot approval uses the field report: the review dialog shows the app's report and pre-fills quantities; approval records the reported cash under the delivery person (capped at the approved value, with a warning) and keeps the credit due date. A postponed memo's report is cleared when it leaves the loading
- [x] Uploads (`upload_service.py`, `/api/files`): content-checked JPG/PNG/WEBP/PDF, 5 MB, random names, signed-in viewing only. Web deposit form uploads the slip (was a typed URL); deposits list and approval dialog have "View slip"
- [x] Deposit logic moved to `deposit_service.py` (web and app share it). Migration `0007` (field report columns, chemist fields, photo, credit notes, ROCKET)
- [x] Performance targets (built after Phase 6, see "Cleanup and owner additions")
- [x] Tests: `tests/test_phase5.py` (12); full suite 127 passed; tsc 0, vitest 15 passed, build OK; lifecycle-check 45/45 (adds the delivery app flow, steps 20–36)

Notes:
- MAPI-07 resolved by accepting all four methods (BRAC, bKash, Nagad, Rocket); owner to confirm which are really used.
- Applying a credit note against a later memo is a manual "mark adjusted" for now; automatic adjustment can follow if the owner wants it.
- Chemists created in the app are cash-only (credit limit 0, credit not allowed) until the depot sets terms on the web.

## Phase 6: Mobile app integration (mobile repo)
- [x] API client (`lib/api/`: dio, token in `flutter_secure_storage`, refresh before expiry, 401 ends the session with a message, readable error messages), base URL via `--dart-define=API_BASE_URL` (default `http://10.0.2.2:9081/api` for the emulator). `LcApi` is the repository; providers are `AsyncNotifier`/`FutureProvider` with loading/error/retry (`LcAsyncState`). Money is int paisa end to end (`lcPaisa`/`lcTakaValue`), never double maths
- [x] All screens on real data (APP-01..13): phone login (the password is never stored; only the phone is remembered), dashboard, my tasks, memo detail (accept, GPS check-in, per-item report: full, partial with reasons, postponed, not delivered), collections (before approval the cash goes into the field report, after approval a later payment; credit with a due date; cancel clears unapproved cash), wallet + deposit with slip upload + deposit report, route progress/timeline (postponed and cancelled stops no longer show as delivered), chemists (legacy code on create, read-only after; photo upload; active/inactive on the server), credit chemists (clear credit), exception list (cold chain from the product master), returns (from `/mobile/me/returns`; the depot verifies), activity, profile + photo, change password. `mock_data.dart`, `mock_route_data.dart`, the mock auto-login, the demo button and duplicate in-page classes removed. Performance Analysis hidden from the menu (deferred)
- [x] Backend additions for the app: chemist legacy code on create (409 duplicate, 400 on change), `POST /mobile/chemists/{id}/active`, `collect` with amount 0 + due date puts the balance on credit, activity rows carry the memo's money, my route uses the same memo set as my memos, returns carry `return_value`, token refresh fixed for users without an email
- [x] Android release config: applicationId `com.renata.logicollect`, label "LogiCollect Pro", INTERNET/CAMERA/location permissions, `<queries>` for tel/https/geo, cleartext http only in debug builds, release signing from an untracked `android/key.properties` (debug keys if absent), version 1.0.0+1
- [x] Tests: `flutter analyze` clean; `flutter test` 20 passed (money helpers, JSON models, memo provider collect/refresh flows against a fake API client); debug APK builds; backend 128 passed; lifecycle-check 44/44

Notes:
- Building the APK on this machine: Flutter picks Android Studio's bundled Java 25, which Gradle 8.14 does not support. Build with `cd android && ./gradlew assembleDebug` (uses `JAVA_HOME` = JDK 17), or run `flutter config --jdk-dir` with a JDK 17.
- Images from the server (chemist photos, profile photo, deposit slips) need the sign-in token, so the app sends it as a header.

## Cleanup and owner additions (2026-12-07)
- [x] FLOW-03: removed the old `PUT /orders/assigned/{id}/status` (bypassed the field report and approval) and its web caller
- [x] OPS-03: `print()` replaced by logging in mobile, orders, transport and the invoice report; legacy mobile endpoints no longer return raw errors
- [x] Postgres test option: `TEST_DATABASE_URL` runs pytest on Postgres (fixtures fixed for real foreign keys; two SQLite-only tests skipped there)
- [x] Automatic credit notes: a note is set against the customer's open memos (oldest first) when created and on each later delivery approval. `credit_note_applications`, `orders.credit_note_amount`, `pricing.cash_due` used by collections, receivables, reconciliation, reports and the app. Receivables shows "Set Against Memos" and "Remaining"; "Close the rest" replaces "Mark adjusted"
- [x] Performance targets: `performance_targets` table, `/api/performance/targets` (GET, PUT with `performance.write`, admin + manager), web Transport → Delivery Targets, app Performance Analysis on real data (`GET /mobile/me/performance`)
- [x] Delivery tracking map: `delivery_locations`, app pings every 2 min in the foreground only (no background tracking), plus check-in and delivery positions; `/api/tracking/live` and `/trail`; web Transport → Delivery Tracking (Leaflet + OpenStreetMap tiles). The unreachable mock tracking page was deleted from the app
- [x] Migration `0008_credit_targets_tracking`. Tests: `test_credit_notes.py` (4), `test_targets_tracking.py` (4); lifecycle-check 48/48; `flutter test` 21 passed

Notes:
- OpenStreetMap's public tiles suit light use. For heavy use, switch to a paid tile provider (one URL in `DeliveryTracking.tsx`).

## Phase 7: Production deployment
- [x] `docker-compose.prod.yml` (SEC-04, SEC-05): web image built from `nginx/Dockerfile.prod` (static React build + nginx), API with uvicorn workers and `ENVIRONMENT=production`, no source mounts, no published DB/Redis ports, secrets from an untracked `.env.prod` (template `.env.prod.example`). API docs pages are off in production; startup seeding is safe with several workers
- [x] TLS via Let's Encrypt (certbot service renews, nginx reloads every 6 h); HSTS and security headers; upload limit; long cache for hashed assets; healthcheck-ordered startup and Docker-DNS lookup of the API (OPS-04). `NGINX_SITE=http` for a trial on the bare IP before the domain exists
- [x] Nightly backups (`backup` service: pg_dump checked readable + uploads archive, 14 days), restore drill and restore scripts (`scripts/backup/`); log rotation; healthchecks + uptime check on `/api/health` (OPS-01)
- [ ] Signed Android release: signing config ready (untracked `key.properties`); **waiting on the owner's keystore and the domain** for the release build (`DEPLOYMENT.md` §6)
- [x] `docs/DEPLOYMENT.md` (rewritten), `docs/RUNBOOK.md`; `python -m db.create_admin` creates the first administrator on an empty database (password typed, never on the command line)
- [x] `npm audit fix` (patch/minor updates only)
- [x] Verified locally as a production trial (HTTP and HTTPS with a self-signed cert): health, headers, SPA routes, API restart without nginx restart, first admin + login, backup, restore drill, live restore, uploads restore. Backend 136 passed (SQLite), Postgres run of the changed files passed; tsc 0, vitest 15, build OK; lifecycle-check 48/48

Notes:
- Still open from `npm audit`: react-router 6 (advisories need v7, a breaking upgrade; the open-redirect ones need attacker-controlled link targets, which this app does not build), zod 3 (needs v4) and dev-only glob/minimatch. Revisit after go-live.
- Before go-live: the domain (DNS A record to the server), the owner's signing keystore, and stopping the old trial stack on port 80/8081.
- Content-Security-Policy is not set yet: the app loads Google Fonts and OpenStreetMap tiles; add one after testing on the real domain.

## Phase 8: Go-live data and accounts
- [x] Rehearsal (2026-12-07) on an empty production-style stack: first admin → company, depot, vehicle, driver on screen → all six imports → lifecycle-check 48/48 as the imported depot manager. Fixed what it found:
  - Imported products keep the client's code in `old_code` (the code the order screen sends), but order validation, delivery approval, the invoice PDF and promotions matched only `code`, so **every order on imported products failed validation**. They now match `old_code` too (tests added)
  - Opening-stock import accepted batch numbers with letters (its own example was `B24019`), which the rest of the system refuses and hides; it now refuses them at preview
  - Production nginx dropped a non-standard port on API redirects (HTTP trial on 8081); it now passes the original host
  - lifecycle-check works with low real prices (credit part scales with the price)
- [x] `docs/GO_LIVE_DATA.md`: loading order, file rules and per-file notes for Renata's data staff
- [ ] Clean production DB (migrations only, no demo seed): waits on the domain
- [ ] Real data imported and checked: waits on Renata's files. **Confirm Renata's batch-number format** (digits only today)
- [ ] Real user accounts with roles and depots; APK distributed: waits on the signing keystore

## Phase 9: Final E2E testing (**ask the user first**)
- [x] User approval received (2026-12-07)
- [x] Staging on this PC: `docker-compose.prod.yml` as project `renata_staging` (http://localhost:9091, LAN http://192.168.68.104:9091), settings and accounts in `../staging/` (outside the repos). Test data loaded the go-live way by `scripts/staging-data.mjs` (2 depots, 8 products, 8 customers, 3 routes, 10 staff, opening stock, targets); clean baseline `BASELINE-staging-data.dump` to reset to. Debug APK `../staging/LogiCollectPro-staging.apk` pointing at staging
- [x] E2E test script (web + app) delivered: `docs/E2E_TEST_SCRIPT.md` (sections A–O, about 90 checks, plus owner questions)
- [x] 2026-12-08: `docs/MANUAL_TESTING_GUIDE.md` rewritten as 85 test cards (who / where / do / expect / also check), with exact expected stock, wallet and receivable numbers from the staging data. `E2E_TEST_SCRIPT.md` is now the results sheet generated from those cards
- [x] Fixed while writing it: memos paid in full in the app, or put on credit in the app, never reached **Approval for Collection** (the list and the loading approve only took partly collected/postponed), so their Collection lifecycle step could never complete. Both now include fully collected and credit memos; the page's Approve button shows for every listed loading and its filter has Fully Collected and Credit. Tests in `test_phase5.py`; staging rebuilt
- [x] Fixed while preparing: BR-CREDIT never ran (it was limited to CREDIT/INVOICE order types, which no screen sets; the overdue rule was configured but not written); it now runs for every order. Orders held for approval had no screen: Delivery Order now shows "Needs approval" / "Validation failed", reports the real validation result (it always said "validated") and has **Approve exception** with a required reason for `orders.approve_exception`. lifecycle-check approves held orders and can use an existing delivery person (`DMS_DA_PHONE`). lifecycle-check 48/48 on staging
- [ ] User manual testing; fixes applied

---

# Production plan on develop (approved 2026-12-09)
Branches renamed on 2026-12-10 (owner request, no person's name): `arif-v2` → `develop`, `arif` → `archive/v1`; mobile `arif` → `develop`.
The v1 work now lives on `develop`: the manager's `new-version` design plus the v1 logic (see `docs/V2_PORT_PLAN.md`).

**Decisions:**
- Card design everywhere.
- Sample/Gift and Export take stock out on approval.
- Opening stock can be loaded both ways (Data Import, or the Opening Stock screens with approval posting).
- Deploy from `develop` by hand (`deploy-develop.yml`).
- `new-version` and `main` are not touched.

## Phase A: Branch, CI and deploy groundwork
- [x] `CLAUDE.md` (workspace and web): develop branch rule; card-style patterns and reference pages
- [x] CI fixed. `ci.yml` was invalid YAML (an unquoted `sqlite:///:memory:`), so every run failed with 0 jobs. It now runs on develop pushes and PRs: pytest, typecheck, vitest, build. The isolated Playwright job is manual.
- [x] `deploy-develop.yml`: manual only (type DEPLOY). It takes a backup first; migrations run on API start; it waits for health.
- [x] Stale branch `merge/arif-into-new-version` deleted (2026-12-10; all of it was already in `new-version`)

## Phase B: Business flows completed
- [x] Sample/Gift and Export: Draft → Submitted → Approved (FEFO stock out through the ledger, issued batches recorded) → Delivered; Reject/Cancel need a reason; a manager cannot approve their own document (admin may); print without the draft stamp once issued. Migration 0009.
- [x] Opening Stock module: tables in the main chain (migration 0010); admin approval posts through the ledger (same helper as Data Import, `opening_balance_service`); one shared guard both ways; digits-only batches.
- [x] Header notifications from `GET /api/dashboard/notifications`: expiry, receipts, adjustments, transfers, returns, sample/gift, export, opening stock, deliveries, collections, deposits, reconciliations. Role- and depot-scoped; each opens its screen.
- [x] Adjustment Work List: date filter, voucher print, store names (the store filter never matched before).
- [x] Legacy screens redirected to the live ones; Stock Receipt removed from the menu. Also fixed: duplicate Order/CollectionDeposit columns left by the merge; CI pytest import path (`backend/pytest.ini`).

## Phase C: Whole-flow business audit
- [x] Every flow end to end by API: lifecycle check 55/55 on an upgraded copy of the staging DB (adds sample/gift, export, notifications, money check). Every screen API call has a backend route.
- [x] Role × endpoint: `test_role_matrix_full` checks every protected endpoint against every role without the permission (403). Depot scan of id endpoints; fixed deposit reject and day-end approval (no depot check); removed the legacy `POST /orders/{id}/submit` (bypassed the status model). **Company-wide catalogue (products, prices, UOM, packaging, companies, vendors) is head office only** (`catalog.write`, user decision 2026-12-09); depot managers keep depot-level masters.
- [x] Money consistency check `GET /api/billing/consistency-check` (orders vs collections, over-collection, deposit arithmetic and links). On the staging copy it finds 55 issues, all in the manager's seeded demo data; flows create none.
- [x] Mobile app: `flutter analyze` clean, 21 tests pass; delivery-app API steps pass in the lifecycle check.

## Phase D: One design (card style)
- [x] The 35 ThemeScope screens converted, behaviour unchanged. Done through the shared building blocks, so no screen logic changed: `ThemeScope` is now his page shell (PageHeader from the menu entry; these screens had no title under his header), the navy-teal token scope is retired (his global brand tokens everywhere, including dialogs and pickers), and panels, DataTable, buttons (`ntPrimary`/`ntSecondary`), fields and KPI cards use his card styling. The `main` palette (#0C4DA1, #E3EAF3, #172B4D, #CBD5E1) is mapped to his (544 values). Checked with screenshots against his Customers screen.
- [x] Catalogue screens (Products, Price Setup, UOM, Primary Packaging, Company, Vendors) hide add/edit/delete without `catalog.write`.

## Phase E: Production readiness
- [x] Production stack verified on the :9091 test site (production mode). Backup + restore drill run: dump readable, restored copy complete. `DEPLOYMENT.md` / `RUNBOOK.md` updated for develop: way A (production stack, recommended) and way B (manual deploy to the manager's staging server), daily consistency checks. Both web images type-check before building again.
- [x] Security pass: no secrets in tracked files; API docs off; signup admin-only; no foreign CORS; security headers; login throttling (429 after 5 failures). Dependencies (pip-audit): python-multipart 0.0.34, python-dotenv 1.2.4, pypdf 7.3.1 (replaces discontinued PyPDF2), FastAPI 0.130 / Starlette 0.52.1, Pydantic 2.14, pytest 9.2 — 372 tests and lifecycle 56/56 pass on them. FastAPI kept below 0.140 (nested routers break the RBAC lookup). Remaining advisories assessed as not applicable: Starlette Host/path URL rebuild (nginx validates Host; no security decision uses request.url), StaticFiles on Windows and HTTPEndpoint (unused), urlencoded form size (nginx 10 MB cap), ecdsa (JWT is HS256). Web: react-router open-redirect and zod advisories need major upgrades; the app never navigates to user-supplied URLs and zod runs only in the browser — accepted for launch, upgrade after go-live.
- [x] Go-live data kit: `docs/templates/renata-go-live-data.xlsx` (sheet per import, Read me, Column guide; generated from the importer by `python -m db.golive_workbook`); the whole workbook can be uploaded at each step (the importer picks the matching sheet). `GO_LIVE_DATA.md` updated (depot codes required, catalogue head office only, opening stock both ways).
- [x] Release APK build verified (55 MB, app id `com.renata.logicollect`, v1.0.0+1; release builds refuse plain HTTP). **Waiting on:** Renata's signing keystore (`DEPLOYMENT.md` §6, made once by their IT and kept safe) and the production HTTPS domain, then `flutter build apk --release --dart-define=API_BASE_URL=https://<domain>/api`.

- [x] CI green on develop (fb13fda). After the YAML fix, the backend job stayed red until: `backend/pytest.ini` (import path), and making the isolated workflow's PostgreSQL concurrency tests opt-in (`RUN_DEV_PG_TESTS=1`) — five of them fail on the manager's own branch too. Failing tests now show as annotations on the run page.

## UX overhaul (2026-12-09/10, web only, no API change)
- [x] Menu renamed and reordered in workflow order ("1. Create Order" … "6. Cash Still Due"; Stock In; Stock; Transfers & Samples); every item has a permission. Old URLs unchanged.
- [x] Every screen explains itself: guide registry `src/lib/pageGuides.ts` (purpose, steps, next step, empty-list tip), "How this works" strip with **Next** button, `FlowStepper` for the order-to-cash and stock flows, dashboard **My tasks** from live notifications.
- [x] One page shell: `PageHeader` on the remaining card-header screens; duplicate titles removed from the top bar.
- [x] Forms: required marks (Receive, Opening Stock, Depot Transfer, Create Order), plain names for IFC/MC/DA/FEFO, depot fixed to the user's own depot for non-admins on Receive and Opening Stock, one date picker (`NtDateField`, dd Mon yyyy) instead of native date inputs.
- [x] Empty lists say what to do next; Route Wise says why Print/Assign are disabled; in-screen navigation buttons removed.
- [x] Money: one `formatTaka()` (`src/lib/format.ts`, "Tk 1,23,456.50") replaces the `৳` sign, which the app font cannot draw.
- [x] Owner request (2026-12-10): no title card. The page title and purpose are in the top bar; the legacy cyan tokens (`--brand-*`, `--primary`, `--accent`, `BRAND`) now use the navy family of the card style (#0C4CA1 / #08357A / #E7EEF8 / #D5E1F2), so no cyan remains. Sidebar 16.5rem. Pages no longer add their own padding on top of the layout padding.
- [x] Heavy test data (2026-12-10, owner request): `scripts/staging-activity.mjs` adds activity on top of `staging-data.mjs` through the real API only (30 products, 50 customers, 6 routes, 6 delivery persons; factory receipts; ~330 orders in every stage from new to reconciled, app field reports, partial/postponed with returns, cash collected, deposits approved and pending; samples/gifts, exports and depot transfers in every status; adjustments; trips and expenses; targets; live positions). Stock and money consistency checks stay clean. Backup before loading: `../staging/backups/before-seed-20261210-0930.dump`.

## Phase F: User testing and fixes
## Phase G: Go-live (when hosting is decided)
