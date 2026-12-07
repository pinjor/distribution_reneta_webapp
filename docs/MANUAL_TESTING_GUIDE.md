# Manual testing guide: start to end

This guide takes you through a full manual test of Renata DMS: the web app and the LogiCollect Pro delivery app, together, on the **staging** copy. Real data is never touched.

It is the companion to [E2E_TEST_SCRIPT.md](E2E_TEST_SCRIPT.md):
- **This guide** says *how*: setup, where to click, what to look at, and what to do when something breaks.
- **The test script** is the checklist. It has one row per check (A1, B1, …), with the expected result and a column to write Pass or Fail.

Keep both open. Do the steps in this guide, and tick the matching rows in the script as you go.

---

## Part 1. Setup (about 20 minutes, once)

### 1.1 What you need
| Item | Where |
|---|---|
| Docker Desktop, running | Windows tray icon must say "Engine running" |
| Staging web app | http://localhost:9091 (this PC) or http://192.168.68.104:9091 (phone / other PC on the same Wi-Fi) |
| Test accounts and passwords | `C:\project\distribution_reneta\staging\ACCOUNTS.md` |
| Delivery app (APK) | `C:\project\distribution_reneta\staging\LogiCollectPro-staging.apk` |
| An Android phone on the same Wi-Fi (or the Android emulator) | |
| Two browsers, or one normal window and one private window | so two people can be signed in at once |
| The checklist | `docs/E2E_TEST_SCRIPT.md`, or a printed copy |

### 1.2 Check that staging is running
1. Open **Docker Desktop**, then **Containers**. Find the group **renata_staging**. Six containers should be green: web, backend, postgres, redis, backup and certbot.
2. Open http://localhost:9091 in the browser. You should see the sign-in page.
3. If it is not running, open Git Bash in `C:\project\distribution_reneta\distribution_reneta_webapp` and run:
   ```bash
   docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging up -d
   ```
   Wait about 1 minute, then reload the page.

### 1.3 Let the phone reach this PC (once)
The phone opens the PC's port 9091, so Windows Firewall must allow it.
1. Open **PowerShell as Administrator**: Start menu, type "PowerShell", right-click, Run as administrator.
2. Run:
   ```powershell
   netsh advfirewall firewall add rule name="Renata staging 9091" dir=in action=allow protocol=TCP localport=9091
   ```
3. Check: on the phone's browser, open `http://192.168.68.104:9091`. The sign-in page should appear.
   - If it does not, the PC's IP may have changed. Run `ipconfig` on the PC, find the Wi-Fi "IPv4 Address", and use that instead. **The app is built for 192.168.68.104**, so if the IP changed, tell me and I will rebuild the APK.
   - Both devices must be on the **same Wi-Fi**. Guest networks often block device-to-device traffic.

### 1.4 Install the delivery app
**On a real phone (recommended, because GPS and the camera are real):**
1. Copy the APK to the phone (USB cable, Google Drive or WhatsApp to yourself).
2. Open it on the phone. Allow "Install unknown apps" for the file manager when asked, then tap **Install**.
3. Open **LogiCollect Pro**. When it asks for location, choose **While using the app**. When it asks for the camera, choose **Allow**.

**Or with a USB cable and adb:** turn on Developer options and USB debugging on the phone, then run `adb install -r C:\project\distribution_reneta\staging\LogiCollectPro-staging.apk`.

**On the emulator:** start the emulator from Android Studio and drag the APK onto its window. Note: the emulator reaches the PC as `10.0.2.2`, not 192.168.68.104, so a real phone is easier.

### 1.5 Who is who
All accounts are fictional; the name says the role. Passwords are in `ACCOUNTS.md`.

| Role in the test | Sign in with | Uses |
|---|---|---|
| Administrator | admin@staging.test | Web: users, imports, audit logs |
| Dhaka manager | manager.dhaka@staging.test | Web: approvals, assign, exceptions, targets |
| Order entry | orders.dhaka@staging.test | Web: create and validate orders |
| Warehouse | warehouse.dhaka@staging.test | Web: stock receipts, returns |
| Transport | transport.dhaka@staging.test | Web: delivery tracking |
| Billing | billing.dhaka@staging.test | Web: deposits, receivables, reconciliation |
| Finance | finance.dhaka@staging.test | Web: finance reports |
| Chattogram manager | manager.ctg@staging.test | Web: checks that depots are kept apart |
| Rahim (delivery) | phone **01710000011** | App only, route DHK-01 |
| Karim (delivery) | phone **01710000012** | App only, route DHK-02 |
| Sumon (delivery) | phone **01710000031** | App only, Chattogram |

