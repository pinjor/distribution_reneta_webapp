import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { Coins, Loader2, PackageCheck, Pencil, RefreshCw, Target, Users } from "lucide-react";
import { format } from "date-fns";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ThemeScope } from "@/components/theme/ThemeScope";
import { DataTable, type DataTableColumn } from "@/components/data-table";
import {
  ActionIconButton,
  KpiCard,
  dialogContentClass,
  fieldClass,
  fieldWrapClass,
  labelClass,
  sectionMotion,
} from "@/components/transport/transportUi";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { apiEndpoints } from "@/lib/api";
import { cn } from "@/lib/utils";

interface TargetRow {
  employee_id: number;
  employee_code: string | null;
  name: string;
  phone: string | null;
  depot_name: string | null;
  target_id: number | null;
  target_deliveries: number;
  target_collections: number;
  target_amount: number | string;
  notes: string | null;
  actual_deliveries: number;
  actual_collections: number;
  actual_amount: number | string;
}

interface TargetForm {
  target_deliveries: string;
  target_collections: string;
  target_amount: string;
  notes: string;
}

function formatMoney(value: number | string | null | undefined) {
  return `৳${Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function percent(actual: number, target: number): number | null {
  if (!target) return null;
  return Math.round((actual / target) * 100);
}

const pillClass = "inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums";
const redPill = "bg-[#FEF2F2] text-[#B91C1C] dark:bg-[#3B1212] dark:text-[#FCA5A5]";
const greenPill = "bg-[#ECFDF5] text-[#15803D] dark:bg-[#052E1C] dark:text-[#4ADE80]";
const amberPill = "bg-[#FFFBEB] text-[#B45309] dark:bg-[#3B2A0A] dark:text-[#FBBF24]";
const greyText = "text-[11px] text-[#64748B] dark:text-[#A9B8CC]";

function Progress({ actual, target, money }: { actual: number; target: number; money?: boolean }) {
  const pct = percent(actual, target);
  return (
    <div className="flex flex-col items-end gap-0.5">
      <span className="tabular-nums font-medium">
        {money ? formatMoney(actual) : actual} <span className={greyText}>/ {money ? formatMoney(target) : target}</span>
      </span>
      {pct === null ? (
        <span className={greyText}>No target</span>
      ) : (
        <span className={cn(pillClass, pct >= 100 ? greenPill : pct >= 70 ? amberPill : redPill)}>{pct}%</span>
      )}
    </div>
  );
}

export default function DeliveryTargets() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const { hasPermission } = useAuth();
  const canEdit = hasPermission("performance.write");
  const reduceMotion = useReducedMotion();
  const motionProps = sectionMotion(reduceMotion);

  const [month, setMonth] = useState(format(new Date(), "yyyy-MM"));
  const [searchTerm, setSearchTerm] = useState("");
  const [editing, setEditing] = useState<TargetRow | null>(null);
  const [form, setForm] = useState<TargetForm>({ target_deliveries: "", target_collections: "", target_amount: "", notes: "" });

  const targets = useQuery({
    queryKey: ["performance-targets", month],
    enabled: /^\d{4}-\d{2}$/.test(month),
    queryFn: async () => (await apiEndpoints.performance.targets({ month })) as { month: string; data: TargetRow[] },
  });
  const rows = useMemo(() => targets.data?.data || [], [targets.data]);

  const filtered = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((row) =>
      [row.name, row.employee_code, row.phone, row.depot_name].some((value) => String(value || "").toLowerCase().includes(q)),
    );
  }, [rows, searchTerm]);

  const totals = useMemo(() => {
    const sum = (key: keyof TargetRow) => rows.reduce((s, r) => s + Number(r[key] || 0), 0);
    return {
      people: rows.length,
      withTarget: rows.filter((r) => r.target_id !== null).length,
      deliveries: sum("actual_deliveries"),
      targetDeliveries: sum("target_deliveries"),
      amount: sum("actual_amount"),
      targetAmount: sum("target_amount"),
    };
  }, [rows]);

  const saveMutation = useMutation({
    mutationFn: (data: Record<string, any>) => apiEndpoints.performance.saveTarget(data),
    onSuccess: () => {
      toast({ title: "Target saved", description: `${editing?.name || "Delivery person"} · ${month}` });
      setEditing(null);
      queryClient.invalidateQueries({ queryKey: ["performance-targets"] });
    },
    onError: (error: any) => {
      toast({ title: "Could not save target", description: error?.message || "Please try again.", variant: "destructive" });
    },
  });

  const openEdit = (row: TargetRow) => {
    setForm({
      target_deliveries: row.target_id ? String(row.target_deliveries) : "",
      target_collections: row.target_id ? String(row.target_collections) : "",
      target_amount: row.target_id ? String(Number(row.target_amount)) : "",
      notes: row.notes || "",
    });
    setEditing(row);
  };

  const deliveries = Number(form.target_deliveries || 0);
  const collections = Number(form.target_collections || 0);
  const amount = Number(form.target_amount || 0);
  const formError =
    !Number.isInteger(deliveries) || deliveries < 0
      ? "Delivered memos must be a whole number, 0 or more"
      : !Number.isInteger(collections) || collections < 0
        ? "Fully collected memos must be a whole number, 0 or more"
        : collections > deliveries
          ? "Fully collected memos cannot be more than delivered memos"
          : !Number.isFinite(amount) || amount < 0
            ? "Amount cannot be negative"
            : null;

  const columns: DataTableColumn<TargetRow>[] = [
    {
      key: "name",
      label: "Delivery Person",
      render: (_val, row) => (
        <div>
          <p className="font-medium">{row.name}</p>
          <p className={greyText}>{[row.employee_code, row.phone, row.depot_name].filter(Boolean).join(" · ")}</p>
        </div>
      ),
    },
    {
      key: "actual_deliveries",
      label: "Memos Delivered",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) => <Progress actual={row.actual_deliveries} target={row.target_deliveries} />,
    },
    {
      key: "actual_collections",
      label: "Fully Collected",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) => <Progress actual={row.actual_collections} target={row.target_collections} />,
    },
    {
      key: "actual_amount",
      label: "Money Collected",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) => <Progress actual={Number(row.actual_amount)} target={Number(row.target_amount)} money />,
    },
    {
      key: "employee_id",
      label: "Action",
      align: "right",
      headerClassName: "text-right",
      render: (_val, row) =>
        canEdit ? (
          <div className="flex justify-end" onClick={(event) => event.stopPropagation()} onKeyDown={(event) => event.stopPropagation()}>
            <ActionIconButton label={row.target_id ? "Edit target" : "Set target"} onClick={() => openEdit(row)}>
              <Pencil className="h-4 w-4" />
            </ActionIconButton>
          </div>
        ) : null,
    },
  ];

  return (
    <ThemeScope className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="nt-page-scroll flex min-h-0 min-w-0 w-full flex-1 flex-col gap-3 overflow-y-auto">
        <motion.div {...motionProps} className="grid shrink-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard title="Delivery Persons" value={totals.people} icon={Users} accent="purple" />
          <KpiCard title="With a Target" value={`${totals.withTarget} / ${totals.people}`} icon={Target} accent="blue" />
          <KpiCard title="Memos Delivered" value={`${totals.deliveries} / ${totals.targetDeliveries}`} icon={PackageCheck} accent="green" />
          <KpiCard title="Money Collected" value={formatMoney(totals.amount)} icon={Coins} accent="blue" />
        </motion.div>

        <motion.div {...motionProps} className="flex h-[36rem] min-h-[36rem] shrink-0 flex-col">
          <DataTable
            className="min-h-0 min-w-0 flex-1 overflow-hidden"
            title="Delivery Targets"
            description="Monthly targets per delivery person against approved deliveries, fully collected memos and money collected. The app shows each person their own."
            toolbarIcon={<Target className="h-4 w-4" />}
            search={{ value: searchTerm, onChange: setSearchTerm, placeholder: "Search name, ID, phone or depot..." }}
            toolbarActions={
              <div className="flex items-center gap-2">
                <Input
                  type="month"
                  aria-label="Month"
                  value={month}
                  max={format(new Date(new Date().getFullYear() + 1, 11, 1), "yyyy-MM")}
                  onChange={(event) => setMonth(event.target.value)}
                  className={cn(fieldClass, "!h-8 w-[150px]")}
                />
                <Button
                  type="button"
                  variant="ntSecondary"
                  className="!h-8"
                  onClick={() => targets.refetch()}
                  disabled={targets.isFetching}
                >
                  {targets.isFetching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                  Refresh
                </Button>
              </div>
            }
            data={filtered}
            columns={columns}
            loading={targets.isLoading}
            error={targets.isError ? (targets.error as Error)?.message || "Unable to load targets" : undefined}
            getRowId={(row) => row.employee_id}
            onRowClick={canEdit ? openEdit : undefined}
            resetPageKey={`${searchTerm}|${month}|${filtered.length}`}
            emptyMessage="No delivery persons in your depot"
          />
        </motion.div>
      </div>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && !saveMutation.isPending && setEditing(null)}>
        <DialogContent className={cn(dialogContentClass, "max-w-[520px]")}>
          <DialogHeader className="border-b border-[#D5E1F2] px-6 py-4 dark:border-[#2C3B50]">
            <DialogTitle className="text-[16px] font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">
              Target for {editing?.name}
            </DialogTitle>
            <DialogDescription className={greyText}>
              {targets.data?.month || month}. Delivered and fully collected memos are counted when the depot approves the delivery.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3 px-6 py-4 sm:grid-cols-2">
            <div className={fieldWrapClass}>
              <Label htmlFor="t-deliveries" className={labelClass}>Memos delivered</Label>
              <Input
                id="t-deliveries"
                type="number"
                min={0}
                step={1}
                value={form.target_deliveries}
                onChange={(event) => setForm((f) => ({ ...f, target_deliveries: event.target.value }))}
                className={fieldClass}
                disabled={saveMutation.isPending}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label htmlFor="t-collections" className={labelClass}>Memos fully collected</Label>
              <Input
                id="t-collections"
                type="number"
                min={0}
                step={1}
                value={form.target_collections}
                onChange={(event) => setForm((f) => ({ ...f, target_collections: event.target.value }))}
                className={fieldClass}
                disabled={saveMutation.isPending}
              />
            </div>
            <div className={cn(fieldWrapClass, "sm:col-span-2")}>
              <Label htmlFor="t-amount" className={labelClass}>Money to collect (৳)</Label>
              <Input
                id="t-amount"
                type="number"
                min={0}
                step="0.01"
                value={form.target_amount}
                onChange={(event) => setForm((f) => ({ ...f, target_amount: event.target.value }))}
                className={fieldClass}
                disabled={saveMutation.isPending}
              />
            </div>
            <div className={cn(fieldWrapClass, "sm:col-span-2")}>
              <Label htmlFor="t-notes" className={labelClass}>Notes</Label>
              <Textarea
                id="t-notes"
                rows={2}
                maxLength={1000}
                value={form.notes}
                onChange={(event) => setForm((f) => ({ ...f, notes: event.target.value }))}
                disabled={saveMutation.isPending}
              />
            </div>
            {formError ? <p className="text-[12px] text-[#B91C1C] sm:col-span-2">{formError}</p> : null}
          </div>
          <DialogFooter className="border-t border-[#D5E1F2] px-6 py-3 dark:border-[#2C3B50]">
            <Button type="button" variant="ntSecondary" className="!h-8" onClick={() => setEditing(null)} disabled={saveMutation.isPending}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="ntPrimary"
              className="!h-8"
              disabled={saveMutation.isPending || formError !== null}
              onClick={() =>
                editing &&
                saveMutation.mutate({
                  employee_id: editing.employee_id,
                  month,
                  target_deliveries: deliveries,
                  target_collections: collections,
                  target_amount: amount.toFixed(2),
                  notes: form.notes.trim() || null,
                })
              }
            >
              {saveMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              Save target
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </ThemeScope>
  );
}
