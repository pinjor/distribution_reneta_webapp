import { useEffect, useState } from "react";
import { Search, Printer, Trash2, CheckCircle } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiEndpoints } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";
import { useToast } from "@/hooks/use-toast";

interface AdjustmentRequest {
  id: string;
  voucherNo: string;
  voucherDate: string;
  store: string;
  status: "pending" | "submitted";
  adjustmentType?: string;
  reason?: string;
  items: any[];
}

/** "DD/MM/YYYY" (as typed in the filter) -> "YYYY-MM-DD"; empty or invalid -> "". */
function filterDateToIso(value: string): string {
  const match = value.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!match) return "";
  const [, day, month, year] = match;
  return `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
}

function formatApiDate(value: unknown) {
  const raw = String(value || "").slice(0, 10);
  const [year, month, day] = raw.split("-");
  if (year && month && day && year.length === 4) {
    return `${day}/${month}/${year}`;
  }
  return String(value || "—");
}
function escapeHtml(value: string | number) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
function printAdjustment(row: AdjustmentRequest) {
  const previous = document.getElementById("stock-adjustment-print-frame");
  previous?.remove();

  const iframe = document.createElement("iframe");
  iframe.id = "stock-adjustment-print-frame";
  iframe.setAttribute("title", `Stock Adjustment ${row.voucherNo}`);
  iframe.style.cssText = "position:absolute;left:-9999px;top:0;width:210mm;height:297mm;border:0;";
  document.body.appendChild(iframe);

  const frameWindow = iframe.contentWindow;
  const frameDocument = frameWindow?.document;
  if (!frameWindow || !frameDocument) {
    iframe.remove();
    return;
  }

  const itemRows =
    row.items.length === 0
      ? `<tr><td colspan="4" class="center">No items</td></tr>`
      : row.items
          .map((item, index) => {
            const name = item.product?.name || item.product_name || item.product_id || "—";
            return `<tr>
              <td class="center">${index + 1}</td>
              <td>${escapeHtml(name)}</td>
              <td class="center">${escapeHtml(item.batch || "—")}</td>
              <td class="right">${escapeHtml(Number(item.quantity_change || 0))}</td>
            </tr>`;
          })
          .join("");

  frameDocument.open();
  frameDocument.write(`<!DOCTYPE html>
