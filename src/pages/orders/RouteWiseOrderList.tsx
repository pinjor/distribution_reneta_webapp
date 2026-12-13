import React, { useState, useMemo, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { useToast } from "@/hooks/use-toast";
import { ToastAction } from "@/components/ui/toast";
import { api, apiEndpoints } from "@/lib/api";
import { netUnitPrice } from "@/lib/pricing";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  FileBarChart,
  FileText,
  Info,
  Loader2,
  MapPinned,
  Package,
  Printer,
  RotateCcw,
  Search,
  Truck,
  UserRound,
  X,
} from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";
import {
  FilterSelect,
  FilterStat,
  OrderPageShell,
  OrderPanel,
  fieldClass,
  panelClass,
  tableHeadClass,
} from "@/components/orders/orderMgmtUi";
import { localDateString } from "@/lib/dates";
import { formatTaka } from "@/lib/format";
import { DateQuickFilter } from "@/components/filters/DateQuickFilter";
import { ALL_DATES, dayHeading, matchesDate, type DateFilterValue } from "@/lib/dateFilter";
import { pickPeople, pickVehicles } from "@/lib/pickers";
import { CardListSkeleton } from "@/components/ui/loading-skeletons";
import { CancelOrdersDialog } from "@/components/orders/CancelOrdersDialog";
import { useAuth } from "@/contexts/AuthContext";

interface RouteWiseOrderItem {
  id: number;
  order_id: number;
  order_number?: string | null;
  memo_number?: string | null;  // 8-digit numeric memo/invoice number
  product_code: string;
  size?: string | null;
  free_goods: number;
  total_quantity: number;
  unit_price: number;
  discount_percent: number;
  total_price: number;
  customer_name: string;
  customer_code?: string | null;
  route_code?: string | null;
  route_name?: string | null;
  validated: boolean;
  printed: boolean;
  postponed: boolean;
  loaded: boolean;
  pso_name?: string | null;
  pso_code?: string | null;
  delivery_date?: string | null;
}

interface Employee {
  id: number;
  employee_id: string;
  first_name: string;
  last_name?: string | null;
  is_active?: boolean;
  is_blocked?: boolean;
  role?: string | null;
  designation?: string | null;
  depot_id?: number | null;
}

interface Vehicle {
  id: number;
  registration_number: string;
  vehicle_type?: string | null;
  model?: string | null;
  is_active?: boolean;
  status?: string | null;
  depot_id?: number | null;
}

interface RouteStats {
  total_order: number;
  validated: number;
  printed: number;
  pending_print: number;
  loaded: number;
  postponed: number;
  loaded_today?: number;
}

interface RouteWiseData {
  route_code?: string | null;
  route_name?: string | null;
  stats: RouteStats;
  items: RouteWiseOrderItem[];
}

/** Where a memo stands on this screen. */
type MemoState = "to_print" | "ready" | "reattempt";

interface OrderSummary {
  orderId: number;
  orderNumber: string;
  memoNumber: string | null;
  customerName: string;
  customerCode: string;
  psoName: string;
  psoCode: string;
  deliveryDate: string;
  routeCode: string;
  routeName: string;
  totalAmount: number;
  totalDiscount: number;
  totalQty: number;
  printed: boolean;
  postponed: boolean;
  state: MemoState;
  items: RouteWiseOrderItem[];
}

interface RouteCard {
  routeCode: string;
  routeName: string;
  totalAmount: number;
  orders: OrderSummary[];
}

/** Postponed memos already have their paper memo and only need a new loading; others must be printed first. */
const memoState = (printed: boolean, postponed: boolean): MemoState =>
  postponed ? "reattempt" : printed ? "ready" : "to_print";

const STATE_LABEL: Record<MemoState, string> = {
  to_print: "To print",
  ready: "Ready to load",
  reattempt: "Re-attempt",
};

const STATE_CHIP: Record<MemoState, string> = {
  to_print: "bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]",
  ready: "bg-[#CCFBF1] text-[#0F766E] dark:bg-[#042F2E] dark:text-[#5EEAD4]",
  reattempt: "bg-[#FEE2E2] text-[#B91C1C] dark:bg-[#450A0A] dark:text-[#FCA5A5]",
};

const STATE_HINT: Record<MemoState, string> = {
  to_print: "Validated. Print the memo before it can go on a loading.",
  ready: "Memo printed. Put it on a loading (delivery person and van).",
  reattempt: "Delivery was postponed. It keeps its printed memo; put it on a new loading.",
};

const toNumber = (value: unknown): number => {
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
};

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

const NO_PRINT_REASON = "Only the transport desk or a depot manager can print memos";
const NO_ASSIGN_REASON = "Only the transport desk or a depot manager can create loadings";
const NO_CANCEL_REASON = "Only the transport desk or a depot manager can cancel memos";

