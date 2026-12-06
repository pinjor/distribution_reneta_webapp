# Release plan v1: progress tracker

Approved 2026-12-06. Finding IDs refer to `AUDIT_REPORT.md`. Tick each item when it is done and verified. Each phase ends with a commit on `release/v1` (no push without the user's go-ahead).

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
| Pricing | (qty − free goods) × unit price × (1 − discount%); free goods not charged; no VAT |
| Sample/Gift & Export | Build properly |
| Old duplicate/fake screens | Hide from menu; keep code |
| App extras | Credit dues, cold-chain list, warehouse return at launch; performance targets deferrable (owner to confirm) |

## Client dependencies (chase now)
- [ ] Domain name for HTTPS
- [ ] Real data spreadsheets: products, prices, customers/chemists, routes, staff, opening stock
- [ ] Deposit methods actually used (BRAC / bKash / Nagad / Rocket?)
- [ ] Launch report list
- [ ] Owner confirmation on performance targets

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

## Phase 2: Data integrity core
- [ ] DATA-01 `pricing_service.py` (Decimal); all totals and the invoice use it; totals stored at validation
- [ ] DATA-11 canonical status model (`STATUS_MODEL.md`) + data migration of existing rows; API returns code + label
- [ ] DATA-10 state guards on every transition; DATA-07 route-wise validate fixed
- [ ] DATA-02 order depot from user (admin picks) + backfill
- [ ] DATA-03/04 FEFO: skip expired/near-expiry, honour chosen batch, no double reservation, Decimal
- [ ] DATA-06/08/09 numbering via locked sequences + unique constraints; memo numbers persisted
- [ ] DATA-14/15 all stock writes through `StockMovementService`; ledger-vs-balance consistency check
- [ ] DATA-12/13 collections additive + validated; deposits linked to transactions; `collection_approved_by`
- [ ] DATA-05/21 + FLOW-05 reconciliation against real collections and deposits; one run per loading; verify/resolve
- [ ] DATA-16 credit check on real receivables
- [ ] DATA-17 soft delete; product→stock cascade removed
- [ ] DATA-18 + SEC-13 single Alembic chain; entrypoint runs migrations; indexes and unique keys
- [ ] FLOW-03/08/09, DATA-19/20/22, OPS-02/03/05 runtime and performance fixes
- [ ] Tests: pricing, guards, FEFO expiry, numbering concurrency (Postgres), collections/deposits, reconciliation

## Phase 3: Partial/postponed delivery and returns (Step 1.4B)
- [ ] FLOW-02 per-item/batch delivery outcomes wired into approval; stock issued only for delivered qty
- [ ] In-depot reservations released; dispatched undelivered goods become verified returns
- [ ] Return request/verify router; Receive Return linked to order/allocation (no duplicates)
- [ ] FLOW-04 postponed re-attempt (re-assign to new loading)
- [ ] Web Assigned Order List review dialog: per-item delivered quantities
- [ ] Tests on Postgres: full, partial, postponed, return-verify, double-approve

## Phase 4: Web completion
- [ ] WEB-01 Sample/Gift + Export backend + screens connected
- [ ] WEB-10 remaining fake handlers wired; superseded screens hidden from menu (WEB-17)
- [ ] WEB-02 fake fallbacks removed
- [ ] WEB-03/15 server search and paging (pickers, settings, audit, trips, expenses)
- [ ] WEB-04 server-generated codes
- [ ] WEB-07/08/09/12 form validation, confirm dialogs, busy states
- [ ] DATA-22 local-date helper everywhere
- [ ] WEB-05/06/13 downloads, CSV export, print layout
- [ ] WEB-11/14/18 TypeScript zero errors (enforced in build), cleanup, code-splitting
- [ ] FLOW-07 launch reports implemented; placeholders hidden
- [ ] WEB-16 dashboard widgets from API

## Phase 5: New backend capabilities
- [ ] Excel/CSV import with validate → preview → commit (products, prices, customers/chemists, routes/stops, employees, opening stock)
- [ ] Receivables: outstanding/overdue per customer, credit records, clear credit
- [ ] Mobile API v1 (`docs/MOBILE_API.md`): MAPI-01..07
- [ ] Performance targets (deferrable)

## Phase 6: Mobile app integration (mobile repo)
- [ ] API client (dio), secure token storage, base URL via `--dart-define`, repositories, AsyncNotifier providers
- [ ] All screens on real data; mock data and auto-login removed (APP-01..13)
- [ ] Android release config: applicationId, label, permissions, `<queries>`, signing, version
- [ ] Widget tests; `flutter analyze` clean

## Phase 7: Production deployment
- [ ] `docker-compose.prod.yml` (static frontend, prod backend, no published DB/Redis ports, secrets from untracked env)
- [ ] TLS via Let's Encrypt; security headers; healthcheck-ordered startup (OPS-04)
- [ ] Nightly backups + restore drill; log rotation; monitoring (OPS-01)
- [ ] Signed Android release
- [ ] `docs/DEPLOYMENT.md`, `docs/RUNBOOK.md`

## Phase 8: Go-live data and accounts
- [ ] Clean production DB (migrations only, no demo seed)
- [ ] Real data imported and checked
- [ ] Real user accounts with roles and depots; APK distributed

## Phase 9: Final E2E testing (**ask the user first**)
- [ ] User approval received
- [ ] E2E test script (web + app) delivered
- [ ] User manual testing; fixes applied
