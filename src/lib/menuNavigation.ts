import type { LucideIcon } from "lucide-react";
import {
  Home,
  Package,
  Truck,
  Settings,
  PackagePlus,
  PackageMinus,
  Wrench,
  AlertCircle,
  PlusCircle,
  List,
  Car,
  Users,
  GitCompare,
  Building2,
  Warehouse,
  UserSquare2,
  UserCheck,
  Package2,
  MapPinned,
  ClipboardList,
  TruckIcon,
  Ruler,
  Tag,
  Gift,
  Globe,
  CheckCircle2,
  Coins,
  FileText,
  BarChart3,
  FileBarChart,
  Stethoscope,
  Store,
  Fuel,
  Route,
  Shield,
  PackageSearch,
  TrendingUp,
  Target,
  Undo2,
} from "lucide-react";

export interface MenuNavItem {
  title: string;
  description?: string;
  icon: LucideIcon;
  path: string;
  permission?: string;
}

export interface MenuNavSection {
  title: string;
  items: MenuNavItem[];
}

/** Sidebar + cockpit navigation — single source of truth for all menus */
/** One sidebar entry: a page link (path) or a group (subItems). permission: hidden unless the user has it. */
export interface SidebarItem {
  title: string;
  icon: LucideIcon;
  path?: string;
  description?: string;
  permission?: string;
  subItems?: readonly SidebarItem[];
}