export default function RouteWiseOrderList() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { hasPermission } = useAuth();
  const canPrint = hasPermission("orders.print");
  const canAssign = hasPermission("orders.assign");
  const canCancel = hasPermission("orders.status");

  useEffect(() => {
    document.title = "Print Memos & Assign | Renata";
  }, []);

  const [selectedOrders, setSelectedOrders] = useState<number[]>([]);
  const [showCancelDialog, setShowCancelDialog] = useState(false);
  const [showAssignConfirm, setShowAssignConfirm] = useState(false);
  const [expandedOrders, setExpandedOrders] = useState<Record<number, boolean>>({});
  const [expandedRoutes, setExpandedRoutes] = useState<Record<string, boolean>>({});
  const [selectedEmployee, setSelectedEmployee] = useState<string>("");
  const [selectedVehicle, setSelectedVehicle] = useState<string>("");
  const [printing, setPrinting] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [routeFilter, setRouteFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<MemoState | "all">("all");
  const [dateFilter, setDateFilter] = useState<DateFilterValue>(ALL_DATES);

  const { data: employeesData, isLoading: employeesLoading } = useQuery({
    queryKey: ['employees'],
    queryFn: apiEndpoints.employees.getAll,
  });

  // Routes, to know the depot of the ticked memos
  const { data: routesData } = useQuery({
    queryKey: ['routes'],
    queryFn: apiEndpoints.routes.getAll,
  });

  const { data: vehiclesData, isLoading: vehiclesLoading } = useQuery({
    queryKey: ['vehicles'],
    queryFn: apiEndpoints.vehicles.getAll,
  });

  const { data: allRouteData, isLoading: ordersLoading, refetch: refetchOrders } = useQuery({
    queryKey: ['route-wise-orders-all'],
    queryFn: async () => apiEndpoints.orders.getAllRouteWise(),
  });

  const employees: Employee[] = Array.isArray(employeesData) ? employeesData : (employeesData?.data || []);
  const allVehicles: Vehicle[] = Array.isArray(vehiclesData) ? vehiclesData : (vehiclesData?.data || []);

  const routeWiseData: RouteWiseData[] = useMemo(
    () =>
      (allRouteData || []).map((data: any) => ({
        route_code: data.route_code || "",
        route_name: data.route_name || "",
        stats: data.stats,
        items: data.items || [],
      })),
    [allRouteData],
  );

  // Memos grouped by route; routes with nothing waiting are left out.
  const routeCards = useMemo(() => {
    const cards: RouteCard[] = [];
    routeWiseData.forEach((routeData) => {
      if (!routeData.route_code) return;
      const routeCode = routeData.route_code;
      const routeName = routeData.route_name || routeCode;
      const orderMap: Record<number, OrderSummary> = {};
      routeData.items.forEach((item) => {
        const order =
          orderMap[item.order_id] ||
          (orderMap[item.order_id] = {
            orderId: item.order_id,
            orderNumber: item.order_number || `order-${item.order_id}`,
            memoNumber: item.memo_number || null,
            customerName: item.customer_name || "—",
            customerCode: item.customer_code || "",
            psoName: item.pso_name || "—",
            psoCode: item.pso_code || "",
            deliveryDate: String(item.delivery_date || "").slice(0, 10),
            routeCode,
            routeName,
            totalAmount: 0,
            totalDiscount: 0,
            totalQty: 0,
            printed: Boolean(item.printed),
            postponed: Boolean(item.postponed),
            state: memoState(Boolean(item.printed), Boolean(item.postponed)),
            items: [],
          });
        order.items.push(item);
        const unitPrice = toNumber(item.unit_price);
        const discount = toNumber(item.discount_percent);
        const qty = toNumber(item.total_quantity);
        order.totalAmount += toNumber(item.total_price);
        order.totalDiscount += (unitPrice * discount) / 100 * qty;
        order.totalQty += qty;
      });
      const orders = Object.values(orderMap).sort(
        (a, b) => (a.deliveryDate || "9999").localeCompare(b.deliveryDate || "9999") || b.orderId - a.orderId,
      );
      if (orders.length === 0) return;
      cards.push({
        routeCode,
        routeName,
        totalAmount: orders.reduce((sum, o) => sum + o.totalAmount, 0),
        orders,
      });
    });
    return cards.sort((a, b) => a.routeCode.localeCompare(b.routeCode));
  }, [routeWiseData]);

  const orderGroups = useMemo(() => routeCards.flatMap((route) => route.orders), [routeCards]);

  // Ticks of memos that have left this screen (assigned, cancelled, by someone else too) are dropped.
  useEffect(() => {
    const ids = new Set(orderGroups.map((o) => o.orderId));
    setSelectedOrders((prev) => (prev.every((id) => ids.has(id)) ? prev : prev.filter((id) => ids.has(id))));
  }, [orderGroups]);

  const counts = useMemo(() => {
    const c = { all: orderGroups.length, to_print: 0, ready: 0, reattempt: 0 };
    orderGroups.forEach((o) => {
      c[o.state] += 1;
    });
    return c;
  }, [orderGroups]);
  const loadedToday = routeWiseData.reduce((sum, r) => sum + (r.stats?.loaded_today || 0), 0);

  const matchesSearch = (order: OrderSummary, term: string) =>
    [order.memoNumber, order.orderNumber, order.customerName, order.customerCode, order.psoName, order.routeCode, order.routeName]
      .some((value) => (value || "").toLowerCase().includes(term));

  // Memos matching route, status and search (the delivery-date chips count these)
  const memosBeforeDate = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return routeCards
      .filter((route) => routeFilter === "all" || route.routeCode === routeFilter)
      .flatMap((route) => route.orders)
      .filter((order) => (statusFilter === "all" || order.state === statusFilter) && (!term || matchesSearch(order, term)));
  }, [routeCards, routeFilter, statusFilter, searchTerm]);

  const filteredRouteCards = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return routeCards
      .filter((route) => routeFilter === "all" || route.routeCode === routeFilter)
      .map((route) => ({
        ...route,
        orders: route.orders.filter(
          (order) =>
            (statusFilter === "all" || order.state === statusFilter) &&
            (!term || matchesSearch(order, term)) &&
            matchesDate(order.deliveryDate, dateFilter, "upcoming"),
        ),
      }))
      .filter((route) => route.orders.length > 0);
  }, [routeCards, routeFilter, statusFilter, searchTerm, dateFilter]);

  const visibleOrderIds = useMemo(
    () => filteredRouteCards.flatMap((route) => route.orders.map((o) => o.orderId)),
    [filteredRouteCards],
  );
  const filtersActive = routeFilter !== "all" || statusFilter !== "all" || searchTerm.trim() !== "" || dateFilter.preset !== "all";
  // A few routes, or a narrowed list, open by themselves; otherwise the user opens the route they work on.
  const autoExpand = filtersActive || filteredRouteCards.length <= 2;
  const isRouteExpanded = (code: string) => expandedRoutes[code] ?? autoExpand;
  const allExpanded = filteredRouteCards.length > 0 && filteredRouteCards.every((r) => isRouteExpanded(r.routeCode));

  // What is ticked (across all routes, also those hidden by a filter)
  const selected = useMemo(
    () => orderGroups.filter((o) => selectedOrders.includes(o.orderId)),
    [orderGroups, selectedOrders],
  );
  const selToPrint = selected.filter((o) => o.state === "to_print");
  const selReady = selected.filter((o) => o.state === "ready");
  const selReattempt = selected.filter((o) => o.state === "reattempt");
  const selAmount = selected.reduce((sum, o) => sum + o.totalAmount, 0);
  const selRoutes = [...new Set(selected.map((o) => o.routeCode))];
  const hiddenTicked = selected.filter((o) => !visibleOrderIds.includes(o.orderId)).length;

  // Delivery persons and vans of the depot of the ticked memos (all depots while nothing, or memos of several depots, are ticked).
  const routeDepot = new Map<string, number | null>(
    (Array.isArray(routesData) ? routesData : routesData?.items || []).map((r: any) => [String(r.code || r.route_id), r.depot_id ?? null]),
  );
  const tickedDepots = new Set(selRoutes.map((code) => routeDepot.get(code) ?? null));
  const assignDepotId = tickedDepots.size === 1 ? [...tickedDepots][0] : null;
  const deliveryPersons = pickPeople(employees, "delivery", assignDepotId, selectedEmployee);
  const vehicles: Vehicle[] = pickVehicles(allVehicles, assignDepotId, selectedVehicle);

  // A choice that no longer fits the ticked memos' depot is cleared.
  useEffect(() => {
    if (assignDepotId == null) return;
    const person = employees.find((e) => String(e.id) === selectedEmployee);
    if (person && person.depot_id != null && person.depot_id !== assignDepotId) setSelectedEmployee("");
    const van = allVehicles.find((v) => String(v.id) === selectedVehicle);
    if (van && van.depot_id != null && van.depot_id !== assignDepotId) setSelectedVehicle("");
  }, [assignDepotId]); // eslint-disable-line react-hooks/exhaustive-deps

  const employeeLabel = (id: string) => {
    const e = employees.find((x) => String(x.id) === id);
    return e ? `${e.first_name}${e.last_name ? ` ${e.last_name}` : ""} (${e.employee_id})` : "";
  };
  const vehicleLabel = (id: string) => {
    const v = allVehicles.find((x) => String(x.id) === id);
    return v ? `${v.registration_number}${v.vehicle_type || v.model ? ` (${v.vehicle_type || v.model})` : ""}` : "";
  };

  // Print: new memos first; when every ticked memo is printed already, a fresh copy (reprint).
  const printMode: "print" | "reprint" | null = selToPrint.length > 0 ? "print" : selReady.length > 0 ? "reprint" : null;
  const printTargets = printMode === "print" ? selToPrint : printMode === "reprint" ? selReady : [];
  const printBlockReason = !canPrint
    ? NO_PRINT_REASON
    : selected.length === 0
      ? "Tick the memos to print first"
      : printMode === null
        ? "Postponed memos keep their printed memo. Put them on a new loading."
        : null;

  const assignBlockReason = !canAssign
    ? NO_ASSIGN_REASON
    : selected.length === 0
      ? "Tick the memos for one van first"
      : selToPrint.length > 0
        ? `Print the ${plural(selToPrint.length, "unprinted memo")} first`
        : tickedDepots.size > 1
          ? "The ticked memos are from different depots. One loading holds memos of one depot."
          : !selectedEmployee
            ? "Choose the delivery person"
            : !selectedVehicle
              ? "Choose the van"
              : null;

  const cancelBlockReason = !canCancel ? NO_CANCEL_REASON : selected.length === 0 ? "Tick the memos to cancel first" : null;

  const busy = printing || assigning || ordersLoading;

  const setTicked = (ids: number[], checked: boolean) => {
    setSelectedOrders((prev) => (checked ? [...new Set([...prev, ...ids])] : prev.filter((id) => !ids.includes(id))));
  };

  const toggleOrderExpand = (orderId: number) => {
    setExpandedOrders((prev) => ({ ...prev, [orderId]: !prev[orderId] }));
  };

  const setAllExpanded = (open: boolean) => {
    setExpandedRoutes(Object.fromEntries(filteredRouteCards.map((r) => [r.routeCode, open])));
  };

  const clearFilters = () => {
    setSearchTerm("");
    setRouteFilter("all");
    setStatusFilter("all");
    setDateFilter(ALL_DATES);
  };

  const handlePrint = async () => {
    if (printBlockReason || printTargets.length === 0) return;
    const reprint = printMode === "reprint";
    const byRoute: Record<string, number[]> = {};
    printTargets.forEach((order) => {
      (byRoute[order.routeCode] ||= []).push(order.orderId);
    });
    setPrinting(true);
    let done = 0;
    const failed: string[] = [];
    try {
      for (const [routeCode, orderIds] of Object.entries(byRoute)) {
        try {
          await api.download(
            `/orders/route-wise/print`,
            `${reprint ? "Reprint" : "Packing_Report"}_${routeCode}_${localDateString()}.pdf`,
            { method: 'POST', body: { order_ids: orderIds, route_code: routeCode, reprint } },
          );
          done += orderIds.length;
        } catch (error: any) {
          failed.push(`${routeCode}: ${error?.message || "failed"}`);
        }
      }
      const skipped = selected.length - printTargets.length;
      if (done > 0) {
        toast({
          title: reprint ? `Reprinted ${plural(done, "memo")}` : `Printed ${plural(done, "memo")}`,
          description: [
            "The PDF (packing list and memos) is downloaded.",
            !reprint && skipped > 0 ? `${plural(skipped, "ticked memo")} already had a printed memo.` : "",
            reprint ? "" : "Next: choose the delivery person and the van, then Create loading.",
          ].filter(Boolean).join(" "),
        });
      }
      if (failed.length > 0) {
        toast({ title: "Some memos were not printed", description: failed.join("; "), variant: "destructive" });
      }
      // The ticks stay, so the printed memos can go straight on a loading.
      await refetchOrders();
    } finally {
      setPrinting(false);
    }
  };

  const handleAssign = async () => {
    if (assignBlockReason) return;
    const orders = selected;
    const routeCodes = [...new Set(orders.map((o) => o.routeCode))];
    try {
      setAssigning(true);
      const result: any = await apiEndpoints.orders.assignRouteWise({
        order_ids: orders.map((o) => o.orderId),
        employee_id: Number(selectedEmployee),
        vehicle_id: Number(selectedVehicle),
        route_code: routeCodes[0] || "",
        route_codes: routeCodes,
      });
      const loading = result?.loading_number || result?.data?.loading_number;
      toast({
        title: loading ? `Loading ${loading} created` : "Loading created",
        description: `${plural(orders.length, "memo")} · ${formatTaka(selAmount)} for ${employeeLabel(selectedEmployee)}, ${vehicleLabel(selectedVehicle)}. The delivery person sees them in the app. When the van is back, approve the delivery in Approve Deliveries.`,
        action: (
          <ToastAction altText="Open Approve Deliveries" onClick={() => navigate("/orders/assigned")}>
            Open
          </ToastAction>
        ),
      });
      queryClient.invalidateQueries({ queryKey: ['route-wise-orders'] });
      queryClient.invalidateQueries({ queryKey: ['assigned-orders'] });
      await refetchOrders();
      setSelectedOrders([]);
      setSelectedEmployee("");
      setSelectedVehicle("");
    } catch (error: any) {
      toast({
        title: "Loading not created",
        description: error?.message || "Please try again.",
        variant: "destructive",
      });
    } finally {
      setAssigning(false);
      setShowAssignConfirm(false);
    }
  };

  const nextStepText = (() => {
    if (ordersLoading) return "";
    if (selected.length === 0) {
      return "Tick the memos for one van. Print the new ones, then choose the delivery person and the van and create the loading.";
    }
    if (canPrint && selToPrint.length > 0) {
      return selToPrint.length === 1 ? "1 ticked memo is not printed yet. Print it first." : `${selToPrint.length} ticked memos are not printed yet. Print them first.`;
    }
    if (assignBlockReason) return `${assignBlockReason}.`.replace(/\.\.$/, ".");
    return `Ready: ${plural(selected.length, "memo")} (${formatTaka(selAmount)}) will go on one loading for ${employeeLabel(selectedEmployee)}, ${vehicleLabel(selectedVehicle)}.`;
  })();

  const disabledWithReason = (reason: string | null, button: React.ReactNode) =>
    reason ? (
      <span title={reason} className="inline-flex">
        {button}
      </span>
    ) : (
      button
    );

  const viewOnly = !canPrint && !canAssign;

  return (
    <OrderPageShell>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
        <FilterStat
          title="All waiting"
          value={counts.all}
          icon={Package}
          onClick={() => setStatusFilter("all")}
          active={statusFilter === "all"}
        />
        <FilterStat
          title="To print"
          value={counts.to_print}
          icon={FileText}
          onClick={() => setStatusFilter(statusFilter === "to_print" ? "all" : "to_print")}
          active={statusFilter === "to_print"}
        />
        <FilterStat
          title="Ready to load"
          value={counts.ready}
          icon={Printer}
          accent="green"
          onClick={() => setStatusFilter(statusFilter === "ready" ? "all" : "ready")}
          active={statusFilter === "ready"}
        />
        <FilterStat
          title="Re-attempt (postponed)"
          value={counts.reattempt}
          icon={RotateCcw}
          accent="purple"
          onClick={() => setStatusFilter(statusFilter === "reattempt" ? "all" : "reattempt")}
          active={statusFilter === "reattempt"}
        />
        <FilterStat
          title="Loaded today →"
          value={loadedToday}
          icon={Truck}
          onClick={() => navigate("/orders/assigned")}
        />
      </div>

      <OrderPanel className="p-4">
        {viewOnly ? (
          <p className="flex items-center gap-2 text-sm text-[#2C4A73] dark:text-[#A9B8CC]" role="status">
            <Info className="h-4 w-4 shrink-0" />
            You can see the memos waiting here. Printing memos and creating loadings is done by the transport desk or a depot manager.
          </p>
        ) : (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="mr-1 min-w-[11rem]">
                <h2 className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">
                  {selected.length === 0 ? "No memos ticked" : `${plural(selected.length, "memo")} ticked · ${formatTaka(selAmount)}`}
                </h2>
                {selected.length > 0 && (
                  <p className="text-[11px] text-[#64748B]">
                    {[
                      selToPrint.length ? `${selToPrint.length} to print` : "",
                      selReady.length ? `${selReady.length} ready` : "",
                      selReattempt.length ? `${selReattempt.length} re-attempt` : "",
                      selRoutes.length > 1 ? `${selRoutes.length} routes` : "",
                      hiddenTicked ? `${hiddenTicked} hidden by filter` : "",
                    ].filter(Boolean).join(" · ")}
                    <button
                      type="button"
                      onClick={() => setSelectedOrders([])}
                      className="ml-2 font-medium text-[#0C4CA1] hover:underline dark:text-[#70ADFF]"
                    >
                      Clear
                    </button>
                  </p>
                )}
              </div>
              {disabledWithReason(
                printBlockReason,
                <Button
                  type="button"
                  variant="ntSecondary"
                  className="!h-8"
                  onClick={handlePrint}
                  disabled={Boolean(printBlockReason) || busy}
                >
                  {printing ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Printer className="mr-2 h-4 w-4" />}
                  {printMode === "reprint" ? `Reprint ${printTargets.length}` : printMode === "print" ? `Print ${printTargets.length}` : "Print"}
                </Button>,
              )}
              <span className="hidden h-6 w-px bg-[#D5E1F2] dark:bg-[#2C3B50] md:block" aria-hidden />
              <FilterSelect
                id="employee"
                label="Delivery person"
                value={selectedEmployee}
                onValueChange={setSelectedEmployee}
                placeholder="Delivery person"
                icon={UserRound}
                disabled={!canAssign || employeesLoading || assigning}
                triggerClassName="w-[15rem] min-w-0"
                emptyMessage={employeesLoading ? "Loading delivery persons..." : "No delivery persons in this depot. Add one in Employees (role: Delivery)."}
                items={deliveryPersons.map((employee) => ({
                  value: String(employee.id),
                  label: employeeLabel(String(employee.id)),
                  icon: UserRound,
                }))}
              />
              <FilterSelect
                id="vehicle"
                label="Van"
                value={selectedVehicle}
                onValueChange={setSelectedVehicle}
                placeholder="Van"
                icon={Truck}
                disabled={!canAssign || vehiclesLoading || assigning}
                triggerClassName="w-[14.5rem] min-w-0"
                emptyMessage={vehiclesLoading ? "Loading vans..." : "No vans available in this depot. Add one in Vehicles."}
                items={vehicles.map((vehicle) => ({
                  value: String(vehicle.id),
                  label: vehicleLabel(String(vehicle.id)),
                  icon: Truck,
                }))}
              />
              <div className="ml-auto flex flex-wrap gap-2">
                {disabledWithReason(
                  cancelBlockReason,
                  <Button
                    type="button"
                    variant="ntSecondary"
                    className="!h-8 border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C] hover:bg-[#FEE2E2] hover:text-[#991B1B]"
                    onClick={() => setShowCancelDialog(true)}
                    disabled={Boolean(cancelBlockReason) || busy}
                  >
                    <Ban className="mr-2 h-4 w-4" />
                    Cancel memos
                  </Button>,
                )}
                {disabledWithReason(
                  assignBlockReason,
                  <Button
                    type="button"
                    variant="ntPrimary"
                    className="!h-8"
                    onClick={() => setShowAssignConfirm(true)}
                    disabled={Boolean(assignBlockReason) || busy}
                  >
                    {assigning ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Truck className="mr-2 h-4 w-4" />}
                    {selected.length > 0 ? `Create loading (${selected.length})` : "Create loading"}
                  </Button>,
                )}
              </div>
            </div>
            {nextStepText && (
              <p
                className={cn(
                  "text-xs",
                  assignBlockReason ? "text-[#2C4A73] dark:text-[#A9B8CC]" : "font-medium text-[#0F766E] dark:text-[#5EEAD4]",
                )}
                role="status"
              >
                {nextStepText}
              </p>
            )}
          </div>
        )}
      </OrderPanel>

      <OrderPanel className="space-y-2.5 p-3">
        <DateQuickFilter
          label="Delivery date"
          direction="upcoming"
          dates={memosBeforeDate.map((o) => o.deliveryDate)}
          value={dateFilter}
          onChange={setDateFilter}
        />
        <div className="flex flex-wrap items-center gap-2">
          {visibleOrderIds.length > 0 && (
            <label className="mr-1 flex cursor-pointer items-center gap-2 whitespace-nowrap text-sm font-medium">
              <Checkbox
                checked={visibleOrderIds.every((id) => selectedOrders.includes(id))}
                onCheckedChange={(checked) => setTicked(visibleOrderIds, Boolean(checked))}
                disabled={ordersLoading}
                aria-label="Tick all memos shown"
              />
              Tick all shown ({visibleOrderIds.length})
            </label>
          )}
          <div className="relative w-64 shrink-0">
            <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
            <Input
              id="search"
              aria-label="Search"
              placeholder="Search memo, shop, PSO, route..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className={cn(fieldClass, "h-8 pl-8")}
            />
          </div>
          <FilterSelect
            id="route"
            label="Route"
            value={routeFilter}
            onValueChange={setRouteFilter}
            placeholder="All routes"
            icon={MapPinned}
            triggerClassName="w-[13rem] min-w-0"
            items={[
              { value: "all", label: "All routes", icon: MapPinned },
              ...routeCards.map((route) => ({
                value: route.routeCode,
                label: `${route.routeName} (${route.routeCode})`,
                icon: MapPinned,
              })),
            ]}
          />
          {filtersActive && (
            <Button type="button" variant="ghost" className="!h-8 text-[#0C4CA1]" onClick={clearFilters}>
              <X className="mr-1 h-4 w-4" />
              Clear filters
            </Button>
          )}
          {filteredRouteCards.length > 0 && (
            <Button
              type="button"
              variant="ghost"
              className="!h-8 ml-auto text-[#2C4A73]"
              onClick={() => setAllExpanded(!allExpanded)}
            >
              {allExpanded ? <ChevronsDownUp className="mr-1 h-4 w-4" /> : <ChevronsUpDown className="mr-1 h-4 w-4" />}
              {allExpanded ? "Collapse all" : "Expand all"}
            </Button>
          )}
        </div>
      </OrderPanel>

      <div className="space-y-2">
        {ordersLoading ? (
          <CardListSkeleton rows={5} />
        ) : orderGroups.length === 0 ? (
          <OrderPanel className="flex flex-col items-center gap-2 py-10 text-center">
            <Package className="h-8 w-8 text-[#94A3B8]" />
            <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">No memos waiting</p>
            <p className="max-w-md text-sm text-[#64748B]">
              Orders come here after they are validated. Memos already on a loading are in Approve Deliveries.
            </p>
            <div className="mt-1 flex gap-2">
              <Button type="button" variant="ntSecondary" className="!h-8" onClick={() => navigate("/orders")}>
                Review & Validate
              </Button>
              <Button type="button" variant="ntSecondary" className="!h-8" onClick={() => navigate("/orders/assigned")}>
                Approve Deliveries
              </Button>
            </div>
          </OrderPanel>
        ) : filteredRouteCards.length === 0 ? (
          <OrderPanel className="flex flex-col items-center gap-2 py-10 text-center">
            <Search className="h-8 w-8 text-[#94A3B8]" />
            <p className="text-sm text-[#64748B]">No memos match the search or filters.</p>
            <Button type="button" variant="ntSecondary" className="!h-8" onClick={clearFilters}>
              Clear filters
            </Button>
          </OrderPanel>
        ) : (
          filteredRouteCards.map((route) => {
            const expanded = isRouteExpanded(route.routeCode);
            const routeIds = route.orders.map((o) => o.orderId);
            const tickedInRoute = routeIds.filter((id) => selectedOrders.includes(id)).length;
            const routeCounts = { to_print: 0, ready: 0, reattempt: 0 } as Record<MemoState, number>;
            route.orders.forEach((o) => {
              routeCounts[o.state] += 1;
            });
            const shownAmount = route.orders.reduce((sum, o) => sum + o.totalAmount, 0);

            return (
              <div key={route.routeCode} className={cn(panelClass, "overflow-hidden")}>
                <div className="flex items-center gap-3 px-3 py-2.5 hover:bg-[#F8FAFC] dark:hover:bg-[#1B283B]">
                  <Checkbox
                    checked={tickedInRoute === routeIds.length}
                    onCheckedChange={(checked) => setTicked(routeIds, Boolean(checked))}
                    aria-label={`Tick all memos of ${route.routeName}`}
                  />
                  <button
                    type="button"
                    onClick={() => setExpandedRoutes((prev) => ({ ...prev, [route.routeCode]: !expanded }))}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                    aria-expanded={expanded}
                    aria-label={expanded ? `Collapse ${route.routeName}` : `Expand ${route.routeName}`}
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-[#D5E1F2] text-[#64748B] dark:border-[#2C3B50]">
                      {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{route.routeName}</span>
                        <span className="rounded-md bg-[#EAF2FC] px-1.5 py-0.5 text-[11px] font-semibold text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
                          {route.routeCode}
                        </span>
                        {(Object.keys(routeCounts) as MemoState[])
                          .filter((state) => routeCounts[state] > 0)
                          .map((state) => (
                            <span key={state} className={cn("rounded-md px-1.5 py-0.5 text-[11px] font-semibold", STATE_CHIP[state])}>
                              {routeCounts[state]} {STATE_LABEL[state].toLowerCase()}
                            </span>
                          ))}
                      </span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end text-[12px] text-[#64748B] sm:flex-row sm:items-center sm:gap-4">
                      {tickedInRoute > 0 && (
                        <span className="font-medium text-[#0C4CA1] dark:text-[#70ADFF]">{tickedInRoute} ticked</span>
                      )}
                      <span>{plural(route.orders.length, "memo")}</span>
                      <span className="font-semibold tabular-nums text-[#0B1B33] dark:text-[#F1F5F9]">{formatTaka(shownAmount)}</span>
                    </span>
                  </button>
                </div>

                {expanded && (
                  <div className="space-y-2 border-t border-[#D5E1F2] px-3 py-2.5 dark:border-[#2C3B50]">
                    {route.orders.map((order) => {
                      const isOrderExpanded = expandedOrders[order.orderId];
                      const isSelected = selectedOrders.includes(order.orderId);
                      return (
                        <div
                          key={order.orderId}
                          className={cn(
                            "rounded-lg border px-3 py-2",
                            isSelected
                              ? "border-[#0C4CA1] bg-[#EAF2FC]/70 dark:bg-[#1B304D]/40"
                              : "border-[#D5E1F2] dark:border-[#2C3B50]",
                          )}
                        >
                          <div className="flex items-start gap-3">
                            <Checkbox
                              checked={isSelected}
                              onCheckedChange={(checked) => setTicked([order.orderId], Boolean(checked))}
                              className="mt-1"
                              aria-label={`Tick memo ${order.memoNumber || order.orderNumber}`}
                            />
                            <button
                              type="button"
                              className="min-w-0 flex-1 text-left"
                              onClick={() => setTicked([order.orderId], !isSelected)}
                            >
                              <p className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">
                                {order.customerName}
                                {order.customerCode && (
                                  <span className="ml-1 text-xs font-normal text-[#94A3B8]">({order.customerCode})</span>
                                )}
                              </p>
                              <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-[#64748B]">
                                <span>
                                  Memo <span className="font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{order.memoNumber || "—"}</span>
                                </span>
                                <span>{order.orderNumber}</span>
                                {order.deliveryDate && (() => {
                                  const h = dayHeading(order.deliveryDate, "upcoming");
                                  return (
                                    <span>
                                      Delivery {h.date.replace(/^\w+ /, "")}
                                      {(h.overdue || h.note === "Today" || h.note === "Tomorrow") && (
                                        <span
                                          className={cn(
                                            "ml-1 rounded px-1 font-semibold",
                                            h.overdue ? "bg-[#FEE2E2] text-[#B91C1C]" : "bg-[#EAF2FC] text-[#0C4CA1]",
                                          )}
                                        >
                                          {h.overdue ? "overdue" : h.note?.toLowerCase()}
                                        </span>
                                      )}
                                    </span>
                                  );
                                })()}
                                <span>
                                  PSO {order.psoName}
                                  {order.psoCode && <span className="text-[#94A3B8]"> ({order.psoCode})</span>}
                                </span>
                                <span>
                                  {plural(order.items.length, "product")} · Qty {order.totalQty.toLocaleString()}
                                </span>
                                {order.totalDiscount > 0 && <span>Disc. {formatTaka(order.totalDiscount)}</span>}
                              </span>
                            </button>
                            <div className="flex shrink-0 items-center gap-2">
                              <span
                                title={STATE_HINT[order.state]}
                                className={cn("rounded-md px-1.5 py-0.5 text-[11px] font-semibold", STATE_CHIP[order.state])}
                              >
                                {STATE_LABEL[order.state]}
                              </span>
                              <span className="min-w-[5.5rem] text-right text-sm font-semibold tabular-nums text-[#0B1B33] dark:text-[#F1F5F9]">
                                {formatTaka(order.totalAmount)}
                              </span>
                              <TooltipProvider>
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <Button
                                      variant="ghost"
                                      size="icon"
                                      onClick={() => navigate(`/orders/mis-report?memo_id=${order.orderId}`)}
                                      className="h-7 w-7"
                                      aria-label="View in MIS Report"
                                    >
                                      <FileBarChart className="h-4 w-4" />
                                    </Button>
                                  </TooltipTrigger>
                                  <TooltipContent>View in MIS Report</TooltipContent>
                                </Tooltip>
                              </TooltipProvider>
                              <button
                                type="button"
                                onClick={() => toggleOrderExpand(order.orderId)}
                                className="flex h-7 w-7 items-center justify-center rounded-md border border-[#D5E1F2] text-[#64748B] hover:text-[#0B1B33] dark:border-[#2C3B50]"
                                aria-label={isOrderExpanded ? "Hide products" : "Show products"}
                                title={isOrderExpanded ? "Hide products" : "Show products"}
                              >
                                {isOrderExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                              </button>
                            </div>
                          </div>
                          {isOrderExpanded && (
                            <div className="mt-2 overflow-hidden rounded-lg border border-[#D5E1F2] dark:border-[#2C3B50]">
                              <Table>
                                <TableHeader className={tableHeadClass}>
                                  <TableRow>
                                    <TableHead className="w-[120px]">Product Code</TableHead>
                                    <TableHead className="w-[80px]">Size</TableHead>
                                    <TableHead className="w-[100px] text-right">Free Goods</TableHead>
                                    <TableHead className="w-[100px] text-right">Total Qty</TableHead>
                                    <TableHead className="w-[110px] text-right">Unit Price</TableHead>
                                    <TableHead className="w-[130px] text-right">Price - Dis.%</TableHead>
                                    <TableHead className="w-[120px] text-right">Total Price</TableHead>
                                  </TableRow>
                                </TableHeader>
                                <TableBody>
                                  {order.items.map((item) => {
                                    const unitPrice = Math.max(0, toNumber(item.unit_price));
                                    const discountPercent = Math.max(0, toNumber(item.discount_percent));
                                    const totalPrice = Math.max(0, toNumber(item.total_price));
                                    return (
                                      <TableRow key={item.id} className="text-sm">
                                        <TableCell className="font-mono text-xs">{item.product_code}</TableCell>
                                        <TableCell>{item.size || "—"}</TableCell>
                                        <TableCell className="text-right">{toNumber(item.free_goods).toLocaleString()}</TableCell>
                                        <TableCell className="text-right">{toNumber(item.total_quantity).toLocaleString()}</TableCell>
                                        <TableCell className="text-right">{formatTaka(unitPrice)}</TableCell>
                                        <TableCell className="text-right">
                                          {formatTaka(netUnitPrice(unitPrice, discountPercent))} ({discountPercent}%)
                                        </TableCell>
                                        <TableCell className="text-right font-medium">{formatTaka(totalPrice)}</TableCell>
                                      </TableRow>
                                    );
                                  })}
                                </TableBody>
                              </Table>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      <AlertDialog open={showAssignConfirm} onOpenChange={(open) => !assigning && setShowAssignConfirm(open)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Create the loading?</AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="space-y-2 text-sm">
                <p>
                  {plural(selected.length, "memo")} · {formatTaka(selAmount)}
                  {selRoutes.length > 0 && ` · ${selRoutes.length > 1 ? "routes" : "route"} ${selRoutes.join(", ")}`}
                </p>
                <p>
                  Delivery person: <span className="font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{employeeLabel(selectedEmployee)}</span>
                  <br />
                  Van: <span className="font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{vehicleLabel(selectedVehicle)}</span>
                </p>
                {selReattempt.length > 0 && <p>{plural(selReattempt.length, "postponed memo")} will be re-attempted on this loading.</p>}
                <p>The memos leave this list and appear in the delivery person's app.</p>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={assigning}>Back</AlertDialogCancel>
            <AlertDialogAction
              disabled={assigning}
              onClick={(e) => {
                e.preventDefault();
                handleAssign();
              }}
              className="bg-[#0C4CA1] text-white hover:bg-[#08357A]"
            >
              {assigning ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Truck className="mr-2 h-4 w-4" />}
              Create loading
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <CancelOrdersDialog
        open={showCancelDialog}
        onOpenChange={setShowCancelDialog}
        orders={selected.map((order) => ({ id: order.orderId, label: order.memoNumber || order.orderNumber }))}
        onCancelled={() => {
          setSelectedOrders([]);
          refetchOrders();
        }}
      />
    </OrderPageShell>
  );
}
