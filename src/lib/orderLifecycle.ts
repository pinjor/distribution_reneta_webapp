import type { LucideIcon } from "lucide-react";
import {
  PlusCircle,
  FileCheck,
  MapPinned,
  TruckIcon,
  Truck,
  CheckCircle2,
  Coins,
  FileBarChart,
} from "lucide-react";

/** Canonical 8-step order lifecycle — matches ORDER_MANAGEMENT documentation & Dashboard */
export type OrderLifecycleKey =
  | "order_creation"
  | "validation"
  | "route_wise"
  | "assignment"
  | "delivery"
  | "collection"
  | "billing"
  | "mis_report";

export type LifecycleStepStatus = "completed" | "current" | "pending" | "blocked";

export interface OrderLifecycleStepDef {
  id: number;
  key: OrderLifecycleKey;
  title: string;
  subtitle: string;
  icon: LucideIcon;
  path: string;
  gradient: string;
  ring: string;
  glow: string;
}

export const ORDER_LIFECYCLE_STEPS: OrderLifecycleStepDef[] = [
  {
    id: 1,
    key: "order_creation",
    title: "Order created",
    subtitle: "1. Create Order",
    icon: PlusCircle,
    path: "/orders/new",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-from/30",
    glow: "shadow-brand-from/40",
  },
  {
    id: 2,
    key: "validation",
    title: "Validated",
    subtitle: "2. Review & Validate",
    icon: FileCheck,
    path: "/orders",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-to/30",
    glow: "shadow-brand-to/40",
  },
  {
    id: 3,
    key: "route_wise",
    title: "Memo printed",
    subtitle: "3. Print Memos & Assign",
    icon: MapPinned,
    path: "/orders/route-wise",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-from/30",
    glow: "shadow-brand-from/40",
  },
  {
    id: 4,
    key: "assignment",
    title: "On a loading",
    subtitle: "Delivery person and van",
    icon: TruckIcon,
    path: "/orders/assigned",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-to/30",
    glow: "shadow-brand-to/40",
  },
  {
    id: 5,
    key: "delivery",
    title: "Delivered",
    subtitle: "App, then 4. Approve Deliveries",
    icon: Truck,
    path: "/orders/assigned",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-from/30",
    glow: "shadow-brand-from/40",
  },
  {
    id: 6,
    key: "collection",
    title: "Cash collected",
    subtitle: "5. Approve Collections / 6. Cash Still Due",
    icon: CheckCircle2,
    path: "/orders/collection-approval",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-deep/30",
    glow: "shadow-brand-deep/40",
  },
  {
    id: 7,
    key: "billing",
    title: "Deposited",
    subtitle: "Bank deposit approved",
    icon: Coins,
    path: "/billing/deposits",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-from/25",
    glow: "shadow-brand-from/35",
  },
  {
    id: 8,
    key: "mis_report",
    title: "Complete",
    subtitle: "Nothing left to do",
    icon: FileBarChart,
    path: "/orders/mis-report",
    gradient: "from-[#0C4CA1] to-[#08357A]",
    ring: "ring-brand-to/30",
    glow: "shadow-brand-to/40",
  },
];

export const LIFECYCLE_STEP_MAP = Object.fromEntries(
  ORDER_LIFECYCLE_STEPS.map((s) => [s.key, s]),
) as Record<OrderLifecycleKey, OrderLifecycleStepDef>;

export function getLifecycleStepLabel(key: string): string {
  return LIFECYCLE_STEP_MAP[key as OrderLifecycleKey]?.title ?? key;
}
