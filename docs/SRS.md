# SRS: Renata DMS v1

Software requirements for the web app, backend and LogiCollect mobile app. Scope and users are in `PRD.md`; statuses in `STATUS_MODEL.md`. Each requirement has an ID: **FR** = functional, **BR** = business rule, **NFR** = non-functional. A requirement is met when its acceptance condition holds.

## 1. Roles and permissions
Permission codes live in `backend/app/core/permissions.py`. Target matrix for v1 (R = read, W = write, A = approve):

| Module | admin | manager | user | warehouse | transport | billing | finance | delivery |
|---|---|---|---|---|---|---|---|---|
| Users and roles | RWA | – | – | – | – | – | – | – |
| Master data | RWA | R | R | R | R | R | R | – |
| Master data import | RWA | – | – | – | – | – | – | – |
| Orders (create/edit) | RW | RW | RW | R | R | R | R | – |
| Validation exceptions | A | A | – | – | – | A | – | – |
| Print / assign | RW | RW | – | – | RW | – | – | – |
| Inventory (receive, adjust, transfer) | RWA | RWA | R | RW | R | – | – | – |
| Delivery approval | A | A | – | – | – | – | – | – |
| Delivery outcome (own memos) | W | W | – | – | – | – | – | W |
| Collections | RW | RWA | R | – | – | RWA | R | W (own) |
| Deposits | RWA | RWA | – | – | – | RW | RWA | W (own) |
| Reconciliation / day-end | RWA | RWA | – | – | – | RW | RWA | – |
| Transport (vehicles, trips, expenses) | RW | RW | – | – | RW | – | R | – |
| Reports | R + export | R + export | R | R | R | R + export | R + export | own |
| Audit log | R | R | – | – | – | R | R | – |
| Performance targets | RW | RW | R | R | R | R | R | own |
| Delivery tracking map | R | R | – | – | R | – | R | sends own position |

- **FR-SEC-1:** Only an admin can create users and assign role, depot, phone and password. There is no public signup.
- **FR-SEC-2:** Every endpoint enforces the matrix. Non-admins see only their depot's data.
- **FR-SEC-3:** The acting user for every approval, receipt, collection and deposit is the authenticated user.
- **FR-SEC-4:** Web users log in by email; delivery users log in by phone number. Failed logins are rate-limited and audited.
- **FR-SEC-5:** The web menu shows only modules the user's role can access.

## 2. Orders
- **FR-ORD-1:** An order is created with customer, PSO, route, delivery date and ≥1 line (product, qty > 0, free goods ≥ 0, unit price ≥ 0, discount 0–100%). The depot is the user's depot; an admin picks one.
- **FR-ORD-2:** An order can be edited or deleted only in `ORDER_CREATED`/`REJECTED`. After that it can only be cancelled, which releases its reservations.
- **FR-ORD-3:** Validation runs the rules engine (BR-CREDIT, product active, stock) and stores a validation run with messages and batch allocations. On success it issues a unique memo number.
- **FR-ORD-4:** Re-validation releases the previous reservations before reserving again. Net reserved quantity always equals the order's chargeable + free quantity.
- **FR-ORD-5:** Print is allowed only for validated orders. Assign is allowed only for printed orders not already on an active loading.
- **FR-ORD-6:** Assign creates one loading number per (delivery person, vehicle, date) and one trip.

## 3. Delivery and returns
- **FR-DLV-1:** For each memo line, the delivery outcome records delivered qty (0..line qty) and a reason when below the line qty. Memo outcome is DELIVERED, PARTIALLY_DELIVERED, POSTPONED or NOT_DELIVERED.
- **FR-DLV-2:** Delivery approval is once per order. It issues delivered qty from the reserved batches (earliest expiry first) and opens a return check for the undelivered qty, which stays reserved until verified. A partial delivery must give the delivered qty per item.
- **FR-DLV-3:** A return is verified at the depot on the Undelivered Returns screen by warehouse staff or a manager (received qty ≤ returned qty). Only the received quantity goes back into sellable stock; a shortfall is written off and audited. A return check is verified once. A customer return of delivered goods (Stock Return Receive) must name the memo, and per batch cannot exceed what that memo delivered minus earlier returns.
- **FR-DLV-4:** A postponed order (nothing delivered, deliver again) keeps its reservation, leaves its loading and can be re-assigned to a new loading. A not-delivered order (refused) returns everything through a return check and owes nothing.
- **FR-DLV-5:** A rejected loading cannot be approved, and an approved loading cannot be rejected.

