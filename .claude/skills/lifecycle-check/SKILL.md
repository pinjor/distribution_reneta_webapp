---
name: lifecycle-check
description: Drive one new order through the full Renata DMS lifecycle (create, validate, print, assign, approve delivery, collect, deposit, approve, MIS, tracker) against the local API and report PASS/FAIL per step. Use after backend changes to orders, stock, delivery, collection, billing or status logic, or when asked whether the order flow works end to end.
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
| master data available | there is a customer, route, PSO, vehicle and a product with ≥10 **unexpired** stock |
| 1 create order | `POST /orders` |
| 2 validate / 2b | rules + memo number; **FEFO never reserves expired batches** (DATA-03) |
| 3 print, 4 assign | memo PDF; loading number + trip (FLOW-01) |
| 5 approve delivery | depot set on order, stock issued (DATA-02) |
| 6–8 collect, deposit, approve | money path |
| 9 MIS, 10 tracker | all 8 lifecycle steps complete (needs DATA-13 deposit linking) |

## Baseline (2026-12-06, before Phase 2)
Steps 2b and 5 FAIL. That is expected until Phase 2 fixes DATA-03 and DATA-02. Step 10 will fail until DATA-13. When a phase claims to fix one of these, this check must show PASS.

When endpoints or payloads change in a phase (e.g. the acting user moves to the JWT and `approver_id` goes away), update `scripts/lifecycle-check.mjs` in the same change.
