import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { apiEndpoints } from "@/lib/api";
import { lineAmount, netUnitPrice } from "@/lib/pricing";
import { masterData } from "@/lib/masterData";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { ChevronDown, ChevronRight, Pencil, ClipboardList, Truck, X, Package, Loader2, Trash2, FileBarChart, Store, UserRound, Ban, ShieldCheck, MoreHorizontal, Search, CheckCircle2, ArrowUpDown } from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/contexts/AuthContext";
import { CancelOrdersDialog } from "@/components/orders/CancelOrdersDialog";
import { FilterSelect, OrderPageShell, OrderPanel } from "@/components/orders/orderMgmtUi";
import { formatTaka } from "@/lib/format";
import { isSalesOfficer } from "@/lib/pickers";
import { localDateString } from "@/lib/dates";
import { Input } from "@/components/ui/input";
import { CardListSkeleton } from "@/components/ui/loading-skeletons";
import { DateGroupHeading, DateQuickFilter } from "@/components/filters/DateQuickFilter";
import { ALL_DATES, describeDateFilter, matchesDate, type DateFilterValue } from "@/lib/dateFilter";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

interface ApiOrderItem {
  id: number;
  product_code: string;  // Renamed from old_code
  product_name: string;
  pack_size?: string | null;
  quantity: number;
  free_goods?: number | null;
  total_quantity?: number | null;
  trade_price: number;
  unit_price?: number | null;
  discount_percent?: number | null;
  batch_number?: string | null;  // Added
  current_stock?: number | null;  // Added
  delivery_date: string;
  selected?: boolean | null;
}

interface ApiOrder {
  id: number;
  order_number?: string | null;
  depot_code: string;
  depot_name: string;
  route_code?: string | null;
  route_name?: string | null;
  customer_id: string;
  customer_name: string;
  customer_code?: string | null;
  pso_id: string;
  pso_name: string;
  pso_code?: string | null;
  delivery_date: string;
  status: "Draft" | "Submitted" | "Approved" | "Partially Approved";
  notes?: string | null;
  items: ApiOrderItem[];
  // Latest validation result: VALIDATED, PENDING_APPROVAL (credit / high value) or FAILED
  validation_status?: string | null;
  requires_approval?: boolean | null;
}

type ValidationOutcome = { validated: ApiOrder[]; pending: ApiOrder[]; failed: ApiOrder[] };

/** Splits the orders returned by POST /orders/validate by their validation result. */
const splitValidation = (orders: ApiOrder[]): ValidationOutcome => ({
  validated: orders.filter((o) => o.validation_status === "VALIDATED"),
  pending: orders.filter((o) => o.validation_status === "PENDING_APPROVAL"),
  failed: orders.filter((o) => o.validation_status !== "VALIDATED" && o.validation_status !== "PENDING_APPROVAL"),
});

/** The reasons the server gave for one order (credit limit, short stock …). */
const validationReason = async (orderId: number): Promise<string> => {
  try {
    const result = await apiEndpoints.validation.getResult(orderId);
    const blocking = (result?.messages || []).filter((m: any) => m.blocking).map((m: any) => m.message);
    return blocking.join("; ") || result?.run?.approval_reason || "";
  } catch {
    return "";
  }
};

type ReviewStatus = "waiting" | "approval" | "failed";
type OrderSort = "delivery" | "delivery_desc" | "newest" | "value" | "shop";

/** Where an order stands on this screen: not yet validated, held for approval, or failed validation. */
const reviewStatus = (order: ApiOrder): ReviewStatus =>
  order.validation_status === "PENDING_APPROVAL" ? "approval" : order.validation_status === "FAILED" ? "failed" : "waiting";

const toAmount = (value: unknown): number => {
  const n = typeof value === "number" ? value : parseFloat(String(value ?? ""));
  return Number.isFinite(n) ? n : 0;
};

/** Order value for the list (same line rule as the expanded view: free goods are not charged). */
const orderValue = (order: ApiOrder): number =>
  order.items.reduce(
    (sum, item) => sum + lineAmount(toAmount(item.quantity), toAmount(item.unit_price) || toAmount(item.trade_price), toAmount(item.discount_percent)),
    0,
  );

const formatDate = (value?: string) => {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString();
};


const mapItemPayload = (item: ApiOrderItem) => ({
  id: item.id,
  product_code: item.product_code || (item as any).old_code || "",  // Support both old and new field names
  product_name: item.product_name,
  pack_size: item.pack_size || null,
  quantity: item.quantity,
  free_goods: item.free_goods || 0,
  total_quantity: item.total_quantity || item.quantity + (item.free_goods || 0),
  trade_price: item.trade_price,
  unit_price: item.unit_price || item.trade_price,
  discount_percent: item.discount_percent || 0,
  delivery_date: item.delivery_date,
  batch_number: item.batch_number || null,  // Include batch_number if it exists
  selected: item.selected !== false,
});

