import { useState, useEffect, useMemo } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useToast } from "@/hooks/use-toast";
import { api, apiEndpoints } from "@/lib/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Search,
  RefreshCw,
  ChevronDown,
  ChevronRight,
  Truck,
  User,
  Package,
  FileBarChart,
  CheckCircle2,
  Loader2,
  Coins,
  Printer,
  X,
  Info,
} from "lucide-react";
import { format } from "date-fns";
import { cn } from "@/lib/utils";
import { FilterSelect, OrderPageShell, OrderPanel, dialogContentClass, fieldClass, numberInputClass, panelClass, tableHeadClass } from "@/components/orders/orderMgmtUi";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { formatTaka } from "@/lib/format";
import { CardListSkeleton } from "@/components/ui/loading-skeletons";
import { useAuth } from "@/contexts/AuthContext";
import { DateQuickFilter } from "@/components/filters/DateQuickFilter";
import { ALL_DATES, matchesDate, type DateFilterValue } from "@/lib/dateFilter";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const collectionBadgeClass = (status: string) => {
  switch (status) {
    case "Fully Collected":
      return "bg-[#ECFDF5] text-[#047857]";
    case "Partially Collected":
      return "bg-[#FFEDD5] text-[#C2410C]";
    case "Postponed":
      return "bg-[#FEE2E2] text-[#B91C1C]";
    case "Pending":
      return "bg-[#EAF2FC] text-[#0C4CA1]";
    default:
      return "bg-[#F1F5F9] text-[#475569]";
  }
};

/** Plain words for a memo's collection status. */
const statusLabel = (status: string) => (status === "Pending" ? "Cash not taken yet" : status);

interface RemainingCashOrder {
  id: number;
  order_number?: string | null;
  memo_number?: string | null;
  customer_name: string;
  customer_code?: string | null;
  pso_name: string;
  pso_code?: string | null;
  collection_status: string;
  collected_amount: number;
  pending_amount: number;
  total_amount: number;
  recorded_amount?: number;
  collection_approved?: boolean;
  loading_number?: string | null;
  loading_date?: string | null;
  area?: string | null;
  assigned_employee_id?: number | null;
  assigned_employee_name?: string | null;
  assigned_employee_code?: string | null;
  assigned_vehicle_registration?: string | null;
}

interface LoadingGroup {
  loading_number: string;
  loading_date?: string | null;
  area?: string | null;
  employee_name?: string | null;
  employee_code?: string | null;
  vehicle_registration?: string | null;
  orders: RemainingCashOrder[];
  total_amount: number;
  /** Money already recorded (to collect: by the app or earlier; done: what was taken) */
  total_received: number;
  /** Done: what is left for Receivables */
  total_due: number;
}

interface CollectionMemo {
  memo_number: string;
  customer_name: string;
  collection_status: string;
  total_amount: number;
  collected_amount: number;
}

type Scope = "open" | "done";

