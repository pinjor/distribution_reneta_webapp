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
  { title: "Dashboard", icon: Home, path: "/" },
  { title: "Distribution Cockpit", icon: MapPinned, path: "/distribution/cockpit" },
  {
    title: "Inventory Management",
    icon: Package,
    subItems: [
      { title: "Stock Management", icon: Wrench, path: "/warehouse/maintenance", description: "Manage inventory and stock levels", permission: "inventory.read" },
      {
        title: "Stock Adjustment",
        icon: AlertCircle,
        subItems: [
          { title: "New Adjustment", icon: PlusCircle, path: "/warehouse/adjustment/new", description: "Create stock adjustments", permission: "inventory.write" },
          { title: "Adjustment Request", icon: List, path: "/warehouse/adjustment/request", description: "View adjustment requests", permission: "inventory.read" },
        ],
      },
    ],
  },
  {
    title: "Stock Receive",
    icon: Package2,
    subItems: [
      { title: "Receive from Factory", icon: PlusCircle, path: "/receive/factory", description: "Record factory incoming stock", permission: "inventory.read" },
      { title: "Receive from Depot", icon: PackagePlus, path: "/receive/depot", description: "Receive transfers from other depots", permission: "inventory.read" },
      { title: "Stock Return Receive", icon: PackageMinus, path: "/receive/return", description: "Process returned stock receipts", permission: "inventory.read" },
      { title: "Delivery Returns", icon: Undo2, path: "/receive/delivery-returns", description: "Count undelivered goods back into stock", permission: "inventory.read" },
      { title: "Opening Stock", icon: PackagePlus, path: "/receive/opening-stock", description: "Create and track initial stock requests", permission: "inventory.read" },
      { title: "All Receipts", icon: ClipboardList, path: "/receive/list", description: "Browse all receipt records", permission: "inventory.read" },
    ],
  },
  {
    title: "Order Management",
    icon: ClipboardList,
    subItems: [
      { title: "Sales Order", icon: PlusCircle, path: "/orders/new", description: "Create new sales orders", permission: "orders.write" },
      { title: "Delivery Order", icon: List, path: "/orders", description: "View and manage order deliveries", permission: "orders.read" },
      { title: "Route Wise Memo List", icon: MapPinned, path: "/orders/route-wise", description: "Route-wise order overview and memo management", permission: "orders.read" },
      { title: "Assigned Order List", icon: TruckIcon, path: "/orders/assigned", description: "View and approve assigned orders", permission: "orders.read" },
      { title: "Remaining Cash and Collection", icon: Coins, path: "/orders/remaining-cash-list", description: "Manage remaining cash deposits and collections", permission: "billing.read" },
      { title: "Approval for Collection", icon: CheckCircle2, path: "/orders/collection-approval", description: "Approve mobile app collection requests", permission: "billing.approve" },
      { title: "Order Lifecycle Tracker", icon: PackageSearch, path: "/orders/tracking", description: "Track an order through each pipeline stage", permission: "orders.read" },
      { title: "MIS Report", icon: FileBarChart, path: "/orders/mis-report", description: "View comprehensive memo lifecycle reports", permission: "reports.read" },
    ],
  },
  {
    title: "Others Delivery",
    icon: Truck,
    subItems: [
      { title: "Depot Transfer", icon: Warehouse, path: "/delivery/depot", description: "Transfer stock between depots", permission: "inventory.read" },
      { title: "Sample Gift Delivery", icon: Gift, path: "/delivery/sample-gift", description: "Manage sample and gift deliveries" },
      { title: "Export", icon: Globe, path: "/delivery/export", description: "Manage export deliveries" },
    ],
  },
  {
    title: "Transport Management",
    icon: Fuel,
    subItems: [
      { title: "Vehicles", icon: Car, path: "/transport/vehicles", description: "Manage fleet vehicles", permission: "orders.assign" },
      { title: "Drivers", icon: Users, path: "/transport/drivers", description: "Manage driver profiles", permission: "orders.assign" },
      { title: "Trip Assignment", icon: Route, path: "/transport/trips", description: "Assign trips and routes", permission: "orders.assign" },
      { title: "Expenses", icon: FileText, path: "/transport/expenses", description: "Track transport expenses", permission: "orders.assign" },
      { title: "Reports & Analytics", icon: TrendingUp, path: "/transport/reports", description: "Transport performance reports", permission: "orders.assign" },
      { title: "Delivery Tracking", icon: MapPinned, path: "/transport/tracking", description: "Where delivery persons are and the shops they visited", permission: "transport.read" },
      { title: "Delivery Targets", icon: Target, path: "/transport/targets", description: "Monthly targets per delivery person against actuals", permission: "performance.write" },
    ],
  },
  {
    title: "Billing",
    icon: Coins,
    subItems: [
      { title: "Collection Deposits", icon: FileText, path: "/billing/deposits", description: "Manage collection deposits", permission: "billing.read" },
      { title: "Receive Remaining Cash", icon: Coins, path: "/billing/deposits/remaining-cash", description: "Document remaining cash from employees", permission: "billing.approve" },
      { title: "Collection Reports", icon: BarChart3, path: "/billing/reports", description: "View collection reports and analytics", permission: "billing.read" },
      { title: "Receivables", icon: Coins, path: "/billing/receivables", description: "What customers owe, overdue memos and credit notes", permission: "billing.read" },
      { title: "Reconciliation", icon: GitCompare, path: "/distribution/reconciliation", description: "Reconcile collections and deposits", permission: "reconciliation.read" },
    ],
  },
  {
    title: "Platform",
    icon: Shield,
    subItems: [
      { title: "Audit Logs", icon: FileText, path: "/platform/audit-logs", description: "Review system audit trail", permission: "audit.read" },
      { title: "Report Center", icon: BarChart3, path: "/platform/reports", description: "Run and export platform reports", permission: "reports.read" },
    ],
  },
  {
    title: "Master Data",
    icon: Settings,
    subItems: [
      { title: "Company", icon: Building2, path: "/settings/company", description: "Company master settings" },
      { title: "Depot", icon: Warehouse, path: "/settings/depot", description: "Depot locations and capacity" },
      { title: "Employees", icon: UserSquare2, path: "/settings/employees", description: "Employee records and roles", permission: "admin.users" },
      { title: "Customers", icon: UserCheck, path: "/settings/customers", description: "Customer master data" },
      { title: "Vendors", icon: Users, path: "/settings/vendors", description: "Vendor and supplier records" },
      { title: "Products", icon: Package, path: "/settings/products", description: "Product catalog management" },
      { title: "Shipping Points", icon: MapPinned, path: "/settings/shipping-points", description: "Shipping point configuration" },
      { title: "Route Shipping Points", icon: Route, path: "/settings/route-shipping-points", description: "Route-to-shipping point mapping" },
      { title: "UOM", icon: Ruler, path: "/settings/uom", description: "Units of measure setup" },
      { title: "Primary Packaging", icon: Package2, path: "/settings/primary-packaging", description: "Packaging type definitions" },
      { title: "Price Setup", icon: Tag, path: "/settings/price-setup", description: "Product pricing configuration" },
      { title: "Role Master", icon: Users, path: "/settings/role-master", description: "Roles and permissions", permission: "admin.roles" },
      { title: "Chemist Shop", icon: Store, path: "/settings/chemist-shop", description: "Chemist shop master data" },
      { title: "Doctor", icon: Stethoscope, path: "/settings/doctor", description: "Doctor master records" },
      { title: "Data Import", icon: FileText, path: "/settings/data-import", description: "Load products, customers, routes, users and opening stock from Excel/CSV", permission: "masters.write" },
      // Vehicles and Drivers live under Transport (/transport/vehicles, /transport/drivers); duplicates hidden.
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
        icon: entry.icon,
        path: entry.path,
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
