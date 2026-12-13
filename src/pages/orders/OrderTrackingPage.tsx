import { useState, useEffect, KeyboardEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { apiEndpoints } from "@/lib/api";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileBarChart,
  FileText,
  History,
  Loader2,
  MapPinned,
  PackageSearch,
  Search,
  UserRound,
  X,
} from "lucide-react";
import { OrderPageShell, OrderPanel, fieldClass } from "@/components/orders/orderMgmtUi";
import {
  OrderLifecyclePipeline3D,
  formatTimestamp,
  getCurrentLifecycleDef,
  type LifecycleTrackingStep,
} from "@/components/orders/OrderLifecyclePipeline3D";
import { ORDER_LIFECYCLE_STEPS } from "@/lib/orderLifecycle";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";

interface TrackingDetails {
  customer_name?: string | null;
  customer_code?: string | null;
  depot_name?: string | null;
  depot_code?: string | null;
  route_code?: string | null;
  route_name?: string | null;
  pso_name?: string | null;
  pso_code?: string | null;
  order_date?: string | null;
  delivery_date?: string | null;
  order_amount?: number | null;
  products?: number | null;
  delivery_status?: string | null;
  collection_status?: string | null;
  loading_number?: string | null;
  delivery_person?: string | null;
  vehicle?: string | null;
  cash_due?: number | null;
  collected_amount?: number | null;
  still_owed?: number | null;
  deposits?: Array<{ deposit_number: string; deposit_date?: string | null; approved: boolean }>;
}

interface TrackingResponse {
  order_id: number;
  order_number?: string;
  memo_number?: string;
  route_code?: string;
  delivery_number?: string;
  current_status?: string;
  current_stage?: string;
  current_stage_label?: string;
  steps: LifecycleTrackingStep[];
  details?: TrackingDetails | null;
  history?: Array<{ at?: string | null; text: string; by?: string | null; detail?: string | null }>;
  next_action?: {
    text: string;
    who?: string | null;
    path?: string | null;
    path_label?: string | null;
    done?: boolean;
    problem?: boolean;
  } | null;
}

const RECENT_KEY = "dms.tracker.recent";
const readRecent = (): string[] => {
  try {
    const list = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
    return Array.isArray(list) ? list.filter((x) => typeof x === "string").slice(0, 6) : [];
  } catch {
    return [];
  }
};

