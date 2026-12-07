# Final end-to-end test script (Phase 9)

A manual test of the whole system, web and delivery app together, on the **staging** copy. Work top to bottom: later tests use the memos from earlier ones. For every check write **Pass**, or **Fail** with a short note (what you did, what you saw, a screenshot). Send the failures back and they will be fixed and retested.

Time needed: about 3–4 hours for sections A–L, plus 1 hour for M–O.

## 0. Before you start
- **Staging:** web `http://localhost:9091`. From a phone or another PC on the same Wi-Fi use `http://192.168.68.104:9091`.
- **Accounts and passwords:** `C:\project\distribution_reneta\staging\ACCOUNTS.md`. All test people are fictional; their names say their role.
- **App:** install `C:\project\distribution_reneta\staging\LogiCollectPro-staging.apk` on an Android phone on the same Wi-Fi (allow "install from unknown sources"), or drag it onto the Android emulator. Allow location when asked.
- **Use two browsers** (or a normal and a private window) so two people can be signed in at once, e.g. the manager and billing.
- **Reset to the clean start at any time** (all test orders are removed; takes a minute). Run these from the `distribution_reneta_webapp` folder:
  ```bash
  docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging stop web backend
  docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging exec backup sh /scripts/restore.sh /backups/BASELINE-staging-data.dump YES
  docker compose --env-file ../staging/.env.staging -f docker-compose.prod.yml -p renata_staging start backend web
  ```

**Test data loaded:**
- **2 depots:** Dhaka (`DEPOT-0001`) and Chattogram (`DEPOT-0002`).
- **8 products:**

  | Product | Price per unit | Note |
  |---|---|---|
  | Rolac 10 mg | ৳12.00 | Two batches: 25101 expires in about 45 days, 25102 in about 500 days |
  | Maxpro 20 mg | ৳7.00 | |
  | Fexo 120 mg | ৳9.00 | |
  | Zymet 250 mg | ৳35.00 | |
  | Calbo-D | ৳10.50 | |
  | Insulin Rapid | ৳520.00 | Cold chain |
  | Hep-B Vaccine | ৳310.00 | Cold chain |
  | Oral Saline | ৳6.00 | Only **5** in Dhaka |

- **8 customers:**

  | Customer | Credit limit | Payment days | Note |
  |---|---|---|---|
  | Jononi Medical Hall | ৳50,000 | 15 | |
  | Shapla Pharmacy | – | – | Cash only |
  | Lazz Pharma | ৳200,000 | 30 | |
  | Arogga Drug House | ৳2,000 | 7 | Small limit |
  | Popular Medicine Corner | ৳30,000 | – | |
  | Moon Pharmacy | ৳25,000 | – | |
  | Chittagong Medical Store | – | – | Chattogram |
  | Agrabad Pharmacy | – | – | Chattogram, cash only |

- **3 routes:**
  - DHK-01: Jononi, Shapla, Popular
  - DHK-02: Lazz, Arogga, Moon
  - CTG-01: Chittagong Medical Store, Agrabad Pharmacy
- **Vehicles and drivers:** 2 vans in Dhaka, 1 van in Chattogram, and 3 drivers.
- **Monthly targets:** 120 deliveries, 100 collections and ৳250,000 for each delivery person.

**Prices:** quantity is the paid quantity; free goods are delivered on top and never charged. A line charges quantity × price × (1 − discount %). No VAT is added.

**Step-by-step help:** [MANUAL_TESTING_GUIDE.md](MANUAL_TESTING_GUIDE.md) explains setup, where to click for each section, reset and troubleshooting.

---

## A. Sign-in and access (roles)
| # | Steps | Expected | Result |
|---|---|---|---|
| A1 | Sign in on the web as **Order entry** | Lands on the dashboard. The menu shows Order Management but **not** Master Data → Employees, Billing approvals or Platform → Audit Logs | |
| A2 | Sign in as **Billing**, then **Warehouse**, then **Transport** | Each sees only their own menus (billing: Billing; warehouse: Inventory and Stock Receive; transport: Transport Management) | |
| A3 | Try a wrong password 6 times for one account | After 5 failures sign-in is refused for a while with a clear message | |
| A4 | On the web sign-in page, try the delivery person's phone **01710000011** | Web screens are refused (delivery staff use the app only) | |
| A5 | Sign in as **Chattogram manager** and open Order Management → Delivery Order | Sees nothing from Dhaka (after section B, check again: still no Dhaka orders) | |
| A6 | Sign out, then press Back in the browser | No data is shown; the sign-in page appears | |

