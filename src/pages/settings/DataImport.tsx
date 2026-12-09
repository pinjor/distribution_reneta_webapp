import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Loader2, Rows3, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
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
import { ThemeScope } from "@/components/theme/ThemeScope";
import { DataTable, type DataTableColumn } from "@/components/data-table";
import { fieldClass, KpiCard, labelClass, sectionMotion, selectItemClass, selectPanelClass } from "@/components/transport/transportUi";
import { useToast } from "@/hooks/use-toast";
import { apiEndpoints } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ImportColumn {
  name: string;
  type: string;
  required: boolean;
  example: string;
  help: string;
}

interface ImportKind {
  key: string;
  label: string;
  description: string;
  columns: ImportColumn[];
}

interface PreviewRow {
  row: number;
  action: "create" | "update" | null;
  errors: string[];
  data: Record<string, unknown>;
}

/** A preview row with up to four of its columns flattened for the table. */
type DisplayRow = PreviewRow & { c0?: string; c1?: string; c2?: string; c3?: string };

interface PreviewResult {
  total: number;
  valid: number;
  invalid: number;
  creates: number;
  updates: number;
  rows: PreviewRow[];
}

/** Import order for a new system: later kinds refer to earlier ones. */
const ORDER = ["products", "customers", "routes", "route_stops", "employees", "opening_stock"];

