import { useMemo, useState, type ReactNode } from "react";
import { motion, useReducedMotion } from "framer-motion";
import { format } from "date-fns";
import { CheckCircle2, Loader2, Undo2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useToast } from "@/hooks/use-toast";
import { apiEndpoints } from "@/lib/api";
import { ThemeScope } from "@/components/theme/ThemeScope";
import { DataTable, type DataTableColumn } from "@/components/data-table";
import { dialogContentClass } from "@/components/orders/orderMgmtUi";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";
import { DateQuickFilter } from "@/components/filters/DateQuickFilter";
import { ALL_DATES, matchesDate, type DateFilterValue } from "@/lib/dateFilter";

/**
 * Delivery returns: goods that came back undelivered on a loading (partial or not delivered memos).
 * They stay reserved until the depot counts them here; verifying puts the received quantity back
 * into available stock and writes off anything missing.
 */
interface DeliveryReturn {
  id: number;
  verification_number: string;
  order_id: number;
  memo_number?: string | null;
  customer_name?: string | null;
  loading_number?: string | null;
  depot_name?: string | null;
  product_code?: string | null;
  product_name?: string | null;
  batch_no: string;
  expected_return_quantity: number | string;
  received_quantity: number | string;
  status: "REQUESTED" | "VERIFIED";
  remarks?: string | null;
  created_at: string;
  verified_at?: string | null;
  verified_by_name?: string | null;
}

type ReturnRow = DeliveryReturn & { sl: number };

const fieldClass =
  "h-10 rounded-lg border border-[#D5E1F2] bg-white text-[13px] shadow-none focus:ring-0 focus-visible:border-[#0C4CA1] focus-visible:ring-2 focus-visible:ring-[#0C4CA1]/20 dark:border-[#2C3B50] dark:bg-[#151F30]";
const labelClass = "text-[13px] font-medium text-[#0B1B33] dark:text-[#F1F5F9]";
const selectPanelClass = "nt-select-panel z-[200] rounded-xl border p-1 shadow-lg";
const selectItemClass = "cursor-pointer rounded-md py-2 pl-8 pr-3 text-[13px] leading-snug";

const qty = (value: number | string | null | undefined) => Number(value || 0);

function ActionIconButton({
  label,
  onClick,
  className,
  disabled,
  children,
}: {
  label: string;
  onClick: () => void;
  className?: string;
  disabled?: boolean;
  children: ReactNode;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={disabled}
          onClick={onClick}
          aria-label={label}
          className={cn("h-8 w-8 rounded-md p-0", className)}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="top">{label}</TooltipContent>
    </Tooltip>
  );
}