const DONE_DAYS = 30;
const toAmount = (v: unknown) => {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : 0;
};
const round2 = (n: number) => Math.round(n * 100) / 100;
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export default function RemainingCashList() {
  const { hasPermission } = useAuth();
  const canCollectCash = hasPermission("billing.write");
  const navigate = useNavigate();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();

  useEffect(() => {
    document.title = "Cash Still Due | Renata";
  }, []);

  // Dashboard links pass ?status_filter=…; "Fully Collected" lives under Done.
  const urlStatus = searchParams.get("status_filter") || "";
  const [scope, setScope] = useState<Scope>(urlStatus === "Fully Collected" ? "done" : "open");
  const [statusFilter, setStatusFilter] = useState<string>(urlStatus && urlStatus !== "Fully Collected" ? urlStatus : "all");
  const [personFilter, setPersonFilter] = useState<string>("all");
  const [expandedLoadingNumbers, setExpandedLoadingNumbers] = useState<Record<string, boolean>>({});
  const [searchTerm, setSearchTerm] = useState("");
  const [dateFilter, setDateFilter] = useState<DateFilterValue>(ALL_DATES);
  const [selectedLoadingGroup, setSelectedLoadingGroup] = useState<LoadingGroup | null>(null);
  const [collectionMemos, setCollectionMemos] = useState<CollectionMemo[]>([]);
  const [isCollecting, setIsCollecting] = useState(false);
  const [printingReceipt, setPrintingReceipt] = useState<string | null>(null);

  const listQuery = (s: Scope) => ({
    queryKey: ['remaining-cash-list', s],
    queryFn: async () => {
      const result = await apiEndpoints.orders.getRemainingCashList(s === "done" ? { scope: s, days: DONE_DAYS } : { scope: s });
      const rows = Array.isArray(result) ? result : (result?.data || []);
      return rows as RemainingCashOrder[];
    },
  });
  const openQuery = useQuery(listQuery("open"));
  const doneQuery = useQuery({ ...listQuery("done"), enabled: scope === "done" });
  const active = scope === "open" ? openQuery : doneQuery;
  const orders: RemainingCashOrder[] = active.data || [];
  const loading = active.isLoading;

  const people = useMemo(() => {
    const map = new Map<string, string>();
    orders.forEach((o) => {
      if (o.assigned_employee_name) {
        map.set(String(o.assigned_employee_id ?? o.assigned_employee_name), `${o.assigned_employee_name}${o.assigned_employee_code ? ` (${o.assigned_employee_code})` : ""}`);
      }
    });
    return [...map.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [orders]);

  const searchedOrders = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    return orders.filter((order) => {
      if (statusFilter !== "all" && order.collection_status !== statusFilter) return false;
      if (personFilter !== "all" && String(order.assigned_employee_id ?? order.assigned_employee_name) !== personFilter) return false;
      if (!term) return true;
      return [order.memo_number, order.order_number, order.customer_name, order.customer_code, order.loading_number, order.assigned_employee_name, order.area]
        .some((v) => (v || "").toLowerCase().includes(term));
    });
  }, [orders, statusFilter, personFilter, searchTerm]);
  const filteredOrders = useMemo(
    () => searchedOrders.filter((order) => matchesDate(order.loading_date, dateFilter, "past")),
    [searchedOrders, dateFilter],
  );

  const loadingGroups = useMemo(() => {
    const groups: Record<string, LoadingGroup> = {};
    filteredOrders.forEach((order) => {
      const loadingNo = order.loading_number || `UNASSIGNED-${order.id}`;
      const g =
        groups[loadingNo] ||
        (groups[loadingNo] = {
          loading_number: loadingNo,
          loading_date: order.loading_date || null,
          area: order.area || null,
          employee_name: order.assigned_employee_name || null,
          employee_code: order.assigned_employee_code || null,
          vehicle_registration: order.assigned_vehicle_registration || null,
          orders: [],
          total_amount: 0,
          total_received: 0,
          total_due: 0,
        });
      g.orders.push(order);
      g.total_amount += toAmount(order.total_amount);
      g.total_received += scope === "open" ? toAmount(order.recorded_amount) : toAmount(order.collected_amount);
      g.total_due += toAmount(order.pending_amount);
    });
    return Object.values(groups).sort((a, b) => {
      const dateA = a.loading_date ? new Date(a.loading_date).getTime() : 0;
      const dateB = b.loading_date ? new Date(b.loading_date).getTime() : 0;
      return dateB - dateA || b.loading_number.localeCompare(a.loading_number);
    });
  }, [filteredOrders, scope]);

  const openTotals = useMemo(() => {
    const rows = openQuery.data || [];
    return {
      loadings: new Set(rows.map((o) => o.loading_number)).size,
      amount: rows.reduce((s, o) => s + toAmount(o.total_amount), 0),
    };
  }, [openQuery.data]);

  const filtersActive = statusFilter !== "all" || personFilter !== "all" || searchTerm.trim() !== "" || dateFilter.preset !== "all";
  const clearFilters = () => {
    setDateFilter(ALL_DATES);
    setStatusFilter("all");
    setPersonFilter("all");
    setSearchTerm("");
  };

  const toggleExpand = (loadingNumber: string) => {
    setExpandedLoadingNumbers((prev) => ({ ...prev, [loadingNumber]: !prev[loadingNumber] }));
  };

  const getStatusBadge = (status: string) => (
    <span className={cn("rounded-md px-1.5 py-0.5 text-[11px] font-semibold", collectionBadgeClass(status))}>
      {statusLabel(status)}
    </span>
  );

  // Always opens the dialog: nothing is recorded without the cashier confirming the amounts.
  const openCollect = (group: LoadingGroup) => {
    setSelectedLoadingGroup(group);
    setCollectionMemos(
      group.orders.map((order) => ({
        memo_number: order.memo_number || order.order_number || `order-${order.id}`,
        customer_name: order.customer_name,
        collection_status: order.collection_status,
        total_amount: toAmount(order.total_amount),
        // The full amount is proposed; an amount the app already recorded is kept
        collected_amount: toAmount(order.collected_amount),
      })),
    );
  };

  const setReceived = (memoNumber: string, value: number) => {
    setCollectionMemos((prev) =>
      prev.map((memo) =>
        memo.memo_number === memoNumber
          ? { ...memo, collected_amount: round2(Math.min(Math.max(0, value), memo.total_amount)) }
          : memo,
      ),
    );
  };

  const dialogTotals = useMemo(() => {
    const total = collectionMemos.reduce((s, m) => s + m.total_amount, 0);
    const received = collectionMemos.reduce((s, m) => s + m.collected_amount, 0);
    return { total, received, due: Math.max(0, total - received) };
  }, [collectionMemos]);

  const printMoneyReceipt = async (loadingNumber: string) => {
    setPrintingReceipt(loadingNumber);
    try {
      await api.download(`/orders/money-receipt/${encodeURIComponent(loadingNumber)}`, `Money_Receipt_${loadingNumber}.pdf`);
    } catch (error: any) {
      toast({ title: "Money receipt not printed", description: error?.message || "Could not make the receipt.", variant: "destructive" });
    } finally {
      setPrintingReceipt(null);
    }
  };

  const handleCollect = async () => {
    const group = selectedLoadingGroup;
    if (!group) return;
    setIsCollecting(true);
    try {
      await apiEndpoints.orders.collectRemainingCash(group.loading_number, {
        memos: collectionMemos.map((memo) => ({
          memo_number: memo.memo_number,
          collected_amount: memo.collected_amount,
          remaining_amount: round2(memo.total_amount - memo.collected_amount),
        })),
      });
      toast({
        title: `Cash taken for loading ${group.loading_number}`,
        description:
          `${formatTaka(dialogTotals.received)} received from ${group.employee_name || "the delivery person"}.` +
          (dialogTotals.due > 0.004 ? ` ${formatTaka(dialogTotals.due)} is still owed and is followed up in Receivables.` : "") +
          " The money receipt is downloading. Next: deposit the cash (Billing → Deposits).",
      });
      setSelectedLoadingGroup(null);
      setCollectionMemos([]);
      queryClient.invalidateQueries({ queryKey: ['remaining-cash-list'] });
      await printMoneyReceipt(group.loading_number);
    } catch (error: any) {
      toast({ title: "Cash not recorded", description: error?.message || "Please try again.", variant: "destructive" });
    } finally {
      setIsCollecting(false);
    }
  };

  const formatDate = (dateString?: string | null) => {
    if (!dateString) return "—";
    try {
      return format(new Date(dateString), "MMM dd, yyyy");
    } catch {
      return dateString;
    }
  };

  const tabs: Array<{ key: Scope; label: string; count?: number }> = [
    { key: "open", label: "To collect", count: openTotals.loadings },
    { key: "done", label: `Done (last ${DONE_DAYS} days)` },
  ];

  const amount = (label: string, value: number, tone: string) => (
    <span className="whitespace-nowrap">
      {label} <span className={cn("font-semibold tabular-nums", tone)}>{formatTaka(value)}</span>
    </span>
  );

  return (
    <OrderPageShell>
      <OrderPanel className="space-y-3 p-3">
        <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Cash still due">
          {tabs.map((tab) => {
            const isActive = scope === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setScope(tab.key)}
                className={cn(
                  "flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold transition-colors",
                  isActive
                    ? "border-[#0C4CA1] bg-[#0C4CA1] text-white"
                    : "border-[#D5E1F2] bg-white text-[#2C4A73] hover:bg-[#EAF2FC] dark:border-[#2C3B50] dark:bg-transparent dark:text-[#A9B8CC]",
                )}
              >
                {tab.label}
                {tab.count !== undefined && (
                  <span className={cn("rounded-full px-1.5 text-[11px]", isActive ? "bg-white/20 text-white" : "bg-[#EAF2FC] text-[#0C4CA1]")}>
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
          {scope === "open" && openTotals.loadings > 0 && (
            <span className="text-xs text-[#2C4A73] dark:text-[#A9B8CC]">
              Cash expected from delivery persons: <span className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{formatTaka(openTotals.amount)}</span>
            </span>
          )}
        </div>
        <DateQuickFilter label="Loading date" direction="past" dates={searchedOrders.map((o) => o.loading_date)} value={dateFilter} onChange={setDateFilter} />
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative w-64 shrink-0">
            <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
            <Input
              aria-label="Search"
              placeholder="Search loading, memo, shop, person..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className={cn(fieldClass, "h-8 pl-8")}
            />
          </div>
          <FilterSelect
            label="Delivery person"
            value={personFilter}
            onValueChange={setPersonFilter}
            placeholder="All delivery persons"
            icon={User}
            triggerClassName="w-[14rem] min-w-0"
            items={[
              { value: "all", label: "All delivery persons", icon: User },
              ...people.map(([value, label]) => ({ value, label, icon: User })),
            ]}
          />
          <FilterSelect
            label="Memo status"
            value={statusFilter}
            onValueChange={setStatusFilter}
            placeholder="All memo statuses"
            icon={Coins}
            triggerClassName="w-[12rem] min-w-0"
            items={[
              { value: "all", label: "All memo statuses", icon: Coins },
              ...(scope === "open"
                ? [{ value: "Pending", label: "Cash not taken yet", icon: Coins }]
                : [{ value: "Fully Collected", label: "Fully Collected", icon: CheckCircle2 }]),
              { value: "Partially Collected", label: "Partially Collected", icon: Coins },
              { value: "Postponed", label: "Postponed", icon: Coins },
            ]}
          />
          {filtersActive && (
            <Button type="button" variant="ghost" className="!h-8 text-[#0C4CA1]" onClick={clearFilters}>
              <X className="mr-1 h-4 w-4" />
              Clear filters
            </Button>
          )}
          <Button type="button" variant="ntSecondary" className="!h-8 ml-auto" onClick={() => active.refetch()}>
            <RefreshCw className={cn("h-3.5 w-3.5", active.isFetching && "animate-spin")} />
            Refresh
          </Button>
        </div>
        {scope === "open" && !canCollectCash && (
          <p className="flex items-center gap-2 text-xs text-[#2C4A73] dark:text-[#A9B8CC]">
            <Info className="h-3.5 w-3.5 shrink-0" />
            You can see the cash still due here. Taking cash from delivery persons is done by billing or a depot manager.
          </p>
        )}
      </OrderPanel>

      <div className="space-y-2">
        {loading ? (
          <CardListSkeleton rows={5} />
        ) : loadingGroups.length === 0 ? (
          <OrderPanel className="flex flex-col items-center gap-2 py-10 text-center">
            <Package className="h-8 w-8 text-[#94A3B8]" />
            {filtersActive ? (
              <>
                <p className="text-sm text-[#64748B]">No loadings match the search or filters.</p>
                <Button type="button" variant="ntSecondary" className="!h-8" onClick={clearFilters}>Clear filters</Button>
              </>
            ) : scope === "open" ? (
              <>
                <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">No cash to collect</p>
                <p className="max-w-md text-sm text-[#64748B]">
                  A loading appears here after its delivery is approved in Approve Deliveries. Cash the app already recorded is approved in Approve Collections.
                </p>
              </>
            ) : (
              <p className="text-sm text-[#64748B]">No cash taken in the last {DONE_DAYS} days.</p>
            )}
          </OrderPanel>
        ) : (
          loadingGroups.map((group) => {
            const isExpanded = expandedLoadingNumbers[group.loading_number];
            const busyHere = isCollecting && selectedLoadingGroup?.loading_number === group.loading_number;
            return (
              <div key={group.loading_number} className={cn(panelClass, "overflow-hidden")}>
                <div className="flex items-center gap-2 px-3 py-2">
                  <button
                    type="button"
                    onClick={() => toggleExpand(group.loading_number)}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left hover:opacity-90"
                    aria-expanded={isExpanded}
                    aria-label={isExpanded ? "Hide memos" : "Show memos"}
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-[#D5E1F2] text-[#64748B] dark:border-[#2C3B50]">
                      {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{group.loading_number}</span>
                        {group.area && (
                          <span className="rounded-md bg-[#EAF2FC] px-1.5 py-0.5 text-[11px] font-semibold text-[#0C4CA1]">{group.area}</span>
                        )}
                        {scope === "done" &&
                          (group.total_due > 0.004 ? (
                            <span className="rounded-md bg-[#FFEDD5] px-1.5 py-0.5 text-[11px] font-semibold text-[#C2410C]">
                              Part paid · rest in Receivables
                            </span>
                          ) : (
                            <span className="rounded-md bg-[#ECFDF5] px-1.5 py-0.5 text-[11px] font-semibold text-[#047857]">Fully collected</span>
                          ))}
                      </span>
                      <span className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[12px] text-[#64748B]">
                        <span>{formatDate(group.loading_date)}</span>
                        {group.employee_name && (
                          <span className="inline-flex items-center gap-1">
                            <User className="h-3 w-3" />
                            {group.employee_name} {group.employee_code ? `(${group.employee_code})` : ""}
                          </span>
                        )}
                        {group.vehicle_registration && (
                          <span className="inline-flex items-center gap-1">
                            <Truck className="h-3 w-3" />
                            {group.vehicle_registration}
                          </span>
                        )}
                        <span>{plural(group.orders.length, "memo")}</span>
                      </span>
                    </span>
                    <span className="hidden shrink-0 flex-col items-end gap-0.5 text-[12px] text-[#64748B] md:flex">
                      {scope === "open" ? (
                        <>
                          {amount("To collect", group.total_amount - group.total_received, "text-[#0B1B33] dark:text-[#F1F5F9]")}
                          {group.total_received > 0.004 && amount("Already recorded", group.total_received, "text-[#047857]")}
                        </>
                      ) : (
                        <>
                          {amount("Received", group.total_received, "text-[#047857]")}
                          {group.total_due > 0.004 && amount("Still owed", group.total_due, "text-[#C2410C]")}
                        </>
                      )}
                    </span>
                  </button>
                  {scope === "open" ? (
                    <span title={canCollectCash ? undefined : "Only billing or a depot manager can take cash"} className="inline-flex">
                      <Button
                        type="button"
                        variant="ntPrimary"
                        className="!h-8 shrink-0"
                        onClick={() => openCollect(group)}
                        disabled={!canCollectCash || busyHere}
                      >
                        {busyHere ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Coins className="h-3.5 w-3.5" />}
                        Take cash
                      </Button>
                    </span>
                  ) : (
                    <Button
                      type="button"
                      variant="ntSecondary"
                      className="!h-8 shrink-0"
                      onClick={() => printMoneyReceipt(group.loading_number)}
                      disabled={printingReceipt === group.loading_number}
                    >
                      {printingReceipt === group.loading_number ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Printer className="h-3.5 w-3.5" />}
                      Receipt
                    </Button>
                  )}
                </div>
                <div className="flex flex-wrap justify-end gap-x-4 px-3 pb-2 text-[12px] text-[#64748B] md:hidden">
                  {scope === "open"
                    ? amount("To collect", group.total_amount - group.total_received, "text-[#0B1B33] dark:text-[#F1F5F9]")
                    : amount("Received", group.total_received, "text-[#047857]")}
                </div>

                {isExpanded && (
                  <div className="border-t border-[#D5E1F2] px-3 py-2.5 dark:border-[#2C3B50]">
                    <div className="overflow-hidden rounded-lg border border-[#D5E1F2] dark:border-[#2C3B50]">
                      <Table>
                        <TableHeader>
                          <TableRow className="hover:bg-transparent">
                            <TableHead className={tableHeadClass}>Memo</TableHead>
                            <TableHead className={tableHeadClass}>Shop</TableHead>
                            <TableHead className={tableHeadClass}>Status</TableHead>
                            <TableHead className={cn(tableHeadClass, "text-right")}>Memo amount</TableHead>
                            <TableHead className={cn(tableHeadClass, "text-right")}>{scope === "open" ? "Recorded" : "Received"}</TableHead>
                            <TableHead className={cn(tableHeadClass, "text-right")}>{scope === "open" ? "To collect" : "Still owed"}</TableHead>
                            <TableHead className={tableHeadClass} />
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {group.orders.map((order) => {
                            const received = scope === "open" ? toAmount(order.recorded_amount) : toAmount(order.collected_amount);
                            const rest = scope === "open" ? toAmount(order.total_amount) - received : toAmount(order.pending_amount);
                            return (
                              <TableRow key={order.id} className="text-[13px]">
                                <TableCell className="font-mono font-semibold">{order.memo_number || order.order_number || `order-${order.id}`}</TableCell>
                                <TableCell>
                                  {order.customer_name}
                                  {order.customer_code && <span className="text-[#94A3B8]"> ({order.customer_code})</span>}
                                </TableCell>
                                <TableCell>{getStatusBadge(order.collection_status)}</TableCell>
                                <TableCell className="text-right tabular-nums">{formatTaka(order.total_amount)}</TableCell>
                                <TableCell className="text-right tabular-nums text-[#047857]">{formatTaka(received)}</TableCell>
                                <TableCell className={cn("text-right font-medium tabular-nums", rest > 0.004 ? "text-[#C2410C]" : "")}>{formatTaka(rest)}</TableCell>
                                <TableCell className="w-10 text-right">
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    className="h-7 w-7"
                                    onClick={() => navigate(`/orders/mis-report?memo_id=${order.id}`)}
                                    aria-label="View in MIS Report"
                                    title="View in MIS Report"
                                  >
                                    <FileBarChart className="h-4 w-4" />
                                  </Button>
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      <Dialog
        open={selectedLoadingGroup !== null}
        onOpenChange={(open) => {
          if (isCollecting || open) return;
          setSelectedLoadingGroup(null);
          setCollectionMemos([]);
        }}
      >
        <DialogContent
          className={cn(dialogContentClass, "max-w-[860px]")}
          onPointerDownOutside={(event) => {
            if (isCollecting) event.preventDefault();
          }}
          onEscapeKeyDown={(event) => {
            if (isCollecting) event.preventDefault();
          }}
        >
          <div className="border-b border-[#D5E1F2] px-5 py-4 dark:border-[#2C3B50]">
            <DialogHeader className="space-y-1 pr-6 text-left">
              <DialogTitle className="text-base font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">
                Take cash for loading {selectedLoadingGroup?.loading_number}
              </DialogTitle>
              <DialogDescription className="text-sm leading-relaxed text-[#64748B]">
                Count the cash {selectedLoadingGroup?.employee_name || "the delivery person"} hands in and enter what was received for each memo.
                Anything not received stays owed by the shop and is followed up in Receivables.
              </DialogDescription>
            </DialogHeader>
          </div>

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4">
            <div className="overflow-hidden rounded-xl border border-[#D5E1F2] dark:border-[#2C3B50]">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className={tableHeadClass}>Memo</TableHead>
                    <TableHead className={tableHeadClass}>Shop</TableHead>
                    <TableHead className={cn(tableHeadClass, "text-right")}>Memo amount</TableHead>
                    <TableHead className={cn(tableHeadClass, "text-right")}>Cash received</TableHead>
                    <TableHead className={cn(tableHeadClass, "text-right")}>Still owed</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {collectionMemos.map((memo) => {
                    const owed = round2(memo.total_amount - memo.collected_amount);
                    return (
                      <TableRow key={memo.memo_number} className="hover:bg-[#F8FAFC] dark:hover:bg-[#1B283B]">
                        <TableCell className="font-mono text-[13px] font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{memo.memo_number}</TableCell>
                        <TableCell className="text-[13px]">{memo.customer_name}</TableCell>
                        <TableCell className="text-right text-[13px] font-medium tabular-nums">{formatTaka(memo.total_amount)}</TableCell>
                        <TableCell className="text-right">
                          <div className="flex items-center justify-end gap-1">
                            <button
                              type="button"
                              className="rounded px-1.5 py-0.5 text-[11px] font-semibold text-[#0C4CA1] hover:bg-[#EAF2FC] dark:text-[#70ADFF]"
                              onClick={() => setReceived(memo.memo_number, memo.total_amount)}
                              disabled={isCollecting}
                            >
                              Full
                            </button>
                            <button
                              type="button"
                              className="rounded px-1.5 py-0.5 text-[11px] font-semibold text-[#64748B] hover:bg-[#F1F5F9] dark:hover:bg-[#1B283B]"
                              onClick={() => setReceived(memo.memo_number, 0)}
                              disabled={isCollecting}
                            >
                              None
                            </button>
                            <Input
                              type="number"
                              min="0"
                              max={memo.total_amount}
                              step="0.01"
                              value={memo.collected_amount}
                              onChange={(e) => setReceived(memo.memo_number, parseFloat(e.target.value) || 0)}
                              className={cn(fieldClass, numberInputClass, "h-8 w-28 text-right")}
                              disabled={isCollecting}
                              aria-label={`Cash received for memo ${memo.memo_number}`}
                            />
                          </div>
                        </TableCell>
                        <TableCell className={cn("text-right text-[13px] font-medium tabular-nums", owed > 0.004 ? "text-[#C2410C]" : "text-[#64748B]")}>
                          {formatTaka(owed)}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                  <TableRow className="bg-[#F8FBFF] font-semibold hover:bg-[#F8FBFF] dark:bg-[#1B283B]">
                    <TableCell colSpan={2} className="text-[13px]">Total ({plural(collectionMemos.length, "memo")})</TableCell>
                    <TableCell className="text-right text-[13px] tabular-nums">{formatTaka(dialogTotals.total)}</TableCell>
                    <TableCell className="text-right text-[13px] tabular-nums text-[#047857]">{formatTaka(dialogTotals.received)}</TableCell>
                    <TableCell className="text-right text-[13px] tabular-nums text-[#C2410C]">{formatTaka(dialogTotals.due)}</TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
            <p className="text-[12px] text-[#64748B]">
              The cash received must match the cash in hand. A money receipt downloads when you confirm.
            </p>
          </div>

          <DialogFooter className="border-t border-[#D5E1F2] px-5 py-3 dark:border-[#2C3B50]">
            <Button
              type="button"
              variant="ntSecondary"
              onClick={() => {
                setSelectedLoadingGroup(null);
                setCollectionMemos([]);
              }}
              disabled={isCollecting}
            >
              Back
            </Button>
            <Button type="button" variant="ntPrimary" onClick={handleCollect} disabled={isCollecting}>
              {isCollecting ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
              {isCollecting ? "Recording..." : `Confirm ${formatTaka(dialogTotals.received)} received`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </OrderPageShell>
  );
}