export const SIDEBAR_MENU: readonly SidebarItem[] = [
  { title: "Dashboard", icon: Home, path: "/", description: "Your tasks for today and the depot's key numbers" },
  { title: "Distribution Cockpit", icon: MapPinned, path: "/distribution/cockpit", description: "Every screen you can use, grouped by area" },
  {
    title: "Orders",
    icon: ClipboardList,
    subItems: [
      { title: "1. Create Order", icon: PlusCircle, path: "/orders/new", description: "Enter a customer's order: products, quantities and delivery date", permission: "orders.write" },
      { title: "2. Review & Validate", icon: List, path: "/orders", description: "Check new orders; validation reserves stock and gives each order a memo number", permission: "orders.read" },
      { title: "3. Print Memos & Assign", icon: MapPinned, path: "/orders/route-wise", description: "Print memos and packing lists per route, then assign a delivery person and vehicle", permission: "orders.print" },
      { title: "4. Approve Deliveries", icon: Truck, path: "/orders/assigned", description: "See what each delivery person delivered and approve it; stock leaves the depot here", permission: "orders.read" },
      { title: "5. Approve Collections", icon: CheckCircle2, path: "/orders/collection-approval", description: "Confirm the cash and credit the delivery app recorded for each memo", permission: "billing.approve" },
      { title: "6. Cash Still Due", icon: Coins, path: "/orders/remaining-cash-list", description: "Memos with money still to collect, and cash to collect from delivery persons", permission: "billing.read" },
      { title: "Order Tracker", icon: PackageSearch, path: "/orders/tracking", description: "Follow one order through every step, from entry to reconciliation", permission: "orders.read" },
      { title: "MIS Report", icon: FileBarChart, path: "/orders/mis-report", description: "Memo-by-memo report of delivery and collection", permission: "reports.read" },
    ],
  },
  {
    title: "Stock In",
    icon: Package2,
    subItems: [
      { title: "Receive from Factory", icon: PlusCircle, path: "/receive/factory", description: "Record stock arriving from the factory, batch by batch", permission: "inventory.read" },
      { title: "Receive from Another Depot", icon: PackagePlus, path: "/receive/depot", description: "Receive stock transferred from another depot", permission: "inventory.read" },
      { title: "Customer Returns", icon: PackageMinus, path: "/receive/return", description: "Take back goods a customer returns after delivery (needs the memo number)", permission: "inventory.read" },
      { title: "Undelivered Returns", icon: Undo2, path: "/receive/delivery-returns", description: "Count goods the van brought back undelivered and put them back in stock", permission: "inventory.read" },
      { title: "Opening Stock", icon: PackagePlus, path: "/receive/opening-stock", description: "Enter the first stock count of a depot for approval", permission: "inventory.read" },
      { title: "All Receipts", icon: ClipboardList, path: "/receive/list", description: "Every receipt: approve saved ones and print receipt reports", permission: "inventory.read" },
    ],
  },
  {
    title: "Stock",
    icon: Package,
    subItems: [
      { title: "Stock on Hand", icon: Wrench, path: "/warehouse/maintenance", description: "Stock by product and batch, with expiry dates; record a cycle count", permission: "inventory.read" },
      { title: "New Adjustment", icon: PlusCircle, path: "/warehouse/adjustment/new", description: "Correct stock for damage, expiry, loss or a count difference", permission: "inventory.write" },
      { title: "Approve Adjustments", icon: List, path: "/warehouse/adjustment/request", description: "Approve or delete pending stock adjustments", permission: "inventory.read" },
    ],
  },
  {
    title: "Transfers, Samples & Exports",
    icon: Truck,
    subItems: [
      { title: "Depot Transfer", icon: Warehouse, path: "/delivery/depot", description: "Send stock to another depot", permission: "inventory.read" },
      { title: "Samples & Gifts", icon: Gift, path: "/delivery/sample-gift", description: "Give free samples or gifts to doctors and partners; stock leaves on approval", permission: "inventory.read" },
      { title: "Exports", icon: Globe, path: "/delivery/export", description: "Ship stock for export; stock leaves on approval", permission: "inventory.read" },
    ],
  },
  {
    title: "Transport",
    icon: Fuel,
    subItems: [
      { title: "Vehicles", icon: Car, path: "/transport/vehicles", description: "Delivery vans and their depots", permission: "orders.assign" },
      { title: "Drivers", icon: Users, path: "/transport/drivers", description: "Drivers and their licences", permission: "orders.assign" },
      { title: "Trip Assignment", icon: Route, path: "/transport/trips", description: "Trips made by each vehicle, from the loadings", permission: "orders.assign" },
      { title: "Expenses", icon: FileText, path: "/transport/expenses", description: "Fuel and other trip expenses", permission: "orders.assign" },
      { title: "Reports & Analytics", icon: TrendingUp, path: "/transport/reports", description: "Transport cost and use reports", permission: "orders.assign" },
      { title: "Delivery Tracking", icon: MapPinned, path: "/transport/tracking", description: "Where delivery persons are and the shops they visited", permission: "transport.read" },
      { title: "Delivery Targets", icon: Target, path: "/transport/targets", description: "Monthly targets per delivery person against actuals", permission: "performance.write" },
    ],
  },
  {
    title: "Billing",
    icon: Coins,
    subItems: [
      { title: "Collection Deposits", icon: FileText, path: "/billing/deposits", description: "Deposits of collected cash (bank, bKash, Nagad, Rocket): check and approve", permission: "billing.read" },
      { title: "Receive Remaining Cash", icon: Coins, path: "/billing/deposits/remaining-cash", description: "Record cash a delivery person hands in at the depot", permission: "billing.approve" },
      { title: "Receivables", icon: Coins, path: "/billing/receivables", description: "What each customer still owes, overdue memos and credit notes", permission: "billing.read" },
      { title: "Collection Reports", icon: BarChart3, path: "/billing/reports", description: "Collections by person, day and method", permission: "billing.read" },
      { title: "Reconciliation", icon: GitCompare, path: "/distribution/reconciliation", description: "Check that each loading's delivered value equals cash plus credit", permission: "reconciliation.read" },
    ],
  },
  {
    title: "Reports & Audit",
    icon: Shield,
    subItems: [
      { title: "Report Center", icon: FileBarChart, path: "/platform/reports", description: "Run and export the standard reports", permission: "reports.read" },
      { title: "Audit Logs", icon: Shield, path: "/platform/audit-logs", description: "Who did what and when", permission: "audit.read" },
    ],
  },
  {
    title: "Master Data",
    icon: Settings,
    subItems: [
      { title: "Company", icon: Building2, path: "/settings/company", description: "Company details shown on memos and reports", permission: "masters.write" },
      { title: "Depot", icon: Warehouse, path: "/settings/depot", description: "Depots: each has a code that imports and reports use", permission: "masters.write" },
      { title: "Employees", icon: UserSquare2, path: "/settings/employees", description: "User accounts: role, depot, phone and password", permission: "admin.users" },
      { title: "Customers", icon: UserCheck, path: "/settings/customers", description: "Chemists and other customers, with credit terms", permission: "masters.write" },
      { title: "Products", icon: Package, path: "/settings/products", description: "Product catalogue (head office edits)", permission: "masters.write" },
      { title: "Price Setup", icon: Tag, path: "/settings/price-setup", description: "Product prices (head office edits)", permission: "masters.write" },
      { title: "UOM", icon: Ruler, path: "/settings/uom", description: "Units of measure (head office edits)", permission: "masters.write" },
      { title: "Primary Packaging", icon: Package2, path: "/settings/primary-packaging", description: "Packaging types (head office edits)", permission: "masters.write" },
      { title: "Vendors", icon: Users, path: "/settings/vendors", description: "Suppliers (head office edits)", permission: "masters.write" },
      { title: "Shipping Points", icon: MapPinned, path: "/settings/shipping-points", description: "Places goods are dispatched from or to", permission: "masters.write" },
      { title: "Route Shipping Points", icon: Route, path: "/settings/route-shipping-points", description: "Which shipping points each route covers", permission: "masters.write" },
      { title: "Chemist Shop", icon: Store, path: "/settings/chemist-shop", description: "Chemist shop records", permission: "masters.write" },
      { title: "Doctor", icon: Stethoscope, path: "/settings/doctor", description: "Doctors, for samples and gifts", permission: "masters.write" },
      { title: "Role Master", icon: Shield, path: "/settings/role-master", description: "Field-force role hierarchy", permission: "admin.roles" },
      { title: "Data Import", icon: FileText, path: "/settings/data-import", description: "Load products, customers, routes, users and opening stock from Excel", permission: "masters.write" },
    ],
  },
];