Tip: keep **Window 1 = Dhaka manager** all day and use **Window 2 (private)** for whoever else is needed (order entry, billing, warehouse). Sign out in Window 2 before switching people.

### 1.6 Start from a clean state
Before a full run, reset staging to the baseline: test data loaded, 0 orders. See [Part 4](#part-4-reset-staging). It takes about a minute.

### 1.7 How prices work (to check the amounts)
- **Quantity** is the paid quantity. **Free goods** are delivered *on top* and are never charged.
- Line amount = quantity × unit price × (1 − discount %). No VAT is added.
- Example: Rolac qty 10 + free 2 at ৳12 means the customer pays **৳120** and receives **12** pieces.
- In a partial delivery, paid goods are counted first and free goods last.

---

## Part 2. The test day, start to end

The day follows one real flow: orders are taken in the morning, the vans go out, the delivery people deliver and collect in the app, and in the evening the depot approves, the cash is deposited and everything is reconciled. Each step names the checklist rows it covers.

> **How to record:** after each action, look at the "Expected" column in the script for that row. Write **Pass**, or **Fail** with a short note and a screenshot (Windows: `Win + Shift + S`; phone: power + volume down). Don't stop at a failure unless it blocks the next step. Note it and continue.

### Step 1. Access and roles (section A, 15 min)
1. Window 2: sign in as **Order entry**. Look at the left menu. Order Management is there; Master Data → Employees, Billing approvals and Platform → Audit Logs are not. → **A1**
2. Sign out, then sign in as **Billing**, then **Warehouse**, then **Transport**, and check each one's menu. → **A2**
3. Choose any account and type a wrong password 6 times. → **A3**
4. On the web sign-in page, enter Rahim's phone number and password. The web must refuse it. → **A4**
5. Sign in as **Chattogram manager**, then open Order Management → **Delivery Order**. It should be empty of Dhaka orders. → **A5** (repeat it after Step 2)
6. Sign out, then press the browser **Back** button. → **A6**

### Step 2. Morning: take orders (section B, 40 min)
Window 2: sign in as **Order entry**.

**Create the first order (B1):**
1. Menu: Order Management → **Sales Order**.
2. **Order type**: leave as is. **Customer**: type "Jononi" and pick **Jononi Medical Hall**.
3. **Route \***: DHK-01. **PSO / Employee**: any. **Delivery date**: today.
4. In the item row, set **Product code** to Rolac 10 mg. The **Batch number \*** fills itself with the earliest-expiring batch (**25101**); leave it. Enter quantity **10** and **Free goods** **2**.
5. Click **Add item**. Check the line total: **৳120.00**.
6. Click **Save & Continue**. You are taken to the **Delivery Order** list with the new order.

**Create two more (B2, B3):** same steps.
- Shapla Pharmacy: Maxpro qty 20, discount 10%, total ৳126.00.
- Popular Medicine Corner: Fexo 10 + Calbo-D 10, total ৳195.00.

**Validate (B4, B5):**
1. On **Delivery Order**, tick the three orders, then **Validate All (3)**. Or use the truck icon (**Validate order**) on each row.
2. Expect "Orders validated". Open Order Management → **Route Wise Memo List**: the three have memo numbers. Write the memo numbers down; you will need them.
3. Open the MIS Report for the Jononi memo (the row icon **View in MIS Report**). Rolac is reserved from batch **25101**. → **B5**

**Short stock (B6) and cancel (B11):**
1. Create an order for Jononi: **Oral Saline** qty **10** (only 5 in stock), then validate it.
2. Expect the red **Validation failed** pill, with a reason about short stock.
3. Later (B11), cancel this order with a reason.

**Credit limit (B7–B9):**
1. Create an order for **Arogga Drug House**, route DHK-02: **Zymet** qty **60** (= ৳2,100; the limit is ৳2,000). Validate it.
2. Expect the orange **Needs approval** pill; the message says it is over the credit limit. → **B7**
3. As Order entry, there is **no** shield icon. → **B8**
4. Window 1, **Dhaka manager**: Delivery Order → the Arogga row → shield icon **Approve exception**.
   - Try to confirm with an empty reason. It must not go through.
   - Type a reason (e.g. "Owner approved, regular customer") and confirm. The order is validated and gets a memo. → **B9**
5. Try to edit a validated order. → **B10**

### Step 3. Print and send the vans (section C, 15 min)
Window 1, **Dhaka manager**:
1. Order Management → **Route Wise Memo List**. Filter: route **DHK-01**.
2. Tick the 3 memos, then **Print** (Memo & Packing list). Check the PDF: memo numbers, lines, free goods at ৳0, totals. → **C1**
3. Keep them ticked. **Assign DA (Employee)**: **Rahim Delivery**. **Assign Vehicle**: VH-DHK-1. Click **Assign**.
4. Expect a loading number like `20261207-0001`, and the memos show **Assigned**. → **C2**
5. Filter route **DHK-02**. Print the Arogga memo, then assign it to **Karim Delivery** with VH-DHK-2. → **C3**
6. Make one more order, validate it, and **don't print**. Try to assign it. It must be refused. → **C4**

### Step 4. On the road: the delivery app (section D, 45 min)
On the phone, as **Rahim**:
1. Open **LogiCollect Pro**, sign in with phone 01710000011 and the password. Close the app fully (swipe it away) and reopen it. You are still signed in. → **D1**
2. **Dashboard** and **My Tasks**: the 3 DHK-01 memos; Karim's Arogga memo is not there. → **D2**
3. **Route** tab: stops in order Jononi → Shapla → Popular. → **D3**
4. Open the **Jononi** memo:
   - **Accept Memo**, then **Check In at Shipment Point**. Allow location if asked. → **D4**
   - In the **DELIVERY TYPE** bar, choose **Full**. Collect **৳120** cash, then **Confirm Full Delivery**. → **D5**
5. **Shapla** memo: Accept, Check in, then **Partial**.
   - Delivered Maxpro **12** of 20; reason "Shop short of cash".
   - Collect **৳75.60** cash, then **Mark as Delivered**. → **D6**
6. **Popular** memo: Accept, Check in, then **Partial**.
   - Fexo 10 of 10, Calbo-D 6 of 10.
   - Collect **৳100** cash; the rest goes on **credit**, due in 7 days. → **D7**
7. Reopen the Jononi memo and change the cash to ৳100, then back to ৳120. It is allowed until the depot approves. → **D8**
8. Menu → **Exception List** (empty for now). → **D9**
9. Menu → **Performance Analysis**: target against actual. → **D10**
10. Turn Wi-Fi off and pull to refresh. You should see a clear "no connection" message with **Retry**. Turn Wi-Fi back on and tap Retry. → **D11**

> Keep the app open on the phone for a few minutes during this step. Step 10 (tracking) uses those positions.

### Step 5. Evening at the depot: approve the delivery (section E, 15 min)
Window 1, **Dhaka manager**:
1. Order Management → **Assigned Order List**. Find Rahim's loading, then **Review delivery**.
2. The dialog is already filled from the app: Jononi full, Shapla 12/20, Popular partial, with the cash amounts. → **E1**
3. Click **Approve Delivery**. → **E2**
4. Inventory → Stock Management. Rolac in Dhaka went down 12 (from batch 25101), and Maxpro went down 12. → **E3**
5. Try **Approve Delivery** again on the same loading. It must be refused. → **E4**
6. Phone: Menu → **Wallet**. Cash in hand is ৳295.60. → **E5**

### Step 6. Undelivered goods come back (section F, 10 min)
1. Phone: Menu → **Return Products**. 8 Maxpro and 4 Calbo-D are waiting. → **F1**
2. Window 2, **Warehouse**: Stock Receive → **Delivery Returns**.
   - Maxpro: enter received **8**, then **Verify return**.
   - Calbo-D: enter received **3** (1 missing), then **Verify return**. → **F2**
3. Try to verify again. It must be refused. → **F3**
4. Phone: Return Products shows **Verified**. → **F4**

### Step 7. Postponed and refused deliveries (section G, 20 min)
1. Order entry: make 2 new DHK-01 orders. Validate, print, and assign them to Rahim. → **G1**
2. Phone:
   - First memo: **Postponed**, then **Postpone Delivery**, reason "Shop closed".
   - Second memo: **Cancel**, then **Cancel Delivery**, reason "Refused". → **G2**
3. Manager: **Review delivery**, then **Approve Delivery**. → **G3**
4. Assign the postponed memo again (new loading). Deliver it in the app, then approve. → **G4**

### Step 8. Cash deposits (section H, 20 min)
1. Phone: Menu → Wallet → **Record Deposit**.
   - Method **bKash**, amount ৳200, transaction no. "TEST123", take a photo of any paper as the slip. Submit. → **H1**
2. Window 2, **Billing**: Billing → **Collection Deposits**. Find the deposit, then **View slip**. → **H2**
3. **Approve deposit**. Phone: Menu → **Deposit Report** shows Approved. → **H3**
4. Phone: record another deposit (e.g. ৳50). Billing: **Reject deposit** with a reason. The wallet gets the ৳50 back. → **H4**
5. Order Management → **Remaining Cash and Collection**. The figures match the app. → **H5**

### Step 9. Credit and returns from customers (sections I and J, 30 min)
1. Billing → **Receivables**: Popular owes ৳53.00 with the due date. → **I1**
2. Phone: Menu → **Credit Chemist Shops**. Popular is listed. → **I2**
3. Phone: open Popular's memo, then **Collect Full Payment** (৳53). Expect the toast "Credit cleared successfully". → **I3**
4. Karim's phone (sign out of Rahim, sign in as 01710000012):
   - Deliver the Arogga memo **Full** but collect **nothing**; put it all on credit, due in 3 days.
   - Manager approves the delivery. → **I4**
5. New Arogga order, then validate. Expect **Needs approval**. → **I5**
6. **Warehouse**: Stock Receive → **Stock Return Receive**. Enter the Arogga memo number and return **10** Zymet, then approve. → **J1**
7. Billing → Receivables: a credit note of ৳350, set against the memo; outstanding is ৳1,750. → **J2**, **J3**
8. Try to return more than was delivered. It must be refused. → **J4**

### Step 10. Close the day (sections K and L, 30 min)
**Reconciliation:**
1. Billing → **Reconciliation** → **New Reconciliation**. Pick Rahim's first loading, then **Create Reconciliation**. → **K1**
2. **Verify**. For any memo with a variance, use **Resolve** with a reason first. → **K2**
3. **Approve reconciliation**. Try to create another one for the same loading; it must be refused. → **K3**
4. Order Lifecycle Tracker (or MIS Report) for the Jononi memo: all 8 steps are complete. → **K4**
5. Platform → **Report Center**. Run each launch report and export one to CSV. Compare the figures with what you did. → **K5**, **K6**

**Tracking and targets:**
1. **Transport**: Transport Management → **Delivery Tracking**. Rahim is online near the phone's location. Click him to see today's trail. → **L1**, **L2**
2. Put the app in the background for 15 minutes. Rahim shows offline. → **L3**
3. Manager: Transport Management → **Delivery Targets**. Change Rahim to 50 deliveries. The app shows 50 after a refresh. → **L4**
4. As Order entry: Delivery Targets is view-only. → **L5**

### Step 11. Inventory (section M, 40 min)
Follow rows **M1–M6** in the script:
- Stock Receive → **Receive from Factory** (batch 26001), then approve as manager.
- Wrong receipts are refused: expiry before manufacturing date, qty 0, batch "A12".
- Stock Adjustment, −5 Fexo "Damaged".
- Depot Transfer, Dhaka → Chattogram 50, received 48 as the Chattogram manager.
- Sample Gift and Export.
- At the end, Stock Management has no negative numbers.

### Step 12. App extras and administration (sections N and O, 30 min)
- **N1:** Profile name and photo; **Privacy & Security**, change password and sign in again.
- **N2:** an Insulin order appears in the **Exception List** as cold chain.
- **N3:** create a chemist shop with a photo.
- **N4:** **My activity** lists everything you did.
- **O1:** Administrator → Master Data → **Employees**. Create a billing user and sign in as them.
- **O2:** Block Rahim; the app stops working. Unblock him.
- **O3:** Master Data → **Data Import** → Customers. Upload a template with one bad row, then Preview: the bad row is flagged and Commit is refused.
- **O4:** Platform → **Audit Logs** shows approvals, the B9 exception reason, adjustments and logins.

### Step 13. Owner questions
While testing, note your answer to the three questions at the end of the script: credit for cash-only shops, the batch number format, and the credit rule and approver.

---

## Part 3. Recording results and reporting failures

1. Fill the **Result** column in your copy of `E2E_TEST_SCRIPT.md` (or on paper).
2. For every **Fail**, send me one block like this:
   ```
   Test: D6
   Account: Rahim (app), phone 01710000011
   Did: Shapla memo → Partial → delivered 12 of 20 → collected 75.60 → Mark as Delivered
   Expected: partial recorded, amount ৳75.60
   Saw: error toast "…"
   Screenshot: attached
   Error id (if the screen shows "Something went wrong on the server"): …
   ```
3. Send the failures in one list at the end of the day, or as soon as one blocks you.
4. When I fix one, I will tell you the test number to re-run. Re-run only that row and the rows after it that depend on it.

---

## Part 4. Reset staging

Use this before a fresh full run, or if test data gets into a confusing state. It removes all test orders and goes back to the loaded master data. It takes about 1 minute.

Run in Git Bash from `C:\project\distribution_reneta\distribution_reneta_webapp`:
```bash
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging stop web backend
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging exec backup sh /scripts/restore.sh /backups/BASELINE-staging-data.dump YES
docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging start backend web
```
Then:
- reload the browser and sign in again;
- in the app, sign out and sign in again;
- if you changed any password in N1 or O1, it is back to the one in `ACCOUNTS.md`.

---

## Part 5. Troubleshooting

| Problem | What to do |
|---|---|
| http://localhost:9091 doesn't open | Docker Desktop is not running, or the stack is stopped. Start Docker Desktop, then run the `up -d` command in 1.2. |
| The phone can't open the site or the app says "no connection" | Same Wi-Fi? Firewall rule added (1.3)? Has the PC's IP changed (`ipconfig`)? If it changed, tell me; the APK needs a rebuild. |
| The page shows "502 Bad Gateway" right after a reset | The API is still starting. Wait 30 seconds and reload. |
| A customer or product is missing from a dropdown | Type part of the name; the pickers search the server. Check you are signed in as a Dhaka user for Dhaka data. |
| "Validation failed" when you didn't expect it | Read the reason in the pill or tooltip: stock, batch expiry or credit. Note it in the report. |
| An order sits at "Needs approval" | Expected for credit-limit or overdue customers. Sign in as Dhaka manager and use the shield **Approve exception**. |
| "Session expired" or you're signed out | Sign in again. After a reset everyone must sign in again. |
| The app keeps showing old data | Pull down to refresh; or sign out and in. |
| The location prompt was denied | Phone Settings → Apps → LogiCollect Pro → Permissions → Location → Allow while using. |
| Something else is badly broken | Take a screenshot, note the test number, and reset (Part 4) if you need to continue. |

To see the server's log for an error (optional, for me):
```bash
docker logs renata_staging-backend-1 --since 10m
```

---

## Checklist summary
| Section | What | Time |
|---|---|---|
| Setup | Part 1 | 20 min |
| A | Sign-in and roles | 15 min |
| B | Orders and validation | 40 min |
| C | Print and assign | 15 min |
| D | Delivery app | 45 min |
| E | Delivery approval | 15 min |
| F | Undelivered returns | 10 min |
| G | Postponed and refused | 20 min |
| H | Deposits | 20 min |
| I–J | Credit and customer returns | 30 min |
| K–L | Reconciliation, reports, tracking | 30 min |
| M | Inventory | 40 min |
| N–O | App extras and administration | 30 min |

Total is about 5½ hours. It can be split over two days. Do A–H on day 1 and I–O on day 2; don't reset in between.
