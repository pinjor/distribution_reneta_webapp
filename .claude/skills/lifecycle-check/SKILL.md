---
name: lifecycle-check
description: Drive new orders through the full Renata DMS lifecycle (create, validate, print, assign, approve delivery, collect, deposit, approve, MIS, tracker; then partial delivery + return verify, a postponed re-attempt, and the delivery app flow) against the local API and report PASS/FAIL per step. Use after backend changes to orders, stock, delivery, collection, billing or status logic, or when asked whether the order flow works end to end.
---

# Lifecycle check

This is a developer regression check, **not** the user's final E2E testing; Phase 9 needs the user's approval.

1. Make sure the local stack is up and seeded. If not, use the `run-stack` skill.
2. Run it from `distribution_reneta_webapp/`:
   ```bash
   node scripts/lifecycle-check.mjs                 # default base http://127.0.0.1:9081/api, seeded admin
   node scripts/lifecycle-check.mjs --base http://127.0.0.1:9081/api
   ```
   It refuses production-looking URLs unless `DMS_ALLOW_REMOTE=1` is set. Never point it at production; it creates an order and a deposit.
3. Read the output. Each step prints PASS or FAIL with the server's error detail. The exit code is non-zero if anything failed.

## What each step proves
| Step | Proves |
|---|---|
| master data available | there is a customer, route, PSO, vehicle and a product with ≥30 **unexpired** stock |
| 1 create order | `POST /orders` |
| 2 validate / 2b | rules + memo number; **FEFO never reserves expired batches** (DATA-03) |
| 3 print, 4 assign | memo PDF; loading number + trip (FLOW-01) |
| 5 approve delivery | depot set on order, stock issued (DATA-02) |
| 6–8 collect, deposit, approve | money path |
| 9 MIS, 10 tracker | all 8 lifecycle steps complete (needs DATA-13 deposit linking) |
| 11–14b partial | 6 of 10 delivered: amount due = delivered value, a return check for 4 appears in Delivery Returns, verifying it once returns the stock, a second verify is refused (FLOW-02) |
| 15–18 postponed | nothing delivered: memo leaves the loading, is re-assigned to a new loading and delivered in full (FLOW-04) |
| 20–36 delivery app | a `delivery` user (phone 01700000099, created once) logs in by phone, sees only their memo, accepts, checks in, reports 7 of 10 part-paid on credit; the depot sees and approves from that report; the cash is recorded under the delivery person, credit is collected later, a Rocket deposit is made; route, returns and receivables respond; the web order list is 403 for the delivery role (Phase 5) |
| 37 consistency | batch, header, ledger and reservations still agree after all of the above |

## Baseline
After Phase 5 (2026-12-07): 45/45 on the first run (44/44 later: the delivery user already exists).
After Phase 3 (2026-12-07): 25/25.

Before Phase 2 (2026-12-06):
Steps 2b and 5 FAIL. That is expected until Phase 2 fixes DATA-03 and DATA-02. Step 10 will fail until DATA-13. When a phase claims to fix one of these, this check must show PASS.

When endpoints or payloads change in a phase (e.g. the acting user moves to the JWT and `approver_id` goes away), update `scripts/lifecycle-check.mjs` in the same change.