## B. Sales order and validation
| # | Steps | Expected | Result |
|---|---|---|---|
| B1 | As **Order entry**: Order Management → Sales Order. Customer **Jononi Medical Hall**, route DHK-01, a PSO, product **Rolac 10 mg** (the **Batch number** fills itself with **25101**, the earliest expiry; leave it) qty **10**, free goods **2**. **Add item**, then **Save & Continue** | Order saved. Line total ৳120.00 (free goods not charged) | |
| B2 | Add a second order: **Shapla Pharmacy**, **Maxpro** qty **20**, discount **10%** | Line total ৳126.00 | |
| B3 | Third order: **Popular Medicine Corner**, **Fexo** qty **10** + **Calbo-D** qty **10** | Total ৳195.00 | |
| B4 | Delivery Order list: validate the three orders (row button **Validate order**, or tick them and **Validate All**) | "Orders validated"; they move to Route Wise Memo List with memo numbers | |
| B5 | Order Lifecycle Tracker (or MIS Report) for the Jononi memo | Rolac reserved from batch **25101** (earliest expiry first), not 25102 | |
| B6 | New order for **Jononi**: **Oral Saline** qty **10** (only 5 in stock). Validate | Not validated: red **Validation failed**, message about short stock. No stock reserved | |
| B7 | New order for **Arogga Drug House** (limit ৳2,000): **Zymet** qty **60** (৳2,100). Validate | Orange **Needs approval**; message "over the credit limit 2000.00" | |
| B8 | As **Order entry**, look at that order | **No** "Approve exception" button (no permission) | |
| B9 | As **Dhaka manager**: Delivery Order → the Arogga order → **Approve exception** (shield icon). Try without a reason, then give one | Without a reason it cannot be approved. With a reason: "Exception approved", the order moves to Route Wise Memo List | |
| B10 | Edit a validated order (try to change qty) | Refused or not editable once validated | |
| B11 | Cancel the short-stock order from B6 | Cancelled with a reason; it leaves the list | |

## C. Print, assign and loading
| # | Steps | Expected | Result |
|---|---|---|---|
| C1 | As **Dhaka manager**: Route Wise Memo List, route DHK-01. Select the 3 memos, **Print** (Memo & Packing list) | PDF opens: memo numbers, customers, lines; free goods shown at ৳0; totals as in B1–B3; no VAT line | |
| C2 | Choose employee **Rahim Delivery**, a vehicle, **Assign** | Loading number created (`YYYYMMDD-NNNN`); memos show **Assigned** | |
| C3 | Assign the Arogga memo (DHK-02) to **Karim Delivery** with the other van | Second loading number | |
| C4 | Try to assign a memo that was not printed | Refused with a message | |

