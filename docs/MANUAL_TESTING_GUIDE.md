# Manual testing guide: Renata DMS, web and delivery app, start to end

This is the complete manual test of Renata DMS on the **staging** copy. Real data is never touched. The test follows one business day:

1. Orders are taken in the morning.
2. The vans are loaded.
3. The delivery people deliver and collect money in the app.
4. In the evening the depot approves the deliveries, counts the returns, banks the cash and reconciles.

The later parts cover credit, customer returns, inventory, tracking and administration.

Each test is a **card**:

| Field | Meaning |
|---|---|
| **Who** | The role that does the action, and where: web Window 1, web Window 2, or the phone app |
| **Where** | The menu path or app screen |
| **Do** | The exact clicks and values |
| **Expect** | What you should see right away |
| **Also check** | What the action changes in **other** places (stock, wallet, receivables, other roles' screens). Open those screens and check them too. |
| **Result** | Tick Pass, or write Fail with a note |

Work top to bottom. Later cards use the memos made by earlier ones. Time: about 6 hours, best split over two days (see [Part 7](#part-7-time-plan)).

---

## Part 1. Setup (once, about 20 minutes)

### 1.1 What you need
| Item | Where |
|---|---|
| Docker Desktop, running | The Windows tray icon says "Engine running" |
| Staging web app | http://localhost:9091 on this PC; http://192.168.68.104:9091 from the phone or another PC on the same Wi-Fi |
| Accounts and passwords | `C:\project\distribution_reneta\staging\ACCOUNTS.md` |
| Delivery app | `C:\project\distribution_reneta\staging\LogiCollectPro-staging.apk` |
| Android phone on the same Wi-Fi | A real phone is best (GPS and camera) |
| Two browser windows | **Window 1:** normal window, signed in as the **Dhaka manager** all day. **Window 2:** a private/incognito window for the other roles. Sign out before switching person. |
| Paper or a copy of this file | to tick results and write down memo and loading numbers |

### 1.2 Check staging is running
1. Docker Desktop → **Containers** → group **renata_staging**. Six containers should be green: web, backend, postgres, redis, backup, certbot.
2. Open http://localhost:9091. The sign-in page appears.
3. If it is not running, open Git Bash in `C:\project\distribution_reneta\distribution_reneta_webapp` and run the command below. Wait 1 minute, then reload.
   ```bash
   docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging up -d
   ```

### 1.3 Let the phone reach this PC (once)
1. Start menu → type "PowerShell" → right-click → **Run as administrator**, then run:
   ```powershell
   netsh advfirewall firewall add rule name="Renata staging 9091" dir=in action=allow protocol=TCP localport=9091
   ```
2. On the phone's browser, open `http://192.168.68.104:9091`. The sign-in page must appear.
   - If it does not, check that both devices are on the same Wi-Fi (not a guest network).
   - Run `ipconfig` on the PC. If the Wi-Fi IPv4 address is no longer 192.168.68.104, the APK must be rebuilt for the new address; ask the developer.

### 1.4 Install the app
1. Copy the APK to the phone (USB, Google Drive or WhatsApp to yourself) and open it.
2. Allow "Install unknown apps", then tap **Install**.
3. Open **LogiCollect Pro**.
   - Location: **While using the app**.
   - Camera: **Allow**.

### 1.5 The people
| Role | Signs in with | Uses | Can do |
|---|---|---|---|
| Administrator | admin@staging.test | Web | Everything; users, imports |
| **Dhaka manager** | manager.dhaka@staging.test | Web | Validate, approve exceptions, print, assign, approve deliveries and collections, approve receipts, adjustments and transfers, targets, reconciliation |
| Order entry | orders.dhaka@staging.test | Web | Create orders; view lists. **Cannot** validate or approve. |
| Warehouse | warehouse.dhaka@staging.test | Web | Stock receipts (save, not approve), delivery returns, adjustments |
| Transport | transport.dhaka@staging.test | Web | Print, assign, vehicles, trips, tracking |
| Billing | billing.dhaka@staging.test | Web | Collections, deposits, receivables, create and verify reconciliation. **Cannot** approve reconciliation. |
| Finance | finance.dhaka@staging.test | Web | Approve deposits and reconciliation, reports |
| Chattogram manager | manager.ctg@staging.test | Web | Same as the Dhaka manager, but only Chattogram data |
| Rahim (delivery) | 01710000011 | **App only** | Route DHK-01 |
| Karim (delivery) | 01710000012 | **App only** | Route DHK-02 |
| Sumon (delivery) | 01710000031 | **App only** | Chattogram |

### 1.6 The starting data (staging baseline)
**Customers:**

| Customer | Route | Credit limit | Payment days | Note |
|---|---|---|---|---|
| Jononi Medical Hall | DHK-01 | ৳50,000 | 15 | |
| Shapla Pharmacy | DHK-01 | – | – | Cash only |
| Popular Medicine Corner | DHK-01 | ৳30,000 | – | |
| Lazz Pharma | DHK-02 | ৳200,000 | 30 | |
| Arogga Drug House | DHK-02 | **৳2,000** | 7 | Small limit, used for the credit tests |
| Moon Pharmacy | DHK-02 | ৳25,000 | – | |
| Chittagong Medical Store | CTG-01 | – | – | Chattogram |
| Agrabad Pharmacy | CTG-01 | – | – | Chattogram |

A blank limit means no limit check.

**Dhaka stock.** Stock Management shows the **available** quantity: on hand minus what is reserved for validated orders.

| Product | Price | Batch (expiry) | Available |
|---|---|---|---|
| Rolac 10 mg | ৳12.00 | **25101** (21 Jan 2027, earliest) · 25102 (20 Apr 2028) | 200 · 2,000 |
| Maxpro 20 mg | ৳7.00 | **25201** (5 Feb 2027) · 25202 (30 May 2028) | 300 · 3,000 |
| Fexo 120 mg | ৳9.00 | 25301 | 1,500 |
| Zymet 250 mg | ৳35.00 | 25401 | 800 |
| Calbo-D | ৳10.50 | 25501 | 2,500 |
| Insulin Rapid (cold chain) | ৳520.00 | 25601 | 60 |
| Hep-B Vaccine (cold chain) | ৳310.00 | 25701 | 40 |
| Oral Saline | ৳6.00 | 25801 | **5** |

Chattogram has its own stock: Rolac 600, Maxpro 900, Zymet 300, Oral Saline 400.

### 1.7 Price rule (use it to check every amount)
- **Quantity** is what the customer pays for. **Free goods** come on top, at ৳0.
- Line amount = quantity × price × (1 − discount %). No VAT.
- **Example:** Rolac qty 10 + free 2 at ৳12 = **৳120**. The customer receives 12 pieces, and 12 leave stock.
- **Partial delivery:** the customer pays only for what was delivered. Paid goods count first, free goods last.

### 1.8 Write these down as you go
| Item | Value |
|---|---|
| Jononi memo no. | |
| Shapla memo no. | |
| Popular memo no. | |
| Arogga memo no. | |
| Rahim's loading no. (first) | |
| Karim's loading no. | |
| Rahim's second loading no. | |
| Rahim's third loading no. | |
| Deposit no. | |

---

## Part 2. Morning at the depot: orders (sections A and B)

### A. Sign-in and access

#### A1 · Order entry sees only order screens
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Sign-in page |
| **Do** | Sign in. Open every menu group in the left sidebar. |
| **Expect** | Shown: Dashboard; Order Management (Sales Order, Delivery Order, Route Wise Memo List, Remaining Cash, Lifecycle Tracker, MIS Report); Inventory (view only); Billing (view only). **Not** shown: Assigned Order List, Approval for Collection, Reconciliation, Stock Receive, Master Data (Employees, Data Import) or Platform → Audit Logs. |
| **Result** | ☐ Pass ☐ Fail |

#### A2 · Each role sees its own menus
| | |
|---|---|
| **Who** | Billing, then Warehouse, then Transport, then Finance (Window 2; sign out between each) |
| **Do** | Sign in as each one and look at the menu. |
| **Expect** | **Billing:** Billing (Collection Deposits, Receivables, Reconciliation), Remaining Cash, Approval for Collection. **Warehouse:** Inventory Management, Stock Receive. **Transport:** Transport Management, Route Wise Memo List, Assigned Order List. **Finance:** Billing, Reconciliation, reports. |
| **Result** | ☐ Pass ☐ Fail |

#### A3 · Too many wrong passwords
| | |
|---|---|
| **Who** | Anyone, Window 2 |
| **Do** | Enter finance.dhaka@staging.test with a wrong password 6 times. |
| **Expect** | After 5 failures sign-in is refused for a while with a clear message, even with the right password. Wait about 15 minutes before using Finance again. |
| **Also check** | Later, in O4: the Audit Logs list the failed logins. |
| **Result** | ☐ Pass ☐ Fail |

#### A4 · Delivery staff cannot use the web
| | |
|---|---|
| **Who** | Rahim, Window 2 |
| **Do** | On the web sign-in page, enter 01710000011 and Rahim's password. |
| **Expect** | Refused. Delivery staff use the app only. |
| **Result** | ☐ Pass ☐ Fail |

#### A5 · Depots are kept apart
| | |
|---|---|
| **Who** | Chattogram manager, Window 2 |
| **Where** | Order Management → Delivery Order; Inventory Management → Stock Management |
| **Do** | Look at both screens. **Repeat after B4**, when Dhaka has orders. |
| **Expect** | No Dhaka orders. Stock shows only Chattogram batches (25103, 25203, 25402, 25802). |
| **Result** | ☐ Pass ☐ Fail |

#### A6 · Sign-out really signs out
| | |
|---|---|
| **Who** | Any web user |
| **Do** | Sign out, then press the browser **Back** button. |
| **Expect** | The sign-in page, not the old data. |
| **Result** | ☐ Pass ☐ Fail |

Now sign in **Window 1 as the Dhaka manager** and keep it open.

### B. Sales orders and validation

#### B1 · Jononi's order (free goods)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Order Management → **Sales Order** |
| **Do** | 1. **Customer**: type "Jononi" and pick **Jononi Medical Hall**. 2. **Route \***: DHK-01. 3. **PSO / Employee**: any. 4. **Delivery date**: today. 5. **Product code**: Rolac 10 mg. The **Batch number \*** fills itself with **25101**; leave it. 6. Quantity **10**, **Free goods** **2**. 7. **Add item**. 8. **Save & Continue**. |
| **Expect** | After Add item, the line total is **৳120.00**. After saving: the toast "Order saved", and you are on **Delivery Order** with the order in status **Order Created**. |
| **Also check** | Stock Management: Rolac 25101 is **still 200**. Nothing is reserved before validation. |
| **Result** | ☐ Pass ☐ Fail |

#### B2 · Shapla's order (discount)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Do** | Sales Order: **Shapla Pharmacy**, route DHK-01, **Maxpro 20 mg** (batch fills itself with **25201**), qty **20**, **Discount % 10**. Add item, then Save & Continue. |
| **Expect** | Line total **৳126.00** (20 × 7 × 0.9). |
| **Result** | ☐ Pass ☐ Fail |

#### B3 · Popular's order (two lines)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Do** | Sales Order: **Popular Medicine Corner**, DHK-01. **Fexo 120 mg** qty **10**, Add item; **Calbo-D** qty **10**, Add item. Save & Continue. |
| **Expect** | Lines ৳90.00 and ৳105.00; order total **৳195.00**. |
| **Result** | ☐ Pass ☐ Fail |

#### B4 · Order entry cannot validate; the manager validates
| | |
|---|---|
| **Who** | First Order entry (Window 2), then the **Dhaka manager** (Window 1) |
| **Where** | Order Management → **Delivery Order** |
| **Do** | 1. As Order entry: look for the truck icon (**Validate order**) and **Validate All**. 2. As the manager: tick the 3 orders, then **Validate All (3)**. |
| **Expect** | Order entry: no validate buttons, or the server refuses with "permission". Manager: the toast "Orders validated". Each order gets an **8-digit memo number** (starts with 26) and status **Validated**. **Write the 3 memo numbers down.** |
| **Also check** | **Stock Management (Batchwise stock):** Rolac 25101 **188** (12 reserved: 10 + 2 free); Maxpro 25201 **280**; Fexo 25301 **1,490**; Calbo-D 25501 **2,490**. **Route Wise Memo List**, route DHK-01: the 3 memos are listed. Repeat **A5** now. |
| **Result** | ☐ Pass ☐ Fail |

#### B5 · The earliest-expiry batch is used (FEFO)
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Order Management → **MIS Report** (or the row icon **View in MIS Report** on Delivery Order) |
| **Do** | Open the Jononi memo. |
| **Expect** | Rolac reserved from batch **25101** (the earliest expiry), not 25102. |
| **Result** | ☐ Pass ☐ Fail |

#### B6 · Short stock is refused
Oral Saline has only 5 in stock. Two orders of 5 each can't both get it.

| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: Sales Order, **Jononi**, DHK-01, **Oral Saline** qty **5**, Save & Continue. 2. Another order: **Shapla**, DHK-01, **Oral Saline** qty **5**, Save & Continue. 3. Manager: Delivery Order → validate the **Jononi** saline order (truck icon). 4. Then validate the **Shapla** saline order. |
| **Expect** | The Jononi saline order is **Validated** and Oral Saline available goes 5 → **0**. The Shapla saline order shows the red **Validation failed** pill; hover or open it to see a short-stock message. It has no memo number, and nothing is reserved. |
| **Also check** | Order entry: try a new saline order now. The quantity field refuses more than the available stock (0). |
| **Result** | ☐ Pass ☐ Fail |

#### B7 · Over the credit limit: held for approval
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: Sales Order, **Arogga Drug House**, route **DHK-02**, **Zymet 250 mg** qty **60**, Save & Continue. 2. Manager: validate it. |
| **Expect** | The order total is **৳2,100** and the limit is ৳2,000. The orange **Needs approval** pill appears; the message says it is over the credit limit 2000.00. No memo number yet. |
| **Also check** | Stock Management: Zymet 25401 is **still 800**. A held order reserves nothing until it is approved. |
| **Result** | ☐ Pass ☐ Fail |

#### B8 · Only managers (and billing) can approve exceptions
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Delivery Order → the Arogga row |
| **Expect** | **No** shield icon (**Approve exception**). |
| **Result** | ☐ Pass ☐ Fail |

#### B9 · The manager approves the exception with a reason
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Delivery Order → Arogga row → shield icon **Approve exception** |
| **Do** | 1. Leave the reason empty and confirm. 2. Type "Owner approved, regular customer" and confirm. |
| **Expect** | 1. Not allowed without a reason. 2. The order becomes **Validated** with a memo number. **Write it down.** |
| **Also check** | Zymet 25401 is now **740**. In O4: the Audit Logs show this approval with your reason. |
| **Result** | ☐ Pass ☐ Fail |

#### B10 · Editing a validated order sends it back
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Delivery Order → **Edit** the validated **Jononi saline** order (from B6). Change qty 5 → 4 and save. |
| **Expect** | The order goes back to **Order Created** and must be validated again; its reservation is released. Stock Management: Oral Saline back to **5**. |
| **Result** | ☐ Pass ☐ Fail |

#### B11 · Cancel or delete orders you no longer need
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 1. **Delete** the failed Shapla saline order (B6): the trash icon, then confirm. 2. Try to **Delete** the Jononi saline order. 3. Instead, use the row icon **Cancel order** with the reason "Test order". |
| **Expect** | 1. Deleted: it never had a memo number. 2. Refused: "This order already has a memo number; cancel it instead of deleting it." 3. The order shows **Cancelled**. Oral Saline stays at **5**. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 3. Loading the vans (section C)

### C. Print and assign

#### C1 · Print the memos
| | |
|---|---|
| **Who** | Dhaka manager (or Transport), Window 1 |
| **Where** | Order Management → **Route Wise Memo List** |
| **Do** | Filter **route DHK-01**. Tick the 3 memos (Jononi, Shapla, Popular), then **Print** (Memo & Packing list). |
| **Expect** | A PDF opens. Each memo shows its number, customer, lines and total: Jononi ৳120.00 with Rolac free 2 at ৳0; Shapla ৳126.00; Popular ৳195.00. The packing list adds up the quantities, with Rolac as 12. |
| **Also check** | The memos now show **Memo Printed**. |
| **Result** | ☐ Pass ☐ Fail |

#### C2 · Assign Rahim and a van
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Keep the 3 memos ticked. **Assign DA (Employee)**: Rahim. **Assign Vehicle**: VH-DHK-1. Click **Assign**. |
| **Expect** | A **loading number** like `20261208-0001`. The memos show **Assigned**. **Write the loading number down.** |
| **Also check** | **Assigned Order List:** a loading group with Rahim, VH-DHK-1 and the 3 memos. **Rahim's app:** after a pull-to-refresh, the 3 memos appear (checked in D2). |
| **Result** | ☐ Pass ☐ Fail |

#### C3 · Assign Karim the Arogga memo
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Route Wise Memo List, route **DHK-02**. Tick the Arogga memo, **Print**, then assign to **Karim** with **VH-DHK-2**. |
| **Expect** | A second loading number. **Write it down.** |
| **Result** | ☐ Pass ☐ Fail |

#### C4 · An unprinted memo cannot be assigned
| | |
|---|---|
| **Who** | Order entry, then the manager |
| **Do** | Order entry: a new order for **Moon Pharmacy**, DHK-02, Fexo qty 5. Manager: validate it, then on Route Wise Memo List (DHK-02) tick it **without printing** and click Assign. |
| **Expect** | Refused with a message that the memo must be printed first. Leave this memo; it is not used again. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 4. On the road: the delivery app (section D)

**How the app works:**
- **Memo screen:** what was *delivered*. Use the DELIVERY TYPE bar: FULL / PARTIAL / POSTPONE / CANCEL.
- **Collections tab:** the *money*. Use FULL / PARTIAL / POSTPONE / CANCEL, then COLLECT.

Everything can be corrected until the depot approves the delivery in the evening.

### D. Delivery app

#### D1 · Sign in and stay signed in
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | Open LogiCollect Pro and sign in with 01710000011 and the password. Close the app fully (swipe it away from recent apps) and open it again. |
| **Expect** | Signed in again without typing the password. The password is never stored on the phone; a secure token is. |
| **Result** | ☐ Pass ☐ Fail |

#### D2 · Rahim sees only his memos
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | **Dashboard** and **My Tasks** tabs |
| **Expect** | The 3 DHK-01 memos with customer, amount and items: Jononi ৳120, Shapla ৳126, Popular ৳195. Karim's Arogga memo is **not** shown. |
| **Result** | ☐ Pass ☐ Fail |

#### D3 · Route order
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | **Route** tab |
| **Expect** | Stops in route order: Jononi → Shapla → Popular, each **pending**. |
| **Result** | ☐ Pass ☐ Fail |

#### D4 · Accept and check in at Jononi
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | My Tasks → tap the Jononi memo |
| **Do** | Tap **Accept Memo**, then **Check In at Shipment Point**. Allow location if asked. |
| **Expect** | The toasts "Memo accepted successfully" and "Checked in at shipment point successfully". The status chip changes PENDING → ACCEPTED → CHECKED IN. |
| **Also check** | Web, Window 1, Assigned Order List: the Jononi memo now shows **At Customer**. |
| **Result** | ☐ Pass ☐ Fail |

#### D5 · Jononi: full delivery, full cash
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. On the Jononi memo, in the **DELIVERY TYPE** bar choose **FULL**, then **Confirm Full Delivery**. 2. Go to the **Collections** tab. Jononi is listed with due ৳120. 3. Choose **FULL**, then **COLLECT**. In the "Collect Full Payment" dialog: Payment Mode **Cash**, then **Collect ৳120.00**. |
| **Expect** | 1. "Delivery completed successfully"; the memo shows **FULL · TO APPROVE**. 3. "Full payment of ৳120.00 collected successfully (cash)". Jononi leaves the Collections list. |
| **Also check** | **Wallet** (Menu → Wallet): ৳120 collected, **waiting for the depot's approval**. You cannot deposit it yet. **Web Assigned Order List:** Jononi shows **Fully Delivered**. |
| **Result** | ☐ Pass ☐ Fail |

#### D6 · Shapla: partial delivery
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Open the Shapla memo, **Accept Memo**, **Check In at Shipment Point**. 2. DELIVERY TYPE **PARTIAL**. Under **DELIVER QTY**, set Maxpro to **12** (of 20) and type the reason "Shop short of cash". 3. **Mark as Delivered**, then confirm in the "Confirm Partial Delivery" dialog. 4. **Collections** tab: Shapla, **FULL**, **COLLECT**, Cash, **Collect ৳75.60**. |
| **Expect** | 2. The panel shows Delivered **৳75.60** (12 × 7 × 0.9) and Left ৳50.40. 3. "Partial delivery recorded. Delivered amount: ৳75.60". 4. Collected ৳75.60. |
| **Also check** | **Wallet:** ৳195.60 awaiting approval. **Web Assigned Order List:** Shapla shows **Partial Delivered**. |
| **Result** | ☐ Pass ☐ Fail |

#### D7 · Popular: partial delivery, part cash, the rest on credit
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Popular memo: Accept, Check in, **PARTIAL**: Fexo **10** of 10, Calbo-D **6** of 10 with the reason "Only 6 needed", then **Mark as Delivered** → Confirm. 2. **Collections** tab: Popular, **PARTIAL**, AMOUNT **100**, then **PARTIAL COLLECT**. 3. Popular is still listed with ৳53 due. Choose **POSTPONE**, reason "Will pay next week", then **POSTPONE** and pick a date **7 days from today**. |
| **Expect** | 1. Delivered **৳153.00** (90 + 6 × 10.50). 2. ৳100 collected, ৳53 due. 3. "Collection postponed to <date>". The ৳53 is now **on credit** until that date, and Popular leaves the Collections list. |
| **Also check** | **Wallet:** ৳295.60 awaiting approval (120 + 75.60 + 100). The credit only counts once the depot approves. |
| **Result** | ☐ Pass ☐ Fail |

#### D8 · Corrections before approval
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Reopen the Jononi memo and choose **PARTIAL**: Rolac 10 of 12, reason "test". Mark as Delivered. 2. Then change it back to **FULL** → Confirm Full Delivery. In **Collections**, check that Jononi is fully paid again; if it shows ৳120 due, collect it again (FULL → Cash). |
| **Expect** | Both changes are accepted. The final state is Jononi FULL, ৳120 cash. The wallet is back to ৳295.60 awaiting approval. |
| **Result** | ☐ Pass ☐ Fail |

#### D9 · Exception List
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Exception List** |
| **Expect** | Empty: there are no cold-chain items on Rahim's memos. (N2 tests a cold-chain item.) |
| **Result** | ☐ Pass ☐ Fail |

#### D10 · Performance
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Performance Analysis** |
| **Expect** | Targets of 120 deliveries, 100 collections and ৳250,000, with this month's actuals (deliveries count only after the depot approves). |
| **Result** | ☐ Pass ☐ Fail |

#### D11 · No connection
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | Turn Wi-Fi off and pull down to refresh My Tasks. Then turn Wi-Fi on and tap **Retry**. |
| **Expect** | A clear "no connection" message with **Retry**, not a crash. After Retry the data is back and nothing is lost. |
| **Result** | ☐ Pass ☐ Fail |

**Keep the app open for a few minutes.** The tracking test (L1) uses the positions it sends.

#### D12 · Karim: full delivery, all on credit (the Arogga memo)
| | |
|---|---|
| **Who** | Karim, phone. In the app: Menu → Profile → sign out, then sign in as 01710000012. |
| **Do** | 1. Open the Arogga memo, **Accept Memo**, **Check In**, **FULL**, **Confirm Full Delivery**. 2. **Collections:** Arogga, **FULL**, **COLLECT**. Switch Payment Mode to **Credit**, set the **Payment Date** to 3 days from today, then **Put on credit**. |
| **Expect** | "Credit payment recorded. Memo will appear again on <date>". Arogga leaves the Collections list. |
| **Also check** | Karim's wallet: ৳0 cash. Afterwards, sign out and **sign back in as Rahim**. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 5. Evening at the depot (sections E, F, collection approval, H)

### E. Delivery approval

#### E1 · Review Rahim's loading
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Order Management → **Assigned Order List** → Rahim's loading → **Review delivery** |
| **Expect** | The dialog is **pre-filled from the app**, one row per item with **Loading qty / Delivered qty / Returned qty**: Rolac 12 / 12 / 0 (Jononi); Maxpro 20 / 12 / 8 (Shapla); Fexo 10 / 10 / 0 and Calbo-D 10 / 6 / 4 (Popular). Each memo shows the cash reported by the app. |
| **Result** | ☐ Pass ☐ Fail |

#### E2 · Approve the delivery
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | In the dialog, click **Approve Delivery**. |
| **Expect** | The toast "Delivery approved". The message says 3 orders moved to collection approval and **2 return checks are waiting in Delivery Returns**. |
| **Also check** | **Stock Management:** the available numbers do **not** change (Rolac 25101 188, Maxpro 25201 280, Calbo-D 2,490). The delivered goods were already reserved, and they have now left on-hand stock. The 8 Maxpro and 4 Calbo-D are still held, waiting for the warehouse to count them (F2). **Rahim's app:** the memos show FULL / PARTIAL without "TO APPROVE". **Wallet:** **TO DEPOSIT ৳295.60**, and **Record Deposit** is now possible. **Receivables** (Billing): Popular owes **৳53.00** on credit, due in 7 days. |
| **Result** | ☐ Pass ☐ Fail |

#### E3 · Same approval for Karim
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Assigned Order List → Karim's loading → Review delivery → **Approve Delivery**. |
| **Expect** | Approved; no returns. |
| **Also check** | **Receivables:** Arogga owes **৳2,100.00** on credit, due in 3 days. |
| **Result** | ☐ Pass ☐ Fail |

#### E4 · Approving twice is refused
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Try Review delivery → Approve Delivery on Rahim's loading again. |
| **Expect** | Refused: already approved, or the buttons are gone. Stock does not change again. |
| **Result** | ☐ Pass ☐ Fail |

### F. Undelivered goods come back

#### F1 · Rahim sees what he must return
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Return Products** |
| **Expect** | Maxpro 8 and Calbo-D 4, both **waiting for the depot check**. |
| **Result** | ☐ Pass ☐ Fail |

#### F2 · The warehouse counts the returns
| | |
|---|---|
| **Who** | Warehouse, Window 2 |
| **Where** | Stock Receive → **Delivery Returns** (filter: **Waiting to verify**) |
| **Do** | 1. Maxpro row → **Verify return**: **Received qty 8** → confirm. 2. Calbo-D row → Verify return: **Received qty 3**, Remarks "1 missing" → confirm. |
| **Expect** | "Return verified" for both; they move to **Verified**. |
| **Also check** | **Stock Management:** Maxpro 25201 **288** (280 + 8); Calbo-D 25501 **2,493** (2,490 + 3). The missing Calbo-D is written off (on hand −1). Rahim's **Return Products** now shows **Verified**. |
| **Result** | ☐ Pass ☐ Fail |

#### F3 · Counting twice is refused
| | |
|---|---|
| **Who** | Warehouse, Window 2 |
| **Do** | Filter **Verified**; try to verify the Maxpro return again. |
| **Expect** | No Verify button, or refused. Stock does not change. |
| **Result** | ☐ Pass ☐ Fail |

### Collection approval (the depot confirms the money)

#### CA1 · Approve the collections of Rahim's loading
| | |
|---|---|
| **Who** | Dhaka manager (or Billing), Window 1 |
| **Where** | Order Management → **Approval for Collection** |
| **Do** | Expand Rahim's loading. Check the memos, then click **Approve**. |
| **Expect** | Listed: Jononi **Fully Collected** ৳120; Shapla **Fully Collected** ৳75.60; Popular **Credit** ৳100 collected, ৳53 pending. After Approve: "Collection approved successfully", and the loading leaves the list. |
| **Also check** | **Order Lifecycle Tracker** for the Jononi memo: **Collection** is now complete (6 of 8 steps). Billing completes after the deposit. |
| **Result** | ☐ Pass ☐ Fail |

#### CA2 · Approve Karim's credit
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Approval for Collection |
| **Do** | Karim's loading → Approve. |
| **Expect** | Arogga **Credit**, ৳0 collected, ৳2,100 pending → approved. |
| **Result** | ☐ Pass ☐ Fail |

### H. Cash to the bank

#### H1 · Rahim deposits part of the cash by bKash
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Wallet** → **Record Deposit** |
| **Do** | Method **bKash**, amount **200**, transaction ID "TEST-BK-001". **Take Photo** of any paper as the slip, then submit. |
| **Expect** | The deposit is created as **Pending**. The wallet shows ৳200 deposited (pending) and **৳95.60 to hand in at the depot**. **Write the deposit number down.** |
| **Also check** | **Deposit Report** (Menu): the deposit, status Pending. |
| **Result** | ☐ Pass ☐ Fail |

#### H2 · Billing sees the slip
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Collection Deposits** |
| **Do** | Find Rahim's deposit; open **View deposit slip**. |
| **Expect** | The row shows Total collection **৳295.60**, Deposit amount **৳200.00**, Remaining **৳95.60**, Method bKash, the transaction number, status **Pending**. The slip photo opens. |
| **Result** | ☐ Pass ☐ Fail |

#### H3 · Billing approves the deposit
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Do** | **Approve deposit** → confirm. |
| **Expect** | "Deposit approved"; the status is **Approved**. |
| **Also check** | Rahim's **Deposit Report**: **Approved**. **Lifecycle Tracker** for Jononi: **all 8 steps complete**. |
| **Result** | ☐ Pass ☐ Fail |

#### H4 · Rahim hands in the remaining cash at the depot
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → Collection Deposits → **Receive Remaining Cash** |
| **Do** | Select collection person **Rahim** and his deposit. Cash Received **95.60**, then save. |
| **Expect** | "Cash Received Successfully" and a printable receipt. New remaining balance **৳0.00**. |
| **Also check** | Rahim's **Wallet:** nothing left to hand in or deposit (৳0). |
| **Result** | ☐ Pass ☐ Fail |

#### H5 · Remaining Cash and Collection list
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Order Management → **Remaining Cash and Collection** |
| **Expect** | It lists only memos whose money is collected at the depot (approved without app cash). Rahim's first loading is **not** here, because its money came through the app. G4 uses this screen. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 6. More cases (sections G, I, J, K, L, M, N, O)

### G. Postponed and refused deliveries

#### G1 · Two more memos for Rahim
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: **Jononi**, DHK-01, **Maxpro** qty **10** (৳70); and **Shapla**, DHK-01, **Fexo** qty **5** (৳45). 2. Manager: validate both, print both (Route Wise Memo List, DHK-01), and assign both to **Rahim** with VH-DHK-1. |
| **Expect** | A new loading number. **Write it down.** |
| **Also check** | Stock: Maxpro 25201 **278**; Fexo 25301 **1,485**. |
| **Result** | ☐ Pass ☐ Fail |

#### G2 · Postpone one, refuse the other
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Jononi (Maxpro) memo: Accept, Check in, **POSTPONE**, reason "Shop closed", then **Postpone Delivery**. 2. Shapla (Fexo) memo: Accept, Check in, **CANCEL**, reason "Refused", then **Cancel Delivery**. |
| **Expect** | The toasts "Memo postponed: Shop closed" and "Memo cancelled: Refused". Neither memo appears in Collections. |
| **Result** | ☐ Pass ☐ Fail |

#### G3 · The depot approves
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Assigned Order List → the new loading → Review delivery → **Approve Delivery**. |
| **Expect** | The message: 1 postponed (put it on a new loading), 1 not delivered, and 1 return check waiting. |
| **Also check** | **Postponed memo:** it leaves this loading; Maxpro **stays reserved** (still 278) and the memo can be assigned again. **Refused memo:** it owes nothing (not in Receivables); its 5 Fexo wait in **Delivery Returns**. As Warehouse, verify **5** → Fexo back to **1,490**. |
| **Result** | ☐ Pass ☐ Fail |

#### G4 · Second attempt; cash taken at the depot
| | |
|---|---|
| **Who** | Manager, then Rahim, then the manager |
| **Do** | 1. Manager: Route Wise Memo List → the postponed Jononi memo → assign to **Rahim** + VH-DHK-1 (a new loading). 2. Rahim: Accept, Check in, **FULL**, Confirm Full Delivery. **Do not collect in the app.** 3. Manager: Review delivery → Approve Delivery. 4. Manager: **Remaining Cash and Collection** → this loading → **Collect** → keep ৳70.00 → confirm. |
| **Expect** | 3. Approved; the memo is **Pending** collection. 4. "Cash collected successfully", and a **money receipt** PDF downloads. The memo shows **Fully Collected**. |
| **Also check** | Rahim's **Wallet:** **TO DEPOSIT ৳70.00**. Cash taken at the depot is still counted to the delivery person until it is deposited. |
| **Result** | ☐ Pass ☐ Fail |

### I. Credit and receivables

#### I1 · Receivables
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Receivables** |
| **Expect** | **Customers Owing:** Popular ৳53.00 on credit (next due in about 7 days) and Arogga ৳2,100.00 (due in 3 days). Expand a customer to see the memo, with Delivered / Due / Value / Collected / Outstanding. |
| **Result** | ☐ Pass ☐ Fail |

#### I2 · The app shows the credit shops
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Credit Chemist Shops** |
| **Expect** | Popular, CREDIT **৳53**, with the days left and the due date. (Arogga is Karim's, so Rahim does not see it.) |
| **Result** | ☐ Pass ☐ Fail |

#### I3 · Popular pays the credit
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | On Popular, tap **Clear Credit** → confirm **Clear Credit**. |
| **Expect** | "Credit cleared successfully"; the list says "All credits cleared". |
| **Also check** | **Receivables** (Billing): Popular is gone. **Wallet:** TO DEPOSIT **৳123.00** (70 + 53). **Approval for Collection** (manager): Popular's memo is back as **Fully Collected**, because new money needs approval. **Approve** it. |
| **Result** | ☐ Pass ☐ Fail |

#### I4 · A deposit can be rejected
| | |
|---|---|
| **Who** | Rahim (phone), then Billing (Window 2) |
| **Do** | 1. Rahim: Wallet → Record Deposit, **Nagad**, amount **123**, transaction "TEST-NG-001", slip photo. 2. Billing: Collection Deposits → this deposit → **Reject deposit**, reason "Wrong transaction number". |
| **Expect** | The deposit is **Rejected**. |
| **Also check** | Rahim's **Wallet:** TO DEPOSIT is back to **৳123.00**, and the Deposit Report shows Rejected. Then record the deposit again (correct number "TEST-NG-002"), and have Billing **Approve** it. The wallet ends at ৳0. |
| **Result** | ☐ Pass ☐ Fail |

#### I5 · A new order for a customer over the limit
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | New order: **Arogga**, DHK-02, **Zymet** qty **1** (৳35). Manager validates it. |
| **Expect** | **Needs approval**, because ৳2,100 owed + ৳35 is over ৳2,000. **Leave it held**; J5 uses it. |
| **Result** | ☐ Pass ☐ Fail |

### J. Customer returns and credit notes

#### J1 · Arogga returns 10 Zymet
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the **manager** approves (Window 1) |
| **Where** | Stock Receive → **Stock Return Receive** |
| **Do** | 1. Depot: Dhaka. **Return From**: Arogga Drug House. **Memo / Invoice Number**: the Arogga memo number. **Return Reason**: "Customer return". 2. **Add Item**: Product Zymet, Batch Number **25401**, Expiry Date 22/12/2027, Depot Quantity **10**, then Save. 3. **Save & Close**. 4. Manager: Stock Receive → **All Receipts** → open the return → **Approve**. |
| **Expect** | The warehouse can save but **not approve**. After the manager approves: "Receipt approved". |
| **Also check** | Stock: Zymet 25401 **750** (740 + 10). |
| **Result** | ☐ Pass ☐ Fail |

#### J2 · A credit note is created and used automatically
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → Receivables → **Credit Notes** tab |
| **Expect** | A credit note of **৳350.00** (10 × 35). **Set Against Memos** ৳350.00, **Remaining** ৳0.00. |
| **Also check** | **Customers Owing:** Arogga now **৳1,750.00**. The credit note is **not cash**: it is not in any wallet or deposit. |
| **Result** | ☐ Pass ☐ Fail |

#### J3 · Cannot return more than was delivered
| | |
|---|---|
| **Who** | Warehouse, then the manager |
| **Do** | A new Stock Return Receive for the same Arogga memo with Zymet **60**. Save, then the manager tries to approve. |
| **Expect** | Refused: only 50 more can come back (60 delivered − 10 returned). |
| **Result** | ☐ Pass ☐ Fail |

#### J4 · The held order passes now
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Delivery Order → the held Arogga Zymet-1 order from I5 → **Validate order** again. |
| **Expect** | **Validated**: ৳1,750 + ৳35 is under the ৳2,000 limit. |
| **Also check** | Zymet 25401 **749**. |
| **Result** | ☐ Pass ☐ Fail |

### K. Reconciliation and reports

#### K1 · Create a reconciliation for Rahim's first loading
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Reconciliation** → **New Reconciliation** |
| **Do** | Enter Rahim's **first** loading number, then **Create Reconciliation**. |
| **Expect** | Per memo: **Delivered** (Jononi 120.00, Shapla 75.60, Popular 153.00 = **৳348.60**), **Collected** (the same), Receivable 0, **Variance 0**. Status **Pending verification**. |
| **Result** | ☐ Pass ☐ Fail |

#### K2 · Verify, then billing cannot approve
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Do** | **Review and verify** → verify. Then look for **Approve reconciliation**. |
| **Expect** | "Reconciliation verified"; status **Pending approval**. Billing has **no** approve button, or is refused. |
| **Result** | ☐ Pass ☐ Fail |

#### K3 · Finance approves; a second one is refused
| | |
|---|---|
| **Who** | Finance, Window 2 |
| **Do** | Reconciliation → the run → **Approve reconciliation**. Then try **New Reconciliation** for the same loading. |
| **Expect** | "Reconciliation approved". The second one is refused (one per loading). |
| **Result** | ☐ Pass ☐ Fail |

#### K4 · A variance must be explained
| | |
|---|---|
| **Who** | Billing, then Finance |
| **Do** | New Reconciliation for **Karim's** loading. |
| **Expect** | Arogga: Delivered 2,100, Collected 0, Receivable 2,100 (approved credit) → no variance. If a memo shows a variance, it needs **Resolve** with a reason before it can be approved. Verify, then Finance approves. |
| **Result** | ☐ Pass ☐ Fail |

#### K5 · The lifecycle is complete
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Order Management → **Order Lifecycle Tracker** |
| **Do** | Enter the Jononi memo number. |
| **Expect** | All 8 steps are done: Order Creation, Validation, Route Wise, Assignment, Delivery, Collection, Billing, MIS Report. |
| **Result** | ☐ Pass ☐ Fail |

#### K6 · Reports match what you did
| | |
|---|---|
| **Who** | Finance (or the manager) |
| **Where** | Platform → **Report Center** |
| **Do** | Date range: today. Run Daily sales by depot, Collections by delivery person, Outstanding by customer, Near-expiry stock, and Delivery performance. Export one to CSV. |
| **Expect** | **Sales:** the delivered value of today's approved deliveries. **Collections:** Rahim's and Karim's figures as in the app. **Outstanding:** Arogga ৳1,750. **Near-expiry:** Rolac 25101 and Maxpro 25201 at the top. **Delivery performance:** full, partial, postponed and not-delivered counts as you did them. The CSV opens in Excel. |
| **Also check** | **MIS Report** for one memo shows the same amounts as the memo PDF. |
| **Result** | ☐ Pass ☐ Fail |

### L. Tracking and targets

#### L1 · Where is Rahim?
| | |
|---|---|
| **Who** | Transport, Window 2 (keep Rahim's app open in the foreground) |
| **Where** | Transport Management → **Delivery Tracking** |
| **Expect** | Rahim is **online** on the map near the phone's location, with today's memos. |
| **Result** | ☐ Pass ☐ Fail |

#### L2 · Today's trail
| | |
|---|---|
| **Who** | Transport, Window 2 |
| **Do** | Click Rahim. |
| **Expect** | A line through his positions, with the check-in and delivery points. |
| **Result** | ☐ Pass ☐ Fail |

#### L3 · No background tracking
| | |
|---|---|
| **Who** | Rahim, phone; then Transport |
| **Do** | Put the app in the background (home button) for 15 minutes, then refresh Delivery Tracking. |
| **Expect** | Rahim shows **offline**. The app does not track in the background. |
| **Result** | ☐ Pass ☐ Fail |

#### L4 · The manager sets a target
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Transport Management → **Delivery Targets** |
| **Do** | Change Rahim's delivery target to **50** and save. |
| **Expect** | Saved. In the app, Performance Analysis shows **50** after a refresh. |
| **Result** | ☐ Pass ☐ Fail |

#### L5 · Order entry can only look
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Delivery Targets |
| **Expect** | Can view; no edit or save. |
| **Result** | ☐ Pass ☐ Fail |

### M. Inventory

#### M1 · Receive from the factory
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the manager (Window 1) |
| **Where** | Stock Receive → **Receive from Factory** |
| **Do** | 1. Factory Name "Renata Mirpur", Depot Dhaka. **Add Item**: Rolac, Batch Number **26001**, Expiry Date one year ahead, Depot Quantity **500**, then Save. **Save & Close**. 2. Manager: Stock Receive → **All Receipts** → open it → **Approve**. |
| **Expect** | Saved as a draft; then "Receipt approved". |
| **Also check** | Stock Management **before** approval: no batch 26001. **After:** Rolac 26001 **500**; Rolac total 188 + 2,000 + 500 = **2,688**. |
| **Result** | ☐ Pass ☐ Fail |

#### M2 · Bad receipts are refused
| | |
|---|---|
| **Who** | Warehouse, Window 2 |
| **Do** | Try to add an item with: (a) batch **A12**, (b) Depot Quantity **0**, (c) an expiry date in the past. |
| **Expect** | Each is refused with a clear message (batch must be digits only; quantity must be more than 0; the batch is expired). |
| **Result** | ☐ Pass ☐ Fail |

#### M3 · Stock adjustment
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the manager |
| **Where** | Inventory Management → Stock Adjustment → **New Adjustment**; approve under **Adjustment Request** |
| **Do** | Fexo, batch 25301, **−5**, reason "Damaged". Save. Manager approves. Then try an adjustment of −5,000 Fexo. |
| **Expect** | After approval, Fexo **1,485**. The −5,000 is refused (stock can't go below 0). |
| **Result** | ☐ Pass ☐ Fail |

#### M4 · Depot transfer Dhaka → Chattogram
| | |
|---|---|
| **Who** | Dhaka manager (Window 1), then the Chattogram manager (Window 2) |
| **Where** | Others Delivery → **Depot Transfer**; then Stock Receive → **Receive from Depot** |
| **Do** | 1. Dhaka manager: new transfer of **50 Maxpro**, batch 25202, to Chattogram. Approve or dispatch it. 2. Chattogram manager: Receive from Depot → this transfer → receive **48** → approve. |
| **Expect** | Dhaka Maxpro 25202 **2,950** after dispatch. Chattogram gets **+48** in a Maxpro batch. The 2-unit difference is recorded. |
| **Result** | ☐ Pass ☐ Fail |

#### M5 · Sample/gift and export
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Others Delivery → **Sample Gift Delivery**, then **Export** |
| **Do** | Sample Gift: **5 Calbo-D** to a doctor, then approve. Export: any product, with country and ports. Create a second one and cancel it while it is Pending. |
| **Expect** | **Approved:** stock goes down (Calbo-D **2,488**). There is no money: nothing appears in collections or receivables. The pending one can be cancelled; an approved one cannot. |
| **Result** | ☐ Pass ☐ Fail |

#### M6 · No negative stock
| | |
|---|---|
| **Who** | Dhaka manager |
| **Where** | Stock Management → Product stock and Batchwise stock |
| **Expect** | No negative numbers anywhere. |
| **Result** | ☐ Pass ☐ Fail |

### N. App extras

#### N1 · Profile and password
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Profile**; Menu → **Privacy & Security** |
| **Do** | Change the name and photo. Change the password, sign out, then sign in with the old password and then the new one. |
| **Expect** | The profile is saved. The old password is refused and the new one works. Note the new password, because a reset (Part 8) brings back the old one. |
| **Result** | ☐ Pass ☐ Fail |

#### N2 · Cold-chain item
| | |
|---|---|
| **Who** | Order entry, then the manager, then Rahim |
| **Do** | An order for **Jononi**, DHK-01, **Insulin Rapid** qty **2** (৳1,040). Validate, print, and assign it to Rahim. In the app, open Menu → **Exception List** and the memo. |
| **Expect** | Insulin is listed as cold chain. The memo shows the STORAGE / cold-chain tag. |
| **Result** | ☐ Pass ☐ Fail |

#### N3 · New chemist shop from the app
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | Open the chemists list and create a new shop with division, district, thana, type and a photo. |
| **Expect** | Saved. On the web (Master Data → Customers or Chemist Shop) it appears as **cash only** until the depot sets credit terms. |
| **Result** | ☐ Pass ☐ Fail |

#### N4 · My activity
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **My activity** |
| **Expect** | Every accept, check-in, delivery and collection from today, newest first. |
| **Result** | ☐ Pass ☐ Fail |

### O. Administration

#### O1 · Create a user
| | |
|---|---|
| **Who** | Administrator, Window 2 |
| **Where** | Master Data → **Employees** |
| **Do** | Create a user with role **billing**, depot Dhaka, email and password. Sign out, then sign in as them. |
| **Expect** | It works; they see only the billing menus (as in A2). |
| **Result** | ☐ Pass ☐ Fail |

#### O2 · Block a delivery person
| | |
|---|---|
| **Who** | Administrator (Window 2), then Rahim (phone) |
| **Do** | Block Rahim, then pull to refresh in the app. Unblock him, then sign in again. |
| **Expect** | Blocked: the app stops at once with a message. Unblocked: it works again. |
| **Result** | ☐ Pass ☐ Fail |

#### O3 · Data import
| | |
|---|---|
| **Who** | Administrator, Window 2 |
| **Where** | Master Data → **Data Import** → Customers |
| **Do** | Download the template. Add 2 customers, one with an error (e.g. an empty name), upload, then **Preview**. Fix the error, Preview again, then **Commit**. |
| **Expect** | The bad row is flagged and Commit is refused. After the fix both customers load, and they appear in the Sales Order customer list. |
| **Result** | ☐ Pass ☐ Fail |

#### O4 · Audit log
| | |
|---|---|
| **Who** | Administrator (or Finance), Window 2 |
| **Where** | Platform → **Audit Logs** |
| **Expect** | Today's approvals and rejections, the B9 exception approval **with its reason**, stock adjustments, logins and the failed logins from A3, each with who and when. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 7. Time plan
| Day | Parts | Time |
|---|---|---|
| Day 1 | Setup, A, B, C, D, E, F, collection approval, H | about 3½ hours |
| Day 2 | G, I, J, K, L, M, N, O | about 3 hours |

Don't reset between day 1 and day 2.

### Expected numbers (quick check)
**Dhaka stock (available)**

| After | Rolac 25101 | Maxpro 25201 | Fexo 25301 | Calbo-D 25501 | Zymet 25401 | Oral Saline |
|---|---|---|---|---|---|---|
| Start | 200 | 300 | 1,500 | 2,500 | 800 | 5 |
| B4 validate | 188 | 280 | 1,490 | 2,490 | 800 | 5 |
| B6 | 188 | 280 | 1,490 | 2,490 | 800 | 0 |
| B9 exception approved | 188 | 280 | 1,490 | 2,490 | 740 | 0 |
| B10/B11 | 188 | 280 | 1,490 | 2,490 | 740 | 5 |
| E2 delivery approved | 188 | 280 | 1,490 | 2,490 | 740 | 5 |
| F2 returns counted | 188 | 288 | 1,490 | 2,493 | 740 | 5 |
| G1 / G3 | 188 | 278 | 1,485 → 1,490 | 2,493 | 740 | 5 |
| J1 / J4 | 188 | 278 | 1,490 | 2,493 | 750 → 749 | 5 |
| M3 / M5 | 188 | 278 | 1,485 | 2,488 | 749 | 5 |

C4 (Moon, Fexo 5) also reserves 5 Fexo when validated, so from C4 on, Fexo shows 5 less than this table.

**Rahim's wallet**

| After | Awaiting approval | To deposit | To hand in |
|---|---|---|---|
| D7 | 295.60 | 0 | 0 |
| E2 | 0 | 295.60 | 0 |
| H1 deposit 200 | 0 | 0 | 95.60 |
| H4 cash handed in | 0 | 0 | 0 |
| G4 depot collected 70 | 0 | 70.00 | 0 |
| I3 credit cleared | 0 | 123.00 | 0 |
| I4 deposited and approved | 0 | 0 | 0 |

**Receivables**

| After | Popular | Arogga |
|---|---|---|
| E2/E3 | 53.00 | 2,100.00 |
| I3 | – | 2,100.00 |
| J2 | – | 1,750.00 |

---

## Part 8. Reset staging
This takes staging back to the start: master data loaded, 0 orders. It takes about a minute. Use it before a new full run, or if the data gets confusing. In Git Bash from `C:\project\distribution_reneta\distribution_reneta_webapp`:
```bash
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging stop web backend
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging exec backup sh /scripts/restore.sh /backups/BASELINE-staging-data.dump YES
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging start backend web
```
After a reset:
- Sign in again on the web and in the app.
- Passwords changed in N1 or O1 are back to the ones in `ACCOUNTS.md`.

---

## Part 9. Reporting a failure
For every Fail, send one block:
```
Test: D6
Who: Rahim (app), 01710000011
Did: Shapla memo → PARTIAL → Maxpro 12 of 20 → Mark as Delivered
Expected: "Partial delivery recorded. Delivered amount: ৳75.60"
Saw: <what happened, exact message>
Screenshot: attached
Error id: <if the screen says "Something went wrong on the server", copy the id>
```
- If a failure **blocks** the next steps, send it at once.
- Otherwise send all failures at the end of the day.
- After a fix you'll be told which card to re-run.

---

## Part 10. Troubleshooting
| Problem | What to do |
|---|---|
| http://localhost:9091 doesn't open | Start Docker Desktop, then run the `up -d` command in 1.2. |
| The phone can't connect | Same Wi-Fi? Firewall rule (1.3)? Check `ipconfig`: if the IP is not 192.168.68.104, the APK needs a rebuild. |
| "502 Bad Gateway" after a reset or restart | The API is starting. Wait 30 seconds and reload. |
| A customer or product is missing from a picker | Type part of the name; pickers search the server. Check you are a **Dhaka** user. |
| The **Record Deposit** button is missing or disabled | Cash can be deposited only after the depot approves the delivery (E2). |
| A memo does not show in the app | Pull down to refresh. Check that it is assigned to this delivery person (Assigned Order List). |
| A memo is missing in the app's **Collections** | Memos leave Collections when fully paid or put on credit. Credit memos are in **Credit Chemist Shops**. |
| An order sits at **Needs approval** | Expected for over-limit or overdue customers. The manager uses the shield **Approve exception**. |
| "Validation failed" | Read the reason (stock, batch or customer) and compare it with the card. |
| Location was denied in the app | Phone Settings → Apps → LogiCollect Pro → Permissions → Location → Allow while using. |
| You are suddenly signed out | Sign in again. After a reset everyone must sign in again. |

To see the server log for an error (optional, for the developer):
```bash
docker logs renata_staging-backend-1 --since 10m
```

---

## Questions for the owner (answer while testing)
1. **Cash-only shops and credit.** The app lets a delivery person put a balance on credit even for a cash-only shop (e.g. Shapla). Should that be blocked?
2. **Batch numbers.** Are Renata's batch numbers digits only? Letters are refused today (M2).
3. **Credit rule.** An order goes to "Needs approval" when outstanding + order > credit limit, or when the customer has a memo past its payment days. Is that right? Who may approve (today: managers, billing and administrators)?
