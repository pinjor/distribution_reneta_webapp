# Manual testing guide: Renata DMS, web and delivery app, start to end

This is the complete manual test of Renata DMS on the **test site** on this PC (http://localhost:9091). Real data is never touched.

## Quick start

### Your plan
| When | Part | Data set | What it proves | Time |
|---|---|---|---|---|
| Once, before Day 1 | [1. Setup](#part-1-setup-once-about-20-minutes) | – | The site runs, the phone reaches it, the app is installed; you know the people and the data | 20 min |
| **Day 1** | [2](#part-2-sign-in-and-access-section-a) Sign-in · [3](#part-3-morning-taking-and-validating-orders-section-b) Orders · [4](#part-4-loading-the-vans-section-c) Loading · [5](#part-5-on-the-road-the-delivery-app-section-d) App · [6](#part-6-evening-at-the-depot-sections-e-to-h) Evening | **A** | One full business day, from the order to the money in the bank | about 3½ h |
| **Day 2** | [7](#part-7-day-2-more-business-cases-sections-i-to-l) More cases · [8](#part-8-day-2-tracking-stock-and-administration-sections-m-to-p) Tracking, stock, admin | **A** (do not reset) | Credit, returns, reconciliation, reports, tracking, stock, users | about 3 h |
| **Day 3** | [9](#part-9-day-3-busy-data-checks-section-x) Busy data · [10](#part-10-day-3-screen-usability-section-u) Usability | **B** (switch first) | Hundreds of records, every approval queue, ease of use | about 2 h |

Switching data sets: [Part 12](#part-12-switch-data-sets-reset). Reporting a failure: [Part 13](#part-13-reporting-a-failure). Something not working: [Part 14](#part-14-troubleshooting).

### The order-to-cash flow, and where it is tested
| Step | Who | Screen | Section |
|---|---|---|---|
| 1. Take the order | Order entry | Orders → 1. Create Order | B |
| 2. Validate (stock is reserved, memo number given) | Manager | Orders → 2. Review & Validate | B |
| 3. Print memos, assign delivery person and van | Manager or transport | Orders → 3. Print Memos & Assign | C |
| Deliver and collect | Delivery person | The app | D |
| 4. Approve the delivery (stock leaves) | Manager | Orders → 4. Approve Deliveries | E |
| Count the goods that came back | Warehouse | Stock In → Undelivered Returns | F |
| 5. Approve the collection (the money) | Manager or billing | Orders → 5. Approve Collections | G |
| 6. Cash still due, deposits | Billing | Orders → 6. Cash Still Due; Billing → Collection Deposits | H, I |
| Reconcile the loading | Billing, then finance | Billing → Reconciliation | L |

### How each test is written
Each test is a **card**. Work top to bottom: later cards use the memos made by earlier ones.

| Field | Meaning |
|---|---|
| **Who** | The role that does the action, and where: web Window 1, web Window 2, or the phone app |
| **Where** | The menu path or app screen |
| **Do** | The exact clicks and values |
| **Expect** | What you should see right away |
| **Also check** | What the action changes in **other** places (stock, wallet, receivables, other roles' screens). Open those screens and check them too. |
| **Result** | Tick Pass, or write Fail with a note ([Part 13](#part-13-reporting-a-failure)) |

**Two browser windows:** Window 1 is a normal window, signed in as the **Dhaka manager** all day. Window 2 is a private (incognito) window for the other roles; sign out before switching person.

---

## Part 1. Setup (once, about 20 minutes)

### 1.1 What you need
| Item | Where |
|---|---|
| Docker Desktop, running | The Windows tray icon says "Engine running" |
| Staging web app | http://localhost:9091 on this PC; http://192.168.68.117:9091 from the phone or another PC on the same Wi-Fi |
| Accounts and passwords | `C:\project\distribution_reneta\staging\ACCOUNTS.md` |
| Delivery app | `C:\project\distribution_reneta\staging\LogiCollectPro-staging-v2.apk` (the older `LogiCollectPro-staging.apk` no longer connects) |
| Android phone on the same Wi-Fi | A real phone is best (GPS and camera) |
| Paper or a copy of this file | to tick results and write down memo and loading numbers |

### 1.2 Check staging is running
1. Docker Desktop → **Containers** → group **renata_v2**. Six containers should be green: web, backend, postgres, redis, backup, certbot.
2. Open http://localhost:9091. The sign-in page appears.
3. If it is not running, open Git Bash in `C:\project\distribution_reneta\distribution_reneta_webapp` and run the command below. Wait 1 minute, then reload.
   ```bash
   docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_v2 up -d
   ```

### 1.3 Let the phone reach this PC (once)
1. Start menu → type "PowerShell" → right-click → **Run as administrator**, then run:
   ```powershell
   netsh advfirewall firewall add rule name="Renata staging 9091" dir=in action=allow protocol=TCP localport=9091
   ```
2. On the phone's browser, open `http://192.168.68.117:9091`. The sign-in page must appear.
   - If it does not, check that both devices are on the same Wi-Fi (not a guest network).
   - Run `ipconfig` on the PC. If the Wi-Fi IPv4 address is no longer 192.168.68.117, the APK must be rebuilt for the new address; ask the developer.

### 1.4 Install the app
1. Copy the APK to the phone (USB, Google Drive or WhatsApp to yourself) and open it.
2. Allow "Install unknown apps", then tap **Install**.
3. Open **LogiCollect Pro**.
   - Location: **While using the app**.
   - Camera: **Allow**.

**Or run the app from VS Code with the phone on a USB cable** (no Wi-Fi or firewall needed):
1. Turn on USB debugging on the phone and plug it in; allow the PC when asked.
2. In VS Code: **Run and Debug** → choose **LogiCollect Pro: phone by USB → test site** → Start. It forwards the phone's port 9091 through the cable (`adb reverse tcp:9091 tcp:9091`) and starts the app pointed at it.
3. If you start it another way, use `flutter run --dart-define=API_BASE_URL=http://127.0.0.1:9091/api` after the `adb reverse` command. Without the address the app calls the emulator default and times out. After unplugging the cable, run `adb reverse` again.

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
| Chattogram order entry | orders.ctg@staging.test | Web | Like Dhaka order entry, Chattogram only (data set B) |
| Sohel, Mamun (delivery) | 01710000013, 01710000014 | **App only** | Dhaka (data set B) |
| Rubel (delivery) | 01710000032 | **App only** | Chattogram (data set B) |

### 1.6 The two data sets
The test site can hold one of two data sets. Switch with [Part 12](#part-12-switch-data-sets-reset); each switch takes about a minute.

| Data set | What is in it | Use it for |
|---|---|---|
| **A. Baseline** (`BASELINE-v2.dump`) | The table below: 8 products, 8 customers, 3 routes, staff, opening stock. **0 orders.** | The scripted test, Parts 2 to 8 (Days 1 and 2): every expected number in this guide is from data set A |
| **B. Busy** (`BUSY-test-data.dump`) | 30 products, 50 customers, 6 routes, 6 delivery persons, about 330 orders in every stage (new to reconciled), deposits, returns, transfers, samples and gifts, exports, adjustments, trips, expenses, targets | Parts 9 and 10 (Day 3): long lists, search, paging, reports, every approval queue |

**Before Part 2, switch to data set A** ([Part 12](#part-12-switch-data-sets-reset)). The test site may be holding data set B.

**Data set A in detail:**

**Customers:**

| Customer | Route | Credit limit | Payment days | Note |
|---|---|---|---|---|
| Jononi Medical Hall | DHK-01 | Tk 50,000 | 15 | |
| Shapla Pharmacy | DHK-01 | – | – | Cash only |
| Popular Medicine Corner | DHK-01 | Tk 30,000 | – | |
| Lazz Pharma | DHK-02 | Tk 200,000 | 30 | |
| Arogga Drug House | DHK-02 | **Tk 2,000** | 7 | Small limit, used for the credit tests |
| Moon Pharmacy | DHK-02 | Tk 25,000 | – | |
| Chittagong Medical Store | CTG-01 | – | – | Chattogram |
| Agrabad Pharmacy | CTG-01 | – | – | Chattogram |

A blank limit means no limit check.

**Dhaka stock.** Stock on Hand shows the **available** quantity: on hand minus what is reserved for validated orders.

| Product | Price | Batch (expiry) | Available |
|---|---|---|---|
| Rolac 10 mg | Tk 12.00 | **25101** (21 Jan 2027, earliest) · 25102 (20 Apr 2028) | 200 · 2,000 |
| Maxpro 20 mg | Tk 7.00 | **25201** (5 Feb 2027) · 25202 (30 May 2028) | 300 · 3,000 |
| Fexo 120 mg | Tk 9.00 | 25301 | 1,500 |
| Zymet 250 mg | Tk 35.00 | 25401 | 800 |
| Calbo-D | Tk 10.50 | 25501 | 2,500 |
| Insulin Rapid (cold chain) | Tk 520.00 | 25601 | 60 |
| Hep-B Vaccine (cold chain) | Tk 310.00 | 25701 | 40 |
| Oral Saline | Tk 6.00 | 25801 | **5** |

Chattogram has its own stock: Rolac 600, Maxpro 900, Zymet 300, Oral Saline 400.

### 1.7 Price rule (use it to check every amount)
- **Quantity** is what the customer pays for. **Free goods** come on top, at Tk 0.
- Line amount = quantity × price × (1 − discount %). No VAT.
- **Example:** Rolac qty 10 + free 2 at Tk 12 = **Tk 120**. The customer receives 12 pieces, and 12 leave stock.
- **Partial delivery:** the customer pays only for what was delivered. Paid goods count first, free goods last.

### 1.8 How the screens work (read once)
- **Menu:** in the order of the day's work. **Orders** is numbered 1 to 6: Create Order, Review & Validate, Print Memos & Assign, Approve Deliveries, Approve Collections, Cash Still Due. You only see the screens your role may use.
- **Page title:** in the top bar, with one line on what the page is for. It changes when you change page.
- **"How this works" box** under the top bar: closed at first. Click it to see the steps. It also shows the flow (Order to cash, or Stock) with the current step highlighted; steps you may open are links. **Next: …** takes you to the usual next screen. Not shown on the Dashboard and the Distribution Cockpit.
- **Amounts:** the web shows "Tk 1,234.50"; the delivery app shows the same amount with the taka sign (৳). This guide writes Tk.
- **Dates:** a calendar picker, shown as "10 Dec 2026". Click the field and pick the day; the arrows and the month/year headings move faster.
- **Required fields** have a red **\***. Saving without them gives a message naming the field.
- **Depot:** a depot user's own depot is filled in and locked on Receive and Opening Stock. The administrator can choose any depot.
- **Empty lists** say what to do next.
- **Date chips** above work lists: for things still to do (Review & Validate, Print Memos, Receivables) **Overdue / Today / Tomorrow / This week / Later**; for history lists **Today / Yesterday / This week / Older**. Each chip shows its count; **Pick dates** chooses a range. On Review & Validate, sorted by delivery date, orders are grouped by day and **Tick this day** ticks that whole day.
- **Sorting:** click a column heading to sort (again for reverse, a third time to switch off). Review & Validate also has a **Sort** box.

### 1.9 Write these down as you go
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

## Part 2. Sign-in and access (section A)
**Day 1, data set A.** **Goal:** each role sees and can do only its own work; depots are kept apart.

### A. Sign-in and access

#### A1 · Order entry: what the menu shows
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Sign-in page |
| **Do** | Sign in. Open every menu group in the left sidebar. |
| **Expect** | **Orders:** 1. Create Order, 2. Review & Validate, 4. Approve Deliveries, 6. Cash Still Due, Order Tracker, MIS Report. **Stock In** and **Transfers & Samples** (view only), **Stock:** Stock on Hand and Approve Adjustments (view only), **Billing:** Collection Deposits, Receivables, Collection Reports (view only), **Reports & Audit:** Report Center. **Not** shown: 3. Print Memos & Assign, 5. Approve Collections, New Adjustment, Transport, Reconciliation, Audit Logs, Master Data. On the view-only screens the approve buttons are missing or refused. |
| **Result** | ☐ Pass ☐ Fail |

#### A2 · Each role sees its own menus
| | |
|---|---|
| **Who** | Billing, then Warehouse, then Transport, then Finance (Window 2; sign out between each) |
| **Do** | Sign in as each one and look at the menu. |
| **Expect** | **Billing:** Orders (2, 4, 5, 6, Order Tracker, MIS Report), all of Billing (Collection Deposits, Receive Remaining Cash, Receivables, Collection Reports, Reconciliation), Reports & Audit (Report Center, Audit Logs). No Stock, Transport or Master Data. **Warehouse:** Orders (2, 4, Order Tracker, MIS Report), all of Stock In, Stock (Stock on Hand, New Adjustment, Approve Adjustments), Transfers & Samples, Report Center. **Transport:** Orders (2, 3, 4, Order Tracker, MIS Report), Stock In and Stock (view only), Transfers & Samples, Transport (all except Delivery Targets), Report Center. **Finance:** Orders (2, 4, 5, 6, Order Tracker, MIS Report), Transport → Delivery Tracking, all of Billing, Report Center and Audit Logs. |
| **Result** | ☐ Pass ☐ Fail |

#### A3 · Too many wrong passwords
| | |
|---|---|
| **Who** | Anyone, Window 2 |
| **Do** | Enter finance.dhaka@staging.test with a wrong password 6 times. |
| **Expect** | After 5 failures sign-in is refused for a while with a clear message, even with the right password. Wait about 15 minutes before using Finance again. |
| **Also check** | Later, in P4: the Audit Logs list the failed logins. |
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
| **Where** | Orders → 2. Review & Validate; Stock → Stock on Hand |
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

---

## Part 3. Morning: taking and validating orders (section B)
**Day 1.** **Goal:** orders are priced right, validation reserves the earliest-expiry stock, and the stock and credit rules hold. **Signed in:** order entry in Window 2, the Dhaka manager in Window 1.

### B. Sales orders and validation

#### B1 · Jononi's order (free goods)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Orders → **1. Create Order** |
| **Do** | 1. **Customer \***: type "Jononi" and pick **Jononi Medical Hall**. 2. **Route \***: DHK-01. 3. **PSO (sales officer) \***: any. 4. **Delivery date**: today. 5. **Product code \***: Rolac 10 mg. **Batch** shows **Auto (earliest expiry)**; leave it. (You may pick a specific batch instead; validation then uses only that batch.) 6. Quantity **10**, **Free goods** **2**. 7. **Add item**. 8. **Save & Continue**. |
| **Expect** | After Add item, the line total is **Tk 120.00**. After saving: the toast "Order saved", and you are on **2. Review & Validate** with the order in status **Order Created**. |
| **Also check** | Stock on Hand: Rolac 25101 is **still 200**. Nothing is reserved before validation. |
| **Result** | ☐ Pass ☐ Fail |

#### B2 · Shapla's order (discount)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Do** | 1. Create Order: **Shapla Pharmacy**, route DHK-01, **Maxpro 20 mg** (batch: leave **Auto**), qty **20**, **Discount % 10**. Add item, then Save & Continue. |
| **Expect** | Line total **Tk 126.00** (20 × 7 × 0.9). |
| **Result** | ☐ Pass ☐ Fail |

#### B3 · Popular's order (two lines)
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Do** | 1. Create Order: **Popular Medicine Corner**, DHK-01. **Fexo 120 mg** qty **10**, Add item; **Calbo-D** qty **10**, Add item. Save & Continue. |
| **Expect** | Lines Tk 90.00 and Tk 105.00; order total **Tk 195.00**. |
| **Result** | ☐ Pass ☐ Fail |

#### B4 · Order entry cannot validate; the manager validates
| | |
|---|---|
| **Who** | First Order entry (Window 2), then the **Dhaka manager** (Window 1) |
| **Where** | Orders → **2. Review & Validate** |
| **Do** | 1. As Order entry: look for the truck icon (**Validate order**) and **Validate All**. 2. As the manager: tick the 3 orders, then **Validate All (3)**. |
| **Expect** | Order entry: no validate buttons, or the server refuses with "permission". Manager: the toast "Orders validated". Each order gets an **8-digit memo number** (starts with 26) and status **Validated**. **Write the 3 memo numbers down.** |
| **Also check** | **Stock on Hand (Batchwise stock):** Rolac 25101 **188** (12 reserved: 10 + 2 free); Maxpro 25201 **280**; Fexo 25301 **1,490**; Calbo-D 25501 **2,490**. **3. Print Memos & Assign**, route DHK-01: the 3 memos are listed. Repeat **A5** now. |
| **Result** | ☐ Pass ☐ Fail |

#### B5 · The earliest-expiry batch is used (FEFO)
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Orders → **MIS Report** (or the row icon **View in MIS Report** on 2. Review & Validate) |
| **Do** | Open the Jononi memo. |
| **Expect** | Rolac reserved from batch **25101** (the earliest expiry), not 25102. |
| **Result** | ☐ Pass ☐ Fail |

#### B6 · Short stock is refused
Oral Saline has only 5 in stock. Two orders of 5 each can't both get it.

| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: 1. Create Order, **Jononi**, DHK-01, **Oral Saline** qty **5**, Save & Continue. 2. Another order: **Shapla**, DHK-01, **Oral Saline** qty **5**, Save & Continue. 3. Manager: 2. Review & Validate → validate the **Jononi** saline order (truck icon). 4. Then validate the **Shapla** saline order. |
| **Expect** | The Jononi saline order is **Validated** and Oral Saline available goes 5 → **0**. The Shapla saline order shows the red **Validation failed** pill; hover or open it to see a short-stock message. It has no memo number, and nothing is reserved. |
| **Also check** | Order entry: try a new saline order now. The quantity field refuses more than the available stock (0). |
| **Result** | ☐ Pass ☐ Fail |

#### B7 · Over the credit limit: held for approval
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: 1. Create Order, **Arogga Drug House**, route **DHK-02**, **Zymet 250 mg** qty **60**, Save & Continue. 2. Manager: validate it. |
| **Expect** | The order total is **Tk 2,100** and the limit is Tk 2,000. The orange **Needs approval** pill appears; the message says it is over the credit limit 2000.00. No memo number yet. |
| **Also check** | Stock on Hand: Zymet 25401 is **still 800**. A held order reserves nothing until it is approved. |
| **Result** | ☐ Pass ☐ Fail |

#### B8 · Only managers (and billing) can approve exceptions
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | 2. Review & Validate → the Arogga row |
| **Expect** | **No** shield icon (**Approve exception**). |
| **Result** | ☐ Pass ☐ Fail |

#### B9 · The manager approves the exception with a reason
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | 2. Review & Validate → Arogga row → shield icon **Approve exception** |
| **Do** | 1. Leave the reason empty and confirm. 2. Type "Owner approved, regular customer" and confirm. |
| **Expect** | 1. Not allowed without a reason. 2. The order becomes **Validated** with a memo number. **Write it down.** |
| **Also check** | Zymet 25401 is now **740**. In P4: the Audit Logs show this approval with your reason. |
| **Result** | ☐ Pass ☐ Fail |

#### B10 · Editing a validated order sends it back
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 2. Review & Validate → **Edit** the validated **Jononi saline** order (from B6). Change qty 5 → 4 and save. |
| **Expect** | The order goes back to **Order Created** and must be validated again; its reservation is released. Stock on Hand: Oral Saline back to **5**. |
| **Result** | ☐ Pass ☐ Fail |

#### B11 · Cancel or delete orders you no longer need
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 1. **Delete** the failed Shapla saline order (B6): the trash icon, then confirm. 2. Try to **Delete** the Jononi saline order. 3. Instead, use the row icon **Cancel order** with the reason "Test order". |
| **Expect** | 1. Deleted: it never had a memo number. 2. Refused: "This order already has a memo number; cancel it instead of deleting it." 3. The order shows **Cancelled**. Oral Saline stays at **5**. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 4. Loading the vans (section C)
**Day 1.** **Goal:** memos print correctly and a loading (delivery person + van) is made.

### C. Print and assign

#### C1 · Print the memos
| | |
|---|---|
| **Who** | Dhaka manager (or Transport), Window 1 |
| **Where** | Orders → **3. Print Memos & Assign** |
| **Do** | Filter **route DHK-01**. Tick the 3 memos (Jononi, Shapla, Popular). The top bar says "3 memos ticked" with the total. Click **Print 3**. |
| **Expect** | A PDF opens. Each memo shows its number, customer, lines and total: Jononi Tk 120.00 with Rolac free 2 at Tk 0; Shapla Tk 126.00; Popular Tk 195.00. The packing list adds up the quantities, with Rolac as 12. |
| **Also check** | The memos now show **Ready to load** and stay ticked. The **To print** tile went down by 3 and **Ready to load** up by 3. With the 3 still ticked, the Print button now says **Reprint 3** (a fresh copy if the paper is lost). |
| **Result** | ☐ Pass ☐ Fail |

#### C2 · Assign Rahim and a van
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Keep the 3 memos ticked. **Delivery person**: Rahim. **Van**: VH-DHK-1. Click **Create loading (3)**, check the summary (3 memos, total, Rahim, VH-DHK-1), then **Create loading**. |
| **Expect** | A message "Loading 20261208-0001 created" (your number differs) with an **Open** button. The 3 memos leave the list and **Loaded today** goes up by 3. **Write the loading number down.** |
| **Also check** | **4. Approve Deliveries:** a loading group with Rahim, VH-DHK-1 and the 3 memos. **Rahim's app:** after a pull-to-refresh, the 3 memos appear (checked in D2). |
| **Result** | ☐ Pass ☐ Fail |

#### C3 · Assign Karim the Arogga memo
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 3. Print Memos & Assign, route **DHK-02**. Tick the Arogga memo, **Print**, then assign to **Karim** with **VH-DHK-2**. |
| **Expect** | A second loading number. **Write it down.** |
| **Result** | ☐ Pass ☐ Fail |

#### C4 · An unprinted memo cannot be assigned
| | |
|---|---|
| **Who** | Order entry, then the manager |
| **Do** | Order entry: a new order for **Moon Pharmacy**, DHK-02, Fexo qty 5. Manager: validate it, then on 3. Print Memos & Assign (DHK-02) tick it **without printing**, and choose a delivery person and van. |
| **Expect** | **Create loading** stays greyed out and the line under it says "Print the 1 unprinted memo first". Leave this memo; it is not used again. |
| **Also check** | Log in as **order entry** and open 3. Print Memos & Assign: a note says printing and loadings are done by the transport desk or a depot manager, and there are no Print or Create loading buttons. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 5. On the road: the delivery app (section D)
**Day 1.** **Goal:** the delivery person sees only their memos, records deliveries and money, and can correct them until the depot approves. **Signed in:** Rahim on the phone.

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
| **Expect** | The 3 DHK-01 memos with customer, amount and items: Jononi Tk 120, Shapla Tk 126, Popular Tk 195. Karim's Arogga memo is **not** shown. |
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
| **Also check** | Web, Window 1, 4. Approve Deliveries: the Jononi memo now shows **At Customer**. |
| **Result** | ☐ Pass ☐ Fail |

#### D5 · Jononi: full delivery, full cash
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. On the Jononi memo, in the **DELIVERY TYPE** bar choose **FULL**, then **Confirm Full Delivery**. 2. Go to the **Collections** tab. Jononi is listed with due Tk 120. 3. Choose **FULL**, then **COLLECT**. In the "Collect Full Payment" dialog: Payment Mode **Cash**, then **Collect Tk 120.00**. |
| **Expect** | 1. "Delivery completed successfully"; the memo shows **FULL · TO APPROVE**. 3. "Full payment of Tk 120.00 collected successfully (cash)". Jononi leaves the Collections list. |
| **Also check** | **Wallet** (Menu → Wallet): Tk 120 collected, **waiting for the depot's approval**. You cannot deposit it yet. **Web 4. Approve Deliveries:** Jononi shows **Fully Delivered**. |
| **Result** | ☐ Pass ☐ Fail |

#### D6 · Shapla: partial delivery
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Open the Shapla memo, **Accept Memo**, **Check In at Shipment Point**. 2. DELIVERY TYPE **PARTIAL**. Under **DELIVER QTY**, set Maxpro to **12** (of 20) and type the reason "Shop short of cash". 3. **Mark as Delivered**, then confirm in the "Confirm Partial Delivery" dialog. 4. **Collections** tab: Shapla, **FULL**, **COLLECT**, Cash, **Collect Tk 75.60**. |
| **Expect** | 2. The panel shows Delivered **Tk 75.60** (12 × 7 × 0.9) and Left Tk 50.40. 3. "Partial delivery recorded. Delivered amount: Tk 75.60". 4. Collected Tk 75.60. |
| **Also check** | **Wallet:** Tk 195.60 awaiting approval. **Web 4. Approve Deliveries:** Shapla shows **Partial Delivered**. |
| **Result** | ☐ Pass ☐ Fail |

#### D7 · Popular: partial delivery, part cash, the rest on credit
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Popular memo: Accept, Check in, **PARTIAL**: Fexo **10** of 10, Calbo-D **6** of 10 with the reason "Only 6 needed", then **Mark as Delivered** → Confirm. 2. **Collections** tab: Popular, **PARTIAL**, AMOUNT **100**, then **PARTIAL COLLECT**. 3. Popular is still listed with Tk 53 due. Choose **POSTPONE**, reason "Will pay next week", then **POSTPONE** and pick a date **7 days from today**. |
| **Expect** | 1. Delivered **Tk 153.00** (90 + 6 × 10.50). 2. Tk 100 collected, Tk 53 due. 3. "Collection postponed to <date>". The Tk 53 is now **on credit** until that date, and Popular leaves the Collections list. |
| **Also check** | **Wallet:** Tk 295.60 awaiting approval (120 + 75.60 + 100). The credit only counts once the depot approves. |
| **Result** | ☐ Pass ☐ Fail |

#### D8 · Corrections before approval
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Reopen the Jononi memo and choose **PARTIAL**: Rolac 10 of 12, reason "test". Mark as Delivered. 2. Then change it back to **FULL** → Confirm Full Delivery. In **Collections**, check that Jononi is fully paid again; if it shows Tk 120 due, collect it again (FULL → Cash). |
| **Expect** | Both changes are accepted. The final state is Jononi FULL, Tk 120 cash. The wallet is back to Tk 295.60 awaiting approval. |
| **Result** | ☐ Pass ☐ Fail |

#### D9 · Exception List
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Exception List** |
| **Expect** | Empty: there are no cold-chain items on Rahim's memos. (O2 tests a cold-chain item.) |
| **Result** | ☐ Pass ☐ Fail |

#### D10 · Performance
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Performance Analysis** |
| **Expect** | Targets of 120 deliveries, 100 collections and Tk 250,000, with this month's actuals (deliveries count only after the depot approves). |
| **Result** | ☐ Pass ☐ Fail |

#### D11 · No connection
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | Turn Wi-Fi off and pull down to refresh My Tasks. Then turn Wi-Fi on and tap **Retry**. |
| **Expect** | A clear "no connection" message with **Retry**, not a crash. After Retry the data is back and nothing is lost. |
| **Result** | ☐ Pass ☐ Fail |

**Keep the app open for a few minutes.** The tracking test (M1) uses the positions it sends.

#### D12 · Karim: full delivery, all on credit (the Arogga memo)
| | |
|---|---|
| **Who** | Karim, phone. In the app: Menu → Profile → sign out, then sign in as 01710000012. |
| **Do** | 1. Open the Arogga memo, **Accept Memo**, **Check In**, **FULL**, **Confirm Full Delivery**. 2. **Collections:** Arogga, **FULL**, **COLLECT**. Switch Payment Mode to **Credit**, set the **Payment Date** to 3 days from today, then **Put on credit**. |
| **Expect** | "Credit payment recorded. Memo will appear again on <date>". Arogga leaves the Collections list. |
| **Also check** | Karim's wallet: Tk 0 cash. Afterwards, sign out and **sign back in as Rahim**. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 6. Evening at the depot (sections E to H)
**Day 1.** **Goal:** the depot approves what was delivered, counts what came back, confirms the money and banks it. This is the order-to-cash flow from step 4 to the deposit.

### E. Approve the deliveries

#### E1 · Review Rahim's loading
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Orders → **4. Approve Deliveries** → Rahim's loading → **Review delivery** |
| **Expect** | The dialog is **pre-filled from the app**, one row per item with **Loading qty / Delivered qty / Returned qty**: Rolac 12 / 12 / 0 (Jononi); Maxpro 20 / 12 / 8 (Shapla); Fexo 10 / 10 / 0 and Calbo-D 10 / 6 / 4 (Popular). Each memo shows the cash reported by the app. |
| **Result** | ☐ Pass ☐ Fail |

#### E2 · Approve the delivery
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | In the dialog, click **Approve Delivery**. |
| **Expect** | The toast "Delivery approved". The message says 3 orders moved to collection approval and **2 return checks are waiting in Stock In → Undelivered Returns**. |
| **Also check** | **Stock on Hand:** the available numbers do **not** change (Rolac 25101 188, Maxpro 25201 280, Calbo-D 2,490). The delivered goods were already reserved, and they have now left on-hand stock. The 8 Maxpro and 4 Calbo-D are still held, waiting for the warehouse to count them (F2). **Rahim's app:** the memos show FULL / PARTIAL without "TO APPROVE". **Wallet:** **TO DEPOSIT Tk 295.60**, and **Record Deposit** is now possible. **Receivables** (Billing): Popular owes **Tk 53.00** on credit, due in 7 days. |
| **Result** | ☐ Pass ☐ Fail |

#### E3 · Same approval for Karim
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 4. Approve Deliveries → Karim's loading → Review delivery → **Approve Delivery**. |
| **Expect** | Approved; no returns. |
| **Also check** | **Receivables:** Arogga owes **Tk 2,100.00** on credit, due in 3 days. |
| **Result** | ☐ Pass ☐ Fail |

#### E4 · Approving twice is refused
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | Try Review delivery → Approve Delivery on Rahim's loading again. |
| **Expect** | Refused: already approved, or the buttons are gone. Stock does not change again. |
| **Result** | ☐ Pass ☐ Fail |

### F. Count the goods that came back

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
| **Where** | Stock In → **Undelivered Returns** (filter: **Waiting to verify**) |
| **Do** | 1. Maxpro row → **Verify return**: **Received qty 8** → confirm. 2. Calbo-D row → Verify return: **Received qty 3**, Remarks "1 missing" → confirm. |
| **Expect** | "Return verified" for both; they move to **Verified**. |
| **Also check** | **Stock on Hand:** Maxpro 25201 **288** (280 + 8); Calbo-D 25501 **2,493** (2,490 + 3). The missing Calbo-D is written off (on hand −1). Rahim's **Return Products** now shows **Verified**. |
| **Result** | ☐ Pass ☐ Fail |

#### F3 · Counting twice is refused
| | |
|---|---|
| **Who** | Warehouse, Window 2 |
| **Do** | Filter **Verified**; try to verify the Maxpro return again. |
| **Expect** | No Verify button, or refused. Stock does not change. |
| **Result** | ☐ Pass ☐ Fail |

### G. Approve the collections (the depot confirms the money)

#### G1 · Approve the collections of Rahim's loading
| | |
|---|---|
| **Who** | Dhaka manager (or Billing), Window 1 |
| **Where** | Orders → **5. Approve Collections** |
| **Do** | Expand Rahim's loading. Check the memos, then click **Approve**. |
| **Expect** | Listed: Jononi **Fully Collected** Tk 120; Shapla **Fully Collected** Tk 75.60; Popular **Credit** Tk 100 collected, Tk 53 pending. After Approve: "Collection approved successfully", and the loading leaves the list. |
| **Also check** | **Order Tracker** for the Jononi memo: **Cash collected** is done (6 of 8 steps), and the next step says "Cash collected. Put it in a bank deposit." |
| **Result** | ☐ Pass ☐ Fail |

#### G2 · Approve Karim's credit
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | 5. Approve Collections |
| **Do** | Karim's loading → Approve. |
| **Expect** | Arogga **Credit**, Tk 0 collected, Tk 2,100 pending → approved. |
| **Result** | ☐ Pass ☐ Fail |

### H. Cash to the bank

#### H1 · Rahim deposits part of the cash by bKash
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Wallet** → **Record Deposit** |
| **Do** | Method **bKash**, amount **200**, transaction ID "TEST-BK-001". **Take Photo** of any paper as the slip, then submit. |
| **Expect** | The deposit is created as **Pending**. The wallet shows Tk 200 deposited (pending) and **Tk 95.60 to hand in at the depot**. **Write the deposit number down.** |
| **Also check** | **Deposit Report** (Menu): the deposit, status Pending. |
| **Result** | ☐ Pass ☐ Fail |

#### H2 · Billing sees the slip
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Collection Deposits** |
| **Do** | Find Rahim's deposit; open **View deposit slip**. |
| **Expect** | The row shows Total collection **Tk 295.60**, Deposit amount **Tk 200.00**, Remaining **Tk 95.60**, Method bKash, the transaction number, status **Pending**. The slip photo opens. |
| **Result** | ☐ Pass ☐ Fail |

#### H3 · Billing approves the deposit
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Do** | **Approve deposit** → confirm. |
| **Expect** | "Deposit approved"; the status is **Approved**. |
| **Also check** | Rahim's **Deposit Report**: **Approved**. **Order Tracker** for Jononi: **all 8 steps complete**. |
| **Result** | ☐ Pass ☐ Fail |

#### H4 · Rahim hands in the remaining cash at the depot
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Receive Remaining Cash** |
| **Do** | Select collection person **Rahim** and his deposit. Cash Received **95.60**, then save. |
| **Expect** | "Cash Received Successfully" and a printable receipt. New remaining balance **Tk 0.00**. |
| **Also check** | Rahim's **Wallet:** nothing left to hand in or deposit (Tk 0). |
| **Result** | ☐ Pass ☐ Fail |

#### H5 · 6. Cash Still Due list
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Orders → **6. Cash Still Due** |
| **Expect** | It lists only memos whose money is collected at the depot (approved without app cash). Rahim's first loading is **not** here, because its money came through the app. I4 uses this screen. |
| **Result** | ☐ Pass ☐ Fail |

### End of Day 1: checkpoint
Before you stop, check these. If one is different, report it before Day 2, because Day 2 builds on it.
- **Rahim's wallet** (app): nothing to deposit or hand in (Tk 0).
- **Receivables** (Billing): Popular Tk 53.00 and Arogga Tk 2,100.00.
- **Stock on Hand** (Batchwise stock): as in the row "F2 returns counted" of [Part 11](#part-11-expected-numbers-data-set-a) (Fexo 5 less because of C4).
- **Order Tracker**, Jononi memo: all 8 steps complete.

Do **not** reset before Day 2.

---

## Part 7. Day 2: more business cases (sections I to L)
**Day 2, same data (do not reset).** **Goal:** the cases that are not a plain full delivery: postponed and refused memos, credit, customer returns, reconciliation and reports.

### I. Postponed and refused deliveries

#### I1 · Two more memos for Rahim
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | 1. Order entry: **Jononi**, DHK-01, **Maxpro** qty **10** (Tk 70); and **Shapla**, DHK-01, **Fexo** qty **5** (Tk 45). 2. Manager: validate both, print both (3. Print Memos & Assign, DHK-01), and assign both to **Rahim** with VH-DHK-1. |
| **Expect** | A new loading number. **Write it down.** |
| **Also check** | Stock: Maxpro 25201 **278**; Fexo 25301 **1,485**. |
| **Result** | ☐ Pass ☐ Fail |

#### I2 · Postpone one, refuse the other
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | 1. Jononi (Maxpro) memo: Accept, Check in, **POSTPONE**, reason "Shop closed", then **Postpone Delivery**. 2. Shapla (Fexo) memo: Accept, Check in, **CANCEL**, reason "Refused", then **Cancel Delivery**. |
| **Expect** | The toasts "Memo postponed: Shop closed" and "Memo cancelled: Refused". Neither memo appears in Collections. |
| **Result** | ☐ Pass ☐ Fail |

#### I3 · The depot approves
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 4. Approve Deliveries → the new loading → Review delivery → **Approve Delivery**. |
| **Expect** | The message: 1 postponed (put it on a new loading), 1 not delivered, and 1 return check waiting. |
| **Also check** | **Postponed memo:** it leaves this loading; Maxpro **stays reserved** (still 278) and the memo can be assigned again. **Refused memo:** it owes nothing (not in Receivables); its 5 Fexo wait in **Undelivered Returns**. As Warehouse, verify **5** → Fexo back to **1,490**. |
| **Result** | ☐ Pass ☐ Fail |

#### I4 · Second attempt; cash taken at the depot
| | |
|---|---|
| **Who** | Manager, then Rahim, then the manager |
| **Do** | 1. Manager: 3. Print Memos & Assign → the postponed Jononi memo → assign to **Rahim** + VH-DHK-1 (a new loading). 2. Rahim: Accept, Check in, **FULL**, Confirm Full Delivery. **Do not collect in the app.** 3. Manager: Review delivery → Approve Delivery. 4. Manager: **6. Cash Still Due** (tab **To collect**) → this loading → **Take cash** → keep Tk 70.00 (**Full**) → **Confirm Tk 70.00 received**. The loading moves to the **Done** tab, where **Receipt** downloads the money receipt again. |
| **Expect** | 3. Approved; the memo is **Pending** collection. 4. "Cash collected successfully", and a **money receipt** PDF downloads. The memo shows **Fully Collected**. |
| **Also check** | Rahim's **Wallet:** **TO DEPOSIT Tk 70.00**. Cash taken at the depot is still counted to the delivery person until it is deposited. |
| **Result** | ☐ Pass ☐ Fail |

### J. Credit and receivables

#### J1 · Receivables
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Receivables** |
| **Expect** | **Customers Owing:** Popular Tk 53.00 on credit (next due in about 7 days) and Arogga Tk 2,100.00 (due in 3 days). Expand a customer to see the memo, with Delivered / Due / Value / Collected / Outstanding. |
| **Result** | ☐ Pass ☐ Fail |

#### J2 · The app shows the credit shops
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Credit Chemist Shops** |
| **Expect** | Popular, CREDIT **Tk 53**, with the days left and the due date. (Arogga is Karim's, so Rahim does not see it.) |
| **Result** | ☐ Pass ☐ Fail |

#### J3 · Popular pays the credit
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | On Popular, tap **Clear Credit** → confirm **Clear Credit**. |
| **Expect** | "Credit cleared successfully"; the list says "All credits cleared". |
| **Also check** | **Receivables** (Billing): Popular is gone. **Wallet:** TO DEPOSIT **Tk 123.00** (70 + 53). **5. Approve Collections** (manager): Popular's memo is back as **Fully Collected**, because new money needs approval. **Approve** it. |
| **Result** | ☐ Pass ☐ Fail |

#### J4 · A deposit can be rejected
| | |
|---|---|
| **Who** | Rahim (phone), then Billing (Window 2) |
| **Do** | 1. Rahim: Wallet → Record Deposit, **Nagad**, amount **123**, transaction "TEST-NG-001", slip photo. 2. Billing: Collection Deposits → this deposit → **Reject deposit**, reason "Wrong transaction number". |
| **Expect** | The deposit is **Rejected**. |
| **Also check** | Rahim's **Wallet:** TO DEPOSIT is back to **Tk 123.00**, and the Deposit Report shows Rejected. Then record the deposit again (correct number "TEST-NG-002"), and have Billing **Approve** it. The wallet ends at Tk 0. |
| **Result** | ☐ Pass ☐ Fail |

#### J5 · A new order for a customer over the limit
| | |
|---|---|
| **Who** | Order entry (Window 2), then the manager (Window 1) |
| **Do** | New order: **Arogga**, DHK-02, **Zymet** qty **1** (Tk 35). Manager validates it. |
| **Expect** | **Needs approval**, because Tk 2,100 owed + Tk 35 is over Tk 2,000. **Leave it held**; K4 uses it. |
| **Result** | ☐ Pass ☐ Fail |

### K. Customer returns and credit notes

#### K1 · Arogga returns 10 Zymet
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the **manager** approves (Window 1) |
| **Where** | Stock In → **Customer Returns** |
| **Do** | 1. **Receiving depot**: Dhaka (already filled in for depot users). **Return From**: Arogga Drug House. **Memo / Invoice Number**: the Arogga memo number. **Return Reason**: "Customer return". 2. **Add Item**: Product Zymet, Batch Number **25401**, **Expiry date** 22 Dec 2027 (pick it in the calendar), **Quantity received** **10**, then Save. 3. **Save & Close**. 4. Manager: Stock In → **All Receipts** → open the return → **Approve**. |
| **Expect** | The warehouse can save but **not approve**. After the manager approves: "Receipt approved". |
| **Also check** | Stock: Zymet 25401 **750** (740 + 10). |
| **Result** | ☐ Pass ☐ Fail |

#### K2 · A credit note is created and used automatically
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → Receivables → **Credit Notes** tab |
| **Expect** | A credit note of **Tk 350.00** (10 × 35). **Set Against Memos** Tk 350.00, **Remaining** Tk 0.00. |
| **Also check** | **Customers Owing:** Arogga now **Tk 1,750.00**. The credit note is **not cash**: it is not in any wallet or deposit. |
| **Result** | ☐ Pass ☐ Fail |

#### K3 · Cannot return more than was delivered
| | |
|---|---|
| **Who** | Warehouse, then the manager |
| **Do** | A new Customer Returns for the same Arogga memo with Zymet **60**. Save, then the manager tries to approve. |
| **Expect** | Refused: only 50 more can come back (60 delivered − 10 returned). |
| **Result** | ☐ Pass ☐ Fail |

#### K4 · The held order passes now
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Do** | 2. Review & Validate → the held Arogga Zymet-1 order from J5 → **Validate order** again. |
| **Expect** | **Validated**: Tk 1,750 + Tk 35 is under the Tk 2,000 limit. |
| **Also check** | Zymet 25401 **749**. |
| **Result** | ☐ Pass ☐ Fail |

### L. Reconciliation and reports

#### L1 · Create a reconciliation for Rahim's first loading
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Where** | Billing → **Reconciliation** → **New Reconciliation** |
| **Do** | Enter Rahim's **first** loading number, then **Create Reconciliation**. |
| **Expect** | Per memo: **Delivered** (Jononi 120.00, Shapla 75.60, Popular 153.00 = **Tk 348.60**), **Collected** (the same), Receivable 0, **Variance 0**. Status **Pending verification**. |
| **Result** | ☐ Pass ☐ Fail |

#### L2 · Verify, then billing cannot approve
| | |
|---|---|
| **Who** | Billing, Window 2 |
| **Do** | **Review and verify** → verify. Then look for **Approve reconciliation**. |
| **Expect** | "Reconciliation verified"; status **Pending approval**. Billing has **no** approve button, or is refused. |
| **Result** | ☐ Pass ☐ Fail |

#### L3 · Finance approves; a second one is refused
| | |
|---|---|
| **Who** | Finance, Window 2 |
| **Do** | Reconciliation → the run → **Approve reconciliation**. Then try **New Reconciliation** for the same loading. |
| **Expect** | "Reconciliation approved". The second one is refused (one per loading). |
| **Result** | ☐ Pass ☐ Fail |

#### L4 · A variance must be explained
| | |
|---|---|
| **Who** | Billing, then Finance |
| **Do** | New Reconciliation for **Karim's** loading. |
| **Expect** | Arogga: Delivered 2,100, Collected 0, Receivable 2,100 (approved credit) → no variance. If a memo shows a variance, it needs **Resolve** with a reason before it can be approved. Verify, then Finance approves. |
| **Result** | ☐ Pass ☐ Fail |

#### L5 · The lifecycle is complete
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Orders → **Order Tracker** |
| **Do** | Enter the Jononi memo number and press Enter. |
| **Expect** | All 8 steps are done: Order created, Validated, Memo printed, On a loading, Delivered, Cash collected, Deposited, Complete. The green line says "Complete: delivered, cash collected and deposited". **Order**, **Delivery** and **Money** show the shop, Rahim, the van, Tk 120 collected and the deposit number. **History** lists every step with time (Dhaka time) and who did it. |
| **Also check** | Enter the number of an order not yet validated: it shows **At step 2: Validated** with a button **Open 2. Review & Validate**. A wrong number says "No order found". |
| **Result** | ☐ Pass ☐ Fail |

#### L6 · Reports match what you did
| | |
|---|---|
| **Who** | Finance (or the manager) |
| **Where** | Reports & Audit → **Report Center** |
| **Do** | Date range: today. Run Daily sales by depot, Collections by delivery person, Outstanding by customer, Near-expiry stock, and Delivery performance. Export one to CSV. |
| **Expect** | **Sales:** the delivered value of today's approved deliveries. **Collections:** Rahim's and Karim's figures as in the app. **Outstanding:** Arogga Tk 1,750. **Near-expiry:** Rolac 25101 and Maxpro 25201 at the top. **Delivery performance:** full, partial, postponed and not-delivered counts as you did them. The CSV opens in Excel. |
| **Also check** | **MIS Report** for one memo shows the same amounts as the memo PDF. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 8. Day 2: tracking, stock and administration (sections M to P)
**Day 2, same data.** **Goal:** live tracking and targets, stock in and out (receipts, adjustments, transfers, samples, exports), app extras and user administration.

### M. Tracking and targets

#### M1 · Where is Rahim?
| | |
|---|---|
| **Who** | Transport, Window 2 (keep Rahim's app open in the foreground) |
| **Where** | Transport → **Delivery Tracking** |
| **Expect** | Rahim is **online** on the map near the phone's location, with today's memos. |
| **Result** | ☐ Pass ☐ Fail |

#### M2 · Today's trail
| | |
|---|---|
| **Who** | Transport, Window 2 |
| **Do** | Click Rahim. |
| **Expect** | A line through his positions, with the check-in and delivery points. |
| **Result** | ☐ Pass ☐ Fail |

#### M3 · No background tracking
| | |
|---|---|
| **Who** | Rahim, phone; then Transport |
| **Do** | Put the app in the background (home button) for 15 minutes, then refresh Delivery Tracking. |
| **Expect** | Rahim shows **offline**. The app does not track in the background. |
| **Result** | ☐ Pass ☐ Fail |

#### M4 · The manager sets a target
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Transport → **Delivery Targets** |
| **Do** | Change Rahim's delivery target to **50** and save. |
| **Expect** | Saved. In the app, Performance Analysis shows **50** after a refresh. |
| **Result** | ☐ Pass ☐ Fail |

#### M5 · Order entry can only look
| | |
|---|---|
| **Who** | Order entry, Window 2 |
| **Where** | Delivery Targets |
| **Expect** | Can view; no edit or save. |
| **Result** | ☐ Pass ☐ Fail |

### N. Stock

#### N1 · Receive from the factory
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the manager (Window 1) |
| **Where** | Stock In → **Receive from Factory** |
| **Do** | 1. Factory Name "Renata Mirpur", **Receiving depot** Dhaka (already filled in). **Add Item**: Rolac, Batch Number **26001**, **Expiry date** one year ahead, **Quantity received** **500**, then Save. **Save & Close**. 2. Manager: Stock In → **All Receipts** → open it → **Approve**. |
| **Expect** | Saved as a draft; then "Receipt approved". |
| **Also check** | Stock on Hand **before** approval: no batch 26001. **After:** Rolac 26001 **500**; Rolac total 188 + 2,000 + 500 = **2,688**. |
| **Result** | ☐ Pass ☐ Fail |

#### N2 · Bad receipts are refused
| | |
|---|---|
| **Who** | Warehouse, Window 2 |
| **Do** | Try to add an item with: (a) batch **A12**, (b) **Quantity received** **0**, (c) an expiry date in the past. |
| **Expect** | Each is refused with a clear message (batch must be digits only; quantity must be more than 0; the batch is expired). |
| **Result** | ☐ Pass ☐ Fail |

#### N3 · Stock adjustment
| | |
|---|---|
| **Who** | Warehouse (Window 2), then the manager |
| **Where** | Stock → **New Adjustment**; approve under Stock → **Approve Adjustments** |
| **Do** | Fexo, batch 25301, **−5**, reason "Damaged". Save. Manager approves. Then try an adjustment of −5,000 Fexo. |
| **Expect** | After approval, Fexo **1,485**. The −5,000 is refused (stock can't go below 0). |
| **Result** | ☐ Pass ☐ Fail |

#### N4 · Depot transfer Dhaka → Chattogram
| | |
|---|---|
| **Who** | Dhaka manager (Window 1), then the Chattogram manager (Window 2) |
| **Where** | Transfers & Samples → **Depot Transfer** |
| **Do** | 1. Dhaka manager: Depot Transfer → **New transfer**: To depot **Chattogram**, Maxpro, batch **25202**, quantity **50**; save. 2. Open it and **Approve** (if the manager may not approve their own transfer, the administrator does). 3. Chattogram manager (Window 2): Depot Transfer → open this transfer → **Receive**. |
| **Expect** | 2. "Transfer approved"; status **In Transit**; the stock has left Dhaka. 3. "Transfer received"; status **Received**. |
| **Also check** | Dhaka Maxpro 25202 **2,950** after step 2. Chattogram: a Maxpro batch **25202** with **50** after step 3 (not before). The Chattogram manager cannot approve; the Dhaka manager cannot receive. |
| **Result** | ☐ Pass ☐ Fail |

#### N5 · Sample/gift and export
| | |
|---|---|
| **Who** | Dhaka manager, Window 1 |
| **Where** | Transfers & Samples → **Samples & Gifts**, then **Exports** |
| **Do** | 1. Manager: Samples & Gifts → **New Sample Gift**: a doctor, **5 Calbo-D**; save the draft, open it, **Submit**. 2. Manager tries **Approve**; then the administrator (Window 2) approves it. 3. Manager: **Mark delivered**. 4. Exports → **New Export**: any product, country and ports; save, Submit. Administrator: **Reject** it (try first without a reason). |
| **Expect** | 2. The manager may not approve their own document; the administrator can. On approval the stock leaves (Calbo-D **2,488**), earliest expiry first. 3. Status **Delivered**. 4. Reject needs a reason; the rejected export moves no stock. |
| **Also check** | No money anywhere: nothing in Collections, Receivables or deposits. |
| **Result** | ☐ Pass ☐ Fail |

#### N6 · No negative stock
| | |
|---|---|
| **Who** | Dhaka manager |
| **Where** | Stock on Hand → Product stock and Batchwise stock |
| **Expect** | No negative numbers anywhere. |
| **Result** | ☐ Pass ☐ Fail |

### O. App extras

#### O1 · Profile and password
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **Profile**; Menu → **Privacy & Security** |
| **Do** | Change the name and photo. Change the password, sign out, then sign in with the old password and then the new one. |
| **Expect** | The profile is saved. The old password is refused and the new one works. Note the new password, because a reset (Part 12) brings back the old one. |
| **Result** | ☐ Pass ☐ Fail |

#### O2 · Cold-chain item
| | |
|---|---|
| **Who** | Order entry, then the manager, then Rahim |
| **Do** | An order for **Jononi**, DHK-01, **Insulin Rapid** qty **2** (Tk 1,040). Validate, print, and assign it to Rahim. In the app, open Menu → **Exception List** and the memo. |
| **Expect** | Insulin is listed as cold chain. The memo shows the STORAGE / cold-chain tag. |
| **Result** | ☐ Pass ☐ Fail |

#### O3 · New chemist shop from the app
| | |
|---|---|
| **Who** | Rahim, phone |
| **Do** | Open the chemists list and create a new shop with division, district, thana, type and a photo. |
| **Expect** | Saved. On the web (Master Data → Customers or Chemist Shop) it appears as **cash only** until the depot sets credit terms. |
| **Result** | ☐ Pass ☐ Fail |

#### O4 · My activity
| | |
|---|---|
| **Who** | Rahim, phone |
| **Where** | Menu → **My activity** |
| **Expect** | Every accept, check-in, delivery and collection from today, newest first. |
| **Result** | ☐ Pass ☐ Fail |

### P. Administration

#### P1 · Create a user
| | |
|---|---|
| **Who** | Administrator, Window 2 |
| **Where** | Master Data → **Employees** |
| **Do** | Create a user with role **billing**, depot Dhaka, email and password. Sign out, then sign in as them. |
| **Expect** | It works; they see only the billing menus (as in A2). |
| **Result** | ☐ Pass ☐ Fail |

#### P2 · Block a delivery person
| | |
|---|---|
| **Who** | Administrator (Window 2), then Rahim (phone) |
| **Do** | Block Rahim, then pull to refresh in the app. Unblock him, then sign in again. |
| **Expect** | Blocked: the app stops at once with a message. Unblocked: it works again. |
| **Result** | ☐ Pass ☐ Fail |

#### P3 · Data import
| | |
|---|---|
| **Who** | Administrator, Window 2 |
| **Where** | Master Data → **Data Import** → Customers |
| **Do** | Download the template. Add 2 customers, one with an error (e.g. an empty name), upload, then **Preview**. Fix the error, Preview again, then **Commit**. |
| **Expect** | The bad row is flagged and Commit is refused. After the fix both customers load, and they appear in the 1. Create Order customer list. |
| **Result** | ☐ Pass ☐ Fail |

#### P4 · Audit log
| | |
|---|---|
| **Who** | Administrator (or Finance), Window 2 |
| **Where** | Reports & Audit → **Audit Logs** |
| **Expect** | Today's approvals and rejections, the B9 exception approval **with its reason**, stock adjustments, logins and the failed logins from A3, each with who and when. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 9. Day 3: busy-data checks (section X)
**Day 3, data set B.** **Goal:** the screens stay correct, fast and easy with hundreds of records, and every approval queue works.

Switch to **data set B** first ([Part 12](#part-12-switch-data-sets-reset)). The numbers below are those of a fresh data set B; they change as you approve things.

#### X1 · My tasks on the Dashboard
| | |
|---|---|
| **Who** | Administrator, then the Dhaka manager |
| **Where** | Dashboard → **My tasks** |
| **Expect** | Administrator: receipts to approve (8), adjustments to approve (6), transfers to approve (4), returns to count (17), sample/gift to approve (4), exports to approve (2), deliveries to approve (23 reported from the app), deposits to approve (4), reconciliations to verify (2) and to approve (2): 10 items, and the bell shows 10. Each **Open** goes to the screen with those items. The Dhaka manager sees only Dhaka items. |
| **Result** | ☐ Pass ☐ Fail |

#### X2 · Long lists: search, filters, pages
| | |
|---|---|
| **Who** | Dhaka manager |
| **Where** | Orders → 2. Review & Validate, 3. Print Memos & Assign, 4. Approve Deliveries, 6. Cash Still Due; Billing → Receivables; Master Data → Customers |
| **Do** | On each: type part of a customer name or memo number in search; use each filter; change the page size; go to page 2. |
| **Expect** | The list narrows as you type; filters and paging work; the row counts look right; amounts show as Tk. No screen takes more than a few seconds. |
| **Result** | ☐ Pass ☐ Fail |

#### X3 · One item from every approval queue
| | |
|---|---|
| **Who** | Dhaka manager, then the administrator for documents the manager made |
| **Do** | 1. Stock In → All Receipts: approve one pending receipt. 2. Stock → Approve Adjustments: approve one. 3. Stock In → Undelivered Returns: count one. 4. Orders → 4. Approve Deliveries: approve one loading the app reported. 5. Billing → Collection Deposits: approve one pending deposit. 6. Transfers & Samples → Samples & Gifts: administrator approves one submitted document. |
| **Expect** | Each one leaves its queue; the My tasks count drops by one. **Also check:** Stock on Hand goes up after 1 and 3 and down after 2 (for a decrease) and 6; Receivables and Cash Still Due change after 4 and 5. |
| **Result** | ☐ Pass ☐ Fail |

#### X4 · Depots stay apart with many records
| | |
|---|---|
| **Who** | Chattogram manager, then Chattogram order entry |
| **Where** | Orders → 2. Review & Validate and 4. Approve Deliveries; Stock → Stock on Hand; Billing → Collection Deposits |
| **Expect** | Only Chattogram orders, loadings, batches and deposits. Searching a Dhaka customer name finds nothing. |
| **Result** | ☐ Pass ☐ Fail |

#### X5 · Reports have real numbers
| | |
|---|---|
| **Who** | Administrator |
| **Where** | Orders → MIS Report; Billing → Collection Reports, Receivables, Reconciliation; Transport → Reports & Analytics, Delivery Targets; Reports & Audit → Report Center |
| **Do** | Open each with today's date range; export or print where offered. |
| **Expect** | Rows and totals appear (not zero); totals agree between screens for the same day (for example deposits in Collection Reports and in Collection Deposits). Exports open. |
| **Result** | ☐ Pass ☐ Fail |

#### X6 · Tracking map and targets
| | |
|---|---|
| **Who** | Dhaka manager |
| **Where** | Transport → Delivery Tracking; Transport → Delivery Targets |
| **Expect** | The map shows the Dhaka delivery persons (Rahim, Karim, Sohel, Mamun) at their last position. Each has a monthly target with delivered and collected so far. |
| **Result** | ☐ Pass ☐ Fail |

#### X7 · The app with many memos
| | |
|---|---|
| **Who** | Sohel (app), then Rubel (app) |
| **Expect** | My Tasks lists their memos; Wallet shows their cash; Collections and Credit Chemist Shops list the right shops. Rubel sees only Chattogram memos. Scrolling long lists is smooth. |
| **Result** | ☐ Pass ☐ Fail |

## Part 10. Day 3: screen usability (section U)
**Day 3, either data set.** **Goal:** every screen says what it is for and what comes next, and the same patterns are used everywhere.

#### U1 · Menu and page titles
| | |
|---|---|
| **Who** | Dhaka manager |
| **Do** | Open every menu item once. |
| **Expect** | The menu is in work order; the group of the open page stays open and nothing jumps. The top bar shows the page's title and a one-line purpose; the browser tab shows the same title. No big coloured title card on the page. |
| **Result** | ☐ Pass ☐ Fail |

#### U2 · "How this works"
| | |
|---|---|
| **Who** | Dhaka manager |
| **Where** | Orders → 2. Review & Validate, then Stock → Stock on Hand |
| **Do** | Open the box, read it, click **Next**. Click a step in the flow line. Go back; close the box; reload. |
| **Expect** | The box opens with 2–4 short steps; the flow line shows the current step highlighted; **Next** and the flow links open the right screens; a closed box stays closed after reload (and an opened one stays open). No box on the Dashboard or the Distribution Cockpit. |
| **Result** | ☐ Pass ☐ Fail |

#### U3 · Required fields, dates and the depot
| | |
|---|---|
| **Who** | Dhaka manager, then the administrator |
| **Where** | Stock In → Receive from Factory; Stock In → Opening Stock → New request |
| **Do** | Try to add an item without a product, then without an expiry date. Pick dates with the calendar. Look at the depot field. |
| **Expect** | Red **\*** on the required fields; a message names what is missing. Dates show as "10 Dec 2026". The manager's depot is filled in and locked; the administrator can choose. |
| **Result** | ☐ Pass ☐ Fail |

#### U4 · Empty lists and greyed buttons
| | |
|---|---|
| **Who** | Dhaka manager (data set A gives more empty lists) |
| **Where** | Transfers & Samples → Samples & Gifts; Orders → 3. Print Memos & Assign |
| **Expect** | An empty list says what to do next (and Samples & Gifts offers **New Sample Gift**). On Print Memos & Assign, with nothing ticked, a line says what to do; hovering a greyed-out button says why. |
| **Result** | ☐ Pass ☐ Fail |

#### U5 · Money, dark mode, small screens
| | |
|---|---|
| **Who** | Any |
| **Do** | Look at amounts on 6. Cash Still Due, Receivables and Transport → Reports & Analytics. Switch dark mode (moon icon). Make the browser window narrow. |
| **Expect** | Every amount reads "Tk …" (no broken sign). Dark mode is readable. On a narrow window the sidebar folds away and the flow line scrolls sideways. |
| **Result** | ☐ Pass ☐ Fail |

---

## Part 11. Expected numbers (data set A)
Use these to check the stock, wallet and receivables numbers on Day 1 and Day 2. **Do not reset between Day 1 and Day 2.**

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
| I1 / I3 | 188 | 278 | 1,485 → 1,490 | 2,493 | 740 | 5 |
| K1 / K4 | 188 | 278 | 1,490 | 2,493 | 750 → 749 | 5 |
| N3 / N5 | 188 | 278 | 1,485 | 2,488 | 749 | 5 |

C4 (Moon, Fexo 5) also reserves 5 Fexo when validated, so from C4 on, Fexo shows 5 less than this table.

**Rahim's wallet**

| After | Awaiting approval | To deposit | To hand in |
|---|---|---|---|
| D7 | 295.60 | 0 | 0 |
| E2 | 0 | 295.60 | 0 |
| H1 deposit 200 | 0 | 0 | 95.60 |
| H4 cash handed in | 0 | 0 | 0 |
| I4 depot collected 70 | 0 | 70.00 | 0 |
| J3 credit cleared | 0 | 123.00 | 0 |
| J4 deposited and approved | 0 | 0 | 0 |

**Receivables**

| After | Popular | Arogga |
|---|---|---|
| E2/E3 | 53.00 | 2,100.00 |
| J3 | – | 2,100.00 |
| K2 | – | 1,750.00 |

---

## Part 12. Switch data sets (reset)
This loads one of the two data sets ([1.6](#16-the-two-data-sets)) and throws away everything done since. It takes about a minute. In Git Bash from `C:\project\distribution_reneta\distribution_reneta_webapp`, run the three lines with the file of the data set you want:

| Data set | File |
|---|---|
| A. Baseline (scripted test) | `/backups/BASELINE-v2.dump` |
| B. Busy | `/backups/BUSY-test-data.dump` |

```bash
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_v2 stop web backend
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_v2 exec backup sh /scripts/restore.sh /backups/BASELINE-v2.dump YES
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_v2 start backend web
```
For data set B, write `/backups/BUSY-test-data.dump` in the second line. It ends with "Done. Schema version: …". If the site shows "502 Bad Gateway", wait 30 seconds and reload.

After a reset:
- Sign in again on the web and in the app.
- Passwords changed in O1 or P1 are back to the ones in `ACCOUNTS.md`.

---

## Part 13. Reporting a failure
For every Fail, send one block:
```
Test: D6
Who: Rahim (app), 01710000011
Did: Shapla memo → PARTIAL → Maxpro 12 of 20 → Mark as Delivered
Expected: "Partial delivery recorded. Delivered amount: Tk 75.60"
Saw: <what happened, exact message>
Screenshot: attached
Error id: <if the screen says "Something went wrong on the server", copy the id>
```
- If a failure **blocks** the next steps, send it at once.
- Otherwise send all failures at the end of the day.
- After a fix you'll be told which card to re-run.

---

## Part 14. Troubleshooting
| Problem | What to do |
|---|---|
| http://localhost:9091 doesn't open | Start Docker Desktop, then run the `up -d` command in 1.2. |
| The phone can't connect | Same Wi-Fi? Firewall rule (1.3)? Check `ipconfig`: if the IP is not 192.168.68.117, the APK needs a rebuild. |
| The app says "The server is taking too long" | The PC's Wi-Fi address has probably changed (the router gives a new one now and then). On the PC run `ipconfig`: if the Wi-Fi IPv4 address is not 192.168.68.117, ask the developer for an APK built for the new address. Then open http://<that address>:9091 in the phone's browser: if it does not load, add the firewall rule in 1.3. |
| "502 Bad Gateway" after a reset or restart | The API is starting. Wait 30 seconds and reload. |
| A customer or product is missing from a picker | Type part of the name; pickers search the server. Check you are a **Dhaka** user. |
| The **Record Deposit** button is missing or disabled | Cash can be deposited only after the depot approves the delivery (E2). |
| A memo does not show in the app | Pull down to refresh. Check that it is assigned to this delivery person (4. Approve Deliveries). |
| A memo is missing in the app's **Collections** | Memos leave Collections when fully paid or put on credit. Credit memos are in **Credit Chemist Shops**. |
| An order sits at **Needs approval** | Expected for over-limit or overdue customers. The manager uses the shield **Approve exception**. |
| "Validation failed" | Read the reason (stock, batch or customer) and compare it with the card. |
| Location was denied in the app | Phone Settings → Apps → LogiCollect Pro → Permissions → Location → Allow while using. |
| You are suddenly signed out | Sign in again. After a reset everyone must sign in again. |

To see the server log for an error (optional, for the developer):
```bash
docker logs renata_v2-backend-1 --since 10m
```

---

## Questions for the owner (answer while testing)
1. **Cash-only shops and credit.** The app lets a delivery person put a balance on credit even for a cash-only shop (e.g. Shapla). Should that be blocked?
2. **Batch numbers.** Are Renata's batch numbers digits only? Letters are refused today (N2).
3. **What order entry may see.** Order entry can open 4. Approve Deliveries, Stock In, Transfers & Samples and Approve Adjustments to look (they cannot approve there). Should those screens be hidden from order entry instead?
4. **Credit rule.** An order goes to "Needs approval" when outstanding + order > credit limit, or when the customer has a memo past its payment days. Is that right? Who may approve (today: managers, billing and administrators)?