export default function DataImport() {
  const reduceMotion = useReducedMotion();
  const motionProps = sectionMotion(reduceMotion);
  const { toast } = useToast();
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    document.title = "Data Import | Renata";
  }, []);

  const [kindKey, setKindKey] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [errorsOnly, setErrorsOnly] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const kinds = useQuery({
    queryKey: ["import-kinds"],
    queryFn: async () => {
      const list = ((await apiEndpoints.imports.kinds()).data || []) as ImportKind[];
      return [...list].sort((a, b) => ORDER.indexOf(a.key) - ORDER.indexOf(b.key));
    },
  });
  const kind = useMemo(() => (kinds.data || []).find((k) => k.key === kindKey) || null, [kinds.data, kindKey]);

  useEffect(() => {
    if (!kindKey && kinds.data && kinds.data.length) setKindKey(kinds.data[0].key);
  }, [kinds.data, kindKey]);

  const resetFile = () => {
    setFile(null);
    setPreview(null);
    setErrorsOnly(false);
    if (fileInput.current) fileInput.current.value = "";
  };

  const previewMutation = useMutation({
    mutationFn: () => apiEndpoints.imports.preview(kindKey, file as File) as Promise<PreviewResult>,
    onSuccess: (result) => {
      setPreview(result);
      setErrorsOnly(result.invalid > 0);
      if (result.invalid > 0) {
        toast({ title: "Fix the rows with errors", description: `${result.invalid} of ${result.total} row(s) have problems. Nothing is saved yet.`, variant: "destructive" });
      }
    },
    onError: (e: Error) => {
      setPreview(null);
      toast({ title: "Could not read the file", description: e.message, variant: "destructive" });
    },
  });

  const commitMutation = useMutation({
    mutationFn: () => apiEndpoints.imports.commit(kindKey, file as File),
    onSuccess: (result: { rows: number; created: number; updated: number }) => {
      toast({ title: "Import saved", description: `${result.rows} row(s): ${result.created} new, ${result.updated} updated.` });
      setConfirmOpen(false);
      resetFile();
    },
    onError: (e: Error) => {
      setConfirmOpen(false);
      toast({ title: "Import not saved", description: e.message, variant: "destructive" });
    },
  });

  const busy = previewMutation.isPending || commitMutation.isPending;
  const canCommit = Boolean(preview && file && preview.invalid === 0 && preview.total > 0);
  const shownColumns = (kind?.columns || []).filter((c) => c.name !== "password").slice(0, 4);
  const cellText = (value: unknown) => (value === null || value === undefined || value === "" ? "—" : String(value));
  const rows: DisplayRow[] = (preview?.rows || [])
    .filter((row) => !errorsOnly || row.errors.length > 0)
    .map((row) => {
      const display: DisplayRow = { ...row };
      shownColumns.forEach((column, index) => {
        display[`c${index}` as "c0"] = cellText(row.data[column.name]);
      });
      return display;
    });
  const flatKeys = ["c0", "c1", "c2", "c3"] as const;

  const columns: DataTableColumn<DisplayRow>[] = [
    { key: "row", label: "Row", className: "tabular-nums w-[64px]" },
    {
      key: "action",
      label: "Result",
      render: (_val, row) =>
        row.errors.length ? (
          <span className="inline-flex rounded-full bg-[#FEF2F2] px-2 py-0.5 text-[11px] font-semibold text-[#B91C1C] dark:bg-[#3B1212] dark:text-[#FCA5A5]">
            Error
          </span>
        ) : row.action === "update" ? (
          <span className="inline-flex rounded-full bg-[#EAF2FC] px-2 py-0.5 text-[11px] font-semibold text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
            Update
          </span>
        ) : (
          <span className="inline-flex rounded-full bg-[#ECFDF5] px-2 py-0.5 text-[11px] font-semibold text-[#15803D] dark:bg-[#052E1C] dark:text-[#4ADE80]">
            New
          </span>
        ),
    },
    ...shownColumns.map<DataTableColumn<DisplayRow>>((column, index) => ({
      key: flatKeys[index],
      label: column.name.replace(/_/g, " "),
    })),
    {
      key: "errors",
      label: "Problems",
      render: (_val, row) =>
        row.errors.length ? (
          <ul className="space-y-0.5 text-[12px] text-[#B91C1C] dark:text-[#FCA5A5]">
            {row.errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        ) : (
          <span className="text-[12px] text-[#15803D]">OK</span>
        ),
    },
  ];

  return (
    <ThemeScope className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="nt-page-scroll flex min-h-0 min-w-0 w-full flex-1 flex-col gap-3 overflow-y-auto">
        <motion.div
          {...motionProps}
          className="shrink-0 rounded-2xl border border-[#D5E1F2] bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-[#2C3B50] dark:bg-[#151F30]"
        >
          <div className="flex flex-wrap items-start gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
              <FileSpreadsheet className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-base font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Import from Excel or CSV</p>
              <p className="text-[13px] text-[#64748B] dark:text-[#A9B8CC]">
                Pick what you are importing, download the template, fill it in, then preview. Nothing is saved until you
                press Import, and a file with any error is not saved at all. Import in this order: products, customers,
                routes, route stops, users, opening stock.
              </p>
            </div>
          </div>

          <div className="nt-form mt-4 flex flex-wrap items-end gap-x-3 gap-y-3">
            <div className="min-w-0 space-y-1">
              <Label className={labelClass}>What are you importing?</Label>
              <Select
                value={kindKey}
                onValueChange={(value) => {
                  setKindKey(value);
                  resetFile();
                }}
                disabled={busy || kinds.isLoading}
              >
                <SelectTrigger className={cn("h-10 w-[300px]", fieldClass)} aria-label="Import type">
                  <SelectValue placeholder={kinds.isLoading ? "Loading..." : "Select"} />
                </SelectTrigger>
                <SelectContent className={selectPanelClass}>
                  {(kinds.data || []).map((item) => (
                    <SelectItem key={item.key} value={item.key} className={selectItemClass}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button
              type="button"
              variant="ntSecondary"
              className="!h-10"
              disabled={!kindKey || busy}
              onClick={() =>
                apiEndpoints.imports.template(kindKey).catch((e: Error) =>
                  toast({ title: "Download failed", description: e.message, variant: "destructive" }),
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Download Template
            </Button>
            <div className="min-w-0 space-y-1">
              <Label htmlFor="import-file" className={labelClass}>
                File (.xlsx or .csv)
              </Label>
              <Input
                id="import-file"
                ref={fileInput}
                type="file"
                accept=".xlsx,.csv"
                className={cn("h-10 w-[320px] cursor-pointer", fieldClass)}
                disabled={busy}
                onChange={(event) => {
                  setFile(event.target.files?.[0] || null);
                  setPreview(null);
                }}
              />
            </div>
            <Button type="button" variant="ntSecondary" className="!h-10" disabled={!file || !kindKey || busy} onClick={() => previewMutation.mutate()}>
              {previewMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Rows3 className="h-3.5 w-3.5" />}
              Preview
            </Button>
            <Button type="button" variant="ntPrimary" className="!h-10" disabled={!canCommit || busy} onClick={() => setConfirmOpen(true)}>
              {commitMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
              Import
            </Button>
          </div>

          {kind ? (
            <div className="mt-4 rounded-xl border border-[#D5E1F2] bg-[#F8FBFF] p-3 dark:border-[#2C3B50] dark:bg-[#1B283B]">
              <p className="text-[13px] text-[#0B1B33] dark:text-[#F1F5F9]">{kind.description}</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {kind.columns.map((column) => (
                  <span
                    key={column.name}
                    title={column.help || undefined}
                    className={cn(
                      "inline-flex rounded-full border px-2 py-0.5 font-mono text-[11px]",
                      column.required
                        ? "border-[#0C4CA1]/30 bg-[#EAF2FC] text-[#0C4CA1] dark:border-[#70ADFF]/30 dark:bg-[#1B304D] dark:text-[#70ADFF]"
                        : "border-[#D5E1F2] bg-white text-[#475569] dark:border-[#2C3B50] dark:bg-[#151F30] dark:text-[#A9B8CC]",
                    )}
                  >
                    {column.name}
                    {column.required ? " *" : ""}
                  </span>
                ))}
              </div>
              <p className="mt-2 text-[11px] text-[#64748B] dark:text-[#A9B8CC]">* required. Hover a column for help. Dates: YYYY-MM-DD or DD/MM/YYYY.</p>
            </div>
          ) : null}
        </motion.div>

        {preview ? (
          <>
            <motion.div {...motionProps} className="grid shrink-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard title="Rows" value={preview.total} icon={Rows3} accent="blue" />
              <KpiCard title="New" value={preview.creates} icon={CheckCircle2} accent="green" />
              <KpiCard title="Updates" value={preview.updates} icon={FileSpreadsheet} accent="purple" />
              <div className="rounded-xl border border-[#D5E1F2] bg-white px-4 py-3 shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-[#2C3B50] dark:bg-[#151F30]">
                <div className="flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#FEF2F2] text-[#B91C1C] dark:bg-[#3B1212] dark:text-[#FCA5A5]">
                    <AlertTriangle className="h-4 w-4" aria-hidden />
                  </span>
                  <div className="min-w-0">
                    <p className="text-[11px] font-medium uppercase tracking-wide text-[#64748B] dark:text-[#A9B8CC]">Rows with errors</p>
                    <p className="text-xl font-semibold tabular-nums tracking-tight text-[#0B1B33] dark:text-[#F1F5F9]">{preview.invalid}</p>
                  </div>
                </div>
              </div>
            </motion.div>

            <motion.div {...motionProps} className="flex h-[30rem] min-h-[30rem] shrink-0 flex-col">
              <DataTable
                className="min-h-0 min-w-0 flex-1 overflow-hidden"
                title={`Preview: ${file?.name || ""}`}
                description={
                  preview.invalid
                    ? "Fix these rows in your file and preview again. Nothing has been saved."
                    : "Every row is valid. Press Import to save them all."
                }
                toolbarIcon={<FileSpreadsheet className="h-4 w-4" />}
                toolbarActions={
                  <Button
                    type="button"
                    variant={errorsOnly ? "ntPrimary" : "ntSecondary"}
                    className="!h-8"
                    disabled={preview.invalid === 0}
                    onClick={() => setErrorsOnly((value) => !value)}
                  >
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Errors only
                  </Button>
                }
                data={rows}
                columns={columns}
                getRowId={(row) => row.row}
                getRowClassName={(row) => (row.errors.length ? "bg-[#FEF2F2]/60 dark:bg-[#3B1212]/30" : "")}
                resetPageKey={`${preview.total}|${errorsOnly}`}
                emptyMessage="No rows"
              />
            </motion.div>
          </>
        ) : null}
      </div>

      <AlertDialog open={confirmOpen} onOpenChange={(open) => !commitMutation.isPending && setConfirmOpen(open)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Import {preview?.total} row(s)?</AlertDialogTitle>
            <AlertDialogDescription>
              {kind?.label}: {preview?.creates} new and {preview?.updates} updated from {file?.name}.
              {kindKey === "opening_stock" ? " The stock goes straight into the depots." : ""} This cannot be undone from here.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={commitMutation.isPending}>Cancel</AlertDialogCancel>
            <AlertDialogAction
              disabled={commitMutation.isPending}
              onClick={(event) => {
                event.preventDefault();
                commitMutation.mutate();
              }}
            >
              {commitMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              Import
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </ThemeScope>
  );
}
