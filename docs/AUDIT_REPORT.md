# Audit report: Renata DMS (web, backend, mobile)

**Date:** 2026-12-06. **Method:** static audit of all three codebases, the backend test suite (62/63 pass), a TypeScript check (69 errors), `flutter analyze` (clean), a match of all 234 web API calls against 266 backend routes (all resolve), and one order driven through the full lifecycle on the local Docker stack.

**Severity:** **C** = critical: wrong money or stock, data loss, security hole, or core flow broken. **H** = high. **M** = medium. **L** = low.
**Phase:** where it is fixed (see `RELEASE_PLAN.md`). Paths are relative to the repo. Backend files are under `backend/`.

---

## SEC: Security and access control
| ID | Sev | Finding | Where | Phase |
|---|---|---|---|---|
| SEC-01 | C | `POST /api/auth/signup` is public; anyone can create an account | `app/routers/auth.py:96` | 1 |
| SEC-02 | C | 35 of ~45 routers only check login, not permission (employees, billing, products, customers, transfers…) | `app/routers/*.py` | 1 |
| SEC-03 | C | Acting user taken from the client: deposit `approver_id`, transfer `approved_by/received_by`, mobile `user_id`, `collection_person_id`; web hard-codes user `1` | `billing.py`, `depot_transfers.py:256,331`, `mobile.py:108`, `src/pages/billing/CollectionDeposits.tsx:594`, `src/pages/delivery/DepotDeliveryList.tsx:167` | 1 |
| SEC-04 | C | ~~Default JWT secret and DB password in compose; prod check never fires (no `ENVIRONMENT=production`)~~ **FIXED** 2026-12-07: `docker-compose.prod.yml` takes secrets from an untracked `.env.prod` and sets `ENVIRONMENT=production`, so the startup check refuses defaults | `docker-compose*.yml`, `app/core/config.py` | done |
| SEC-05 | C | ~~Prod runs Vite dev server + `uvicorn --reload` + source mounts over plain HTTP; Postgres port published~~ **FIXED** 2026-12-07: `docker-compose.prod.yml` serves a static build behind nginx with TLS, uvicorn workers without reload, no source mounts, no published DB/Redis ports | `docker-compose.server.yml`, `docker-entrypoint.frontend.sh`, `backend/Dockerfile` | done |
| SEC-06 | H | No way to assign a system role (admin/manager/…) except seed scripts or SQL | `app/routers/employees.py` | 1 |
| SEC-07 | H | Login page has one-click demo logins incl. admin/admin123 | `src/lib/demoUsers.ts`, `src/components/ui/sign-in-card-2.tsx` | 1 |
| SEC-08 | H | Error handler returns `str(exc)`; some routes return tracebacks | `main.py` handler, `orders.py:179-184,271-277` | 1 |
| SEC-09 | H | Depot scoping missing on many list/detail endpoints; users without depot see all | `app/core/depot_scope.py:33-48`; orders MIS/loading/money-receipt, mobile, billing, stock, transfers, reconciliation, reports | 1 |
| SEC-10 | M | `REQUIRE_AUTH=false` bypass not blocked in production | `app/core/deps.py:52-56` | 1 |
| SEC-11 | M | Sidebar shows every menu to every role | `src/components/layout/AppSidebar.tsx` | 1 |
| SEC-12 | M | Logout doesn't clear react-query cache; token never refreshed; network/500 errors log the user out | `src/contexts/AuthContext.tsx`, `src/App.tsx` | 1 |
| SEC-13 | L | Hard-coded DB credentials in `alembic.ini:64` | `backend/alembic.ini` | 2 |

