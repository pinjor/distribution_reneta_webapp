# Delivery app API (v1)

The API that the LogiCollect Pro Android app uses. The code is in `backend/app/routers/mobile.py` and the rules in `backend/app/services/mobile_service.py`. `scripts/lifecycle-check.mjs` (steps 20–36) and `backend/tests/test_phase5.py` exercise it.

## Basics
- **Base URL:** `https://<domain>/api`. Locally: `http://<pc-ip>:9081/api`.
- **Auth:** `Authorization: Bearer <access_token>` on every call except login.
- **Who can call it:** users with the `mobile.access` permission. Delivery staff have role `delivery`, which has `mobile.access` and nothing else, so the web screens return 403 for them.
- **Acting user:** every action is done as the signed-in user. The app never sends a user id. A memo that is not assigned to the caller returns **404**.
- **Money:** JSON numbers with 2 decimals (taka). Convert them to paisa integers (`(x * 100).round()`) before adding them up.
- **Dates:** business dates are `YYYY-MM-DD` in Asia/Dhaka. Timestamps are UTC ISO-8601.
- **Errors:** non-2xx responses have the shape `{"detail": "<message for the user>"}`:
  - 400: rule broken. Show the message.
  - 401: token missing or expired. Log in again.
  - 403: role not allowed.
  - 404: not found, or not yours.
  - 409: the record changed meanwhile. Refresh.

## Auth and device
| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/auth/login` | `{phone, password}` | Returns `{access_token, token_type, user}`. Repeated failures are throttled. |
| POST | `/auth/refresh` | – | Returns a new token before the old one expires. |
| POST | `/auth/logout` | – | |
| POST | `/auth/change-password` | `{current_password, new_password}` | |
| POST | `/devices/register` | device info | Call this once after login. |

## Profile
| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/mobile/me` | – | Profile: id, employee_id, first_name, last_name, phone, email, role, depot, photo_url. |
| PUT | `/mobile/me` | `{first_name?, last_name?, email?, photo_url?}` | The phone is the login, so only an administrator can change it. For `photo_url`, upload the photo first (see Files). |

## Memos (invoices)
`GET /mobile/me/memos[?date=YYYY-MM-DD]` returns `{data: [Memo], business_date}`.
- **Without `date`:** every memo on my loadings that is not yet approved, plus today's.
- **With `date`:** the memos of that loading date.

`GET /mobile/me/memos/{id}` returns one Memo.

**Memo fields**
- **Identity:** `id`, `memo_number`, `loading_number`, `loading_date`, `delivery_date`, `route_code`, `route_name`.
- **Customer:**
  - `customer_id`, `customer_code`, `customer_name`, `customer_address`, `customer_phone`
  - `customer_outstanding`: what this customer still owes on all their memos
  - `credit_allowed`: the customer may take goods on credit
- **Status:**
  - `delivery_status` (code) and `delivery_status_label`
  - `collection_status` and `collection_status_label` (both null until the depot approves the delivery)
  - `accepted`, `accepted_at`, `checked_in_at`
- **Field report:** `field_outcome`, `field_reason`, `field_reported_at`, `field_payment_mode`, `credit_due_date`.
- **Approval:** `delivery_approved`, `delivery_approved_at`.
- **Money:**
  - `total_amount`: memo value
  - `delivered_amount`: the approved value once approved, otherwise the value of the field report (null if there is no report)
  - `credit_note_amount`: credit notes set against this memo (not cash)
  - `collected_amount`, `balance_due` (= delivered − credit notes − collected)
- **Items:**
  - `has_cold_chain`: true if any item is cold chain
  - `items[]`: `id` (order item id), `product_code`, `product_name`, `pack_size`, `unit`, `quantity` (paid), `free_goods`, `total_quantity` (paid + free), `unit_price`, `discount_percent`, `net_unit_price`, `line_amount`, `reported_delivered_quantity`, `delivered_quantity` (approved), `cold_chain`

**Delivery status codes:**
- `ASSIGNED`: new, not accepted
- `IN_DELIVERY`: accepted
- `DELIVERY_IN_PROGRESS`: checked in at the customer
- `DELIVERED`, `PARTIALLY_DELIVERED`, `POSTPONED`, `NOT_DELIVERED`
- `CANCELLED`

**Collection status codes** (after approval): `DUE`, `PARTIALLY_COLLECTED`, `COLLECTED`, `CREDIT`, `POSTPONED`, `CANCELLED`, `NOT_DUE`.

