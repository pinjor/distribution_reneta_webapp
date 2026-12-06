# Order status model (implemented in Phase 2)

Today an order carries status in several loosely related fields: `delivery_status`, `collection_status` (free strings), `validated`, `printed`, `loaded`, `postponed`, `mobile_accepted`, `delivery_rejected`, `collection_approved`. Different code paths write different literals. This document defines **the one canonical model**. All writes go through `app/services/status_service.py`.

The order has two independent axes: **delivery**, meaning where the goods are, and **collection**, meaning where the money is. The boolean flags stay as derived or legacy columns for compatibility, but they are set *only* by the status service.

## 1. Delivery axis: `orders.delivery_status`

| Code | Meaning | Set by (event) |
|---|---|---|
| `ORDER_CREATED` | Saved, not yet validated | create |
| `PENDING_APPROVAL` | Validation raised an exception that needs a manager's approval | `VALIDATE` (with warnings that require approval) |
| `VALIDATED` | Rules passed, stock reserved (FEFO), memo number issued | `VALIDATE` / `APPROVE_EXCEPTION` |
| `REJECTED` | Validation rejected; reservations released | `REJECT` |
| `MEMO_PRINTED` | Memo printed for the route | `PRINT_MEMO` |
| `ASSIGNED` | On a loading (loading number + delivery person + vehicle) | `ASSIGN` |
| `IN_DELIVERY` | Delivery person accepted it / van dispatched | `ACCEPT_ASSIGNMENT` / `DISPATCH` |
| `DELIVERY_IN_PROGRESS` | Delivery person checked in at the shop | `CHECK_IN` |
| `DELIVERED` | All lines delivered | `DELIVER_FULL` |
| `PARTIALLY_DELIVERED` | Some quantity delivered; the rest is returned to the depot | `DELIVER_PARTIAL` |
| `POSTPONED` | Nothing delivered; to be re-attempted | `POSTPONE` |
| `NOT_DELIVERED` | Shop refused/closed permanently; everything returns | `REFUSE` |
| `CANCELLED` | Order cancelled before dispatch; reservations released | `CANCEL` |

Transitions (anything not listed is rejected with 400):

```
ORDER_CREATED | REJECTED | PENDING_APPROVAL | VALIDATED ──VALIDATE──▶ VALIDATED
ORDER_CREATED | REJECTED | PENDING_APPROVAL | VALIDATED ──VALIDATE_WITH_EXCEPTION──▶ PENDING_APPROVAL
ORDER_CREATED | VALIDATED | PENDING_APPROVAL ──VALIDATION_FAILED──▶ ORDER_CREATED   (REJECTED stays REJECTED)
VALIDATED | PENDING_APPROVAL ──EDIT──▶ ORDER_CREATED   (items changed after validation; reservations released)
ORDER_CREATED | PENDING_APPROVAL | VALIDATED ──REJECT──▶ REJECTED
PENDING_APPROVAL ──APPROVE_EXCEPTION──▶ VALIDATED
VALIDATED ──PRINT_MEMO──▶ MEMO_PRINTED
MEMO_PRINTED ──PRINT_MEMO──▶ MEMO_PRINTED            (reprint allowed)
MEMO_PRINTED ──ASSIGN──▶ ASSIGNED
ASSIGNED ──ACCEPT_ASSIGNMENT | DISPATCH──▶ IN_DELIVERY
IN_DELIVERY ──CHECK_IN──▶ DELIVERY_IN_PROGRESS
ASSIGNED | IN_DELIVERY | DELIVERY_IN_PROGRESS ──DELIVER_FULL────▶ DELIVERED
ASSIGNED | IN_DELIVERY | DELIVERY_IN_PROGRESS ──DELIVER_PARTIAL─▶ PARTIALLY_DELIVERED
ASSIGNED | IN_DELIVERY | DELIVERY_IN_PROGRESS ──POSTPONE────────▶ POSTPONED
ASSIGNED | IN_DELIVERY | DELIVERY_IN_PROGRESS ──REFUSE──────────▶ NOT_DELIVERED
(any final outcome) ──DELIVER_* | POSTPONE | REFUSE──▶ (corrected outcome)   until delivery is approved
POSTPONED ──ASSIGN──▶ ASSIGNED                         (re-attempt on a new loading)
ORDER_CREATED | VALIDATED | PENDING_APPROVAL | MEMO_PRINTED | ASSIGNED | REJECTED ──CANCEL──▶ CANCELLED
```

Outcomes are allowed from `ASSIGNED` because the depot may record them from the van's return sheet on the web.

`CANCEL` and `REJECT` release the order's stock reservations inside the status service; `CANCEL` also sets the collection status to `CANCELLED`.

**Who may trigger what.** Validate, print, assign and delivery approval have their own endpoints, which do the stock and numbering work. The generic `POST /api/orders/{id}/transition-status` accepts only `CANCEL`, `DISPATCH`, `ACCEPT_ASSIGNMENT`, `CHECK_IN` and the outcome events (before approval).

**Edit and delete.** An order can be edited while it is `ORDER_CREATED`, `REJECTED`, `PENDING_APPROVAL` or `VALIDATED`. Editing a validated order's items sends it back through `EDIT`. Delete is only allowed before validation and before a memo number exists; afterwards the order must be cancelled.