const dateOnly = (value?: string | null) => {
  if (!value) return "—";
  const d = new Date(value.length <= 10 ? `${value}T00:00:00` : value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

function Fact({ label, value, tone }: { label: string; value?: React.ReactNode; tone?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-[11px] font-medium uppercase tracking-wide text-[#64748B] dark:text-[#A9B8CC]">{label}</p>
      <p className={cn("truncate text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]", tone)}>{value ?? "—"}</p>
    </div>
  );
}

export default function OrderTrackingPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [orderInput, setOrderInput] = useState(searchParams.get("q") || "");
  const [loading, setLoading] = useState(false);
  const [notFound, setNotFound] = useState<string | null>(null);
  const [tracking, setTracking] = useState<TrackingResponse | null>(null);
  const [recent, setRecent] = useState<string[]>(readRecent);

  useEffect(() => {
    document.title = "Order Tracker | Renata";
  }, []);

  const track = async (raw: string) => {
    const value = raw.trim();
    if (!value) return;
    setOrderInput(value);
    setLoading(true);
    setNotFound(null);
    try {
      const response = (await apiEndpoints.orderDeliveries.track(value)) as TrackingResponse;
      setTracking(response);
      setSearchParams({ q: value }, { replace: true });
      const next = [value, ...recent.filter((r) => r.toLowerCase() !== value.toLowerCase())].slice(0, 6);
      setRecent(next);
      localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch {
      setTracking(null);
      setNotFound(value);
    } finally {
      setLoading(false);
    }
  };

  // A link such as /orders/tracking?q=26000271 opens the order straight away.
  useEffect(() => {
    const q = searchParams.get("q");
    if (q) track(q);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onSearchKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") track(orderInput);
  };

  const clear = () => {
    setTracking(null);
    setNotFound(null);
    setOrderInput("");
    setSearchParams({}, { replace: true });
  };

  const currentDef = tracking ? getCurrentLifecycleDef(tracking.steps) : null;
  const completedSteps = tracking?.steps.filter((s) => s.status === "completed").length ?? 0;
  const stopped = tracking?.steps.some((s) => s.status === "blocked");
  const d = tracking?.details || {};
  const action = tracking?.next_action;

  return (
    <OrderPageShell>
      <OrderPanel className="space-y-2 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative w-full sm:w-96">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8AA0BE]" />
            <Input
              placeholder="Memo number (e.g. 26000271) or order number (order-278)"
              aria-label="Memo or order number"
              value={orderInput}
              onChange={(e) => setOrderInput(e.target.value)}
              onKeyDown={onSearchKeyDown}
              className={cn(fieldClass, "h-9 pl-8")}
              autoFocus
            />
          </div>
          <Button type="button" variant="ntPrimary" onClick={() => track(orderInput)} disabled={loading || !orderInput.trim()}>
            {loading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Search className="mr-2 h-4 w-4" />}
            Track
          </Button>
          {(tracking || notFound) && (
            <Button type="button" variant="ghost" className="text-[#0C4CA1]" onClick={clear}>
              <X className="mr-1 h-4 w-4" />
              Clear
            </Button>
          )}
        </div>
        {recent.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 text-xs text-[#64748B]">
            <History className="h-3.5 w-3.5" />
            Recent:
            {recent.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => track(r)}
                className="rounded-full border border-[#D5E1F2] bg-white px-2 py-0.5 font-medium text-[#0C4CA1] hover:bg-[#EAF2FC] dark:border-[#2C3B50] dark:bg-transparent dark:text-[#70ADFF]"
              >
                {r}
              </button>
            ))}
          </div>
        )}
      </OrderPanel>

      {notFound && !loading && (
        <OrderPanel className="flex flex-col items-center gap-2 py-8 text-center">
          <AlertTriangle className="h-8 w-8 text-[#C2410C]" />
          <p className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">No order found for "{notFound}"</p>
          <p className="max-w-md text-xs text-[#64748B]">
            Use the 8-digit memo number from the printed memo, or the order number shown in Review & Validate (for example order-278).
            Orders of another depot are not shown.
          </p>
        </OrderPanel>
      )}

      {tracking && (
        <div className="space-y-4">
          <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)] dark:border-[#2C3B50] dark:bg-[#151F30]">
            <CardHeader className="border-b border-[#D5E1F2] dark:border-[#2C3B50]">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <CardTitle className="text-xl font-bold text-[#0C4CA1] dark:text-[#70ADFF]">
                    {d.customer_name || tracking.order_number || `Order #${tracking.order_id}`}
                    {d.customer_code && <span className="ml-2 text-sm font-normal text-[#64748B]">({d.customer_code})</span>}
                  </CardTitle>
                  <div className="mt-2 flex flex-wrap gap-2 text-sm text-[#2C4A73] dark:text-[#A9B8CC]">
                    {tracking.memo_number && (
                      <span className="inline-flex items-center gap-1 rounded-md border border-[#D5E1F2] px-2 py-0.5 dark:border-[#2C3B50]">
                        <FileText className="h-3.5 w-3.5" />
                        Memo {tracking.memo_number}
                      </span>
                    )}
                    {tracking.order_number && (
                      <span className="inline-flex items-center gap-1 rounded-md border border-[#D5E1F2] px-2 py-0.5 dark:border-[#2C3B50]">
                        {tracking.order_number}
                      </span>
                    )}
                    {(d.route_name || tracking.route_code) && (
                      <span className="inline-flex items-center gap-1 rounded-md border border-[#D5E1F2] px-2 py-0.5 dark:border-[#2C3B50]">
                        <MapPinned className="h-3.5 w-3.5" />
                        {d.route_name || tracking.route_code}
                        {d.route_name && tracking.route_code ? ` (${tracking.route_code})` : ""}
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    className={cn(
                      "border-0 px-3 py-1 text-sm text-white shadow-md",
                      stopped ? "bg-[#B91C1C]" : action?.done ? "bg-[#047857]" : "bg-[#0C4CA1]",
                    )}
                  >
                    {stopped ? "Cancelled" : action?.done ? "Complete" : `At step ${currentDef?.id ?? ""}: ${currentDef?.title || tracking.current_stage_label}`}
                  </Badge>
                  <Badge variant="outline" className="border-[#0C4CA1]/40 text-[#0C4CA1] dark:text-[#70ADFF]">
                    {completedSteps} / {ORDER_LIFECYCLE_STEPS.length} done
                  </Badge>
                  <Button
                    type="button"
                    variant="ntSecondary"
                    className="!h-8"
                    onClick={() => navigate(`/orders/mis-report?memo_id=${tracking.order_id}`)}
                    disabled={!tracking.memo_number}
                    title={tracking.memo_number ? "Open this memo in the MIS Report" : "The MIS Report lists memos (after validation)"}
                  >
                    <FileBarChart className="mr-1 h-4 w-4" />
                    MIS Report
                  </Button>
                </div>
              </div>
            </CardHeader>
            {action && (
              <div
                className={cn(
                  "flex flex-wrap items-center gap-3 border-b px-6 py-3",
                  action.done && !action.problem
                    ? "border-[#BBF7D0] bg-[#F0FDF4] dark:border-[#14532D] dark:bg-[#052E1C]"
                    : action.problem
                      ? "border-[#FECACA] bg-[#FEF2F2] dark:border-[#7F1D1D] dark:bg-[#450A0A]"
                      : "border-[#D5E1F2] bg-[#F8FBFF] dark:border-[#2C3B50] dark:bg-[#1B283B]",
                )}
                role="status"
              >
                {action.done && !action.problem ? (
                  <CheckCircle2 className="h-5 w-5 shrink-0 text-[#047857]" />
                ) : action.problem ? (
                  <AlertTriangle className="h-5 w-5 shrink-0 text-[#B91C1C]" />
                ) : (
                  <ArrowRight className="h-5 w-5 shrink-0 text-[#0C4CA1]" />
                )}
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                    {action.done ? "Status" : "Next step"}
                    {action.who && <span className="normal-case"> · {action.who}</span>}
                  </p>
                  <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{action.text}</p>
                </div>
                {action.path && (
                  <Button type="button" variant="ntPrimary" className="!h-8" onClick={() => navigate(action.path!)}>
                    Open {action.path_label}
                    <ArrowRight className="ml-1 h-4 w-4" />
                  </Button>
                )}
              </div>
            )}
            <CardContent className="p-6 sm:p-8">
              <OrderLifecyclePipeline3D steps={tracking.steps} />
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-5">
            <OrderPanel className="space-y-4 p-5 lg:col-span-3">
              <h2 className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Order</h2>
              <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                <Fact label="Depot" value={d.depot_name || d.depot_code} />
                <Fact label="PSO" value={d.pso_name ? `${d.pso_name}${d.pso_code ? ` (${d.pso_code})` : ""}` : undefined} />
                <Fact label="Order date" value={dateOnly(d.order_date)} />
                <Fact label="Delivery date" value={dateOnly(d.delivery_date)} />
                <Fact label="Products" value={d.products ?? undefined} />
                <Fact label="Order amount" value={d.order_amount != null ? formatTaka(d.order_amount) : undefined} />
              </div>
              <h2 className="pt-1 text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Delivery</h2>
              <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                <Fact label="Delivery status" value={d.delivery_status} />
                <Fact label="Loading" value={d.loading_number} />
                <Fact
                  label="Delivery person"
                  value={d.delivery_person ? (
                    <span className="inline-flex items-center gap-1">
                      <UserRound className="h-3.5 w-3.5" />
                      {d.delivery_person}
                    </span>
                  ) : undefined}
                />
                <Fact label="Van" value={d.vehicle} />
              </div>
              <h2 className="pt-1 text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Money</h2>
              <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3">
                <Fact label="Cash due" value={d.cash_due != null ? formatTaka(d.cash_due) : "After delivery approval"} />
                <Fact label="Collection" value={d.collection_status} />
                <Fact label="Collected" value={d.collected_amount != null ? formatTaka(d.collected_amount) : undefined} tone="text-[#047857]" />
                <Fact
                  label="Still owed"
                  value={d.still_owed != null ? formatTaka(d.still_owed) : undefined}
                  tone={d.still_owed ? "text-[#C2410C]" : undefined}
                />
                <Fact
                  label="Deposit"
                  value={
                    d.deposits && d.deposits.length > 0
                      ? d.deposits.map((dep) => `${dep.deposit_number}${dep.approved ? " (approved)" : " (waiting)"}`).join(", ")
                      : undefined
                  }
                />
              </div>
            </OrderPanel>

            <OrderPanel className="p-5 lg:col-span-2">
              <h2 className="mb-3 text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">History</h2>
              {tracking.history && tracking.history.length > 0 ? (
                <ol className="relative space-y-3 border-l border-[#D5E1F2] pl-4 dark:border-[#2C3B50]">
                  {tracking.history.map((h, i) => (
                    <li key={`${h.at}-${i}`} className="relative">
                      <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-[#0C4CA1] dark:border-[#151F30]" />
                      <p className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{h.text}</p>
                      <p className="text-[11px] text-[#64748B]">
                        {formatTimestamp(h.at || undefined, "—")}
                        {h.by ? ` · ${h.by}` : ""}
                      </p>
                      {h.detail && <p className="mt-0.5 text-xs text-[#2C4A73] dark:text-[#A9B8CC]">{h.detail}</p>}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-sm text-[#64748B]">No steps recorded yet.</p>
              )}
            </OrderPanel>
          </div>
        </div>
      )}

      {!tracking && !loading && !notFound && (
        <OrderPanel className="grid place-items-center gap-3 py-14 text-center">
          <PackageSearch className="h-14 w-14 text-[#0C4CA1]/50" />
          <div className="max-w-md space-y-1">
            <p className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Find any order and see where it is</p>
            <p className="text-xs text-[#64748B] dark:text-[#A9B8CC]">
              Type the memo number from the printed memo, or the order number, and press Enter. You see every step it has passed,
              who did it and when, the money, and what has to happen next.
            </p>
          </div>
        </OrderPanel>
      )}
    </OrderPageShell>
  );
}
