/**
 * Screen guides: what each screen is for, how to use it in a few steps, and where to go next.
 * Shown by <PageGuide> under every page header (components/layout/PageGuide.tsx).
 *
 * Titles and one-line purposes of menu screens come from SIDEBAR_MENU (lib/menuNavigation.ts);
 * entries here may set `title`/`purpose` for screens that are not in the menu (forms, details).
 * Plain English, short sentences. Keys are route paths; ":id" matches any value.
 */

export interface GuideLink {
  label: string;
  path: string;
}

export interface PageGuideEntry {
  /** Title for screens that are not in the menu. */
  title?: string;
  /** One sentence: what this screen is for (menu screens use the menu description). */
  purpose?: string;
  /** How it works, 2–4 short steps. */
  steps: string[];
  /** The usual next screen in the flow. */
  next?: GuideLink;
  /** Shown when a list is empty. */
  emptyHint?: string;
}

export const PAGE_GUIDES: Record<string, PageGuideEntry> = {
  "/": {
    steps: [
      "My tasks lists what is waiting for you, with a button to open each one.",
      "The cards below show today's orders, stock and alerts for your depot.",
    ],
  },
  "/distribution/cockpit": {
    steps: ["Every screen you can use is listed here by area. Click a card to open it."],
  },

  // ---------------------------------------------------------------- Orders (order to cash)
  "/orders/new": {
    steps: [
      "Choose the customer, the PSO and the route.",
      "Add each product with its quantity (free goods are extra and not charged).",
      "Save the order. It waits in Review & Validate.",
    ],
    next: { label: "2. Review & Validate", path: "/orders" },
  },
  "/orders": {
    steps: [
      "New orders appear here. Open one to check or edit it.",
      "Validate checks credit and stock, reserves the stock (earliest expiry first) and gives a memo number.",
      "An order that breaks a rule (credit limit, overdue) needs a manager's approval with a reason.",
      "Use the Delivery date chips (Overdue, Today, Tomorrow…) to work one day at a time; Tick this day ticks every order of that day.",
    ],
    next: { label: "3. Print Memos & Assign", path: "/orders/route-wise" },
    emptyHint: "No orders yet. Create one with 1. Create Order.",
  },
  "/orders/route-wise": {
    steps: [
      "Validated memos are grouped by route. Tick the memos for one van (tick a route to take all of it).",
      "Print the new memos and the packing list for the warehouse. Postponed memos (Re-attempt) keep their memo.",
      "Choose the delivery person and the van, then Create loading: this makes a loading number.",
    ],
    next: { label: "4. Approve Deliveries", path: "/orders/assigned" },
    emptyHint: "Nothing to print. Validate orders first in 2. Review & Validate.",
  },
  "/orders/assigned": {
    steps: [
      "Each loading shows its memos and what the delivery app reported (delivered, partial, postponed).",
      "Open a loading, check the quantities, then Approve delivery: delivered stock leaves the depot.",
      "Undelivered goods go to Undelivered Returns to be counted back into stock.",
    ],
    next: { label: "5. Approve Collections", path: "/orders/collection-approval" },
    emptyHint: "No loadings yet. Assign memos in 3. Print Memos & Assign.",
  },
  "/orders/collection-approval": {
    steps: [
      "Memos whose money was recorded in the delivery app appear here (paid, part paid or credit).",
      "Check the amounts and approve. Credit becomes a receivable for the customer.",
    ],
    next: { label: "Collection Deposits", path: "/billing/deposits" },
    emptyHint: "Nothing to approve. Collections appear after the delivery app records them.",
  },
  "/orders/remaining-cash-list": {
    steps: [
      "To collect: loadings whose delivery is approved and whose cash is not taken yet, by delivery person.",
      "Take cash: count the cash, enter what was received per memo and confirm. A money receipt downloads.",
      "Anything not received stays owed by the shop and is followed up in Receivables. Done keeps the last 30 days.",
    ],
    next: { label: "Receivables", path: "/billing/receivables" },
  },
  "/orders/tracking": {
    steps: [
      "Type the memo number (from the printed memo) or the order number and press Enter.",
      "See every step done, who did it and when, the money, and the next step with a button to that screen.",
    ],
  },
  "/orders/mis-report": {
    steps: ["Filter by date, route or person. Each line is one memo with its delivery and collection status."],
  },
  "/orders/delivery": { title: "Delivery Orders", purpose: "Delivery orders made from validated sales orders.", steps: ["Open a delivery order to see its items and status."] },
  "/orders/delivery/:id": { title: "Delivery Order", purpose: "One delivery order with its items.", steps: ["Check the items and their batches."] },
  "/orders/picking": { title: "Packing Board", purpose: "What the warehouse must pack for each loading.", steps: ["Pick and pack the listed quantities for each loading."] },
  "/orders/loading-request": { title: "Loading Requests", purpose: "Requests to load packed goods onto a vehicle.", steps: ["Open a request to check and approve it."], next: { label: "New loading request", path: "/orders/loading-request/new" } },
  "/orders/loading-request/new": { title: "New Loading Request", purpose: "Ask the warehouse to load the deliveries of one loading number.", steps: ["Enter the loading number and pick its deliveries, then save."] },
  "/orders/loading-request/:id": { title: "Loading Request", purpose: "One loading request.", steps: ["Check the deliveries, then approve the loading."] },
  "/orders/loading-list": { title: "Vehicle Loading", purpose: "Loadings and the memos on each vehicle.", steps: ["Open a loading to see its memos and customer totals."] },

  // ---------------------------------------------------------------- Stock in
  "/receive/factory": {
    steps: [
      "Fill in the receipt header (date, depot, vehicle).",
      "Add each product with its batch number (digits only), expiry date and quantity.",
      "Save. A manager then approves it in All Receipts and the stock becomes available.",
    ],
    next: { label: "All Receipts", path: "/receive/list" },
  },
  "/receive/depot": {
    steps: [
      "Pick the transfer sent by the other depot.",
      "Count what arrived and save; a manager approves it in All Receipts.",
    ],
    next: { label: "All Receipts", path: "/receive/list" },
  },
  "/receive/return": {
    steps: [
      "Enter the memo number the goods were delivered on.",
      "Add the returned products and quantities, then save for approval.",
    ],
    next: { label: "All Receipts", path: "/receive/list" },
  },
  "/receive/delivery-returns": {
    steps: [
      "Lines come here when a delivery is approved with goods not delivered.",
      "Count what physically came back and confirm: it goes back into available stock.",
    ],
    next: { label: "Stock on Hand", path: "/warehouse/maintenance" },
    emptyHint: "Nothing to count. Returns appear after a partial or postponed delivery is approved.",
  },
  "/receive/opening-stock": {
    steps: [
      "Create a request with each product's batch, expiry and quantity on the go-live day.",
      "Submit it. An administrator approves it and the stock is posted.",
      "You can also load opening stock with Data Import; each product gets only one opening.",
    ],
    next: { label: "Stock on Hand", path: "/warehouse/maintenance" },
    emptyHint: "No opening stock requests. Use New request, or Data Import for a whole depot.",
  },
  "/receive/opening-stock/new": { title: "New Opening Stock", purpose: "Enter a depot's first stock count.", steps: ["Add each product, batch (digits only), expiry and quantity.", "Save, then Submit for an administrator's approval."] },
  "/receive/opening-stock/:id/edit": { title: "Edit Opening Stock", purpose: "Change a draft opening stock request.", steps: ["Correct the lines, save, then Submit."] },
  "/receive/opening-stock/:id": { title: "Opening Stock Request", purpose: "One opening stock request and its history.", steps: ["Submit a draft. An administrator approves (stock is posted) or rejects it with a reason."] },
  "/receive/list": {
    steps: [
      "Saved receipts wait here for approval. Open one to check it.",
      "Approve: the stock becomes available. Print the receipt report if needed.",
    ],
    next: { label: "Stock on Hand", path: "/warehouse/maintenance" },
    emptyHint: "No receipts yet. Record one in Receive from Factory.",
  },

  // ---------------------------------------------------------------- Stock
  "/warehouse/maintenance": {
    steps: [
      "Stock per product and batch: on hand, reserved for orders, and available.",
      "Batches close to expiry are highlighted.",
      "Cycle count: enter what you counted; a difference becomes an adjustment for approval.",
    ],
  },
  "/warehouse/adjustment/new": {
    steps: [
      "Choose the depot and add each product and batch to correct.",
      "Pick the reason: Found adds stock; Write off, Damaged and Expired remove it.",
      "Save. A manager approves it in Approve Adjustments.",
    ],
    next: { label: "Approve Adjustments", path: "/warehouse/adjustment/request" },
  },
  "/warehouse/adjustment/request": {
    steps: [
      "Pending adjustments are listed first. Check the voucher (print it if needed).",
      "Approve (tick): the stock changes. Delete removes a pending one.",
    ],
    next: { label: "Stock on Hand", path: "/warehouse/maintenance" },
    emptyHint: "No adjustments. Create one in New Adjustment.",
  },
  "/warehouse/adjustment": { title: "Stock Adjustments", purpose: "All stock adjustments.", steps: ["Open an adjustment to see its lines."] },

  // ---------------------------------------------------------------- Transfers, samples, exports
  "/delivery/depot": {
    steps: ["Create a transfer with the products and batches to send.", "A manager approves it; the receiving depot records it in Receive from Another Depot."],
    emptyHint: "No transfers yet. Use New transfer.",
  },
  "/delivery/depot/new": { title: "New Depot Transfer", purpose: "Send stock to another depot.", steps: ["Choose the destination depot.", "Add products, batches and quantities, then save for approval."] },
  "/delivery/depot/:id": { title: "Depot Transfer", purpose: "One transfer between depots.", steps: ["Approve to send the stock; the other depot receives it."] },
  "/delivery/sample-gift": {
    steps: [
      "Create a draft with the recipient and products, then Submit it.",
      "Another manager or an administrator approves it: the stock leaves the depot (earliest expiry first).",
      "Mark it Delivered when the recipient has it. Print it from the list or the document.",
    ],
    emptyHint: "No samples or gifts yet. Create one with New Sample Gift.",
  },
  "/delivery/sample-gift/new": { title: "New Sample / Gift", purpose: "A free sample or gift for a doctor or partner.", steps: ["Fill in the recipient and add the products.", "Save the draft, then open it and Submit."] },
  "/delivery/sample-gift/:id/edit": { title: "Edit Sample / Gift", purpose: "Change a draft before it is submitted.", steps: ["Correct the details and save."] },
  "/delivery/sample-gift/:id/preview": { title: "Print Sample / Gift", purpose: "The printable document.", steps: ["Use Print."] },
  "/delivery/sample-gift/:id": { title: "Sample / Gift", purpose: "One sample or gift document and its status.", steps: ["Draft → Submit → Approve (stock leaves) → Mark delivered. Reject or Cancel need a reason."] },
  "/delivery/export": {
    steps: [
      "Create a draft with the shipment details and products, then Submit it.",
      "Approval takes the stock out of the depot (a chosen batch, or earliest expiry first).",
    ],
    emptyHint: "No exports yet. Create one with New Export.",
  },
  "/delivery/export/new": { title: "New Export", purpose: "An export shipment.", steps: ["Fill in the shipment details and products.", "Save the draft, then open it and Submit."] },
  "/delivery/export/:id/edit": { title: "Edit Export", purpose: "Change a draft before it is submitted.", steps: ["Correct the details and save."] },
  "/delivery/export/:id/preview": { title: "Print Export", purpose: "The printable document.", steps: ["Use Print."] },
  "/delivery/export/:id": { title: "Export", purpose: "One export document and its status.", steps: ["Draft → Submit → Approve (stock leaves) → Mark delivered. Reject or Cancel need a reason."] },

  // ---------------------------------------------------------------- Transport
  "/transport/vehicles": { steps: ["Add each delivery van with its depot and capacity."], next: { label: "Drivers", path: "/transport/drivers" }, emptyHint: "No vehicles yet. Add one with Add Vehicle." },
  "/transport/drivers": { steps: ["Add each driver with licence number and expiry."], emptyHint: "No drivers yet. Add one with Add Driver." },
  "/transport/trips": { steps: ["Trips are made from loadings (Backfill from Orders) or assigned here by hand.", "Each trip shows the vehicle, driver, route and cost."], next: { label: "Expenses", path: "/transport/expenses" }, emptyHint: "No trips yet. Trips are made when memos are assigned to a delivery person and vehicle." },
  "/transport/expenses": { steps: ["Record fuel and other costs per trip."] },
  "/transport/reports": { steps: ["Choose a period to see transport costs and use."] },
  "/transport/tracking": { steps: ["The map shows each delivery person's last position and the shops visited today.", "Pick a person to see their route for a day."] },
  "/transport/targets": { steps: ["Set each delivery person's monthly targets.", "Actual deliveries and collections fill in automatically."] },

  // ---------------------------------------------------------------- Billing
  "/billing/deposits": {
    steps: [
      "A delivery person deposits all the cash they collected (bank, bKash, Nagad or Rocket).",
      "Check the slip and transaction number, then approve or reject.",
      "Cash not deposited is handed in at the depot: Receive Remaining Cash.",
    ],
    next: { label: "Reconciliation", path: "/distribution/reconciliation" },
    emptyHint: "No deposits yet. They appear when a delivery person deposits collected cash.",
  },
  "/billing/reports": { steps: ["Choose a period and filter by person or method."] },
  "/billing/receivables": {
    steps: [
      "What each customer owes: unpaid memos, overdue days and credit notes.",
      "Open a customer to see the memos; collect the money when it is paid.",
    ],
  },
  "/distribution/reconciliation": {
    steps: [
      "Create a reconciliation for a loading: delivered value is compared with cash and credit.",
      "Billing verifies it; finance or a manager approves it.",
    ],
    emptyHint: "No reconciliations yet. Create one from a loading number.",
  },

  // ---------------------------------------------------------------- Reports & audit
  "/platform/reports": { steps: ["Pick a report, set the filters, then view or export it to Excel."] },
  "/platform/audit-logs": { steps: ["Filter by user, action or date to see who did what."] },

  // ---------------------------------------------------------------- Master data
  "/settings/company": { steps: ["Keep the company name and address correct: they print on memos."], emptyHint: "No companies yet. Add one with Add New." },
  "/settings/depot": { steps: ["Add each depot with a code (e.g. DEPOT-0001). Imports and reports use the code."], next: { label: "Data Import", path: "/settings/data-import" }, emptyHint: "No depots yet. Add one with Add New." },
  "/settings/employees": { steps: ["Add a user with role, depot and phone. Delivery persons log in to the app with their phone.", "Set or reset a password; block a user who leaves."], emptyHint: "No employees yet. Add one with New Employee." },
  "/settings/customers": { steps: ["Add chemists and other customers with their route, credit limit and payment days."], emptyHint: "No customers yet. Add one with Add New, or load many at once in Data Import." },
  "/settings/products": { steps: ["The product catalogue. Only head office (administrators) can add or change products."], emptyHint: "No products yet. Add one with New Product, or load the catalogue in Data Import." },
  "/settings/price-setup": { steps: ["Prices per product. Only head office can change them."], emptyHint: "No prices yet. Add one with Add Price Setup." },
  "/settings/uom": { steps: ["Units of measure. Only head office can change them."], emptyHint: "No units yet. Add one with Add UOM." },
  "/settings/primary-packaging": { steps: ["Packaging types. Only head office can change them."], emptyHint: "No packaging types yet. Add one with Add Packaging." },
  "/settings/vendors": { steps: ["Suppliers. Only head office can change them."], emptyHint: "No vendors yet. Add one with Add New." },
  "/settings/shipping-points": { steps: ["Add the places goods are dispatched from or to."], emptyHint: "No routes yet. Add one with Add New." },
  "/settings/route-shipping-points": { steps: ["Link each route to the shipping points it covers."], emptyHint: "No links yet. Add one with Add Mapping." },
  "/settings/chemist-shop": { steps: ["Chemist shop records. The delivery app can also add shops."], emptyHint: "No chemist shops yet. Add one with Add New." },
  "/settings/doctor": { steps: ["Doctors who receive samples and gifts."], emptyHint: "No doctors yet. Add one with Add New." },
  "/settings/role-master": { steps: ["The field-force hierarchy (e.g. NSH, RSM, AM, MPO)."], emptyHint: "No roles yet. Add one with Add Role." },
  "/settings/data-import": {
    steps: [
      "Choose what to load, download the template (or use the go-live workbook) and fill it in.",
      "Preview shows every problem row by row; nothing is saved yet.",
      "Commit loads the whole file. Load in order: products, customers, routes, route stops, users, opening stock.",
    ],
  },
  "/profile": { title: "My Profile", purpose: "Your name, photo and password.", steps: ["Change your details or password and save."] },
};

function matches(pattern: string, path: string): boolean {
  const a = pattern.split("/").filter(Boolean);
  const b = path.split("/").filter(Boolean);
  return a.length === b.length && a.every((part, i) => part.startsWith(":") || part === b[i]);
}

/** Guide for a location: exact path first, then a pattern with ":id" segments. */
export function guideFor(pathname: string): PageGuideEntry | undefined {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (PAGE_GUIDES[path]) return PAGE_GUIDES[path];
  const key = Object.keys(PAGE_GUIDES).find((pattern) => pattern.includes(":") && matches(pattern, path));
  return key ? PAGE_GUIDES[key] : undefined;
}

/** What to do when a list on this screen is empty: the registry hint without its "No … yet." opening. */
export function emptyTipFor(pathname: string): string | undefined {
  const hint = guideFor(pathname)?.emptyHint;
  if (!hint) return undefined;
  const cut = hint.search(/\.\s/);
  return cut > 0 && /^(no|nothing)\b/i.test(hint) ? hint.slice(cut + 2) : hint;
}
