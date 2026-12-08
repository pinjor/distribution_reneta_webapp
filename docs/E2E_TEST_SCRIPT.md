# Results sheet: final end-to-end test (Phase 9)

The full instructions for every test are in [MANUAL_TESTING_GUIDE.md](MANUAL_TESTING_GUIDE.md): who does it, where, the exact clicks, the expected result and what changes elsewhere. Use this sheet only to record results (print it, or copy it per test run).

Tester: ____________  Date: ____________  Staging reset before the run: ☐ yes

## A. Sign-in and access

| Test | What | Result | Note |
|---|---|---|---|
| A1 | Order entry sees only order screens | ☐ Pass ☐ Fail | |
| A2 | Each role sees its own menus | ☐ Pass ☐ Fail | |
| A3 | Too many wrong passwords | ☐ Pass ☐ Fail | |
| A4 | Delivery staff cannot use the web | ☐ Pass ☐ Fail | |
| A5 | Depots are kept apart | ☐ Pass ☐ Fail | |
| A6 | Sign-out really signs out | ☐ Pass ☐ Fail | |

## B. Sales orders and validation

| Test | What | Result | Note |
|---|---|---|---|
| B1 | Jononi's order (free goods) | ☐ Pass ☐ Fail | |
| B2 | Shapla's order (discount) | ☐ Pass ☐ Fail | |
| B3 | Popular's order (two lines) | ☐ Pass ☐ Fail | |
| B4 | Order entry cannot validate; the manager validates | ☐ Pass ☐ Fail | |
| B5 | The earliest-expiry batch is used (FEFO) | ☐ Pass ☐ Fail | |
| B6 | Short stock is refused | ☐ Pass ☐ Fail | |
| B7 | Over the credit limit: held for approval | ☐ Pass ☐ Fail | |
| B8 | Only managers (and billing) can approve exceptions | ☐ Pass ☐ Fail | |
| B9 | The manager approves the exception with a reason | ☐ Pass ☐ Fail | |
| B10 | Editing a validated order sends it back | ☐ Pass ☐ Fail | |
| B11 | Cancel or delete orders you no longer need | ☐ Pass ☐ Fail | |

## C. Print and assign

| Test | What | Result | Note |
|---|---|---|---|
| C1 | Print the memos | ☐ Pass ☐ Fail | |
| C2 | Assign Rahim and a van | ☐ Pass ☐ Fail | |
| C3 | Assign Karim the Arogga memo | ☐ Pass ☐ Fail | |
| C4 | An unprinted memo cannot be assigned | ☐ Pass ☐ Fail | |

## D. Delivery app

| Test | What | Result | Note |
|---|---|---|---|
| D1 | Sign in and stay signed in | ☐ Pass ☐ Fail | |
| D2 | Rahim sees only his memos | ☐ Pass ☐ Fail | |
| D3 | Route order | ☐ Pass ☐ Fail | |
| D4 | Accept and check in at Jononi | ☐ Pass ☐ Fail | |
| D5 | Jononi: full delivery, full cash | ☐ Pass ☐ Fail | |
| D6 | Shapla: partial delivery | ☐ Pass ☐ Fail | |
| D7 | Popular: partial delivery, part cash, the rest on credit | ☐ Pass ☐ Fail | |
| D8 | Corrections before approval | ☐ Pass ☐ Fail | |
| D9 | Exception List | ☐ Pass ☐ Fail | |
| D10 | Performance | ☐ Pass ☐ Fail | |
| D11 | No connection | ☐ Pass ☐ Fail | |
| D12 | Karim: full delivery, all on credit (the Arogga memo) | ☐ Pass ☐ Fail | |

## E. Delivery approval

| Test | What | Result | Note |
|---|---|---|---|
| E1 | Review Rahim's loading | ☐ Pass ☐ Fail | |
| E2 | Approve the delivery | ☐ Pass ☐ Fail | |
| E3 | Same approval for Karim | ☐ Pass ☐ Fail | |
| E4 | Approving twice is refused | ☐ Pass ☐ Fail | |

## F. Undelivered goods come back

| Test | What | Result | Note |
|---|---|---|---|
| F1 | Rahim sees what he must return | ☐ Pass ☐ Fail | |
| F2 | The warehouse counts the returns | ☐ Pass ☐ Fail | |
| F3 | Counting twice is refused | ☐ Pass ☐ Fail | |

## Collection approval (the depot confirms the money)