export default function DeliveryReturns() {
  const { hasPermission } = useAuth();
  // Warehouse staff or a manager count returns (same rule as the server).
  const canApproveStock = hasPermission("inventory.approve") || hasPermission("inventory.write");
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const reduceMotion = useReducedMotion();
  const [statusFilter, setStatusFilter] = useState<string>("REQUESTED");
  const [dateFilter, setDateFilter] = useState<DateFilterValue>(ALL_DATES);
  const [selected, setSelected] = useState<DeliveryReturn | null>(null);
  const [receivedQty, setReceivedQty] = useState("");
  const [remarks, setRemarks] = useState("");

  const { data: returns = [], isLoading } = useQuery({
    queryKey: ["delivery-returns", statusFilter],
    queryFn: async () => {
      const response = await apiEndpoints.deliveryReturns.getAll(statusFilter === "ALL" ? {} : { status: statusFilter });
      return (Array.isArray(response) ? response : response?.data || []) as DeliveryReturn[];
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (row: DeliveryReturn) =>
      apiEndpoints.deliveryReturns.verify(row.id, {
        received_quantity: Number(receivedQty),
        remarks: remarks.trim() || undefined,
      }),
    onSuccess: (_data, row) => {
      const shortfall = qty(row.expected_return_quantity) - Number(receivedQty);
      toast({
        title: "Return verified",
        description:
          shortfall > 0
            ? `${receivedQty} back in stock; ${shortfall} written off as missing.`
            : `${receivedQty} back in stock for batch ${row.batch_no}.`,
      });
      setSelected(null);
      queryClient.invalidateQueries({ queryKey: ["delivery-returns"] });
    },
    onError: (error: any) => {
      toast({ title: "Unable to verify return", description: error?.message || "Please try again later.", variant: "destructive" });
    },
  });

  const openVerify = (row: DeliveryReturn) => {
    setSelected(row);
    setReceivedQty(String(qty(row.expected_return_quantity)));
    setRemarks("");
  };

  const expected = selected ? qty(selected.expected_return_quantity) : 0;
  const received = Number(receivedQty);
  const receivedValid = receivedQty.trim() !== "" && Number.isFinite(received) && received >= 0 && received <= expected;

  const pendingQuantity = useMemo(
    () => returns.filter((row) => row.status === "REQUESTED").reduce((sum, row) => sum + qty(row.expected_return_quantity), 0),
    [returns],
  );

  const tableRows: ReturnRow[] = returns.map((row, index) => ({ ...row, sl: index + 1 }));

  const columns: DataTableColumn<ReturnRow>[] = [
    { key: "sl", label: "SL", className: "w-12 tabular-nums text-[#64748B]" },
    {
      key: "verification_number",
      label: "Return no.",
      render: (val) => <span className="font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{String(val || "—")}</span>,
    },
    { key: "loading_number", label: "Loading", className: "font-mono text-xs", render: (val) => String(val || "—") },
    {
      key: "memo_number",
      label: "Memo",
      render: (val, row) => (
        <span>
          <span className="font-mono text-xs">{String(val || "—")}</span>
          {row.customer_name ? <span className="block text-[12px] text-[#64748B]">{row.customer_name}</span> : null}
        </span>
      ),
    },
    {
      key: "product_name",
      label: "Product",
      render: (val, row) => (
        <span>
          {String(val || "—")}
          {row.product_code ? <span className="block font-mono text-[11px] text-[#64748B]">{row.product_code}</span> : null}
        </span>
      ),
    },
    { key: "batch_no", label: "Batch no.", className: "font-mono text-xs" },
    {
      key: "expected_return_quantity",
      label: "Returned qty",
      align: "right",
      className: "tabular-nums",
      render: (val) => qty(val as number).toLocaleString(),
    },
    {
      key: "received_quantity",
      label: "Received qty",
      align: "right",
      className: "tabular-nums",
      render: (val, row) => (row.status === "VERIFIED" ? qty(val as number).toLocaleString() : "—"),
    },
    {
      key: "status",
      label: "Status",
      render: (val, row) => {
        const verified = val === "VERIFIED";
        return (
          <span
            className={cn(
              "inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold",
              verified
                ? "bg-[#ECFDF5] text-[#15803D] dark:bg-[#052E1C] dark:text-[#4ADE80]"
                : "bg-[#F1F5F9] text-[#475569] dark:bg-[#1B283B] dark:text-[#A9B8CC]",
            )}
            title={verified && row.verified_by_name ? `Verified by ${row.verified_by_name}` : undefined}
          >
            {verified ? "Verified" : "Waiting"}
          </span>
        );
      },
    },
    {
      key: "created_at",
      label: "Date",
      className: "whitespace-nowrap tabular-nums",
      render: (val) => (val ? format(new Date(String(val)), "dd MMM yyyy") : "—"),
    },
    {
      key: "id",
      label: "Actions",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) => (
        <div className="flex justify-end gap-0.5">
          <ActionIconButton
            label={canApproveStock ? "Verify return" : "Only warehouse staff or a depot manager can count returns"}
            disabled={row.status !== "REQUESTED" || !canApproveStock}
            onClick={() => openVerify(row)}
            className="text-[#16A34A] hover:bg-[#ECFDF5] hover:text-[#15803D]"
          >
            <CheckCircle2 className="h-4 w-4" />
          </ActionIconButton>
        </div>
      ),
    },
  ];

  const sectionMotion = {
    initial: reduceMotion ? false : { opacity: 0, y: 6 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: reduceMotion ? 0 : 0.18 },
  };

  return (
    <ThemeScope className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="flex min-h-0 min-w-0 w-full flex-1 flex-col gap-3 overflow-x-hidden">
        <motion.div {...sectionMotion} className="nt-form shrink-0">
          <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
            <div className="w-[180px] max-w-full space-y-1">
              <Label className={labelClass}>Status</Label>
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className={cn("w-full", fieldClass)}>
                  <SelectValue placeholder="All statuses" />
                </SelectTrigger>
                <SelectContent className={selectPanelClass}>
                  <SelectItem value="REQUESTED" className={selectItemClass}>
                    Waiting to verify
                  </SelectItem>
                  <SelectItem value="VERIFIED" className={selectItemClass}>
                    Verified
                  </SelectItem>
                  <SelectItem value="ALL" className={selectItemClass}>
                    All statuses
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>
            <p className="ml-auto pb-1 text-[13px] text-[#64748B]">
              Waiting quantity{" "}
              <span className="font-semibold tabular-nums text-[#0B1B33] dark:text-[#F1F5F9]">{pendingQuantity.toLocaleString()}</span>
            </p>
          </div>
        </motion.div>

        <motion.div {...sectionMotion} className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <DataTable
            className="min-h-0 min-w-0 flex-1 overflow-hidden"
            title="Delivery returns"
            description="Goods that came back undelivered on a loading. Count them in to return them to stock."
            toolbarIcon={<Undo2 className="h-4 w-4" />}
            filterBar={
              <DateQuickFilter label="Date" direction="past" dates={tableRows.map((r) => r.created_at)} value={dateFilter} onChange={setDateFilter} />
            }
            data={tableRows.filter((r) => matchesDate(r.created_at, dateFilter, "past"))}
            columns={columns}
            loading={isLoading}
            getRowId={(row) => row.id}
            resetPageKey={`${statusFilter}|${returns.length}`}
            emptyMessage="No delivery returns found."
          />
        </motion.div>
      </div>

      <Dialog
        open={Boolean(selected)}
        onOpenChange={(open) => {
          if (verifyMutation.isPending) return;
          if (!open) setSelected(null);
        }}
      >
        <DialogContent className={cn(dialogContentClass, "max-w-[520px]")}>
          <div className="border-b border-[#D5E1F2] px-5 py-4 dark:border-[#2C3B50]">
            <DialogHeader className="space-y-1 pr-6 text-left">
              <DialogTitle className="text-base font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Verify return</DialogTitle>
              <DialogDescription className="text-sm leading-relaxed text-[#64748B]">
                Count what came back for memo {selected?.memo_number || "—"}, batch {selected?.batch_no}. Anything not received is written off.
              </DialogDescription>
            </DialogHeader>
          </div>
          <div className="space-y-3 px-5 py-4">
            <div className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-xl border border-[#D5E1F2] bg-[#F8FBFF] px-4 py-3 text-[13px] dark:border-[#2C3B50] dark:bg-[#1B283B]">
              <div>
                <p className="text-[11px] text-[#64748B]">Product</p>
                <p className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{selected?.product_name || "—"}</p>
              </div>
              <div>
                <p className="text-[11px] text-[#64748B]">Returned qty</p>
                <p className="font-semibold tabular-nums text-[#0B1B33] dark:text-[#F1F5F9]">{expected.toLocaleString()}</p>
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor="received-qty" className={labelClass}>
                Received qty
              </Label>
              <Input
                id="received-qty"
                type="number"
                min="0"
                max={expected}
                value={receivedQty}
                onChange={(event) => setReceivedQty(event.target.value)}
                className={cn(fieldClass, "text-right tabular-nums")}
                disabled={verifyMutation.isPending}
              />
              {!receivedValid && (
                <p className="text-[12px] text-[#B91C1C]">Enter a quantity between 0 and {expected}.</p>
              )}
              {receivedValid && received < expected && (
                <p className="text-[12px] text-[#C2410C]">{expected - received} will be written off as missing.</p>
              )}
            </div>
            <div className="space-y-1">
              <Label htmlFor="return-remarks" className={labelClass}>
                Remarks
              </Label>
              <Textarea
                id="return-remarks"
                value={remarks}
                onChange={(event) => setRemarks(event.target.value)}
                placeholder="Optional (required in practice when something is missing)"
                className="min-h-[64px] rounded-lg border-[#D5E1F2] text-[13px] shadow-none dark:border-[#2C3B50] dark:bg-[#151F30]"
                disabled={verifyMutation.isPending}
              />
            </div>
          </div>
          <DialogFooter className="border-t border-[#D5E1F2] px-5 py-3 dark:border-[#2C3B50]">
            <Button type="button" variant="ntSecondary" onClick={() => setSelected(null)} disabled={verifyMutation.isPending}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="ntPrimary"
              onClick={() => selected && verifyMutation.mutate(selected)}
              disabled={!receivedValid || verifyMutation.isPending}
            >
              {verifyMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
              {verifyMutation.isPending ? "Verifying..." : "Verify"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </ThemeScope>
  );
}
