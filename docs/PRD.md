# PRD: Renata DMS v1 (web + LogiCollect mobile app)

**Status:** draft for owner confirmation · **Date:** 2026-12-06 · **Release:** v1 (first production release)

## 1. Problem
Renata manufactures medicines and distributes them from regional **depots** to thousands of **chemist shops**. The work between "stock arrives at the depot" and "cash is in Renata's bank" is spread across people, paper memos and cash in hand. Stock that expires on shelves, unrecorded partial deliveries, and cash that isn't deposited all cost money, and there is no reliable way to see them.

## 2. Goal for v1
One system of record for depot distribution. Every order is tracked from entry to bank deposit:
- correct stock: batch- and expiry-aware, with every movement logged
- correct money: one pricing rule, and every taka traced from collection to deposit
- field staff record deliveries and collections live on an Android app

**Success measures (first month live):**
- 100% of orders created in DMS pass through all lifecycle steps.
- Daily reconciliation per loading shows real variances, not zero by construction.
- Stock in DMS matches a physical count at each depot within agreed tolerance.
- Deposits are approved within 1 working day of collection.

## 3. Users
| User | Role code | Uses |
|---|---|---|
| System administrator | `admin` | Web: users, roles, master data, everything |
| Depot manager | `manager` | Web: approvals (validation exceptions, delivery, collection, adjustments, transfers), reports for their depot |
| Order desk / PSO data entry | `user` | Web: sales orders, order lists |
| Warehouse staff | `warehouse` | Web: receive stock, adjustments, transfers, picking and packing |
| Transport desk | `transport` | Web: print memos, assign loadings, vehicles, drivers, trips, expenses |
| Billing staff | `billing` | Web: collections, deposits |
| Finance | `finance` | Web: deposit approval, reconciliation, financial reports |
| Delivery person (DA) | `delivery` | **Mobile app only:** accept memos, deliver, collect, deposit |

## 4. Core workflow (in scope)
1. **Receive stock:** from factory, from another depot, or returns. Batch, expiry and quantity are recorded, then approved and posted to stock.
2. **Sales order:** order desk enters customer, PSO, route, products, quantities, free goods and discount. The order belongs to the user's depot.
3. **Validation:** customer active, credit limit/period, product active, stock available. Stock is reserved by **FEFO, excluding expired and near-expiry batches**. Exceptions go to a manager for approval. An 8-digit memo number is issued.
4. **Route-wise memo printing**, then **assignment** to a delivery person and vehicle, which creates a **loading number** and a trip.
5. **Delivery (mobile):** the DA accepts memos, checks in at the shop (GPS), and records delivered quantity per item: full, partial, postponed or refused, with reasons.
6. **Delivery approval (web):** the manager reviews the loading's outcomes. Stock is issued for delivered quantities. Reservations are released for goods that never left the depot. Dispatched but undelivered goods become **returns**, which must be verified on receipt.
7. **Collection (mobile or web):** cash, credit (with due date), partial or postponed. The amount due is computed by the server on delivered quantities.
8. **Collection approval (web):** the manager confirms the cash handed in by the DA.
9. **Deposit:** the DA or billing records a bank/mobile-wallet deposit with transaction number and receipt image, linked to the collections it covers. Finance approves it.
10. **Reconciliation:** per loading, expected amount vs collected vs deposited, with variances explained and approved. A day-end closing per depot follows.
11. **Reports:** MIS, sales, collections, outstanding/receivables, stock and expiry, delivery performance, transport cost.

## 5. Also in scope for v1
- **Depot transfers** (send, then receive, through the stock ledger).
- **Stock adjustments** with approval.
- **Sample/gift delivery** (stock out, no cash) and **export delivery**.
- **Transport:** vehicles, drivers, trips, expenses, reports.
- **Master data:** company, depots, employees, customers, chemist shops, doctors, products, UOM, packaging, prices, routes and stops, shipping points. **Bulk Excel/CSV import** for initial load.
- **Mobile:** credit chemists (dues), cold-chain exception list, warehouse return of undelivered goods, wallet, deposit with photo, route progress, chemist create/edit, profile and password.
- **Audit log** of all writes, logins and status changes.
- **Credit notes** from customer returns are set against the customer's open memos automatically.
- **Delivery targets:** monthly targets per delivery person against actuals (web and app).
- **Delivery tracking map:** last known position and day trail of delivery staff, from the app while it is open (no background tracking).

## 6. Out of scope for v1
- Oracle ERP, Field Force, SMS, Power BI and other integrations (adapters stay in sandbox).
- Offline mode in the mobile app; it is online-only with clear errors.
- iOS app.

## 7. Business rules (summary; detail in `SRS.md`)
- **Pricing:** line amount = paid quantity × unit price × (1 − discount%). Free goods are delivered on top of the paid quantity (total = paid + free) and are never charged. No VAT is added on the memo. Amounts are Decimal, 2 dp.
- **FEFO:** earliest expiry first among **non-expired** batches with at least the minimum remaining shelf life. A batch chosen on the order line is honoured if valid.
- **Credit:** order blocked if the customer's unpaid delivered amount + this order > credit limit, or if any invoice is overdue beyond payment days.
- **One loading** = one delivery person + one vehicle + one date. Memo and loading numbers are unique and never reused.
- **Cash:** the collected amount is the sum of collection transactions; deposits must not exceed undeposited cash.
- **Business date:** Asia/Dhaka.

## 8. Launch reports (built in Phase 4; owner to confirm)
Report Center, filtered by date range and depot (admins pick a depot), with CSV export:
1. Daily sales by depot (approved deliveries, delivered value, collected, outstanding)
2. Product sales (delivered quantities)
3. Collections by delivery person
4. Outstanding by customer
5. Pending collection
6. Stock by batch
7. Near-expiry stock
8. Delivery performance (full / partial / postponed / refused)
9. Failed delivery
10. Sample/gift and export issues
11. Collection summary

Loading reconciliation is on the Reconciliation page; transport cost stays on the Transport reports. Other old report entries are hidden until needed.

## 9. Release criteria
All phases 0–8 in `RELEASE_PLAN.md` complete. Developer checks green: pytest, TypeScript 0 errors, vitest, `flutter analyze`/tests, lifecycle check. Production deployed with HTTPS and backups. Real data loaded. **Final E2E testing approved and done by the project owner (Phase 9).**