## DATA: Money, stock and status integrity
| ID | Sev | Finding | Where | Phase |
|---|---|---|---|---|
| DATA-01 | C | Three different price formulas; free goods charged; invoice adds 15% VAT and a 2% discount and falls back to a fake 100.00 price | `orders.py:131,226,477,544,2620,3038`, `mobile.py:63`, `reconciliation_service.py:39`, `reports/invoice_report.py:319-495` | 2 |
| DATA-02 | C | Web-created orders have no `depot_code`, so delivery approval fails "Invalid depot" | `src/pages/orders/OrderEntry.tsx` payload, `orders.py:2663` | 2 |
| DATA-03 | C | FEFO reserves **expired** batches first and ignores the batch chosen on the line | `app/services/order_validation_service.py:101-141` | 2 |
| DATA-04 | C | Re-validating an order reserves stock again (double reservation) | `orders.py:1149`, `validation.py:36,49`, `order_validation_service.py:157` | 2 |
| DATA-05 | C | Reconciliation always balances: delivery approval records full amount as collected; reconciliation never looks at deposits | `orders.py:2738-2740`, `reconciliation_service.py:78-104` | 2 |
| DATA-06 | C | Trip numbers repeat from day 2 of each month; failure path has no rollback, so 500 after orders are committed | `orders.py:1737-1744,1821-1842,1971`, `transport.py:256` | 2 |
| DATA-07 | C | `/route-wise/validate` marks orders validated with no rules, reservation or memo number | `orders.py:2813-2858` | 2 |
| DATA-08 | H | Memo numbers random-then-insert (collisions); loading/deposit/adjustment/transfer numbers use max+1 with no lock or unique key | `orders.py:30-46,1663-1686,1909` | 2 |
| DATA-09 | H | Memo numbers shown at validation are never committed; print generates different ones | `orders.py:1231-1237,1435` | 2 |
| DATA-10 | H | No state guards: assign/print accept unvalidated or already delivered orders; reject after approval; edit/delete any state; client can create an order as APPROVED | `orders.py:787,827-1132,1416,1648,2783` | 2 |
| DATA-11 | H | Status literals inconsistent (`"Partial Collection"` vs `"Partially Collected"`, `"Full"` vs `"Fully Collected"`); state machine keys collection states as delivery states, so collection events never fire | `billing.py:387`, `status_service.py:28-32` | 2 |
| DATA-12 | H | Collections overwrite instead of add; no amount checks (negative, > due); postponed can reset a paid order; `collection_approved_by` never set | `billing.py:387-389,582,611`, `orders.py:2899-3110` | 2 |
| DATA-13 | H | Deposits not linked to collection transactions or orders; lifecycle "Billing" never completes | `billing.py` create deposit | 2 |
| DATA-14 | H | Depot transfers and stock edit endpoints bypass `StockMovementService` (no ledger; can ship reserved stock) | `depot_transfers.py:261-385`, `product_item_stock.py:77-158` | 2 |
| DATA-15 | H | Deleting an order delivery releases reservations never made | `order_deliveries.py:350-363` | 2 |
| DATA-16 | H | Credit check uses `CustomerCreditBalance` (credit owed *to* customer) as debt; unpaid orders not counted | `order_validation_service.py:214-217` | 2 |
| DATA-17 | H | Hard deletes: product delete cascades away its stock; employee/order deletes 500 on FKs | `products.py:91`, `employees.py:53`, `orders.py:1113` | 2 |
| DATA-18 | H | No reliable schema migration: `create_all` + one ALTER + ad-hoc SQL/py scripts; alembic 002 conflicts with `create_all`; nothing runs alembic | `main.py`, `alembic/`, `db/migrations/` | 2 |
| DATA-19 | M | Float maths on quantities; delivery approval quantities are `int` (fractional orders can never be approved) | `order_validation_service.py`, `schemas.py:1364` | 2 |
| DATA-20 | M | Bulk validate commits per order (partial state on error) | `orders.py:1171-1182` | 2 |
| DATA-21 | M | Reconciliation allows duplicate runs and runs before delivery approval; no state checks | `reconciliation.py:71-95` | 2 |
| DATA-22 | M | UTC vs Asia/Dhaka business date mismatches (backend numbering; web date strings) | backend numbering; `src/**` `toISOString().split("T")[0]` (12 places) | 2, 4 |
| DATA-23 | L | Demo stock almost all expired (63 of 66 batches) | seed data | 8 (prod starts clean) |

## FLOW: Unfinished or broken business flows
| ID | Sev | Finding | Where | Phase |
|---|---|---|---|---|
| FLOW-01 | C | ~~Assign crashed (bad import)~~ **FIXED** 2026-12-06 | `orders.py:1637` | done |
| FLOW-02 | C | Partial/postponed delivery blocked; returns not linked to stock (Step 1.4B) | `orders.py:2721-2730`, `delivery_outcome_service.py` | 3 |
| FLOW-03 | H | ~~`PUT /orders/assigned/{id}/status` "Delivered" is a no-op~~ **FIXED** 2026-12-07: endpoint removed; delivery goes through the field report and approval | `orders.py:2596` | done |
| FLOW-04 | H | Postponed orders have no re-attempt path | `status_service.py` | 3 |
| FLOW-05 | H | Reconciliation can't be completed: UI never calls verify; variances can't be resolved | `src/pages/Reconciliation.tsx:306` | 2, 4 |
| FLOW-06 | H | Sync push only logs events; never applies them | `app/services/sync_service.py:45-51` | 5 (online-only at launch) |
| FLOW-07 | M | 53 of 65 reports are placeholders | `app/services/report_registry.py` | 4 |
| FLOW-08 | M | Unreachable endpoints: `/orders/validation-pending`, `/validation-rules` shadowed by `/orders/{id}` | `main.py:139-140` | 2 |
| FLOW-09 | M | `NameError` (`Response`) in remaining-cash error path | `orders.py:181` | 2 |