## 4. Collections, deposits and reconciliation
- **FR-COL-1:** A collection transaction records order, amount > 0, mode (cash/credit), date and collector (the authenticated user). The order's collected amount is the sum of its transactions, which cannot exceed the amount due.
- **FR-COL-2:** Credit mode leaves the unpaid balance as a receivable. Its due date is the date the delivery person agreed (app), otherwise delivery approval date + customer payment days (0 = due on delivery).
- **FR-AR-1:** Receivables (Billing → Receivables) list per customer: open memos, outstanding, overdue (past due date), on credit, open credit notes and net owed. Limited to the user's depot (admins see all).
- **FR-AR-2:** Approving a customer return (Stock Return Receive) creates a credit note (CN-YYYYMMDD-NNNN) for the paid goods returned (returned goods come off the free part first). A credit note is never cash. It is set against the customer's open memos automatically, oldest note first and oldest memo first, when it is created and again whenever a later delivery of that customer is approved. Each amount set is recorded per memo (`credit_note_applications`) and lowers that memo's cash due (`pricing_service.cash_due`); a memo fully covered by notes counts as collected. A fully used note becomes ADJUSTED. Billing approvers can close the rest of a note by hand with a reason (for example a cash refund).
- **FR-COL-3:** Postponed records a promised date and leaves the amount due.
- **FR-COL-4:** Collection approval records approver and time.
- **FR-DEP-1:** A deposit records method (BRAC, bKash, Nagad, Rocket), amount, transaction number, date and an optional slip (image/PDF upload, signed-in viewing only). It is linked to the collection transactions it covers, and the amount must equal the linked transactions' sum minus remaining cash in hand.
- **FR-DEP-2:** Deposit approval or rejection is by finance/billing/manager. Rejection unlinks the transactions.
- **FR-REC-1:** Reconciliation per loading compares expected (BR-PRICE on delivered qty) vs collected vs deposited, and lists variances per memo. Approval needs every variance resolved with a reason. One reconciliation per loading.

## 5. Inventory
- **FR-INV-1:** Every stock change (receipt, issue, reservation, release, transfer out/in, adjustment, return, opening balance) is a ledger movement through `StockMovementService`. Balances never change any other way.
- **FR-INV-2:** Receipts need batch, expiry (> manufacturing date) and qty > 0. They post to stock on approval.
- **FR-INV-3:** A depot transfer issues from the source depot on dispatch and receives into the destination on receipt, with any variance recorded.
- **FR-INV-4:** An adjustment needs a reason and approval. A decrease cannot take available stock below 0.
- **FR-INV-5:** Sample/gift and export deliveries are stock-out documents with approval. No cash. A sample/gift needs a recipient; an export needs destination country and both ports. Approval (inventory approve permission) issues stock earliest expiry first from the document depot (a named batch is honoured; expired or short-shelf-life batches are refused). Status Pending → Dispatched (sample) / Shipped (export) → Delivered; only Pending can be cancelled, with a reason.
- **FR-INV-6:** A consistency check confirms that the sum of ledger movements equals the balance for every (product, depot, batch).

## 6. Master data
- **FR-MD-1:** Codes are generated by the server and unique. A requested auto-format code that is taken moves to the next free one; a typed custom duplicate is refused.
- **FR-MD-2:** Records with history are deactivated, never hard-deleted.
- **FR-MD-3:** Bulk import (Master Data → Data Import, CSV/XLSX) runs validate → preview (errors per row) → commit, all-or-nothing per file. Kinds and permission: products + trade price, customers, routes, route stops (masters.write); users (admin.users; administrators are never imported); opening stock (inventory.approve). Re-importing a code updates the record. Opening stock posts through the stock movement service (same as a receipt); expired batches and batches that already hold stock are refused.

