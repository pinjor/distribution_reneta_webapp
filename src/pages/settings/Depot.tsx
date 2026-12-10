import { useEffect, useMemo, useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Warehouse, ArrowLeft, MapPin, Layers } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { useToast } from "@/hooks/use-toast";
import { MasterDataTable, ColumnDef } from "@/components/master-data/MasterDataTable";
import { getBadgeVariant } from "@/utils/badgeColors";
import { FormDialog } from "@/components/master-data/FormDialog";
import { fieldClass, fieldWrapClass, labelClass, requiredMark } from "@/components/transport/transportUi";
import { useRoutedForm } from "@/hooks/useRoutedForm";
import { cn } from "@/lib/utils";
import { apiEndpoints } from "@/lib/api";

interface Depot {
  id: string;
  code: string;
  name: string;
  location: string;
  capacity: string;
  status: "active" | "inactive";
  companyId?: string;
  warehouse?: string;
  zone?: string;
  storageType?: "General Store" | "Cold" | "Cool";
}


export default function Depot() {
  const { toast } = useToast();
  const [showAddForm, setShowAddForm] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [selectedDepot, setSelectedDepot] = useState<Depot | null>(null);
  const [warehouse, setWarehouse] = useState("");
  const [zone, setZone] = useState("");
  const [storageType, setStorageType] = useState<"General Store" | "Cold" | "Cool">("General Store");
  const [companies, setCompanies] = useState<Array<{ id: number; name: string; code: string }>>([]);
  const [companyId, setCompanyId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    code: "",
    name: "",
    location: "",
    capacity: "",
  });

  const [depots, setDepots] = useState<Depot[]>([]);

  const mapDepot = (row: any): Depot => ({
    id: String(row.id),
    code: row.code || "",
    name: row.name || "",
    location: row.city || row.address || "",
    capacity: "",
    status: row.is_active === false ? "inactive" : "active",
    companyId: row.company_id != null ? String(row.company_id) : "",
    warehouse: "",
    zone: "",
    storageType: "General Store",
  });

  const formatApiError = (err: unknown): string => {
    const anyErr = err as { message?: string; details?: { detail?: unknown } };
    const detail = anyErr?.details?.detail;
    if (Array.isArray(detail)) {
      return detail.map((item: any) => item?.msg || JSON.stringify(item)).join("; ");
    }
    if (typeof detail === "string") return detail;
    return anyErr?.message || "Request failed";
  };

  const loadDepots = async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await apiEndpoints.depots.getAll();
      setDepots(Array.isArray(rows) ? rows.map(mapDepot) : []);
    } catch (err) {
      const message = formatApiError(err);
      setError(message);
      setDepots([]);
      toast({ title: "Failed to load depots", description: message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    document.title = "Depot | Renata";
    fetchCompanies();
    loadDepots();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchCompanies = async () => {
    try {
      const data = await apiEndpoints.companies.getAll();
      setCompanies(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("Failed to fetch companies:", error);
    }
  };

  const resetForm = () => {
    setFormData({
      code: "",
      name: "",
      location: "",
      capacity: "",
    });
    setWarehouse("");
    setZone("");
    setStorageType("General Store");
    setCompanyId("");
    setEditMode(false);
    setSelectedDepot(null);
    setShowAddForm(false);
  };

  const handleChange = (field: "code" | "name" | "location" | "capacity", value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const validateDepot = (): boolean => {
    if (!formData.code.trim() || !formData.name.trim() || !formData.location.trim()) {
      toast({
        title: "Missing information",
        description: "Depot code, name, and location are required.",
        variant: "destructive",
      });
      return false;
    }

    const duplicate = depots.some(
      (depot) => depot.code.trim().toLowerCase() === formData.code.trim().toLowerCase() && depot.id !== selectedDepot?.id,
    );

    if (duplicate) {
      toast({
        title: "Duplicate depot code",
        description: "This depot code already exists. Please provide a unique code.",
        variant: "destructive",
      });
      return false;
    }

    return true;
  };

  const handleAdd = async () => {
    if (!validateDepot()) return;
    if (!companyId) {
      toast({
        title: "Missing information",
        description: "Company is required.",
        variant: "destructive",
      });
      return;
    }
    const payload = {
      code: formData.code.trim(),
      name: formData.name.trim(),
      city: formData.location.trim(),
      address: formData.location.trim(),
      company_id: Number(companyId),
      is_active: true,
    };
    setSaving(true);
    try {
      if (editMode && selectedDepot) {
        await apiEndpoints.depots.update(Number(selectedDepot.id), payload);
        toast({ title: "Depot updated", description: "Depot information has been updated successfully." });
      } else {
        const created = await apiEndpoints.depots.create(payload);
        toast({ title: "Depot added", description: `New depot created with code ${created.code}.` });
      }
      await loadDepots();
      route.close();
    } catch (err) {
      toast({
        title: editMode ? "Failed to update depot" : "Failed to create depot",
        description: formatApiError(err),
        variant: "destructive",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleEdit = (depot: Depot) => {
    setSelectedDepot(depot);
    setFormData({
      code: depot.code,
      name: depot.name,
      location: depot.location,
      capacity: depot.capacity,
    });
    setWarehouse(depot.warehouse || "");
    setZone(depot.zone || "");
    setStorageType(depot.storageType || "General Store");
    setCompanyId(depot.companyId || "");
    setEditMode(true);
    setShowAddForm(true);
  };

  const handleDelete = async (depot: Depot) => {
    if (!window.confirm(`Delete depot ${depot.name}? This cannot be undone.`)) return;
    try {
      await apiEndpoints.depots.delete(Number(depot.id));
      toast({ title: "Depot deleted", description: "The depot has been removed.", variant: "destructive" });
      await loadDepots();
    } catch (err) {
      toast({ title: "Failed to delete depot", description: formatApiError(err), variant: "destructive" });
    }
  };

  const handleCancel = () => {
    resetForm();
  };

  const columns: ColumnDef<Depot>[] = useMemo(
    () => [
      {
        key: "name",
        header: "Depot Name",
        render: (_, depot) => <span className="font-medium">{depot.name}</span>,
      },
      {
        key: "location",
        header: "Location",
        render: (_, depot) => (
          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-muted-foreground" />
            {depot.location}
          </div>
        ),
      },
    ],
    [],
  );

  // The add/edit form is a modal kept in the address (?form=new / ?form=edit&id=...), so a refresh keeps it open.
  const route = useRoutedForm({
    key: "depot",
    isOpen: showAddForm,
    items: loading ? null : depots,
    getId: (row: Depot) => row.id,
    onOpenNew: () => {
      resetForm();
      setShowAddForm(true);
    },
    onOpenEdit: handleEdit,
    onClose: resetForm,
    values: formData,
    setValues: setFormData,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Depot Management"
        subtitle="Manage warehouses, distribution centers, and storage facilities"
        icon={Warehouse}
        variant="indigo"
      />

      {error && <p className="text-sm text-destructive">{error}</p>}

      <MasterDataTable
        title="All Depots"
        description={`Total locations: ${depots.length}`}
        data={depots}
        columns={columns}
        searchPlaceholder="Search depots..."
        searchFields={["code", "name", "location", "warehouse", "zone"]}
        itemsPerPage={10}
        onAdd={route.openNew}
        onEdit={route.openEdit}
        onDelete={handleDelete}
        emptyMessage={loading ? "Loading depots..." : "No depots found"}
        showCode={true}
        codeKey="code"
      />
      <FormDialog
        open={showAddForm}
        onClose={route.close}
        onSubmit={handleAdd}
        icon={Warehouse}
        title={editMode ? "Edit Depot" : "Add New Depot"}
        description={editMode ? "Update depot information" : "Create a new depot or warehouse"}
        submitLabel={editMode ? "Update Depot" : "Create Depot"}
        busy={saving}
        wide
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="depot-company">Company {requiredMark}</Label>
              <Select value={companyId} onValueChange={setCompanyId}>
                <SelectTrigger id="depot-company">
                  <SelectValue placeholder="Select company" />
                </SelectTrigger>
                <SelectContent>
                  {companies.length > 0 ? (
                    companies.map((company) => (
                      <SelectItem key={company.id} value={String(company.id)}>
                        {company.name} ({company.code})
                      </SelectItem>
                    ))
                  ) : (
                    <div className="px-2 py-1.5 text-sm text-muted-foreground">No companies available</div>
                  )}
                </SelectContent>
              </Select>
              <p className="text-[11px] text-[#64748B]">Select company from master data</p>
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="depot-code">Depot Code {requiredMark}</Label>
              <Input
                id="depot-code"
                placeholder="e.g., 120"
                value={formData.code}
                onChange={(e) => handleChange("code", e.target.value)}
                className={fieldClass}
              />
              <p className="text-[11px] text-[#64748B]">Unique identifier used throughout the system.</p>
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="depot-name">Depot Name {requiredMark}</Label>
              <Input
                id="depot-name"
                placeholder="Kushtia Depot"
                value={formData.name}
                onChange={(e) => handleChange("name", e.target.value)}
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="depot-location">Location {requiredMark}</Label>
              <Input
                id="depot-location"
                placeholder="City, Region"
                value={formData.location}
                onChange={(e) => handleChange("location", e.target.value)}
                className={fieldClass}
              />
            </div>
          </div>
        </div>
      </FormDialog>
    </div>
  );
}