/**
 * Permission needed (any of the listed codes) to see a menu entry, by path prefix; the longest prefix wins.
 * Mirrors the backend RBAC table (backend/app/core/route_policies.py). Paths not listed are open to every
 * signed-in user. The backend still enforces every call; this only hides what a role cannot use.
 */
const MENU_PERMISSIONS: Record<string, string[]> = {
  "/warehouse": ["inventory.read"],
  "/receive": ["inventory.write"],
  "/orders": ["orders.read"],
  "/orders/new": ["orders.write"],
  "/orders/assigned": ["orders.assign", "delivery.approve"],
  "/orders/remaining-cash-list": ["billing.read"],
  "/orders/collection-approval": ["billing.approve"],
  "/delivery": ["inventory.read"],
  "/transport": ["transport.read"],
  "/transport/tracking": ["transport.read", "delivery.approve"],
  "/transport/targets": ["reports.read", "performance.write"],
  "/billing": ["billing.read"],
  "/billing/receivables": ["billing.read", "orders.read"],
  "/distribution/reconciliation": ["reconciliation.read"],
  "/distribution/vehicles": ["transport.read"],
  "/distribution/drivers": ["transport.read"],
  "/platform/audit-logs": ["audit.read"],
  "/platform/reports": ["reports.read"],
  "/settings": ["masters.write"],
  "/settings/employees": ["admin.users"],
  "/settings/role-master": ["admin.roles"],
  "/settings/data-import": ["masters.write", "admin.users", "inventory.approve"],
};

