import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Coins, FileText, Loader2, ReceiptText, RefreshCw, Users } from "lucide-react";
import { format } from "date-fns";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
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
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ThemeScope } from "@/components/theme/ThemeScope";
import { DataTable, type DataTableColumn } from "@/components/data-table";
import { ActionIconButton, KpiCard, sectionMotion } from "@/components/transport/transportUi";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { apiEndpoints } from "@/lib/api";
import { NAVY_TEAL_SCOPE_CLASS } from "@/lib/navyTealTheme";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";
import { DateQuickFilter } from "@/components/filters/DateQuickFilter";
import { ALL_DATES, matchesDate, type DateFilterValue } from "@/lib/dateFilter";

interface CustomerReceivable {
  customer_code: string;
  customer_name: string;
  customer_id: number | null;
  phone: string | null;
  open_memos: number;
  outstanding: number;
  overdue_amount: number;
  credit_amount: number;
  credit_note_balance: number;
  net_outstanding: number;
  credit_limit: number;
  payment_days: number | null;
  max_overdue_days: number;
  next_due_date: string | null;
}

interface OpenMemo {
  order_id: number;
  memo_number: string;
  delivery_date: string | null;
  due_date: string;
  delivered_value: number;
  collected: number;
  outstanding: number;
  overdue_days: number;
  is_credit: boolean;
  route_code: string | null;
}

interface CreditNote {
  id: number;
  credit_note_number: string;
  credit_note_date: string;
  customer_code: string;
  customer_name: string | null;
  memo_number: string | null;
  amount: number;
  applied_amount: number;
  remaining_amount: number;
  status: string;
  reason: string | null;
}

function formatMoney(value: number | string | null | undefined) {
  return `${formatTaka(Number(value || 0))}`;
}

function formatDate(value: string | null | undefined) {
  return value ? format(new Date(String(value)), "MMM dd, yyyy") : "—";
}

const pillClass = "inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold";
const redPill = "bg-[#FEF2F2] text-[#B91C1C] dark:bg-[#3B1212] dark:text-[#FCA5A5]";
const greenPill = "bg-[#ECFDF5] text-[#15803D] dark:bg-[#052E1C] dark:text-[#4ADE80]";
const amberPill = "bg-[#FFFBEB] text-[#B45309] dark:bg-[#3B2A0A] dark:text-[#FBBF24]";