## 7. Mobile app (delivery role)
- **FR-APP-1:** Phone + password login. Token kept in secure storage; the password is never stored. The device is registered after login.
- **FR-APP-2:** The DA sees only memos assigned to them for the selected date, with items, prices, customer contact, cold-chain and credit flags.
- **FR-APP-3:** Accept (single/bulk), check-in (GPS), field report (per-item delivered quantity, reason, cash taken, cash/credit with due date), later collection of a credit balance, deposit with slip photo, returns status. The field report moves no stock or money: the depot approves the loading on the web from it (pre-filled); approval issues the stock and records the cash under the delivery person (capped at the approved value, with a warning). The report can be corrected until approval. API: `docs/MOBILE_API.md`.
- **FR-APP-4:** Wallet (server-computed): cash in hand = undeposited approved collections + cash in field reports awaiting approval + deposit remainders to hand in; deposits pending/approved; credit outstanding on my memos.
- **FR-APP-5:** Route progress shows today's stops in route order with real statuses.
- **FR-APP-6:** Chemist list/create/edit with photo. Credit chemists list with outstanding and overdue.
- **FR-APP-8:** While the app is open and signed in it sends the phone's position about every 2 minutes (`POST /mobile/me/location`), only if location is already allowed. No background tracking. Check-in and the field report also record a position.
- **FR-APP-9:** Performance Analysis shows my targets against actuals for a month or a date range (`GET /mobile/me/performance`).
- **FR-APP-7:** Every action shows loading and error states. With no connection the app shows a clear message and lets the user retry. Nothing is silently lost.

### Targets and tracking (web)
- **FR-TGT-1:** Transport → Delivery Targets sets a monthly target per delivery person: deliveries, collections and amount collected. Collections cannot exceed deliveries. Actuals: deliveries = memos approved in the period as delivered or partly delivered; collections = those fully collected; amount = collection transactions recorded by the person in the period. A target for part of a month is pro-rated by days. Non-admins see their depot only.
- **FR-TRK-1:** Transport → Delivery Tracking shows each delivery person's last position today on a map (online if seen in the last 10 minutes), memos today and done, and a day's trail with check-in and delivery stops. Positions closer than 45 s apart are dropped. Non-admins see their depot only.

## 8. Business rules
- **BR-PRICE:** line = round(paid qty × unit_price × (1 − disc/100), 2), where paid qty = ordered qty excluding free goods; memo = Σ lines. Decimal only. One implementation (`pricing_service.py`) used by orders, mobile, invoice PDF, reconciliation and reports.
- **BR-DUE:** the amount due after delivery approval prices the delivered quantity: charged qty per line = min(delivered qty, paid qty). Paid goods are handed over first and free goods last, so free goods are only earned once the paid quantity is delivered. Not delivered = 0 due. (`pricing_service.due_amount`.)
- **BR-FEFO:** candidate batches are those of the order's depot with status Unrestricted/Sellable, available > 0 and expiry ≥ business date + `MIN_SHELF_LIFE_DAYS` (default 30, configurable). They are ordered by expiry then batch. A requested batch is used first if it is a candidate.
- **BR-CREDIT:** for every order, hold it for approval if outstanding (unpaid delivered amounts after credit notes, as on Receivables) + order amount > credit limit (when the limit > 0), or if any unpaid memo is past its due date (credit due date, else approval date + payment days). A held order shows "Needs approval" on Delivery Order; a user with `orders.approve_exception` (manager, admin) approves it with a reason (audit-logged), which reserves the stock and issues the memo number.
- **BR-NUM:** memo (8 digits), loading (`YYYYMMDD-NNNN` per depot), trip, deposit, adjustment, transfer and return numbers come from locked sequences. They are unique and never reused.
- **BR-DATE:** the business date is in Asia/Dhaka. Date-only fields are never derived from UTC timestamps.

## 9. Non-functional
- **NFR-1 Security:** HTTPS only. Secrets come from an untracked env file. JWT secret ≥ 32 random bytes. bcrypt passwords. No stack traces to clients. The DB/Redis ports are not public.
- **NFR-2 Integrity:** multi-row business operations run in one DB transaction; concurrent approvals can't double-post (row locks and unique constraints).
- **NFR-3 Performance:** list endpoints are paginated (default 50, max 500). Typical list/detail responses < 1 s with 100k orders. Indexes exist on hot filters.
- **NFR-4 Availability and recovery:** nightly backups kept 14 days with a tested restore. `/health` checks DB and Redis. Containers restart automatically.
- **NFR-5 Auditability:** every write, login and status change is audit-logged with user, time, IP and before/after values.
- **NFR-6 Maintainability:** schema changes only through Alembic migrations. CI checks: pytest, TypeScript 0 errors, vitest, `flutter analyze`.
- **NFR-7 Compatibility:** web on current Chrome/Edge; Android 8+ (API 26+).
- **NFR-8 UI:** the existing owner-approved design and theme are unchanged.