**Delivery approval** (depot confirmsthe van's results and posts stock) is **not** a status. It is the timestamp `delivery_approved_at`, set once per order. Before approval the delivery outcome can still be corrected; after it, stock has moved and the outcome is locked. Approval requires a final outcome: `DELIVERED`, `PARTIALLY_DELIVERED`, `POSTPONED` or `NOT_DELIVERED`.

Stock effect at approval:
- Delivered quantity is issued (it leaves stock).
- Undelivered quantity that never left the depot has its reservation released.
- Undelivered quantity that was dispatched becomes a **return** that must be verified (`verify_return`) before it is sellable again.

Legacy values in existing rows are migrated: `PICKING_IN_PROGRESS`, `PACKING_IN_PROGRESS`, `PLANNED_FOR_DELIVERY` and `READY_TO_DISPATCH` become `MEMO_PRINTED` or `ASSIGNED`, inferred from `printed` and `loaded`.

## 2. Collection axis: `orders.collection_status`

| Code | Meaning |
|---|---|
| `NOT_DUE` | Nothing delivered yet, so nothing owed |
| `DUE` | Delivered, nothing collected yet |
| `PARTIALLY_COLLECTED` | Some money collected, balance still owed |
| `COLLECTED` | Fully paid |
| `POSTPONED` | Customer promised to pay later (promised date stored) |
| `CREDIT` | Approved credit sale; tracked as a receivable with a due date |
| `CANCELLED` | Nothing to collect (order not delivered or cancelled) |

The **amount due** is always computed by `app/services/pricing_service.py` on **delivered** quantities:
- Line amount = (qty − free goods) × unit price × (1 − discount%), in Decimal, rounded to 2 dp.
- Free goods are not charged, and no VAT is added.

`collected_amount` is the **sum** of collection transactions. It is never overwritten.

**Collection approval** (`collection_approved`, `collection_approved_by`, `collection_approved_at`) is the depot manager confirming the cash the delivery person handed in. **Deposit**: each collection transaction gets a `deposit_id` once deposited. A deposit's approval confirms that the bank or mobile-wallet money arrived.

Legacy strings are migrated as follows:

| Legacy value | New code |
|---|---|
| `"Pending"` | `DUE` |
| `"Partially Collected"`, `"Partial Collection"` | `PARTIALLY_COLLECTED` |
| `"Fully Collected"` | `COLLECTED` |
| `"Postponed"` | `POSTPONED` |
| `NULL` | `NOT_DUE` (or `DUE` if delivered) |

## 3. Validation outcomes
`OrderValidationService.validate_order`:
- **VALIDATED**: every rule passed. Stock is reserved per batch and the memo number is issued (format `YY` + 6-digit yearly sequence).
- **PENDING_APPROVAL**: only approvable rules tripped (credit limit, credit day, high value). Batches are allocated, and reserved only when a manager approves the exception.
- **FAILED**: a hard rule tripped (no depot, short stock, chosen batch expired or missing, inactive or missing customer or product, no price). Nothing is reserved.

FEFO allocates only in the order's depot. It skips batches expiring on or before the delivery date + `MIN_SHELF_LIFE_DAYS` (default 0). When the order line names a batch, only that batch is used. Re-validation releases the order's reservations first, so stock is never reserved twice.

## 4. Numbers
Memo, loading, trip, deposit, adjustment, transfer and reconciliation numbers come from `app/services/numbering_service.py`: a row in `number_sequences`, locked while it is incremented and seeded from the highest existing number. Formats are unchanged.

## 5. Collections, deposits, reconciliation
- All money recorded for a memo goes through `app/services/collection_service.py`. Amounts add up, may not exceed the amount due, and each change writes a `collection_transactions` row.
- A deposit covers **all** undeposited collections of the collection person: deposit + remaining cash = total. `GET /api/billing/undeposited-summary?collection_person_id=` returns that total. The transactions are linked to the deposit; rejecting the deposit unlinks them.
- Reconciliation (one run per loading) compares delivered value with collected cash plus receivables the depot approved (postponed, credit, partly paid). Anything else is a variance, which must be resolved before approval. Flow: create → verify → approve.

## 6. API compatibility
The web screens compare display strings ("Fully Delivered", "Partial Delivered", "Postponed", "Pending", "Fully Collected"). The API therefore keeps returning the **label** in `collection_status` / `delivery_status` and adds `collection_status_code` where a list needs the code. The database stores codes only. List filters accept either a label or a code. `GET /api/status/config` returns codes and labels.

## 7. Order lifecycle tracker mapping(`order_lifecycle_service.py`)
| Step | Complete when |
|---|---|
| Order Creation | status ≠ draft |
| Validation | `VALIDATED` reached |
| Route Wise | `MEMO_PRINTED` reached |
| Assignment | `ASSIGNED` reached |
| Delivery | `delivery_approved_at` set |
| Collection | `COLLECTED`, or `CREDIT` approved, with `collection_approved` |
| Billing | all collection transactions deposited and approved |
| MIS Report | billing complete |