function MemosDialog({ customer, onOpenChange }: { customer: CustomerReceivable | null; onOpenChange: (open: boolean) => void }) {
  const memos = useQuery({
    queryKey: ["receivable-memos", customer?.customer_code],
    enabled: customer !== null,
    queryFn: async () => (await apiEndpoints.receivables.customerMemos(customer!.customer_code)).data as OpenMemo[],
  });
  const rows = memos.data || [];

  return (
    <Dialog open={customer !== null} onOpenChange={onOpenChange}>
      <DialogContent
        className={cn(
          NAVY_TEAL_SCOPE_CLASS,
          "flex max-h-[85vh] w-[calc(100%-1.5rem)] max-w-[820px] flex-col gap-0 overflow-hidden rounded-[20px] border border-[#D5E1F2] p-0 shadow-[0_24px_48px_rgba(15,23,42,0.16)] dark:border-[#2C3B50] dark:bg-[#151F30]",
        )}
      >
        <div className="shrink-0 border-b border-[#D5E1F2] px-5 py-4 dark:border-[#2C3B50]">
          <DialogHeader className="space-y-0 text-left">
            <div className="flex items-start gap-3 pr-6">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
                <ReceiptText className="h-5 w-5" />
              </span>
              <div className="min-w-0">
                <DialogTitle className="text-base font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">
                  {customer?.customer_name || "Customer"}
                </DialogTitle>
                <DialogDescription className="mt-1 text-sm leading-relaxed text-[#64748B] dark:text-[#A9B8CC]">
                  {customer?.customer_code} · owes {formatMoney(customer?.outstanding)}
                  {customer && Number(customer.credit_note_balance) > 0
                    ? ` · credit notes ${formatMoney(customer.credit_note_balance)}`
                    : ""}
                </DialogDescription>
              </div>
            </div>
          </DialogHeader>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {memos.isLoading ? (
            <div className="flex items-center gap-2 text-sm text-[#64748B]">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading...
            </div>
          ) : memos.isError ? (
            <p className="text-sm text-[#B91C1C]">{(memos.error as Error)?.message || "Unable to load memos"}</p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#D5E1F2] dark:border-[#2C3B50]">
              <table className="w-full text-[12px]">
                <thead className="bg-[#F8FAFC] text-left text-[#64748B] dark:bg-[#1B283B]">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Memo</th>
                    <th className="px-3 py-2 font-semibold">Delivered</th>
                    <th className="px-3 py-2 font-semibold">Due</th>
                    <th className="px-3 py-2 text-right font-semibold">Value</th>
                    <th className="px-3 py-2 text-right font-semibold">Collected</th>
                    <th className="px-3 py-2 text-right font-semibold">Outstanding</th>
                    <th className="px-3 py-2 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-3 py-3 text-center text-[#64748B]">No open memos</td>
                    </tr>
                  ) : (
                    rows.map((memo) => (
                      <tr key={memo.order_id} className="border-t border-[#D5E1F2] dark:border-[#2C3B50]">
                        <td className="px-3 py-2 font-mono">{memo.memo_number || "—"}</td>
                        <td className="px-3 py-2 whitespace-nowrap">{formatDate(memo.delivery_date)}</td>
                        <td className="px-3 py-2 whitespace-nowrap">{formatDate(memo.due_date)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{formatMoney(memo.delivered_value)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">{formatMoney(memo.collected)}</td>
                        <td className="px-3 py-2 text-right font-semibold tabular-nums">{formatMoney(memo.outstanding)}</td>
                        <td className="px-3 py-2">
                          {memo.overdue_days > 0 ? (
                            <span className={cn(pillClass, redPill)}>{memo.overdue_days} day(s) overdue</span>
                          ) : (
                            <span className={cn(pillClass, memo.is_credit ? amberPill : greenPill)}>
                              {memo.is_credit ? "Credit" : "Not due yet"}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function InfoText({ children }: { children: ReactNode }) {
  return <span className="text-[12px] text-[#64748B] dark:text-[#A9B8CC]">{children}</span>;
}

export default function Receivables() {
  const reduceMotion = useReducedMotion();
  const motionProps = sectionMotion(reduceMotion);
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { hasPermission } = useAuth();
  const canAdjust = hasPermission("billing.approve");

  useEffect(() => {
    document.title = "Receivables | Renata";
  }, []);

  const [searchTerm, setSearchTerm] = useState("");
  const [overdueOnly] = useState(false);
  const [dueFilter, setDueFilter] = useState<DateFilterValue>(ALL_DATES);
  const [openCustomer, setOpenCustomer] = useState<CustomerReceivable | null>(null);
  const [noteSearch, setNoteSearch] = useState("");
  const [adjusting, setAdjusting] = useState<CreditNote | null>(null);
  const [adjustNote, setAdjustNote] = useState("");

  const receivables = useQuery({
    queryKey: ["receivables", overdueOnly],
    queryFn: async () => {
      const res = await apiEndpoints.receivables.customers(overdueOnly ? { overdue_only: true } : undefined);
      return res as { data: CustomerReceivable[]; totals: { customers: number; outstanding: number; overdue_amount: number; credit_note_balance: number } };
    },
  });

  const creditNotes = useQuery({
    queryKey: ["credit-notes"],
    queryFn: async () => ((await apiEndpoints.receivables.creditNotes()).data || []) as CreditNote[],
  });

  const adjustMutation = useMutation({
    mutationFn: ({ id, note }: { id: number; note: string }) => apiEndpoints.receivables.adjustCreditNote(id, note),
    onSuccess: () => {
      toast({ title: "Credit note closed", description: "The rest no longer reduces what the customer owes." });
      setAdjusting(null);
      queryClient.invalidateQueries({ queryKey: ["credit-notes"] });
      queryClient.invalidateQueries({ queryKey: ["receivables"] });
    },
    onError: (e: Error) => toast({ title: "Error", description: e.message, variant: "destructive" }),
  });

  const rows = receivables.data?.data || [];
  const totals = receivables.data?.totals;
  const searched = useMemo(() => {
    const term = searchTerm.trim().toLowerCase();
    if (!term) return rows;
    return rows.filter((row) =>
      [row.customer_name, row.customer_code, row.phone].some((value) => String(value || "").toLowerCase().includes(term)),
    );
  }, [rows, searchTerm]);
  // By the next due date: Overdue · Today · Tomorrow · This week · Later
  const filtered = useMemo(() => searched.filter((row) => matchesDate(row.next_due_date, dueFilter, "upcoming")), [searched, dueFilter]);
  const notes = useMemo(() => {
    const term = noteSearch.trim().toLowerCase();
    const list = creditNotes.data || [];
    if (!term) return list;
    return list.filter((note) =>
      [note.credit_note_number, note.customer_name, note.customer_code, note.memo_number].some((value) =>
        String(value || "").toLowerCase().includes(term),
      ),
    );
  }, [creditNotes.data, noteSearch]);

  const customerColumns: DataTableColumn<CustomerReceivable>[] = [
    {
      key: "customer_name",
      label: "Customer",
      render: (_val, row) => (
        <div className="min-w-0">
          <p className="font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{row.customer_name || "—"}</p>
          <InfoText>
            {row.customer_code}
            {row.phone ? ` · ${row.phone}` : ""}
          </InfoText>
        </div>
      ),
    },
    { key: "open_memos", label: "Open Memos", className: "tabular-nums" },
    {
      key: "outstanding",
      label: "Outstanding",
      align: "right",
      className: "tabular-nums font-medium",
      render: (val) => formatMoney(Number(val)),
    },
    {
      key: "overdue_amount",
      label: "Overdue",
      align: "right",
      className: "tabular-nums",
      render: (val, row) =>
        Number(val) > 0 ? (
          <span className="font-semibold text-[#B91C1C]">
            {formatMoney(Number(val))}
            <span className="ml-1 text-[11px] font-normal">({row.max_overdue_days}d)</span>
          </span>
        ) : (
          <span className="text-[#15803D]">{formatMoney(0)}</span>
        ),
    },
    {
      key: "credit_amount",
      label: "On Credit",
      align: "right",
      className: "tabular-nums text-[#B45309]",
      render: (val) => formatMoney(Number(val)),
    },
    {
      key: "credit_note_balance",
      label: "Credit Notes",
      align: "right",
      className: "tabular-nums text-[#0C4CA1]",
      render: (val) => (Number(val) > 0 ? `− ${formatMoney(Number(val))}` : "—"),
    },
    {
      key: "net_outstanding",
      label: "Net Owed",
      align: "right",
      className: "tabular-nums font-semibold",
      render: (val) => formatMoney(Number(val)),
    },
    {
      key: "next_due_date",
      label: "Next Due",
      className: "whitespace-nowrap",
      render: (val) => formatDate(val as string | null),
    },
    {
      key: "customer_id",
      label: "Memos",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) => (
        <div className="flex justify-end" onClick={(event) => event.stopPropagation()} onKeyDown={(event) => event.stopPropagation()}>
          <ActionIconButton label="Open memos" onClick={() => setOpenCustomer(row)} className="text-[#0C4CA1] hover:bg-[#EAF2FC]">
            <FileText className="h-4 w-4" />
          </ActionIconButton>
        </div>
      ),
    },
  ];

  const noteColumns: DataTableColumn<CreditNote>[] = [
    {
      key: "credit_note_number",
      label: "Credit Note",
      render: (val) => <span className="font-medium text-[#0C4CA1] dark:text-[#70ADFF]">{String(val)}</span>,
    },
    { key: "credit_note_date", label: "Date", className: "whitespace-nowrap", render: (val) => formatDate(val as string) },
    {
      key: "customer_name",
      label: "Customer",
      render: (_val, row) => (
        <div>
          <p className="font-medium">{row.customer_name || "—"}</p>
          <InfoText>{row.customer_code}</InfoText>
        </div>
      ),
    },
    { key: "memo_number", label: "Memo", className: "font-mono text-[13px]", render: (val) => String(val || "—") },
    {
      key: "amount",
      label: "Amount",
      align: "right",
      className: "tabular-nums font-medium",
      render: (val) => formatMoney(Number(val)),
    },
    {
      key: "applied_amount",
      label: "Set Against Memos",
      align: "right",
      className: "tabular-nums",
      render: (val) => formatMoney(Number(val)),
    },
    {
      key: "remaining_amount",
      label: "Remaining",
      align: "right",
      className: "tabular-nums font-medium",
      render: (val, row) => formatMoney(row.status === "OPEN" ? Number(val) : 0),
    },
    {
      key: "status",
      label: "Status",
      render: (val) => (
        <span className={cn(pillClass, val === "OPEN" ? amberPill : greenPill)}>{val === "OPEN" ? "Open" : "Adjusted"}</span>
      ),
    },
    {
      key: "id",
      label: "Action",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) =>
        row.status === "OPEN" && canAdjust ? (
          <div className="flex justify-end" onClick={(event) => event.stopPropagation()} onKeyDown={(event) => event.stopPropagation()}>
            <ActionIconButton
              label="Close the rest"
              onClick={() => {
                setAdjustNote("");
                setAdjusting(row);
              }}
              className="text-[#15803D] hover:bg-[#ECFDF5]"
            >
              <CheckCircle2 className="h-4 w-4" />
            </ActionIconButton>
          </div>
        ) : null,
    },
  ];

  return (
    <ThemeScope className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="nt-page-scroll flex min-h-0 min-w-0 w-full flex-1 flex-col gap-3 overflow-y-auto">
        <motion.div {...motionProps} className="grid shrink-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard title="Customers Owing" value={totals?.customers ?? 0} icon={Users} accent="purple" />
          <KpiCard title="Outstanding" value={formatMoney(totals?.outstanding)} icon={Coins} accent="blue" />
          <div className="rounded-xl border border-[#D5E1F2] bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-[#2C3B50] dark:bg-[#151F30]">
            <div className="flex items-center gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#FEF2F2] text-[#B91C1C] dark:bg-[#3B1212] dark:text-[#FCA5A5]">
                <AlertTriangle className="h-4 w-4" aria-hidden />
              </span>
              <div className="min-w-0">
                <p className="text-[11px] font-medium uppercase tracking-wide text-[#64748B] dark:text-[#A9B8CC]">Overdue</p>
                <p className="text-xl font-semibold tabular-nums tracking-tight text-[#0B1B33] dark:text-[#F1F5F9]">
                  {formatMoney(totals?.overdue_amount)}
                </p>
              </div>
            </div>
          </div>
          <KpiCard title="Open Credit Notes" value={formatMoney(totals?.credit_note_balance)} icon={ReceiptText} accent="green" />
        </motion.div>

        <motion.div {...motionProps} className="flex h-[32rem] min-h-[32rem] shrink-0 flex-col">
          <DataTable
            className="min-h-0 min-w-0 flex-1 overflow-hidden"
            title="Outstanding by Customer"
            description="Approved deliveries not fully paid. Due date = credit date agreed, or delivery + payment days."
            toolbarIcon={<Coins className="h-4 w-4" />}
            search={{ value: searchTerm, onChange: setSearchTerm, placeholder: "Search customer, code or phone..." }}
            toolbarActions={
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="ntSecondary"
                  className="!h-8"
                  onClick={() => {
                    receivables.refetch();
                    creditNotes.refetch();
                  }}
                  disabled={receivables.isFetching}
                >
                  {receivables.isFetching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Refresh
                </Button>
              </div>
            }
            filterBar={
              <DateQuickFilter
                label="Next due date"
                direction="upcoming"
                dates={searched.map((row) => row.next_due_date)}
                value={dueFilter}
                onChange={setDueFilter}
              />
            }
            data={filtered}
            columns={customerColumns}
            loading={receivables.isLoading}
            error={receivables.isError ? (receivables.error as Error)?.message || "Unable to load receivables" : undefined}
            getRowId={(row) => row.customer_code}
            onRowClick={(row) => setOpenCustomer(row)}
            resetPageKey={`${searchTerm}|${dueFilter.preset}|${filtered.length}`}
            emptyMessage="No customer owes money"
          />
        </motion.div>

        <motion.div {...motionProps} className="flex h-[26rem] min-h-[26rem] shrink-0 flex-col">
          <DataTable
            className="min-h-0 min-w-0 flex-1 overflow-hidden"
            title="Credit Notes"
            description="Value of delivered goods customers returned (Stock In → Customer Returns). Set against the customer's unpaid memos automatically, oldest first; any rest is used on their next delivery."
            toolbarIcon={<ReceiptText className="h-4 w-4" />}
            search={{ value: noteSearch, onChange: setNoteSearch, placeholder: "Search credit note, customer or memo..." }}
            data={notes}
            columns={noteColumns}
            loading={creditNotes.isLoading}
            error={creditNotes.isError ? (creditNotes.error as Error)?.message || "Unable to load credit notes" : undefined}
            getRowId={(row) => row.id}
            resetPageKey={`${noteSearch}|${notes.length}`}
            emptyMessage="No credit notes"
          />
        </motion.div>
      </div>

      <MemosDialog customer={openCustomer} onOpenChange={(open) => !open && setOpenCustomer(null)} />

      <AlertDialog open={adjusting !== null} onOpenChange={(open) => !open && !adjustMutation.isPending && setAdjusting(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Close the rest of {adjusting?.credit_note_number}</AlertDialogTitle>
            <AlertDialogDescription>
              {formatMoney(adjusting?.remaining_amount)} of {formatMoney(adjusting?.amount)} for {adjusting?.customer_name || adjusting?.customer_code} is
              not yet set against a memo. Credit notes are set against the customer's unpaid memos automatically; close the rest
              only if it was settled another way (e.g. refunded in cash). This cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-1.5">
            <Label htmlFor="cn-note" className="text-[13px] font-medium text-[#0B1B33] dark:text-[#F1F5F9]">
              How was it settled?
            </Label>
            <Textarea
              id="cn-note"
              value={adjustNote}
              onChange={(event) => setAdjustNote(event.target.value)}
              placeholder="e.g. Refunded in cash"
              className="min-h-[72px] rounded-lg border-[#D5E1F2] text-[13px] shadow-none dark:border-[#2C3B50] dark:bg-[#151F30]"
              disabled={adjustMutation.isPending}
            />
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={adjustMutation.isPending}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              disabled={adjustMutation.isPending || !adjustNote.trim()}
              onClick={(event) => {
                event.preventDefault();
                if (adjusting) adjustMutation.mutate({ id: adjusting.id, note: adjustNote.trim() });
              }}
            >
              {adjustMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              Close the rest
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </ThemeScope>
  );
}