| Test | What | Result | Note |
|---|---|---|---|
| CA1 | Approve the collections of Rahim's loading | ☐ Pass ☐ Fail | |
| CA2 | Approve Karim's credit | ☐ Pass ☐ Fail | |

## H. Cash to the bank

| Test | What | Result | Note |
|---|---|---|---|
| H1 | Rahim deposits part of the cash by bKash | ☐ Pass ☐ Fail | |
| H2 | Billing sees the slip | ☐ Pass ☐ Fail | |
| H3 | Billing approves the deposit | ☐ Pass ☐ Fail | |
| H4 | Rahim hands in the remaining cash at the depot | ☐ Pass ☐ Fail | |
| H5 | Remaining Cash and Collection list | ☐ Pass ☐ Fail | |

## G. Postponed and refused deliveries

| Test | What | Result | Note |
|---|---|---|---|
| G1 | Two more memos for Rahim | ☐ Pass ☐ Fail | |
| G2 | Postpone one, refuse the other | ☐ Pass ☐ Fail | |
| G3 | The depot approves | ☐ Pass ☐ Fail | |
| G4 | Second attempt; cash taken at the depot | ☐ Pass ☐ Fail | |

## I. Credit and receivables

| Test | What | Result | Note |
|---|---|---|---|
| I1 | Receivables | ☐ Pass ☐ Fail | |
| I2 | The app shows the credit shops | ☐ Pass ☐ Fail | |
| I3 | Popular pays the credit | ☐ Pass ☐ Fail | |
| I4 | A deposit can be rejected | ☐ Pass ☐ Fail | |
| I5 | A new order for a customer over the limit | ☐ Pass ☐ Fail | |

## J. Customer returns and credit notes

| Test | What | Result | Note |
|---|---|---|---|
| J1 | Arogga returns 10 Zymet | ☐ Pass ☐ Fail | |
| J2 | A credit note is created and used automatically | ☐ Pass ☐ Fail | |
| J3 | Cannot return more than was delivered | ☐ Pass ☐ Fail | |
| J4 | The held order passes now | ☐ Pass ☐ Fail | |

## K. Reconciliation and reports

| Test | What | Result | Note |
|---|---|---|---|
| K1 | Create a reconciliation for Rahim's first loading | ☐ Pass ☐ Fail | |
| K2 | Verify, then billing cannot approve | ☐ Pass ☐ Fail | |
| K3 | Finance approves; a second one is refused | ☐ Pass ☐ Fail | |
| K4 | A variance must be explained | ☐ Pass ☐ Fail | |
| K5 | The lifecycle is complete | ☐ Pass ☐ Fail | |
| K6 | Reports match what you did | ☐ Pass ☐ Fail | |

## L. Tracking and targets

| Test | What | Result | Note |
|---|---|---|---|
| L1 | Where is Rahim? | ☐ Pass ☐ Fail | |
| L2 | Today's trail | ☐ Pass ☐ Fail | |
| L3 | No background tracking | ☐ Pass ☐ Fail | |
| L4 | The manager sets a target | ☐ Pass ☐ Fail | |
| L5 | Order entry can only look | ☐ Pass ☐ Fail | |

## M. Inventory

| Test | What | Result | Note |
|---|---|---|---|
| M1 | Receive from the factory | ☐ Pass ☐ Fail | |
| M2 | Bad receipts are refused | ☐ Pass ☐ Fail | |
| M3 | Stock adjustment | ☐ Pass ☐ Fail | |
| M4 | Depot transfer Dhaka → Chattogram | ☐ Pass ☐ Fail | |
| M5 | Sample/gift and export | ☐ Pass ☐ Fail | |
| M6 | No negative stock | ☐ Pass ☐ Fail | |

## N. App extras

| Test | What | Result | Note |
|---|---|---|---|
| N1 | Profile and password | ☐ Pass ☐ Fail | |
| N2 | Cold-chain item | ☐ Pass ☐ Fail | |
| N3 | New chemist shop from the app | ☐ Pass ☐ Fail | |
| N4 | My activity | ☐ Pass ☐ Fail | |

## O. Administration

| Test | What | Result | Note |
|---|---|---|---|
| O1 | Create a user | ☐ Pass ☐ Fail | |
| O2 | Block a delivery person | ☐ Pass ☐ Fail | |
| O3 | Data import | ☐ Pass ☐ Fail | |
| O4 | Audit log | ☐ Pass ☐ Fail | |

## Summary

| | Count |
|---|---|
| Pass | |
| Fail | |
| Not run | |