/** Whether a user with these permission codes may open the page at `path`. Unknown permissions (null) allow all. */
export function canAccessPath(path: string, permissions: readonly string[] | null | undefined): boolean {
  if (!permissions) return true;
  let required: string[] | undefined;
  let bestLength = -1;
  for (const [prefix, codes] of Object.entries(MENU_PERMISSIONS)) {
    if ((path === prefix || path.startsWith(`${prefix}/`)) && prefix.length > bestLength) {
      required = codes;
      bestLength = prefix.length;
    }
  }
  return !required || required.some((code) => permissions.includes(code));
}

/** A sidebar entry: a page link (`path`) or a group (`subItems`). */
export interface MenuEntry {
  title: string;
  icon: LucideIcon;
  path?: string;
  description?: string;
  subItems?: readonly MenuEntry[];
}

/** SIDEBAR_MENU without the entries the user cannot open; sections left empty are dropped. */
export function filterMenuByPermissions(
  items: readonly MenuEntry[],
  permissions: readonly string[] | null | undefined,
): MenuEntry[] {
  const result: MenuEntry[] = [];
  for (const item of items) {
    if (item.subItems) {
      const children = filterMenuByPermissions(item.subItems, permissions);
      if (children.length > 0) result.push({ ...item, subItems: children });
    } else if (!item.path || canAccessPath(item.path, permissions)) {
      result.push(item);
    }
  }
  return result;
}

function flattenSubItems(subItems: readonly any[]): MenuNavItem[] {
  const result: MenuNavItem[] = [];
  for (const item of subItems) {
    if (item.subItems) {
      result.push(...flattenSubItems(item.subItems));
    } else if (item.path) {
        result.push({
        title: item.title,
        description: item.description ?? `Open ${item.title}`,
        icon: item.icon,
        path: item.path,
        permission: item.permission,
      });
    }
  }
  return result;
}

function allowsItem(item: { permission?: string }, permissions: readonly string[] | null): boolean {
  if (!item.permission) return true;
  if (!permissions) return false;
  return permissions.includes(item.permission);
}

/** Drop entries whose permission is missing. Parents with no visible children are dropped. */
export function filterSidebarMenu<T extends { title: string }>(
  items: readonly T[],
  permissions: readonly string[] | null,
): T[] {
  const visible: T[] = [];
  for (const item of items) {
    const entry = item as T & { permission?: string; subItems?: readonly T[] };
    if (entry.subItems) {
      const subItems = filterSidebarMenu(entry.subItems, permissions);
      if (subItems.length > 0) {
        visible.push({ ...item, subItems });
      }
    } else if (allowsItem(entry, permissions)) {
      visible.push(item);
    }
  }
  return visible;
}

/** All navigable sections for Distribution Cockpit card grid */
export function getCockpitSections(permissions: readonly string[] | null = null): MenuNavSection[] {
  return filterSidebarMenu(SIDEBAR_MENU, permissions)
    .filter((item) => "subItems" in item && item.subItems)
    .map((section) => ({
      title: section.title,
      items: flattenSubItems(section.subItems),
    }));
}

export interface PageTitleMeta {
  title: string;
  description?: string;
}

/** Flatten SIDEBAR_MENU leaf routes (exact existing menu titles). */
export function getNavigableMenuItems(): MenuNavItem[] {
  const items: MenuNavItem[] = [];
  for (const entry of SIDEBAR_MENU) {
    if ("path" in entry && entry.path) {
      items.push({
        title: entry.title,
        description: entry.description,
        icon: entry.icon,
        path: entry.path,
        permission: entry.permission,
      });
    }
    if ("subItems" in entry && entry.subItems) {
      items.push(...flattenSubItems(entry.subItems));
    }
  }
  return items;
}

/**
 * Routes that exist in the app but are not leaf entries in SIDEBAR_MENU.
 * Titles mirror existing PageHeader / document.title wording where available.
 */