<html>
  <head>
    <meta charset="utf-8" />
    <title>${escapeHtml(row.voucherNo)}</title>
    <style>
      @page { size: A4 portrait; margin: 12mm; }
      body { font-family: Arial, Helvetica, sans-serif; color: #111; margin: 0; padding: 8px; }
      h1 { font-size: 20px; letter-spacing: .08em; text-align: center; margin: 0 0 4px; }
      .subtitle { text-align: center; text-transform: uppercase; font-size: 13px; margin: 0 0 16px; }
      .meta { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 32px; font-size: 13px; margin-bottom: 16px; }
      .meta p { margin: 3px 0; }
      table { width: 100%; border-collapse: collapse; font-size: 12px; }
      th, td { border: 1px solid #111; padding: 6px 8px; }
      th { text-transform: uppercase; background: #f3f3f3; }
      .center { text-align: center; }
      .right { text-align: right; }
    </style>
  </head>
  <body>
    <h1>RENATA LIMITED</h1>
    <p class="subtitle">Stock Adjustment</p>
    <div class="meta">
      <div>
        <p><strong>Voucher No:</strong> ${escapeHtml(row.voucherNo)}</p>
        <p><strong>Voucher Date:</strong> ${escapeHtml(row.voucherDate)}</p>
        <p><strong>Store:</strong> ${escapeHtml(row.store)}</p>
      </div>
      <div>
        <p><strong>Status:</strong> ${escapeHtml(row.status === "submitted" ? "Approved" : "Pending")}</p>
        <p><strong>Type:</strong> ${escapeHtml(row.adjustmentType || "—")}</p>
        <p><strong>Reason:</strong> ${escapeHtml(row.reason || "—")}</p>
      </div>
    </div>
    <table>
      <thead>
        <tr><th>SL</th><th>Item</th><th>Batch</th><th>Qty Change</th></tr>
      </thead>
      <tbody>${itemRows}</tbody>
    </table>
  </body>
</html>`);
  frameDocument.close();

  window.setTimeout(() => {
    frameWindow.focus();
    frameWindow.print();
  }, 150);
}


export default function AdjustmentRequest() {
  const { hasPermission } = useAuth();
  const canApproveStock = hasPermission("inventory.approve");
  const canEditStock = hasPermission("inventory.write");
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [selectedStore, setSelectedStore] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [statusFilter, setStatusFilter] = useState<"pending" | "approved">("pending");
  const [searchQuery, setSearchQuery] = useState("");

  // Load depots/stores
  const { data: depotsResponse, isLoading: depotsLoading } = useQuery({
    queryKey: ['depots'],
    queryFn: apiEndpoints.depots.getAll,
  });

  const depots = depotsResponse?.data || depotsResponse || [];

  const { data: adjustmentsResponse, isLoading: adjLoading } = useQuery({
    queryKey: ["stock-adjustments"],
    queryFn: apiEndpoints.stockAdjustments.getAll,
  });

  const adjustments: AdjustmentRequest[] = (Array.isArray(adjustmentsResponse) ? adjustmentsResponse : []).map(
    (adj: any) => ({
      id: String(adj.id),
      voucherNo: adj.adjustment_number || String(adj.id),
      voucherDate: adj.adjustment_date || "",
      store: adj.depot?.name || depots.find((depot: any) => depot.id === adj.depot_id)?.name || String(adj.depot_id ?? ""),
      status: String(adj.status || "pending").toLowerCase() === "pending" ? "pending" : "submitted",
      adjustmentType: adj.adjustment_type || undefined,
      reason: adj.reason || undefined,
      items: Array.isArray(adj.items) ? adj.items : [],
    }),
  );

  const filteredAdjustments = adjustments.filter((adj) => {
    const matchesStore = !selectedStore || adj.store === selectedStore;
    // Map "approved" filter to "submitted" status in data
    const matchesStatus = statusFilter === "approved" 
      ? adj.status === "submitted" 
      : adj.status === statusFilter;
    const matchesSearch =
      !searchQuery ||
      adj.voucherNo.toLowerCase().includes(searchQuery.toLowerCase()) ||
      adj.store.toLowerCase().includes(searchQuery.toLowerCase());
    
    // Dates are typed DD/MM/YYYY; the voucher date is YYYY-MM-DD, so plain string comparison works.
    const from = filterDateToIso(fromDate);
    const to = filterDateToIso(toDate);
    const day = String(adj.voucherDate || "").slice(0, 10);
    const matchesDate = (!from || day >= from) && (!to || day <= to);

    return matchesStore && matchesStatus && matchesSearch && matchesDate;
  });

  const handleSearch = () => {
    // Search logic is handled by filteredAdjustments
  };

  const handleClear = () => {
    setSelectedStore("");
    setFromDate("");
    setToDate("");
    setSearchQuery("");
  };

  const handlePrint = (voucherNo: string) => {
    const row = adjustments.find((adj) => adj.voucherNo === voucherNo);
    if (row) printAdjustment(row);
  };

  // Approval posts the quantities through the stock ledger; only pending adjustments can be deleted.
  const approveMutation = useMutation({
    mutationFn: (id: string) => apiEndpoints.stockAdjustments.approve(Number(id)),
    onSuccess: () => {
      toast({ title: "Adjustment approved", description: "Stock has been updated." });
      queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });
    },
    onError: (error: any) => {
      toast({ title: "Unable to approve", description: error?.message, variant: "destructive" });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiEndpoints.stockAdjustments.delete(Number(id)),
    onSuccess: () => {
      toast({ title: "Adjustment deleted" });
      queryClient.invalidateQueries({ queryKey: ["stock-adjustments"] });
    },
    onError: (error: any) => {
      toast({ title: "Unable to delete", description: error?.message, variant: "destructive" });
    },
  });

  const busy = approveMutation.isPending || deleteMutation.isPending;

  const handleDelete = (id: string) => {
    const row = adjustments.find((adj) => adj.id === id);
    if (busy || !window.confirm(`Delete adjustment ${row?.voucherNo || id}? Only pending adjustments can be deleted.`)) return;
    deleteMutation.mutate(id);
  };

  const handleSubmit = (id: string) => {
    const row = adjustments.find((adj) => adj.id === id);
    if (busy || !window.confirm(`Approve adjustment ${row?.voucherNo || id}? Stock will change.`)) return;
    approveMutation.mutate(id);
  };

  const fieldClass =
    "border-[#D5E1F2] bg-white text-[#0B1B33] placeholder:text-[#8AA0BE] focus-visible:ring-[#0C4CA1]/30";

  useEffect(() => {
    document.title = "Approve Adjustments | Renata";
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader title="Approve Adjustments" subtitle="Approve or delete pending stock adjustments" icon={CheckCircle} />
      {/* Filter Section */}
      <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
        <CardHeader className="pb-4">
          <CardTitle className="flex items-center gap-3 text-lg font-semibold">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white shadow-[0_8px_16px_-10px_rgba(12,76,161,0.9)]">
              <CheckCircle className="h-4 w-4" />
            </div>
            <div>
              <span className="block text-[#0C4CA1]">Find adjustments</span>
              <span className="text-sm font-normal text-[#2C4A73]">
                Filter by store, date or voucher number.
              </span>
            </div>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <Label htmlFor="store" className="text-sm font-medium text-[#2C4A73]">Store</Label>
              <Select value={selectedStore} onValueChange={setSelectedStore} disabled={depotsLoading}>
                <SelectTrigger id="store" className={`mt-1 ${fieldClass}`}>
                  <SelectValue placeholder="Select Store" />
                </SelectTrigger>
                <SelectContent>
                  {depotsLoading ? (
                    <div className="px-2 py-1.5 text-sm text-muted-foreground">Loading...</div>
                  ) : depots.length === 0 ? (
                    <div className="px-2 py-1.5 text-sm text-muted-foreground">No stores available</div>
                  ) : (
                    depots.map((depot: any) => (
                      <SelectItem key={depot.id} value={depot.name}>
                        {depot.name}
                      </SelectItem>
                    ))
                  )}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="fromDate" className="text-sm font-medium text-[#2C4A73]">From</Label>
              <Input
                id="fromDate"
                type="text"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
                placeholder="DD/MM/YYYY"
                className={`mt-1 ${fieldClass}`}
              />
            </div>
            <div>
              <Label htmlFor="toDate" className="text-sm font-medium text-[#2C4A73]">To</Label>
              <Input
                id="toDate"
                type="text"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
                placeholder="DD/MM/YYYY"
                className={`mt-1 ${fieldClass}`}
              />
            </div>
            <div className="flex items-end gap-2">
              <Button onClick={handleSearch} className="flex-1 bg-[#0C4CA1] text-white hover:bg-[#08357A]">
                <Search className="h-4 w-4 mr-2" />
                Search
              </Button>
              <Button
                onClick={handleClear}
                variant="outline"
                className="flex-1 border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
              >
                Clear
              </Button>
            </div>
          </div>

          <div className="flex items-center gap-6">
            <div className="flex items-center gap-4">
              <Label className="text-sm font-medium text-[#2C4A73]">Status:</Label>
              <RadioGroup
                value={statusFilter}
                onValueChange={(value) => setStatusFilter(value as "pending" | "approved")}
                className="flex gap-4"
              >
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="pending" id="pending" />
                  <Label htmlFor="pending" className="cursor-pointer font-normal text-[#0B1B33]">Pending</Label>
                </div>
                <div className="flex items-center space-x-2">
                  <RadioGroupItem value="approved" id="approved" />
                  <Label htmlFor="approved" className="cursor-pointer font-normal text-[#0B1B33]">Approved</Label>
                </div>
              </RadioGroup>
            </div>

            <div className="flex-1 max-w-md">
              <div className="relative">
                <Search className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#8AA0BE]" />
                <Input
                  placeholder="Search records..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className={`pr-10 ${fieldClass}`}
                />
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Table Section */}
      <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
        <CardContent className="p-6">
          <div className="overflow-x-auto rounded-lg border border-[#D5E1F2]">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">SL</TableHead>
                  <TableHead>Voucher No.</TableHead>
                  <TableHead>Voucher Date</TableHead>
                  <TableHead>Store</TableHead>
                  <TableHead className="w-32">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredAdjustments.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                      No adjustment requests found
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredAdjustments.map((adj, index) => (
                    <TableRow key={adj.id} className={index % 2 === 0 ? "bg-white" : "bg-gray-50"}>
                      <TableCell>{index + 1}</TableCell>
                      <TableCell className="font-medium">{adj.voucherNo}</TableCell>
                      <TableCell>{adj.voucherDate}</TableCell>
                      <TableCell>{adj.store}</TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handlePrint(adj.voucherNo)}
                            className="h-8 w-8 p-0 text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
                            title="Print"
                          >
                            <Printer className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDelete(adj.id)}
                            disabled={busy || adj.status !== "pending" || !canEditStock}
                            className="h-8 w-8 p-0 text-red-600 hover:text-red-700 hover:bg-red-50"
                            title={canEditStock ? "Delete" : "Only warehouse or a depot manager can delete adjustments"}
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                          {adj.status === "pending" && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleSubmit(adj.id)}
                              disabled={busy || !canApproveStock}
                              className="h-8 w-8 p-0 text-green-600 hover:text-green-700 hover:bg-green-50"
                              title={canApproveStock ? "Approve" : "Only a depot manager can approve adjustments"}
                            >
                              <CheckCircle className="h-4 w-4" />
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