Mapping to the app's enums:

| App `InvoiceStatus` | Codes |
|---|---|
| pending | ASSIGNED |
| accepted | IN_DELIVERY |
| inTransit | DELIVERY_IN_PROGRESS |
| fullDelivered | DELIVERED |
| partialDelivered | PARTIALLY_DELIVERED |
| postponed | POSTPONED |
| canceled | NOT_DELIVERED, CANCELLED |

| App `PaymentStatus` | Codes |
|---|---|
| fullCollected | COLLECTED, or `balance_due` = 0 |
| partialCollected | PARTIALLY_COLLECTED, or 0 < collected < delivered |
| due | DUE or CREDIT |
| postponed | POSTPONED |
| canceled | CANCELLED |

## Actions on a memo
| Method | Path | Body | Result |
|---|---|---|---|
| POST | `/mobile/me/memos/accept` | `{order_ids: [..]}` | `{accepted: [ids], failed: [{order_id, detail}]}`. Each memo succeeds or fails on its own. |
| POST | `/mobile/me/memos/{id}/check-in` | `{latitude?, longitude?}` | Memo. Accepts the memo first if needed. Tapping again does nothing. |
| POST | `/mobile/me/memos/{id}/delivery` | see below | Memo. This is the **field report**; it can be corrected until the depot approves. |
| POST | `/mobile/me/memos/{id}/collect` | `{amount, note?, credit_due_date?}` | Memo. Records a later payment on an **approved** memo that still has a balance (clears credit). `amount` must be more than 0, except that `amount: 0` with a `credit_due_date` puts the whole balance on credit until that date. With a `credit_due_date`, the date must not be in the past and the amount must be less than the balance (a full payment needs no credit date); the rest goes on credit. |

**Field report body**
```json
{
  "outcome": "FULL | PARTIAL | POSTPONED | NOT_DELIVERED",
  "items": [{"order_item_id": 12, "delivered_quantity": 7}],
  "reason": "Shop short of space",
  "collected_amount": 495.00,
  "payment_mode": "cash | credit",
  "credit_due_date": "2026-12-14",
  "latitude": 23.78, "longitude": 90.40
}
```

**Rules for the field report:**
- **Items:**
  - `FULL` ignores `items`; every line is delivered in full.
  - `PARTIAL` needs every line, each between 0 and `total_quantity`. The total must be above 0 and below the full quantity.
  - `POSTPONED` and `NOT_DELIVERED` deliver nothing.
- **Reason:** required for `PARTIAL`, `POSTPONED` and `NOT_DELIVERED`.
- **Value:** the value delivered counts paid goods first and free goods last, and free goods are never charged.
- **Cash:** `collected_amount` must be between 0 and that value. It must be 0 for `POSTPONED` and `NOT_DELIVERED`.
- **Credit:** `payment_mode=credit` is only for a part-paid or unpaid delivery, and needs a `credit_due_date` of today or later.
- **Posting:** nothing is posted yet. When the depot approves the loading on the web, the stock is issued and the cash is recorded under your name. The web dialog is pre-filled from your report. If the depot approves less than you reported, the cash recorded is capped at the approved value and the approver is warned.

## Wallet and deposits
`GET /mobile/me/wallet` returns:

| Field | Meaning |
|---|---|
| `cash_in_hand` | `undeposited_amount` + `awaiting_approval_amount` + `to_hand_in_at_depot` |
| `undeposited_amount` | Approved collections not yet in a deposit. This is the amount you can deposit now. |
| `awaiting_approval_amount` | Cash from field reports the depot has not approved yet. |
| `to_hand_in_at_depot` | The part of earlier deposits still to be handed in as cash. |
| `deposited_pending_amount`, `deposited_approved_amount` | |
| `total_collected`, `collected_today` | |
| `credit_outstanding`, `credit_memos` | Unpaid credit on your memos. |
| `can_deposit` | |

| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/mobile/me/deposits[?limit=]` | – | `{data: [Deposit]}`. Deposit fields: id, deposit_number, deposit_date, method, deposit_amount, total_collection_amount, remaining_amount, transaction_number, attachment_url, notes, status (`PENDING`, `APPROVED`, `REJECTED`). |
| POST | `/mobile/me/deposits` | `{method, amount, transaction_number, attachment_url?, note?, deposit_date?}` | 201 with a Deposit. It covers **all** your undeposited cash: `amount` goes to the bank or mobile wallet, and the rest (`remaining_amount`) is handed in at the depot. `method` is `BRAC`, `bKash`, `Nagad` or `Rocket`. Upload the slip first. |

## Route, returns, activity, credit
| Method | Path | Result |
|---|---|---|
| GET | `/mobile/me/route[?date=]` | `{date, total_stops, completed_stops, stops: [...]}`, built from the same memos as `GET /mobile/me/memos` (without `date`: not yet approved plus today's), one stop per customer in route order (RouteStop sequence). Stop fields: customer_id, customer_code, customer_name, address, phone, route_code, sequence, latitude, longitude, memo_ids, memo_numbers, checked_in_at, delivered_at, `status`, distance_from_previous_km, estimated_minutes. `status` is `pending`, `checked_in`, `delivered`, `partial`, `postponed` or `not_delivered`. |
| GET | `/mobile/me/returns` | `{data: [...]}`, goods that did not reach the customer. Fields: order_id, memo_number, customer_name, order_item_id, product_code, product_name, unit, ordered/delivered/return quantity, net_unit_price, `return_value` (the money value of the returned goods: paid goods count as delivered first, so returned free goods are worth 0), status, reference, reason, verified_at. Status is `TO_HAND_IN` (reported, not yet approved), `WAITING_CHECK` (the depot is counting them) or `VERIFIED`. |
| GET | `/mobile/me/activity[?limit=]` | `{data: [...]}`, my recent status changes, newest first. Fields: order_id, memo_number, customer_name, event, delivery_status (the status this change moved to), current_delivery_status, collection_status, reason, at, plus the memo's money now: total_amount, delivered_amount, collected_amount, balance_due. |
| GET | `/mobile/me/credit-chemists` | `{data: [...]}`, customers of my memos who still owe. Fields: outstanding, overdue_amount, credit_amount, next_due_date, credit_note_balance, and `memos[]` with due dates. |

## Position and performance
| Method | Path | Body | Result |
|---|---|---|---|
| POST | `/mobile/me/location` | `{latitude, longitude, accuracy?}` | `{recorded}`. For the depot's tracking map. Send about every 2 minutes while the app is open; a position less than 45 s after the last one is not stored (`recorded: false`). Check-in and the field report already record a position. |
| GET | `/mobile/me/performance[?month=YYYY-MM]` or `?start=&end=` | – | `{start, end, has_target, target_deliveries, target_collections, target_amount, actual_deliveries, actual_collections, actual_amount}`. Default is the current month. Targets are pro-rated for part of a month; a range is at most 366 days. |

The **exception list** (cold-chain items) needs no endpoint. It is built from `items[].cold_chain` of my memos.

## Chemists (customers)
| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `/mobile/chemists[?search=&include_inactive=&limit=]` | – | `{data: [Chemist]}`. Chemist fields: id, code, name, type, phone, email, owner_name, address, city, division, district, thana, image_url, credit_limit, payment_days, credit_allowed, is_active, outstanding, credit_note_balance (the app's "CN balance"). |
| POST | `/mobile/chemists` | `{code?, name, type?, phone?, email?, owner_name?, address?, city?, division?, district?, thana?, image_url?}` | 201 with a Chemist. `code` is the shop's legacy code; if it is left out a code is generated (CUST-NNNN). A code that already exists returns **409**. The new chemist is cash-only until the depot sets credit terms. Send blank optional fields as null (an empty `email` is rejected). |
| PUT | `/mobile/chemists/{id}` | same fields | Orders refer to the code, so a different `code` returns **400**. Credit limit and payment days are set on the web only. |
| POST | `/mobile/chemists/{id}/active` | `{active}` | Chemist. Marks the shop active or inactive (audit-logged). |

## Files
| Method | Path | Notes |
|---|---|---|
| POST | `/files/{kind}` | Multipart field `file`. `kind` is `deposit` (image or PDF), `chemist` (image) or `profile` (image). Limit 5 MB; the type is checked from the file's content. Returns `{url}`; put it in `attachment_url`, `image_url` or `photo_url`. |
| GET | `/files/{kind}/{name}` | Signed-in users only. Send the Bearer token, e.g. with `Image.network(url, headers: ...)`. |

## Older endpoints
`/mobile/assigned-memos`, `/mobile/accept-memo`, `/mobile/my-accepted-memos` and `/mobile/loading-number/{n}/status` are kept for older builds. New code uses the `/mobile/me/...` endpoints.