const EXTRA_ROUTE_TITLES: (PageTitleMeta & { path: string })[] = [
  { path: "/profile", title: "My Profile" },
  { path: "/masters", title: "Master Data" },
  { path: "/warehouse/issuance", title: "Stock Issuance" },
  { path: "/warehouse/issuance/loading", title: "Vehicle Loading" },
  { path: "/warehouse/adjustment", title: "Stock Adjustment" },
  { path: "/orders/distribution-cockpit", title: "Distribution Cockpit" },
  { path: "/orders/delivery", title: "Delivery Orders" },
  { path: "/orders/picking", title: "Packing Board" },
  { path: "/orders/picking/report", title: "Packing Report" },
  { path: "/orders/loading-request", title: "Loading Requests" },
  { path: "/orders/loading-request/new", title: "New Loading Request" },
  { path: "/orders/loading-list", title: "Vehicle Loading" },
  { path: "/distribution/routes", title: "Route Planning" },
  { path: "/delivery/depot/new", title: "New Depot Transfer" },
  { path: "/delivery/sample-gift/new", title: "New Sample Gift Delivery" },
  { path: "/delivery/export/new", title: "New Export Delivery" },
  { path: "/receive/report", title: "Receipt Report" },
];

function normalizePathname(pathname: string): string {
  if (!pathname) return "/";
  const bare = pathname.split("?")[0].split("#")[0];
  if (bare.length > 1 && bare.endsWith("/")) return bare.slice(0, -1);
  return bare || "/";
}

function matchLongestPrefix(
  pathname: string,
  candidates: Array<{ path: string; title: string; description?: string }>,
): PageTitleMeta | null {
  let best: { path: string; title: string; description?: string } | null = null;
  for (const candidate of candidates) {
    if (pathname === candidate.path) {
      return { title: candidate.title, description: candidate.description };
    }
    if (pathname.startsWith(`${candidate.path}/`)) {
      if (!best || candidate.path.length > best.path.length) {
        best = candidate;
      }
    }
  }
  return best ? { title: best.title, description: best.description } : null;
}

/**
 * Resolve the navbar page title from the current location.
 * Prefers exact SIDEBAR_MENU labels; uses longest-prefix among menu + extras for detail routes.
 */
export function resolvePageTitle(pathname: string): PageTitleMeta {
  const path = normalizePathname(pathname);
  const candidates = [
    ...getNavigableMenuItems().map((item) => ({
      path: item.path,
      title: item.title,
      description: item.description,
    })),
    ...EXTRA_ROUTE_TITLES,
  ];

  const exact = candidates.find((item) => item.path === path);
  if (exact) {
    return { title: exact.title, description: exact.description };
  }

  const prefix = matchLongestPrefix(path, candidates);
  if (prefix) return prefix;

  return { title: "RENATA DMS" };
}

/** Icon of the menu entry that best matches the location (exact path, else longest prefix). */
export function resolvePageIcon(pathname: string): LucideIcon | undefined {
  const path = normalizePathname(pathname);
  let best: MenuNavItem | undefined;
  for (const item of getNavigableMenuItems()) {
    if (item.path === path) return item.icon;
    if (path.startsWith(`${item.path}/`) && (!best || item.path.length > best.path.length)) best = item;
  }
  return best?.icon;
}

/** The menu entry for an exact path (after normalising), if any. */
export function menuItemForPath(pathname: string): MenuNavItem | undefined {
  const path = normalizePathname(pathname);
  return getNavigableMenuItems().find((item) => item.path === path);
}

/** True when the user may open this menu path (no permission needed, or they have it). */
export function canAccessMenuPath(path: string, permissions: readonly string[] | null | undefined): boolean {
  const item = menuItemForPath(path);
  if (!item?.permission) return true;
  return !!permissions && permissions.includes(item.permission);
}
