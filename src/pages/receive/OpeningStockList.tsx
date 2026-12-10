import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { format } from "date-fns";
import { Eye, Pencil, PackagePlus, RefreshCw, Send, ClipboardList, Clock, CheckCircle, XCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KPICard } from "@/components/dashboard/KPICard";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { NtDateField, dateTriggerClass } from "@/components/theme/NtDateField";
import { DataTableLoading } from "@/components/data-table/DataTableLoading";
import { apiEndpoints } from "@/lib/api";

interface OpeningRow {
  id: number;
  requestNumber: string;
  depotName?: string;
  productCount: number;
  totalQuantity: number;
  requestedByName?: string;
  requestDate?: string;
  status: string;
  postingStatus: string;
  reviewedByName?: string | null;
  requestedBy: number;
}

const statusVariant = (status: string) => {
  if (status === "Approved") return "default";
  if (status === "Rejected") return "destructive";
  if (status === "Pending Approval") return "secondary";
  return "outline";
};

export default function OpeningStockList() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [loading, setLoading] = useState(false);
  const [rows, setRows] = useState<OpeningRow[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const limit = 20;
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [depotId, setDepotId] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [depots, setDepots] = useState<Array<{ id: number; name: string }>>([]);
  const [summary, setSummary] = useState({ total: 0, pendingApproval: 0, approved: 0, rejected: 0 });
  const [summaryError, setSummaryError] = useState(false);

  const load = async () => {
    try {
      setLoading(true);
      const params: Record<string, unknown> = { skip, limit };
      if (q.trim()) params.q = q.trim();
      if (status !== "all") params.status = status;
      if (depotId !== "all") params.depot_id = Number(depotId);
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      const [list, counts] = await Promise.all([
        apiEndpoints.openingStock.getAll(params),
        apiEndpoints.openingStock.summary(),
      ]);
      setRows(list.items || []);
      setTotal(list.total || 0);
      setSummary({
        total: counts.total || 0,
        pendingApproval: counts.pendingApproval || 0,
        approved: counts.approved || 0,
        rejected: counts.rejected || 0,
      });
      setSummaryError(false);
    } catch (error: any) {
      setRows([]);
      setSummaryError(true);
      toast({ title: "Unable to load opening stock", description: error?.message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    apiEndpoints.depots.getAll().then((data) => setDepots(Array.isArray(data) ? data : [])).catch(() => setDepots([]));
  }, []);

  useEffect(() => {
    load();
  }, [skip, status, depotId]);

  const submitDraft = async (id: number) => {
    try {
      await apiEndpoints.openingStock.submit(id);
      toast({ title: "Submitted for approval" });
      load();
    } catch (error: any) {
      toast({ title: "Submit failed", description: error?.message, variant: "destructive" });
    }
  };

  const fieldClass =
    "border-[#D5E1F2] bg-white text-[#0B1B33] placeholder:text-[#8AA0BE] focus-visible:ring-[#0C4CA1]/30";
  const metric = (value: number) => (loading ? "..." : summaryError ? "—" : value.toLocaleString());

  useEffect(() => {
    document.title = "Opening Stock | Renata";
  }, []);

  return (
    <main className="space-y-6">
      <PageHeader title="Opening Stock" subtitle="Enter the first stock count of a depot for approval" icon={PackagePlus} />
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button
          variant="outline"
          size="sm"
          onClick={load}
          disabled={loading}
          className="border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
        >
          <RefreshCw className="h-4 w-4 mr-2" />
          Refresh
        </Button>
        <Button
          size="sm"
          className="bg-[#0C4CA1] text-white hover:bg-[#08357A]"
          onClick={() => navigate("/receive/opening-stock/new")}
        >
          <PackagePlus className="h-4 w-4 mr-1.5" />
          New Request
        </Button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KPICard title="Total Requests" value={metric(summary.total)} icon={ClipboardList} description="All opening stock requests" index={0} />
        <KPICard title="Pending Approval" value={metric(summary.pendingApproval)} icon={Clock} description="Waiting for admin review" index={1} />
        <KPICard title="Approved" value={metric(summary.approved)} icon={CheckCircle} description="Approved and posted to stock" index={2} />
        <KPICard title="Rejected" value={metric(summary.rejected)} icon={XCircle} description="Returned to the requester" index={3} />
      </div>

      <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
        <CardHeader className="pb-4">
          <CardTitle className="flex items-center gap-3 text-lg font-semibold">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white shadow-[0_8px_16px_-10px_rgba(12,76,161,0.9)]">
              <PackagePlus className="h-4 w-4" />
            </div>
            <div>
              <span className="block text-[#0C4CA1]">Opening Stock</span>
              <span className="text-sm font-normal text-[#2C4A73]">
                Create, submit and track initial stock requests. Stock is added only after admin approval.
              </span>
            </div>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="space-y-2">
              <Label className="text-[#2C4A73]">Search</Label>
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Request number" className={`w-[200px] ${fieldClass}`} />
            </div>
            <div className="space-y-2">
              <Label className="text-[#2C4A73]">Status</Label>
              <Select value={status} onValueChange={(v) => { setSkip(0); setStatus(v); }}>
                <SelectTrigger className={`w-[200px] ${fieldClass}`}><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="Draft">Draft</SelectItem>
                  <SelectItem value="Pending Approval">Pending Approval</SelectItem>
                  <SelectItem value="Approved">Approved</SelectItem>
                  <SelectItem value="Rejected">Rejected</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label className="text-[#2C4A73]">Depot</Label>
              <Select value={depotId} onValueChange={(v) => { setSkip(0); setDepotId(v); }}>
                <SelectTrigger className={`w-[200px] ${fieldClass}`}><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All depots</SelectItem>
                  {depots.map((depot) => (
                    <SelectItem key={depot.id} value={String(depot.id)}>{depot.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label className="text-[#2C4A73]">From</Label>
              <NtDateField value={dateFrom} onChange={(value) => setDateFrom(value)} triggerClassName={dateTriggerClass} />
            </div>
            <div className="space-y-2">
              <Label className="text-[#2C4A73]">To</Label>
              <NtDateField value={dateTo} onChange={(value) => setDateTo(value)} triggerClassName={dateTriggerClass} />
            </div>
            <Button
              className="bg-[#0C4CA1] text-white hover:bg-[#08357A]"
              onClick={() => { setSkip(0); load(); }}
              disabled={loading}
            >
              Apply
            </Button>
          </div>

          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Request Number</TableHead>
                <TableHead>Depot</TableHead>
                <TableHead>Product Count</TableHead>
                <TableHead>Total Quantity</TableHead>
                <TableHead>Requested By</TableHead>
                <TableHead>Request Date</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Posting</TableHead>
                <TableHead>Reviewed By</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading && (
                <DataTableLoading columns={10} />
              )}
              {!loading && rows.length === 0 && (
                <TableRow><TableCell colSpan={10}>No opening stock requests found.</TableCell></TableRow>
              )}
              {!loading && rows.map((row) => (
                <TableRow key={row.id}>
                  <TableCell className="font-medium">{row.requestNumber}</TableCell>
                  <TableCell>{row.depotName || "—"}</TableCell>
                  <TableCell>{row.productCount}</TableCell>
                  <TableCell>{row.totalQuantity}</TableCell>
                  <TableCell>{row.requestedByName || "—"}</TableCell>
                  <TableCell>{row.requestDate ? format(new Date(row.requestDate), "dd MMM yyyy") : "—"}</TableCell>
                  <TableCell><Badge variant={statusVariant(row.status)}>{row.status}</Badge></TableCell>
                  <TableCell>
                    <Badge variant="outline">{row.postingStatus === "posted" ? "Posted" : row.postingStatus === "failed" ? "Posting Failed" : "Not Posted"}</Badge>
                  </TableCell>
                  <TableCell>{row.reviewedByName || "—"}</TableCell>
                  <TableCell className="space-x-2">
                    <Button size="sm" variant="ghost" className="text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]" onClick={() => navigate(`/receive/opening-stock/${row.id}`)}>
                      <Eye className="h-4 w-4" />
                    </Button>
                    {row.status === "Draft" && (user?.id === row.requestedBy || user?.role === "admin") && (
                      <Button size="sm" variant="ghost" onClick={() => navigate(`/receive/opening-stock/${row.id}/edit`)}>
                        <Pencil className="h-4 w-4" />
                      </Button>
                    )}
                    {row.status === "Draft" && (user?.id === row.requestedBy || user?.role === "admin") && (
                      <Button size="sm" variant="ghost" onClick={() => submitDraft(row.id)}>
                        <Send className="h-4 w-4" />
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <div className="flex items-center justify-between text-sm text-[#2C4A73]">
            <span>{total} request(s)</span>
            <div className="space-x-2">
              <Button variant="outline" size="sm" className="border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]" disabled={skip === 0} onClick={() => setSkip(Math.max(0, skip - limit))}>Previous</Button>
              <Button variant="outline" size="sm" className="border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]" disabled={skip + limit >= total} onClick={() => setSkip(skip + limit)}>Next</Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </main>
  );
}