export default function OrderListPage() {
  const { toast } = useToast();
  const { hasPermission } = useAuth();
  const canApproveException = hasPermission("orders.approve_exception");
  // What this user may do here (the server refuses the rest): buttons they may not use are shown greyed out with the reason.
  const canValidate = hasPermission("orders.validate");
  const canEditOrders = hasPermission("orders.write");
  const canCancelOrders = hasPermission("orders.status");
  const noValidateReason = "Only a manager (or billing) can validate orders";
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [approvingOrder, setApprovingOrder] = useState<ApiOrder | null>(null);
  const [approveReason, setApproveReason] = useState("");
  const [approvingException, setApprovingException] = useState(false);
  const [orders, setOrders] = useState<ApiOrder[]>([]);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [selectedOrders, setSelectedOrders] = useState<number[]>([]);
  const [validatingOrders, setValidatingOrders] = useState<Set<number>>(new Set());
  const [savingSelection, setSavingSelection] = useState<Set<number>>(new Set());
  const [deletingOrderId, setDeletingOrderId] = useState<number | null>(null);
  const [cancellingOrder, setCancellingOrder] = useState<{ id: number; label: string } | null>(null);
  const [loading, setLoading] = useState(false);
  
  // Filter states
  const [filterPSO, setFilterPSO] = useState<string>("");
  const [filterCustomer, setFilterCustomer] = useState<string>("");
  const [dateFilter, setDateFilter] = useState<DateFilterValue>(ALL_DATES);
  const [search, setSearch] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<ReviewStatus | "all">("all");
  const [sortBy, setSortBy] = useState<OrderSort>("delivery");
  
  // Master data for filters
  const [psoList, setPsoList] = useState<Array<{id: string; name: string; code?: string}>>([]);
  const [customerList, setCustomerList] = useState<Array<{id: string; name: string; code?: string}>>([]);
  const [loadingMasterData, setLoadingMasterData] = useState(false);

  const loadOrders = useCallback(async (mode: "initial" | "update" = "update") => {
    try {
      setLoading(true);
      const data: ApiOrder[] = await apiEndpoints.orders.getAll();
      setOrders(data);
      setSelectedOrders((prev) => {
        if (mode === "initial") return [];
        const filtered = prev.filter((id) =>
          data.some((order) => order.id === id && order.items.some((item) => item.selected !== false)),
        );
        return filtered;
      });
    } catch (error: any) {
      console.error("Failed to load orders", error);
      toast({
        title: "Unable to load orders",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  // Load master data for filters
  useEffect(() => {
    const loadMasterData = async () => {
      try {
        setLoadingMasterData(true);
        const [employees, customers] = await Promise.all([
          masterData.getEmployees(),
          masterData.getCustomers(),
        ]);
        // Filter by sales officer: PSOs only (inactive ones too, their older orders still show).
        setPsoList(employees.filter(isSalesOfficer).map((emp) => ({
          id: emp.id,
          name: emp.name || '',
          code: emp.code || '',
        })));
        setCustomerList(customers.map((cust) => ({
          id: cust.id,
          name: cust.name || '',
          code: cust.code || '',
        })));
      } catch (error) {
        console.error("Failed to load master data for filters", error);
        setPsoList([]);
        setCustomerList([]);
      } finally {
        setLoadingMasterData(false);
      }
    };
    loadMasterData();
  }, []);

  useEffect(() => {
    document.title = "Review & Validate | Renata";
    loadOrders("initial");
  }, [loadOrders]);

  // Filter orders based on selected filters (all but the date: the date chips count these)
  const ordersBeforeDate = useMemo(() => {
    return orders.filter((order) => {
      // IMPORTANT: Only show orders with a route assigned (no orders without route in delivery list)
      if (!order.route_code || order.route_code.trim() === '') {
        return false;
      }
      
      // Filter by PSO (match by ID or code)
      if (filterPSO) {
        const psoMatch = String(order.pso_id) === filterPSO || 
                        String(order.pso_code) === filterPSO ||
                        order.pso_id === filterPSO ||
                        order.pso_code === filterPSO;
        if (!psoMatch) {
          return false;
        }
      }
      
      // Filter by Customer (match by ID or code)
      if (filterCustomer) {
        const customerMatch = String(order.customer_id) === filterCustomer || 
                             String(order.customer_code) === filterCustomer ||
                             order.customer_id === filterCustomer ||
                             order.customer_code === filterCustomer;
        if (!customerMatch) {
          return false;
        }
      }
      
      if (statusFilter !== "all" && reviewStatus(order) !== statusFilter) return false;

      const term = search.trim().toLowerCase();
      if (term) {
        const haystack = [order.customer_name, order.customer_code, order.order_number, order.pso_name, order.route_name, order.route_code]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(term)) return false;
      }
      return true;
    });
  }, [orders, filterPSO, filterCustomer, statusFilter, search]);

  const filteredOrders = useMemo(
    () =>
      ordersBeforeDate
        .filter((order) => matchesDate(order.delivery_date, dateFilter, "upcoming"))
        .sort((a, b) => {
          const byDate = String(a.delivery_date).localeCompare(String(b.delivery_date));
          switch (sortBy) {
            case "delivery_desc":
              return -byDate || a.id - b.id;
            case "newest":
              return b.id - a.id;
            case "value":
              return orderValue(b) - orderValue(a) || a.id - b.id;
            case "shop":
              return String(a.customer_name).localeCompare(String(b.customer_name)) || byDate;
            default:
              return byDate || a.id - b.id;
          }
        }),
    [ordersBeforeDate, dateFilter, sortBy],
  );
  // Sorted by delivery date, the list is grouped by day (with a "tick this day" shortcut).
  const groupByDay = sortBy === "delivery" || sortBy === "delivery_desc";

  // Counts for the status chips (all orders with a route, before the status filter).
  const statusCounts = useMemo(() => {
    const withRoute = orders.filter((order) => order.route_code && order.route_code.trim() !== "");
    return {
      all: withRoute.length,
      waiting: withRoute.filter((o) => reviewStatus(o) === "waiting").length,
      approval: withRoute.filter((o) => reviewStatus(o) === "approval").length,
      failed: withRoute.filter((o) => reviewStatus(o) === "failed").length,
    };
  }, [orders]);
  const today = localDateString(new Date());
  const selectedValue = useMemo(
    () => orders.filter((o) => selectedOrders.includes(o.id)).reduce((sum, o) => sum + orderValue(o), 0),
    [orders, selectedOrders],
  );

  const clearFilters = () => {
    setFilterPSO("");
    setFilterCustomer("");
    setDateFilter(ALL_DATES);
    setSearch("");
    setStatusFilter("all");
  };

  const hasActiveFilters = filterPSO || filterCustomer || dateFilter.preset !== "all" || search || statusFilter !== "all";

  const toggleExpand = (orderId: number) => {
    setExpanded((prev) => ({ ...prev, [orderId]: !prev[orderId] }));
  };

  const handleOrderSelection = (orderId: number, checked: boolean) => {
    setSelectedOrders((prev) => {
      if (checked) {
        return [...prev, orderId];
      }
      return prev.filter((id) => id !== orderId);
    });
  };

  const handleSelectAll = (checked: boolean) => {
    if (checked) {
      // Select all orders in the filtered list
      const allOrderIds = filteredOrders.map((order) => order.id);
      setSelectedOrders(allOrderIds);
    } else {
      // Unselect all orders
      setSelectedOrders([]);
    }
  };

  const handleValidateAll = async () => {
    if (selectedOrders.length === 0) {
      toast({
        title: "No orders selected",
        description: "Please select at least one order to validate.",
        variant: "destructive",
      });
      return;
    }

    // Filter to only orders that can be validated (have route and all items selected)
    const ordersToValidate = filteredOrders.filter((order) => {
      if (!selectedOrders.includes(order.id)) return false;
      if (!order.route_code) return false;
      const allItemsSelected = order.items.every((item) => item.selected !== false);
      return allItemsSelected && order.items.length > 0;
    });
    
    // Get list of orders that were selected but cannot be validated
    const invalidOrders = filteredOrders.filter((order) => {
      if (!selectedOrders.includes(order.id)) return false;
      if (!order.route_code) return true;
      const allItemsSelected = order.items.every((item) => item.selected !== false);
      return !allItemsSelected || order.items.length === 0;
    });

    // Check if there are any valid orders to validate
    if (ordersToValidate.length === 0) {
      toast({
        title: "No valid orders to validate",
        description: selectedOrders.length > 0 
          ? "Selected orders are missing routes or have unselected items. Please ensure all orders have routes assigned and all items selected."
          : "Please select orders with routes assigned and all items selected.",
        variant: "destructive",
      });
      return;
    }

    try {
      setLoading(true);
      const validOrderIds = ordersToValidate.map(order => order.id);
      setValidatingOrders(new Set(validOrderIds));
      
      // Update all valid orders to ensure items are marked as selected
      for (const order of ordersToValidate) {
        const itemsToUpdate = order.items.map((item) => ({
          ...mapItemPayload(item),
          selected: item.selected !== false,
        }));
        await apiEndpoints.orders.update(order.id, {
          items: itemsToUpdate,
        });
      }
      
      // Validate only the valid orders
      const response = await apiEndpoints.orders.validate({
        order_ids: validOrderIds,
      });
      const outcome = splitValidation(response?.orders || []);

      // Reload orders to get updated status
      await loadOrders();

      // Invalidate cache to sync with Route Wise List
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['route-wise-orders'] });

      // Report what the server decided for each order
      const problems = outcome.pending.length + outcome.failed.length;
      toast({
        title: problems ? "Validation finished with issues" : "Orders validated",
        description: [
          `${outcome.validated.length} validated`,
          outcome.pending.length ? `${outcome.pending.length} need approval (marked "Needs approval")` : "",
          outcome.failed.length ? `${outcome.failed.length} failed (marked "Validation failed"; open the order to see why)` : "",
        ].filter(Boolean).join(", ") + ".",
        variant: problems ? "destructive" : undefined,
      });

      // Clear selection
      setSelectedOrders([]);

      // Go to the route-wise list only when everything passed
      if (!problems) {
        setTimeout(() => {
          navigate("/orders/route-wise");
        }, 1000);
      }
    } catch (error: any) {
      console.error("Failed to validate orders", error);
      toast({
        title: "Unable to validate orders",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setLoading(false);
      setValidatingOrders(new Set());
    }
  };

  const handleValidate = async (order: ApiOrder) => {
    if (!order.route_code) {
      toast({
        title: "Route required",
        description: "Order must have a route assigned before validation.",
        variant: "destructive",
      });
      return;
    }

    // Check if at least one item is selected
    const selectedItems = order.items.filter((item) => item.selected !== false);
    if (selectedItems.length === 0) {
      toast({
        title: "No items selected",
        description: "Please select at least one item to validate.",
        variant: "destructive",
      });
      return;
    }

    try {
      setLoading(true);
      
      // First, ensure selected items are marked as selected in the database
      const itemsToUpdate = order.items.map((item) => ({
        ...mapItemPayload(item),
        selected: item.selected !== false,
      }));
      
      // Update order with item selections
      await apiEndpoints.orders.update(order.id, {
        items: itemsToUpdate,
      });
      
      // Then validate the order (backend will validate based on selected items)
      const response = await apiEndpoints.orders.validate({
        order_ids: [order.id],
      });
      const outcome = splitValidation(response?.orders || []);

      // Reload orders to get updated status
      await loadOrders();

      // Invalidate cache to sync with Route Wise List
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['route-wise-orders'] });

      if (!outcome.validated.length) {
        const reason = await validationReason(order.id);
        const pending = outcome.pending.length > 0;
        toast({
          title: pending ? "Order needs approval" : "Order not validated",
          description: `${reason || "See the validation result."}${pending ? " A manager can approve it with \"Approve exception\"." : ""}`,
          variant: "destructive",
        });
        return;
      }

      const allSelected = selectedItems.length === order.items.length;
      toast({
        title: "Order validated",
        description: `${selectedItems.length} of ${order.items.length} item(s) validated. ${allSelected ? "Order is fully validated." : "Order is partially validated."}`,
      });
      
      // Navigate to route-wise order list only if all items are validated
      if (allSelected) {
        setTimeout(() => {
          navigate("/orders/route-wise");
        }, 1000);
      }
    } catch (error: any) {
      console.error("Failed to validate order", error);
      toast({
        title: "Unable to validate order",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setLoading(false);
    }
  };

  const handleEdit = (orderId: number) => {
    navigate(`/orders/new?orderId=${orderId}`);
  };

  const openApproveException = (order: ApiOrder) => {
    setApproveReason("");
    setApprovingOrder(order);
  };

  const handleApproveException = async () => {
    if (!approvingOrder) return;
    if (!approveReason.trim()) {
      toast({ title: "Reason required", description: "Say why this order may go ahead.", variant: "destructive" });
      return;
    }
    try {
      setApprovingException(true);
      await apiEndpoints.validation.approveException(approvingOrder.id, approveReason.trim());
      toast({
        title: "Exception approved",
        description: `${approvingOrder.order_number || `order-${approvingOrder.id}`} is validated and moves to the route-wise list.`,
      });
      setApprovingOrder(null);
      await loadOrders();
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['route-wise-orders'] });
    } catch (error: any) {
      toast({
        title: "Unable to approve",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setApprovingException(false);
    }
  };

  const handleDelete = async (orderId: number) => {
    try {
      setLoading(true);
      await apiEndpoints.orders.delete(orderId);
      
      // Remove from selected orders if it was selected
      setSelectedOrders((prev) => prev.filter((id) => id !== orderId));
      
      // Reload orders to reflect deletion
      await loadOrders();
      
      toast({
        title: "Order deleted",
        description: "The order has been successfully deleted.",
      });
    } catch (error: any) {
      console.error("Failed to delete order", error);
      toast({
        title: "Unable to delete order",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setLoading(false);
      setDeletingOrderId(null);
    }
  };

  // Ticking an item shows at once and is saved in the background: only this order changes, the list is not reloaded.
  const updateSelection = async (order: ApiOrder, items: ApiOrderItem[]) => {
    const before = order.items;
    setOrders((prev) => prev.map((o) => (o.id === order.id ? { ...o, items } : o)));
    setSavingSelection((prev) => new Set(prev).add(order.id));
    try {
      await apiEndpoints.orders.update(order.id, {
        items: items.map(mapItemPayload),
      });
    } catch (error: any) {
      console.error("Failed to update selection", error);
      setOrders((prev) => prev.map((o) => (o.id === order.id ? { ...o, items: before } : o)));
      toast({
        title: "Unable to update selection",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setSavingSelection((prev) => {
        const next = new Set(prev);
        next.delete(order.id);
        return next;
      });
    }
  };

  const handleToggleHeaderSelection = (order: ApiOrder, checked: boolean) => {
    const updatedItems = order.items.map((item) => ({ ...item, selected: checked }));
    updateSelection(order, updatedItems);
    setSelectedOrders((prev) => {
      if (checked) {
        return Array.from(new Set([...prev, order.id]));
      }
      return prev.filter((id) => id !== order.id);
    });
  };

  const handleToggleItem = (order: ApiOrder, itemId: number, checked: boolean) => {
    const updatedItems = order.items.map((item) =>
      item.id === itemId ? { ...item, selected: checked } : item,
    );
    updateSelection(order, updatedItems);
  };


  const chips: Array<{ key: ReviewStatus | "all"; label: string; tone: string }> = [
    { key: "all", label: "All", tone: "text-[#0C4CA1]" },
    { key: "waiting", label: "Waiting to validate", tone: "text-[#0C4CA1]" },
    { key: "approval", label: "Needs approval", tone: "text-[#C2410C]" },
    { key: "failed", label: "Validation failed", tone: "text-[#B91C1C]" },
  ];

  return (
    <OrderPageShell>
      <OrderPanel className="p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Order status">
            {chips.map((chip) => {
              const active = statusFilter === chip.key;
              return (
                <button
                  key={chip.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setStatusFilter(chip.key)}
                  className={`flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
                    active
                      ? "border-[#0C4CA1] bg-[#0C4CA1] text-white"
                      : "border-[#D5E1F2] bg-white text-[#2C4A73] hover:bg-[#EAF2FC]"
                  }`}
                >
                  {chip.label}
                  <span className={`rounded-full px-1.5 text-[11px] ${active ? "bg-white/20 text-white" : `bg-[#EAF2FC] ${chip.tone}`}`}>
                    {statusCounts[chip.key]}
                  </span>
                </button>
              );
            })}
          </div>
          <DateQuickFilter
            label="Delivery date"
            direction="upcoming"
            dates={ordersBeforeDate.map((o) => o.delivery_date)}
            value={dateFilter}
            onChange={setDateFilter}
          />
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-[15rem]">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8AA0BE]" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search shop, order no., PSO, route"
                aria-label="Search orders"
                className="h-8 rounded-full border-[#D5E1F2] bg-white pl-8 text-[13px]"
              />
            </div>
            <FilterSelect
              id="filter-pso"
              label="PSO"
              value={filterPSO || "all"}
              onValueChange={(value) => setFilterPSO(value === "all" ? "" : value)}
              placeholder="All PSOs"
              icon={UserRound}
              disabled={loadingMasterData}
              triggerClassName="w-[10.75rem] min-w-0"
              items={[
                { value: "all", label: "All PSOs", icon: UserRound },
                ...psoList.map((pso) => ({
                  value: pso.id,
                  label: `${pso.name}${pso.code ? ` (${pso.code})` : ""}`,
                  icon: UserRound,
                })),
              ]}
            />

            <FilterSelect
              id="filter-customer"
              label="Customer"
              value={filterCustomer || "all"}
              onValueChange={(value) => setFilterCustomer(value === "all" ? "" : value)}
              placeholder="All Customers"
              icon={Store}
              disabled={loadingMasterData}
              triggerClassName="w-[10.75rem] min-w-0"
              items={[
                { value: "all", label: "All Customers", icon: Store },
                ...customerList.map((customer) => ({
                  value: customer.id,
                  label: `${customer.name}${customer.code ? ` (${customer.code})` : ""}`,
                  icon: Store,
                })),
              ]}
            />

            <FilterSelect
              id="sort-orders"
              label="Sort"
              value={sortBy}
              onValueChange={(value) => setSortBy(value as OrderSort)}
              placeholder="Sort"
              icon={ArrowUpDown}
              triggerClassName="w-[13rem] min-w-0"
              items={[
                { value: "delivery", label: "Delivery date: soonest first", icon: ArrowUpDown },
                { value: "delivery_desc", label: "Delivery date: latest first", icon: ArrowUpDown },
                { value: "newest", label: "Newest order first", icon: ArrowUpDown },
                { value: "value", label: "Highest value first", icon: ArrowUpDown },
                { value: "shop", label: "Shop name A–Z", icon: ArrowUpDown },
              ]}
            />

            {hasActiveFilters && (
              <Button
                variant="ghost"
                size="sm"
                onClick={clearFilters}
                className="h-8 px-2 text-[#64748B]"
              >
                <X className="h-4 w-4 mr-1" />
                Clear
              </Button>
            )}

            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Button
                  type="button"
                  variant="ntPrimary"
                  onClick={handleValidateAll}
                  disabled={!canValidate || loading || validatingOrders.size > 0 || selectedOrders.length === 0}
                  title={!canValidate ? noValidateReason : selectedOrders.length === 0 ? "Tick the orders to validate first" : undefined}
                  className="!h-8"
                >
                  {loading && validatingOrders.size > 0 ? (
                    <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                  ) : (
                    <Truck className="h-4 w-4 mr-2" />
                  )}
                  {selectedOrders.length === 0
                    ? "Validate selected"
                    : `Validate ${selectedOrders.length} selected · ${formatTaka(selectedValue)}`}
                </Button>
              <Button type="button" variant="ntSecondary" className="!h-8" onClick={() => navigate("/orders/new")}>
                Create new order
              </Button>
            </div>
          </div>

          {loading && orders.length === 0 ? (
            <CardListSkeleton rows={6} />
          ) : filteredOrders.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
              <ClipboardList className="h-10 w-10" />
              <p className="text-sm">
                {hasActiveFilters 
                  ? `No orders match the selected filters${dateFilter.preset !== "all" ? ` (delivery ${describeDateFilter(dateFilter, "upcoming")})` : ""}.` 
                  : "No orders found. Create a new order to get started."}
              </p>
              {hasActiveFilters && (
                <Button variant="outline" size="sm" onClick={clearFilters} className="mt-2">
                  Clear filters
                </Button>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              {/* Select All Checkbox */}
              <div className="flex items-center gap-2 p-2 border-b">
                <Checkbox
                  checked={filteredOrders.length > 0 && filteredOrders.every((order) => 
                    selectedOrders.includes(order.id)
                  )}
                  onCheckedChange={handleSelectAll}
                  disabled={loading}
                />
                <Label className="text-sm font-medium">Select all shown ({filteredOrders.length})</Label>
                {selectedOrders.length > 0 ? (
                  <span className="text-xs text-muted-foreground">
                    {selectedOrders.length} selected
                  </span>
                ) : (
                  <span className="text-xs text-muted-foreground">
                    {canValidate ? "Tick orders to validate them together" : "You can view and edit orders; a manager validates them"}
                  </span>
                )}
              </div>
              {filteredOrders.map((order, index) => {
                const day = String(order.delivery_date).slice(0, 10);
                const dayStarts = groupByDay && (index === 0 || String(filteredOrders[index - 1].delivery_date).slice(0, 10) !== day);
                const dayOrders = dayStarts ? filteredOrders.filter((o) => String(o.delivery_date).slice(0, 10) === day) : [];
                const dayTicked = dayStarts && dayOrders.every((o) => selectedOrders.includes(o.id));
                const isExpanded = expanded[order.id];
                const status = reviewStatus(order);
                const allItemsSelected = order.items.every((item) => item.selected !== false);
                const someItemsSelected = order.items.some((item) => item.selected !== false);
                const headerCheckboxState = allItemsSelected ? true : someItemsSelected ? "indeterminate" : false;
                // Note: Validated orders won't appear in this list (filtered in backend)
                // So we only need to check if all items are selected
                const allItemsValidated = false; // Will be true after validation, but order will disappear from list

                return (
                  <Fragment key={order.id}>
                  {dayStarts && (
                    <DateGroupHeading
                      date={day}
                      direction="upcoming"
                      count={dayOrders.length}
                      amount={dayOrders.reduce((sum, o) => sum + orderValue(o), 0)}
                      action={
                        <button
                          type="button"
                          className="rounded-full px-2 py-0.5 text-[11px] font-semibold text-[#0C4CA1] hover:bg-[#EAF2FC] dark:text-[#70ADFF] dark:hover:bg-[#1B304D]"
                          onClick={() =>
                            setSelectedOrders((prev) =>
                              dayTicked ? prev.filter((id) => !dayOrders.some((o) => o.id === id)) : [...new Set([...prev, ...dayOrders.map((o) => o.id)])],
                            )
                          }
                        >
                          {dayTicked ? "Untick this day" : "Tick this day"}
                        </button>
                      }
                    />
                  )}
                  <div className={`rounded-xl border border-[#D5E1F2] bg-white dark:border-[#2C3B50] dark:bg-[#151F30] ${selectedOrders.includes(order.id) ? 'border-[#0C4CA1] bg-[#EAF2FC]/50 dark:bg-[#1B304D]/40' : ''}`}>
                    <div className="flex items-center justify-between gap-3 px-4 py-3">
                      <div className="flex min-w-0 flex-1 items-center gap-3">
                        <Checkbox
                          checked={selectedOrders.includes(order.id)}
                          onCheckedChange={(checked) => handleOrderSelection(order.id, Boolean(checked))}
                          disabled={loading}
                          aria-label={`Select order for ${order.customer_name}`}
                          className="mr-1"
                        />
                        <button
                          onClick={() => toggleExpand(order.id)}
                          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border bg-background text-muted-foreground transition hover:text-foreground"
                          aria-label={isExpanded ? "Hide items" : "Show items"}
                        >
                          {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                        </button>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="truncate text-[15px] font-semibold text-[#0B1B33]">
                              {order.customer_name || order.customer_code}
                            </span>
                            {status === "approval" && (
                              <span className="rounded-md bg-[#FFEDD5] px-1.5 py-0.5 text-[11px] font-semibold text-[#C2410C]">Needs approval</span>
                            )}
                            {status === "failed" && (
                              <span className="rounded-md bg-[#FEE2E2] px-1.5 py-0.5 text-[11px] font-semibold text-[#B91C1C]">Validation failed</span>
                            )}
                            {!order.route_code && (
                              <Badge variant="destructive" className="text-[11px]">No route</Badge>
                            )}
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#64748B]">
                            <span className="font-mono">{order.order_number || `order-${order.id}`}</span>
                            <span className="font-semibold text-[#0B1B33]">{formatTaka(orderValue(order))}</span>
                            <span>
                              {order.items.length} item{order.items.length === 1 ? "" : "s"}
                              {!allItemsSelected && (
                                <span className="ml-1 rounded bg-[#FFEDD5] px-1 font-semibold text-[#C2410C]">
                                  {order.items.filter((item) => item.selected === false).length} left out
                                </span>
                              )}
                            </span>
                            <span>
                              Delivery {formatDate(order.delivery_date)}
                              {String(order.delivery_date).slice(0, 10) < today && (
                                <span className="ml-1 rounded bg-[#FEE2E2] px-1 font-semibold text-[#B91C1C]">overdue</span>
                              )}
                              {String(order.delivery_date).slice(0, 10) === today && (
                                <span className="ml-1 rounded bg-[#EAF2FC] px-1 font-semibold text-[#0C4CA1]">today</span>
                              )}
                            </span>
                            {(order.route_name || order.route_code) && <span>Route {order.route_name || order.route_code}</span>}
                            <span>PSO {order.pso_name || order.pso_code}</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex shrink-0 items-center gap-2">
                        {status === "approval" && canApproveException ? (
                          <Button type="button" variant="ntSecondary" className="!h-8" onClick={() => openApproveException(order)} disabled={loading}>
                            <ShieldCheck className="h-3.5 w-3.5" />
                            Approve
                          </Button>
                        ) : (
                          <Button
                            type="button"
                            variant="ntPrimary"
                            className="!h-8"
                            onClick={() => handleValidate(order)}
                            disabled={!canValidate || loading || validatingOrders.has(order.id) || savingSelection.has(order.id) || !someItemsSelected}
                            title={!canValidate ? noValidateReason : !someItemsSelected ? "Tick at least one item (open the order) to validate" : allItemsSelected ? (status === "failed" ? "Try validating again" : "Validate this order") : "Validate the ticked items only"}
                          >
                            {validatingOrders.has(order.id) ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                            {status === "failed" ? "Retry" : "Validate"}
                          </Button>
                        )}
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button type="button" variant="ntSecondary" className="!h-8 !px-2" aria-label="More actions" disabled={loading}>
                              <MoreHorizontal className="h-4 w-4" />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end" className="w-48">
                            <DropdownMenuItem disabled={!canEditOrders} onClick={() => handleEdit(order.id)}>
                              <Pencil className="mr-2 h-4 w-4" /> Edit order
                            </DropdownMenuItem>
                            <DropdownMenuItem onClick={() => toggleExpand(order.id)}>
                              <Package className="mr-2 h-4 w-4" /> {isExpanded ? "Hide items" : "Show items"}
                            </DropdownMenuItem>
                            <DropdownMenuItem onClick={() => navigate(`/orders/mis-report?memo_id=${order.id}`)}>
                              <FileBarChart className="mr-2 h-4 w-4" /> View in MIS Report
                            </DropdownMenuItem>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              disabled={!canCancelOrders}
                              className="text-[#B91C1C] focus:text-[#B91C1C]"
                              onClick={() => setCancellingOrder({ id: order.id, label: order.order_number || `order-${order.id}` })}
                            >
                              <Ban className="mr-2 h-4 w-4" /> Cancel order…
                            </DropdownMenuItem>
                            <DropdownMenuItem disabled={!canEditOrders} className="text-[#B91C1C] focus:text-[#B91C1C]" onClick={() => setDeletingOrderId(order.id)}>
                              <Trash2 className="mr-2 h-4 w-4" /> Delete order…
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                        <AlertDialog open={deletingOrderId === order.id} onOpenChange={(open) => !open && setDeletingOrderId(null)}>
                          <AlertDialogContent>
                            <AlertDialogHeader>
                              <AlertDialogTitle>Delete order</AlertDialogTitle>
                              <AlertDialogDescription>
                                Delete <strong>{order.order_number || `order-${order.id}`}</strong> for {order.customer_name}? This cannot be undone.
                                An order that already has a memo number cannot be deleted: cancel it instead.
                              </AlertDialogDescription>
                            </AlertDialogHeader>
                            <AlertDialogFooter>
                              <AlertDialogCancel onClick={() => setDeletingOrderId(null)}>Keep order</AlertDialogCancel>
                              <AlertDialogAction
                                onClick={() => handleDelete(order.id)}
                                className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
                                disabled={loading}
                              >
                                {loading ? (
                                  <>
                                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                                    Deleting...
                                  </>
                                ) : (
                                  "Delete"
                                )}
                              </AlertDialogAction>
                            </AlertDialogFooter>
                          </AlertDialogContent>
                        </AlertDialog>
                      </div>
                    </div>

                    {isExpanded && (
                      <ScrollArea className="px-4 pb-4">
                        <div className="overflow-hidden rounded-lg border">
                          <div className="grid grid-cols-9 bg-muted/50 px-4 py-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                            <span>Product code</span>
                            <span>Size</span>
                            <span className="text-right">Free goods</span>
                            <span className="text-right">Total Qty</span>
                            <span className="text-right">Unit Price</span>
                            <span className="text-right">Price - Dis.%</span>
                            <span className="text-right">Total Price</span>
                            <span className="text-right">Include</span>
                          </div>
                          <div className="divide-y">
                            {order.items.map((item) => {
                              const checked = item.selected !== false;
                              const freeGoods = Number(item.free_goods) || 0;
                              const quantity = Number(item.quantity) || 0;
                              const totalQty = Number(item.total_quantity) || (quantity + freeGoods);
                              // Safely convert prices to numbers
                              const parsePrice = (value: any): number => {
                                if (value === null || value === undefined || value === '') return 0;
                                if (typeof value === 'number') {
                                  return (!isNaN(value) && isFinite(value) && value >= 0) ? value : 0;
                                }
                                const num = Number(value);
                                return (!isNaN(num) && isFinite(num) && num >= 0) ? num : 0;
                              };
                              
                              // Get unit price, fallback to trade price
                              let unitPrice = parsePrice(item.unit_price);
                              if (unitPrice === 0) {
                                unitPrice = parsePrice(item.trade_price);
                              }
                              // Ensure it's always a number
                              unitPrice = typeof unitPrice === 'number' ? unitPrice : 0;
                              
                              const discountPercent = parsePrice(item.discount_percent);
                              const priceAfterDiscount = netUnitPrice(unitPrice, discountPercent);
                              // Free goods are not charged (SRS BR-PRICE).
                              const totalPrice = lineAmount(quantity, unitPrice, discountPercent);
                              
                              // Helper function to safely format numbers
                              const formatPrice = (value: any): string => {
                                const num = typeof value === 'number' ? value : Number(value);
                                if (typeof num !== 'number' || isNaN(num) || !isFinite(num)) {
                                  return '0.00';
                                }
                                return num.toFixed(2);
                              };
                              
                              return (
                                <div key={item.id} className="grid grid-cols-9 items-center gap-2 px-4 py-3 text-sm">
                                  <span className="font-mono text-xs text-muted-foreground">{item.product_code || (item as any).old_code || "—"}</span>
                                  <span>{item.pack_size || "—"}</span>
                                  <span className="text-right">{freeGoods}</span>
                                  <span className="text-right">{totalQty}</span>
                                  <span className="text-right">{formatTaka(unitPrice)}</span>
                                  <span className="text-right">{formatTaka(priceAfterDiscount)} ({discountPercent}%)</span>
                                  <span className="text-right font-medium">{formatTaka(totalPrice)}</span>
                                  <span className="flex justify-end">
                                    <Checkbox
                                      checked={checked}
                                      onCheckedChange={(value) => handleToggleItem(order, item.id, Boolean(value))}
                                      disabled={loading}
                                    />
                                  </span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </ScrollArea>
                    )}
                  </div>
                  </Fragment>
                );
              })}
            </div>
          )}
      </OrderPanel>
      <CancelOrdersDialog
        open={Boolean(cancellingOrder)}
        onOpenChange={(open) => !open && setCancellingOrder(null)}
        orders={cancellingOrder ? [cancellingOrder] : []}
        onCancelled={() => {
          setSelectedOrders((prev) => prev.filter((id) => id !== cancellingOrder?.id));
          loadOrders();
        }}
      />

      <AlertDialog open={Boolean(approvingOrder)} onOpenChange={(open) => !open && !approvingException && setApprovingOrder(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Approve exception</AlertDialogTitle>
            <AlertDialogDescription>
              Order <strong>{approvingOrder?.order_number || `order-${approvingOrder?.id}`}</strong> for{" "}
              <strong>{approvingOrder?.customer_name}</strong> needs approval (for example over the credit limit, overdue
              credit or a high value). Approving reserves its stock and lets it be printed and assigned. The reason is kept in the audit log.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1.5">
            <Label className="text-sm font-medium">Reason</Label>
            <Textarea
              value={approveReason}
              onChange={(e) => setApproveReason(e.target.value)}
              placeholder="e.g. Customer paid the old dues today; approved by depot manager"
              rows={3}
            />
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={approvingException}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => {
                e.preventDefault();
                handleApproveException();
              }}
              disabled={approvingException || !approveReason.trim()}
            >
              {approvingException ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Approving...
                </>
              ) : (
                "Approve"
              )}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </OrderPageShell>
  );
}