## WEB: Frontend
| ID | Sev | Finding | Where | Phase |
|---|---|---|---|---|
| WEB-01 | C | Sample/Gift and Export: lists/details are mock; "New" forms are rejected by the backend on every save | `src/pages/delivery/SampleGift*`, `Export*` | 4 |
| WEB-02 | C | `lib/masterData.ts` silently substitutes fake customers/PSOs/products when the API fails | `src/lib/masterData.ts:44-201` | 4 |
| WEB-03 | C | Pickers and settings lists capped at the first 100 records (backend default `limit=100`) | OrderEntry, OrderListPage, CollectionDeposits, AssignedOrderList, settings pages | 4 |
| WEB-04 | H | Master-data codes generated in the browser from ≤100 rows (collisions) | `src/utils/codeGenerator.ts` (11 pages) | 4 |
| WEB-05 | H | 4 PDF downloads fall back to `http://localhost/api` and skip auth handling | ApprovalForCollection:210, AssignedOrderList:307, RemainingCashList:296, RouteWiseOrderList:484 | 4 |
| WEB-06 | H | Report Center CSV export always 401 (`window.open` has no token) and drops filters | `src/pages/platform/ReportCenterPage.tsx:115` | 4 |
| WEB-07 | H | Deposit form: no amount validation; total ≠ deposit + remaining allowed | `CollectionDeposits.tsx:1018` | 4 |
| WEB-08 | H | Receipt and picking approve/delete: no confirm, no busy state, errors swallowed (double click posts twice) | `receive/ReceiveList.tsx:125`, `orders/PickingOrdersList.tsx:61` | 4 |
| WEB-09 | H | Receive form: negative qty allowed, batch/expiry optional, approve skips unsaved edits; "Generate Invoice" dead | `receive/ReceiveFormPage.tsx` | 4 |
| WEB-10 | H | Fake handlers: StockMaintenance cycle count, StockAdjustment (old), StockIssuance, RoutePlanning, Depot Transfer print, StockReceipt Oracle check/save, VehicleLoading invoices | various | 4 |
| WEB-11 | M | 69 TypeScript errors incl. real bugs (`isLoading` in Vehicles, `items` in VehicleLoading, TripAssignment columns) | `tsc` | 4 |
| WEB-12 | M | OrderEntry edit can't set 0; discount not limited to 0–100; bulk validate not atomic | `OrderEntry.tsx:835,894`, `OrderListPage.tsx:291` | 4 |
| WEB-13 | M | Print routes print inside the app layout (sidebar, clipping) | PickingOrderPrint, PackingReport, ReceiveReport | 4 |
| WEB-14 | M | Wrong query param `status` (backend expects `status_filter`) | `StockIssuance.tsx:24` | 4 |
| WEB-15 | M | Audit logs/trips/expenses totals from the first 100 rows only | AuditLogsPage:56, ExpenseManagement:65, TripAssignment:57 | 4 |
| WEB-16 | L | Dashboard StockChart/ExpiryAlerts/Notifications static | `components/dashboard/*` | 4 |
| WEB-17 | L | Duplicate/dead pages: `/distribution/vehicles`, `/distribution/drivers`, Masters, Index, DeliveryOrderList/Detail (unrouted) | — | 4 (hide) |
| WEB-18 | L | 2.1 MB single bundle; debug `console.log`s; `queryFn` passed raw | — | 4 |
| WEB-19 | L | 3 vitest failures (jsdom localStorage setup) | `src/lib/api.test.ts` | 0 |

