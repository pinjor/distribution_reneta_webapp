import { useEffect, useState } from "react";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Building2, Mail, Phone, MapPin } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { MasterDataTable, ColumnDef } from "@/components/master-data/MasterDataTable";
import { FormDialog } from "@/components/master-data/FormDialog";
import { fieldClass, fieldWrapClass, labelClass, requiredMark } from "@/components/transport/transportUi";
import { useRoutedForm } from "@/hooks/useRoutedForm";
import { generateCode } from "@/utils/codeGenerator";
import { getBadgeVariant } from "@/utils/badgeColors";
import { apiEndpoints } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Company {
  id: string;
  code: string;
  name: string;
  taxId: string;
  email: string;
  phone: string;
  address: string;
  city: string;
  country: string;
  status: "active" | "inactive";
}

const emptyForm = { name: "", taxId: "", email: "", phone: "", address: "", city: "", country: "" };

export default function Company() {
  // Company-wide catalogue: head office only (catalog.write, decision 2026-12-09).
  const { hasPermission } = useAuth();
  const canEdit = hasPermission("catalog.write");
  const { toast } = useToast();
  const [showAddForm, setShowAddForm] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [selectedCompany, setSelectedCompany] = useState<Company | null>(null);
  const [newCompanyCode, setNewCompanyCode] = useState<string>("");
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formData, setFormData] = useState(emptyForm);

  const mapCompany = (row: any): Company => ({
    id: String(row.id),
    code: row.code || "",
    name: row.name || "",
    taxId: row.gstin || "",
    email: row.email || "",
    phone: row.phone || "",
    address: row.address || "",
    city: row.city || "",
    country: row.country || "",
    status: row.is_active === false ? "inactive" : "active",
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

  const loadCompanies = async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await apiEndpoints.companies.getAll();
      setCompanies(Array.isArray(rows) ? rows.map(mapCompany) : []);
    } catch (err) {
      const message = formatApiError(err);
      setError(message);
      setCompanies([]);
      toast({ title: "Failed to load companies", description: message, variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    document.title = "Company | Renata";
    loadCompanies();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const generateCompanyCode = (): string => generateCode("COMP", companies.map((c) => c.code));

  // Generate code when form opens for new company
  useEffect(() => {
    if (showAddForm && !editMode) {
      setNewCompanyCode(generateCompanyCode());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showAddForm, editMode, companies.length]);

  const resetForm = () => {
    setFormData(emptyForm);
    setNewCompanyCode("");
    setEditMode(false);
    setSelectedCompany(null);
    setShowAddForm(false);
  };

  const route = useRoutedForm({
    key: "company",
    isOpen: showAddForm,
    items: loading ? null : companies,
    getId: (company: Company) => company.id,
    onOpenNew: () => {
      resetForm();
      setShowAddForm(true);
    },
    onOpenEdit: (company: Company) => {
      setSelectedCompany(company);
      setFormData({
        name: company.name,
        taxId: company.taxId,
        email: company.email,
        phone: company.phone,
        address: company.address,
        city: company.city,
        country: company.country,
      });
      setEditMode(true);
      setShowAddForm(true);
    },
    onClose: resetForm,
    values: formData,
    setValues: setFormData,
  });

  const handleSave = async () => {
    if (!formData.name.trim()) {
      toast({ title: "Missing required fields", description: "Company name is required.", variant: "destructive" });
      return;
    }
    const payload = {
      name: formData.name.trim(),
      address: formData.address || null,
      city: formData.city || null,
      country: formData.country || null,
      email: formData.email || null,
      phone: formData.phone || null,
      gstin: formData.taxId || null,
    };
    setSaving(true);
    try {
      if (editMode && selectedCompany) {
        await apiEndpoints.companies.update(Number(selectedCompany.id), payload);
        toast({ title: "Company updated", description: "Company information has been updated successfully." });
      } else {
        const created = await apiEndpoints.companies.create({
          ...payload,
          code: newCompanyCode || generateCompanyCode(),
          is_active: true,
        });
        toast({ title: "Company added", description: `New company created with code ${created.code}.` });
      }
      await loadCompanies();
      route.close();
    } catch (err) {
      toast({
        title: editMode ? "Failed to update company" : "Failed to create company",
        description: formatApiError(err),
        variant: "destructive",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (company: Company) => {
    if (!window.confirm(`Delete company ${company.name}? This cannot be undone.`)) return;
    try {
      await apiEndpoints.companies.delete(Number(company.id));
      toast({ title: "Company deleted", description: "The company has been removed.", variant: "destructive" });
      await loadCompanies();
    } catch (err) {
      toast({ title: "Failed to delete company", description: formatApiError(err), variant: "destructive" });
    }
  };

  const handleChange = (field: keyof typeof emptyForm, value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const columns: ColumnDef<Company>[] = [
    {
      key: "name",
      header: "Company Name",
      render: (_, company) => <span className="font-medium">{company.name}</span>,
    },
    {
      key: "taxId",
      header: "Tax ID",
      render: (_, company) => <span className="text-sm">{company.taxId || "—"}</span>,
    },
    {
      key: "email",
      header: "Contact",
      render: (_, company) => (
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-sm">
            <Mail className="h-3 w-3 text-muted-foreground" />
            {company.email || "—"}
          </div>
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Phone className="h-3 w-3" />
            {company.phone || "—"}
          </div>
        </div>
      ),
    },
    {
      key: "city",
      header: "Location",
      render: (_, company) => (
        <div className="flex items-center gap-2 text-sm">
          <MapPin className="h-4 w-4 text-muted-foreground" />
          <div>
            <div>{company.city}</div>
            <div className="text-muted-foreground">{company.country}</div>
          </div>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (value) => <Badge variant={getBadgeVariant(value)}>{String(value)}</Badge>,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader title="Company Management" subtitle="Manage company profiles and business entities" icon={Building2} />

      {error && <p className="text-sm text-destructive">{error}</p>}

      <MasterDataTable
        title="All Companies"
        description={`Total entities: ${companies.length}`}
        data={companies}
        columns={columns}
        searchPlaceholder="Search companies..."
        searchFields={["name", "code", "email", "taxId", "city", "country"]}
        itemsPerPage={10}
        onAdd={canEdit ? route.openNew : undefined}
        onEdit={canEdit ? route.openEdit : undefined}
        onDelete={canEdit ? handleDelete : undefined}
        emptyMessage={loading ? "Loading companies..." : "No companies found"}
        showCode={true}
        codeKey="code"
      />

      <FormDialog
        open={showAddForm}
        onClose={route.close}
        onSubmit={handleSave}
        icon={Building2}
        title={editMode ? "Edit Company" : "Add New Company"}
        description={editMode ? "Update company information." : "Create a new company profile."}
        submitLabel={editMode ? "Update Company" : "Create Company"}
        busy={saving}
        canSubmit={Boolean(formData.name.trim())}
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-code">
              Company Code {requiredMark}
            </Label>
            <Input
              id="company-code"
              value={editMode && selectedCompany?.code ? selectedCompany.code : newCompanyCode}
              disabled
              className={cn(fieldClass, "font-mono")}
            />
            <p className="text-[11px] text-[#64748B]">Auto-generated code (cannot be changed)</p>
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-name">
              Company Name {requiredMark}
            </Label>
            <Input
              id="company-name"
              value={formData.name}
              onChange={(e) => handleChange("name", e.target.value)}
              placeholder="Enter company name"
              className={fieldClass}
            />
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-tax">
              Tax ID / BIN
            </Label>
            <Input
              id="company-tax"
              value={formData.taxId}
              onChange={(e) => handleChange("taxId", e.target.value)}
              placeholder="Tax or BIN number"
              className={fieldClass}
            />
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-email">
              Email
            </Label>
            <Input
              id="company-email"
              type="email"
              value={formData.email}
              onChange={(e) => handleChange("email", e.target.value)}
              placeholder="contact@company.com"
              className={fieldClass}
            />
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-phone">
              Phone
            </Label>
            <Input
              id="company-phone"
              type="tel"
              value={formData.phone}
              onChange={(e) => handleChange("phone", e.target.value)}
              placeholder="01XXXXXXXXX"
              className={fieldClass}
            />
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-city">
              City
            </Label>
            <Input
              id="company-city"
              value={formData.city}
              onChange={(e) => handleChange("city", e.target.value)}
              placeholder="City"
              className={fieldClass}
            />
          </div>
          <div className={cn(fieldWrapClass, "sm:col-span-2")}>
            <Label className={labelClass} htmlFor="company-address">
              Address
            </Label>
            <Textarea
              id="company-address"
              value={formData.address}
              onChange={(e) => handleChange("address", e.target.value)}
              placeholder="House, road, area"
              rows={2}
              className={cn(fieldClass, "h-auto")}
            />
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="company-country">
              Country
            </Label>
            <Input
              id="company-country"
              value={formData.country}
              onChange={(e) => handleChange("country", e.target.value)}
              placeholder="Bangladesh"
              className={fieldClass}
            />
          </div>
        </div>
      </FormDialog>
    </div>
  );
}