## D. Delivery app (Rahim, phone 01710000011)
| # | Steps | Expected | Result |
|---|---|---|---|
| D1 | Open the app, sign in with phone + password. Close and reopen the app | Signed in again without typing the password; the password is never stored | |
| D2 | **Dashboard**, **My Tasks** | The 3 DHK-01 memos with customers, amounts and items. Karim's memo is **not** shown | |
| D3 | **Route** tab | Stops in order Jononi → Shapla → Popular, with distances | |
| D4 | Open the Jononi memo → **Accept Memo**, then **Check In at Shipment Point** | Accepted; check-in recorded (location asked once) | |
| D5 | Delivery type **Full** → collect **৳120** cash → **Confirm Full Delivery** | "Delivery completed successfully". Wallet shows ৳120 awaiting approval | |
| D6 | Shapla memo: accept, check in, type **Partial**: deliver **12 of 20** Maxpro, reason "Shop short of cash", collect ৳75.60 cash | Partial recorded; delivered amount ৳75.60 (12 × ৳7 − 10%) | |
| D7 | Popular memo: accept, check in, **Partial**: Fexo 10 of 10, Calbo-D 6 of 10; collect **৳100** now, rest on **credit**, due date in 7 days | Recorded; balance ৳53.00 on credit until that date | |
| D8 | Before the depot approves: reopen the Jononi memo and change the cash to ৳100, then back to ৳120 | The report can be corrected until approval | |
| D9 | Menu → **Exception List** | Empty (no cold-chain items on Rahim's memos). It shows Insulin/Vaccine if those are ordered (see N2) | |
| D10 | Menu → **Performance Analysis** | Target 120 / 100 / ৳250,000 against this month's actuals | |
| D11 | Turn Wi-Fi off and try to refresh | A clear "no connection" message with **Retry**; nothing is lost | |

## E. Delivery approval at the depot
| # | Steps | Expected | Result |
|---|---|---|---|
| E1 | As **Dhaka manager**: Assigned Order List → Rahim's loading → **Review delivery** | The dialog is **pre-filled from the app**: Jononi full, Shapla 12/20, Popular partial, with the cash from the app | |
| E2 | **Approve Delivery** | Approved. The memos move to collection; stock is issued only for the delivered quantities | |
| E3 | Inventory → Stock Management, Rolac and Maxpro in Dhaka | Rolac −12 (10 + 2 free) from batch 25101; Maxpro −12. The undelivered 8 Maxpro and 4 Calbo-D are **not** back in stock yet (waiting for the return check) | |
| E4 | Try to approve the same loading again | Refused: already approved | |
| E5 | In the app, Menu → **Wallet** | Cash in hand ৳295.60 (120 + 75.60 + 100), ready to deposit | |

## F. Returns of undelivered goods
| # | Steps | Expected | Result |
|---|---|---|---|
| F1 | App → Menu → **Return Products** | 8 Maxpro and 4 Calbo-D listed, waiting for the depot check | |
| F2 | Web as **Warehouse**: Stock Receive → **Delivery Returns**. Verify Maxpro received **8**; Calbo-D received **3** (1 missing) | Both verified. 8 + 3 back in sellable stock; the missing 1 is written off and audited | |
| F3 | Try to verify the same return again | Refused | |
| F4 | App → Return Products | Status **Verified** | |

## G. Postponed and not delivered
| # | Steps | Expected | Result |
|---|---|---|---|
| G1 | Make 2 new orders on DHK-01 (any products), validate, print, assign to Rahim | New loading | |
| G2 | In the app: first memo **Postpone Delivery** (reason "Shop closed"); second **Cancel Delivery** (reason "Refused") | Both recorded; no cash allowed | |
| G3 | Web: Review delivery → Approve | Postponed memo keeps its stock reserved and can be assigned again; the refused memo owes nothing and its goods go to Delivery Returns | |
| G4 | Assign the postponed memo to a **new** loading, deliver it in the app, approve | Delivered normally the second time | |

## H. Cash collection, deposits and billing
| # | Steps | Expected | Result |
|---|---|---|---|
| H1 | App → Menu → Wallet → **Record Deposit**: method **bKash**, amount ৳200, transaction no., photo of a slip | Deposit created, status Pending. The remaining ৳95.60 is "to hand in at depot" | |
| H2 | Web as **Billing**: Billing → Collection Deposits → that deposit → **View slip** | The photo opens (signed-in only) | |
| H3 | **Approve deposit** | Approved; the app's Deposit Report shows Approved | |
| H4 | Create a second deposit, then **Reject deposit** with a reason | Rejected; its cash is back as undeposited in the wallet | |
| H5 | Order Management → **Remaining Cash and Collection** | Rahim's loading with collected, deposited and remaining amounts that match the app | |

## I. Credit and receivables
| # | Steps | Expected | Result |
|---|---|---|---|
| I1 | Web as **Billing**: Billing → **Receivables** | Popular: ৳53.00 on credit with the due date from D7. Arogga's memo appears after it is delivered | |
| I2 | App → Menu → **Credit Chemist Shops** | Popular listed with ৳53.00 and the due date | |
| I3 | App: open Popular's memo → collect **৳53** (credit cleared) | "Credit cleared successfully". Receivables no longer list it | |
| I4 | Karim: deliver the Arogga memo in full but collect **nothing**, credit due in 3 days. Approve on the web | Arogga owes ৳2,100 on credit | |
| I5 | New order for **Arogga** (any amount). Validate | **Needs approval**: outstanding ৳2,100 + this order is over the ৳2,000 limit | |

## J. Customer returns and credit notes
| # | Steps | Expected | Result |
|---|---|---|---|
| J1 | Web as **Warehouse**: Stock Receive → **Stock Return Receive**. Memo = the **Arogga** memo from I4; return **10** Zymet (batch from the memo). Approve | Receipt approved; 10 Zymet back in stock | |
| J2 | Billing → Receivables → Credit notes | A note for ৳350.00 (10 × ৳35), already **set against** Arogga's memo; Remaining ৳0 | |
| J3 | Receivables for Arogga | Outstanding drops from ৳2,100 to ৳1,750. The credit note is **not** cash: it is not in any wallet or deposit | |
| J4 | Try to return more Zymet than that memo delivered | Refused | |

## K. Reconciliation and reports
| # | Steps | Expected | Result |
|---|---|---|---|
| K1 | Billing → **Reconciliation** → **New Reconciliation** for Rahim's first loading → Create | Expected (delivered value), collected and deposited side by side, with a variance per memo | |
| K2 | **Verify**; a memo with a variance needs **Resolve** with a reason first | Cannot approve until every variance is resolved | |
| K3 | **Approve reconciliation**; then try to create another for the same loading | Approved; a second one is refused | |
| K4 | Order Lifecycle Tracker for the Jononi memo | All 8 steps complete | |
| K5 | Platform → **Report Center**: run daily sales by depot, collections by person, outstanding by customer, near-expiry, delivery performance; export one to CSV | Figures match what you did above; the CSV downloads | |
| K6 | Memo PDF / MIS Report for one memo | Same amounts as the screens | |

## L. Tracking and targets
| # | Steps | Expected | Result |
|---|---|---|---|
| L1 | Keep the app open on Rahim's phone for 5 minutes. Web as **Transport**: Transport Management → **Delivery Tracking** | Rahim shown **online** on the map near the phone's location, memos today / done | |
| L2 | Click Rahim → today's trail | A line through the positions, with check-in and delivery stops | |
| L3 | Put the app in the background for 15 minutes | Rahim shows **offline** (no background tracking) | |
| L4 | Transport → **Delivery Targets** as manager: change Rahim's target to 50 deliveries | Saved; the app's Performance Analysis shows 50 after refresh | |
| L5 | As **Order entry**, open Delivery Targets | Can view, cannot edit | |

## M. Inventory
| # | Steps | Expected | Result |
|---|---|---|---|
| M1 | As **Warehouse**: Stock Receive → **Receive from Factory**: Rolac batch **26001**, expiry next year, qty 500. Save, then approve as manager | Stock +500 only after approval | |
| M2 | Try a receipt with expiry before manufacturing date, or qty 0, or batch "A12" | Refused with clear messages | |
| M3 | Inventory → Stock Adjustment → New Adjustment: −5 Fexo, reason "Damaged". Approve | Stock −5; trying to go below 0 is refused | |
| M4 | Others Delivery → **Depot Transfer**: 50 Maxpro from Dhaka to Chattogram. Approve; as **Chattogram manager**, receive 48 | Dhaka −50 on dispatch; Chattogram +48; the 2 variance recorded | |
| M5 | Others Delivery → **Sample Gift Delivery** (5 Calbo-D to a doctor) and **Export** (with country and ports). Approve | Stock out, no money; cancel works only while Pending | |
| M6 | After all of the above: Stock Management totals | No negative stock anywhere | |

## N. App extras
| # | Steps | Expected | Result |
|---|---|---|---|
| N1 | App → Menu → Profile: change name and photo. Privacy & Security: change password, sign out, sign in with the new one | Works; the old password is refused | |
| N2 | Order **Insulin Rapid** for Jononi, assign to Rahim | App Exception List shows Insulin as cold chain; the memo shows the cold-chain flag | |
| N3 | App: chemists list → create a new chemist shop with a photo | Saved as cash-only until the depot sets credit terms on the web | |
| N4 | App → Menu → **My activity** | Every accept / check-in / delivery / collection above, newest first | |

## O. Administration
| # | Steps | Expected | Result |
|---|---|---|---|
| O1 | As **Administrator**: Master Data → Employees: create a user (role billing, depot Dhaka), sign in as them | Works; they see the billing menus only | |
| O2 | Block Rahim; try the app | The app stops working at once with a message. Unblock: works again | |
| O3 | Master Data → Data Import → Customers: download the template, add 2 rows (one with an error), Preview | The error row is shown; Commit refused until it is fixed; then both load | |
| O4 | Platform → Audit Logs | Approvals, rejections, the exception approval reason from B9, stock adjustments and logins are all listed with who and when | |

---

## Questions for the owner while testing
1. **Cash-only customers and credit.** The app lets a delivery person put a balance on credit even for a cash-only shop (e.g. Shapla). Should that be blocked?
2. **Batch numbers.** Are Renata's batch numbers digits only? Letters are refused today (M2).
3. **Credit rules.** An order goes to "Needs approval" when outstanding + order > credit limit, or when the customer has a memo past its payment days. Is that the right rule, and who may approve (today: managers and administrators)?

## Reporting a failure
For each Fail, give: the test number, the account used, what you did, what you expected, what happened, and a screenshot. If the screen shows "Something went wrong on the server", copy the error id it shows.