## APP: Mobile app (Flutter)
| ID | Sev | Finding | Where | Phase |
|---|---|---|---|---|
| APP-01 | C | No HTTP client; every screen runs on mock data | `pubspec.yaml`, `lib/data/mock_data.dart` | 6 |
| APP-02 | C | Hard-coded login 01711111111/demo123; fresh install auto-logs in as the mock user | `mock_data.dart:6-20`, `auth_provider.dart:15,29-31` | 6 |
| APP-03 | C | Password stored in plain SharedPreferences | `auth_provider.dart:67-68` | 6 |
| APP-04 | C | Release AndroidManifest has no INTERNET permission; release signed with debug key; `applicationId` `com.example.logicollect_pro` | `android/app/src/main/AndroidManifest.xml`, `build.gradle.kts:19,34,47` | 6 |
| APP-05 | H | Credit collection only shows a toast; wallet is a constant; deposits don't change balance | `collections_page.dart:342`, `wallet_page.dart:30` | 6 |
| APP-06 | H | Per-item delivery reasons discarded; cancel/postpone reasons only toasted; balance never recalculated | `invoice_detail_page.dart:481,527,535` | 6 |
| APP-07 | H | Route progress shows postponed/cancelled stops as delivered | `route_progress_page.dart:146,158` | 6 |
| APP-08 | H | Credit chemists and exception list use their own in-page mock classes | `credit_chemists_page.dart:8-65`, `exception_list_page.dart` | 6 |
| APP-09 | H | Editing a chemist resets its type, CN balance and active flag | `create_chemist_page.dart:137-153`, `chemist_provider.dart:113` | 6 |
| APP-10 | M | No loading/error states anywhere; no location permission/plugin for check-in | — | 6 |
| APP-11 | M | No `<queries>` for tel/maps, so call/map buttons silently fail on Android 11+; no CAMERA permission | `AndroidManifest.xml` | 6 |
| APP-12 | M | Security page tiles do nothing; `/tracking` unreachable; version shown 1.0.0 vs pubspec 0.1.0 | `security_page.dart`, `main.dart:104`, `menu_page.dart:133` | 6 |
| APP-13 | M | Mock totals inconsistent (INV001 items sum 13,500 vs total 12,500) | `mock_data.dart` | 6 (removed) |

## MAPI: Backend support needed by the app
| ID | Sev | Finding | Phase |
|---|---|---|---|
| MAPI-01 | C | Login is email-only; no phone login; no `delivery` role with `mobile.access` | 1, 5 |
| MAPI-02 | C | `/mobile/assigned-memos` returns every user's memos; accept trusts the body `user_id`; no items, prices or customer contact in the response | 5 |
| MAPI-03 | C | No per-item delivery outcome endpoint for field users | 3, 5 |
| MAPI-04 | H | `/transition-status` needs `orders.status`, so mobile users get 403 | 5 |
| MAPI-05 | H | No wallet, my-route, receivables (credit), return-request, profile-update, change-password or file-upload endpoints | 5 |
| MAPI-06 | H | `ChemistShop` lacks division/district/thana/type/image; `owner_name` required | 5 |
| MAPI-07 | M | Deposit methods differ (app: BRAC/bKash/Rocket; backend: BRAC/bKash/Nagad) | 5 (confirm with client) |

## OPS: Operations and performance
| ID | Sev | Finding | Phase |
|---|---|---|---|
| OPS-01 | H | ~~No backups, no TLS, no log rotation, no monitoring~~ **FIXED** 2026-12-07: Let's Encrypt TLS with renewal, nightly DB + uploads backups with restore drill, rotated logs, healthchecks (`RUNBOOK.md`) | done |
| OPS-02 | M | N+1 queries and no pagination on assigned/remaining-cash/collection-approval/MIS/orders/deposits lists; missing indexes (loading_number, route_code, delivery_date, customer, assigned_to) | 2 |
| OPS-03 | M | `/health` doesn't check DB/Redis; `print()` instead of logging; Redis URL hard-coded and unused; dashboard 500s if Redis is down | 2 |
| OPS-04 | M | ~~Nginx exits if the frontend isn't up yet (startup race)~~ **FIXED** 2026-12-07: healthcheck-ordered startup; nginx finds the API through Docker DNS | done |
| OPS-05 | L | Sync DB calls inside async handlers block the event loop (dashboard, deps, audit middleware) | 2 |

## Status literals found (to be normalised in Phase 2; see `STATUS_MODEL.md`)
- **`delivery_status`:** ORDER_CREATED, VALIDATED, REJECTED, PICKING_IN_PROGRESS, PACKING_IN_PROGRESS, PLANNED_FOR_DELIVERY, READY_TO_DISPATCH, IN_DELIVERY, DELIVERY_IN_PROGRESS, DELIVERED, CANCELLED, POSTPONED.
- **Computed display labels:** "Rejected", "Fully Delivered", "Partial Delivered", "Postponed", "Pending", "Out for Delivery", "Available", "Accepted".
- **`collection_status`:** NULL, "Pending", "Partially Collected", "Postponed", "Fully Collected", "Partial Collection" (stray).
- **`collection_type`:** "Full", "Partial", "Postponed" vs enum "Fully Collected", "Partial Collection", "Postponed".
