import { useEffect, useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { User, ArrowLeft, Mail, Phone, MapPin, GraduationCap } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { useToast } from "@/hooks/use-toast";
import { MasterDataTable, ColumnDef } from "@/components/master-data/MasterDataTable";
import { generateCode } from "@/utils/codeGenerator";
import { getBadgeVariant } from "@/utils/badgeColors";
import { FormDialog } from "@/components/master-data/FormDialog";
import { fieldClass, fieldWrapClass, labelClass, requiredMark } from "@/components/transport/transportUi";
import { useRoutedForm } from "@/hooks/useRoutedForm";
import { cn } from "@/lib/utils";
import { apiEndpoints } from "@/lib/api";

interface Doctor {
  id: string;
  code: string;
  name: string;
  specialization: string;
  registrationNumber: string;
  qualification: string;
  email: string;
  phone: string;
  address: string;
  city: string;
  status: "active" | "inactive";
}

export default function Doctor() {
  const { toast } = useToast();
  const [showAddForm, setShowAddForm] = useState(false);
  const [editMode, setEditMode] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState<Doctor | null>(null);
  const [newDoctorCode, setNewDoctorCode] = useState<string>("");
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [formData, setFormData] = useState({
    name: "",
    specialization: "",
    registrationNumber: "",
    qualification: "",
    email: "",
    phone: "",
    address: "",
    city: "",
  });

  const mapDoctor = (row: any): Doctor => ({
    id: String(row.id),
    code: row.code || "",
    name: row.name || "",
    specialization: row.specialization || "",
    registrationNumber: row.registration_number || "",
    qualification: row.qualification || "",
    email: row.email || "",
    phone: row.phone || "",
    address: row.address || "",
    city: row.city || "",
    status: row.is_active === false ? "inactive" : "active",
  });

  const formatApiError = (err: unknown): string => {
    const anyErr = err as { message?: string; details?: { detail?: unknown } };
    const detail = anyErr?.details?.detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item: any) => item?.msg || JSON.stringify(item))
        .join("; ");
    }
    if (typeof detail === "string") return detail;
    return anyErr?.message || "Request failed";
  };

  const loadDoctors = async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await apiEndpoints.doctors.getAll();
      setDoctors(Array.isArray(rows) ? rows.map(mapDoctor) : []);
    } catch (err) {
      const message = formatApiError(err);
      setError(message);
      setDoctors([]);
      toast({
        title: "Failed to load doctors",
        description: message,
        variant: "destructive",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    document.title = "Doctor | Renata";
    loadDoctors();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const generateDoctorCode = (): string => {
    const existingCodes = doctors.map(d => d.code);
    return generateCode("DOC", existingCodes);
  };

  // Generate code when form opens for new doctor
  useEffect(() => {
    if (showAddForm && !editMode) {
      setNewDoctorCode(generateDoctorCode());
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showAddForm, editMode]);

  const handleAdd = async () => {
    if (!formData.name.trim() || !formData.specialization.trim() || !formData.registrationNumber.trim()) {
      toast({
        title: "Missing required fields",
        description: "Name, specialization, and registration number are required.",
        variant: "destructive",
      });
      return;
    }
    const payload = {
      name: formData.name.trim(),
      specialization: formData.specialization.trim(),
      registration_number: formData.registrationNumber.trim(),
      qualification: formData.qualification || null,
      email: formData.email || null,
      phone: formData.phone || null,
      address: formData.address || null,
      city: formData.city || null,
    };
    setSaving(true);
    try {
      if (editMode && selectedDoctor) {
        await apiEndpoints.doctors.update(Number(selectedDoctor.id), payload);
        toast({
          title: "Doctor updated",
          description: "Doctor information has been updated successfully.",
        });
      } else {
        const created = await apiEndpoints.doctors.create({
          ...payload,
          code: newDoctorCode || undefined,
          is_active: true,
        });
        toast({
          title: "Doctor added",
          description: `New doctor created with code ${created.code}.`,
        });
      }
      await loadDoctors();
      route.close();
    } catch (err) {
      toast({
        title: editMode ? "Failed to update doctor" : "Failed to create doctor",
        description: formatApiError(err),
        variant: "destructive",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleEdit = (doctor: Doctor) => {
    setSelectedDoctor(doctor);
    setFormData({
      name: doctor.name,
      specialization: doctor.specialization,
      registrationNumber: doctor.registrationNumber,
      qualification: doctor.qualification,
      email: doctor.email,
      phone: doctor.phone,
      address: doctor.address,
      city: doctor.city,
    });
    setEditMode(true);
    setShowAddForm(true);
  };

  const handleDelete = async (doctor: Doctor) => {
    if (!window.confirm(`Delete doctor ${doctor.name}? This cannot be undone.`)) return;
    try {
      await apiEndpoints.doctors.delete(Number(doctor.id));
      toast({
        title: "Doctor deleted",
        description: "The doctor has been removed.",
        variant: "destructive",
      });
      await loadDoctors();
    } catch (err) {
      toast({
        title: "Failed to delete doctor",
        description: formatApiError(err),
        variant: "destructive",
      });
    }
  };

  const handleCancel = () => {
    resetForm();
  };

  const resetForm = () => {
    setFormData({
      name: "",
      specialization: "",
      registrationNumber: "",
      qualification: "",
      email: "",
      phone: "",
      address: "",
      city: "",
    });
    setNewDoctorCode("");
    setEditMode(false);
    setSelectedDoctor(null);
    setShowAddForm(false);
  };

  const handleChange = (field: string, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }));
  };

  // Define table columns
  const columns: ColumnDef<Doctor>[] = [
    {
      key: "name",
      header: "Doctor Name",
      render: (_, doctor) => (
        <span className="font-medium">{doctor.name}</span>
      ),
    },
    {
      key: "specialization",
      header: "Specialization",
      render: (_, doctor) => (
        <Badge variant="outline">{doctor.specialization}</Badge>
      ),
    },
    {
      key: "qualification",
      header: "Qualification",
      render: (_, doctor) => (
        <div className="flex items-center gap-2 text-sm">
          <GraduationCap className="h-4 w-4 text-muted-foreground" />
          {doctor.qualification}
        </div>
      ),
    },
    {
      key: "registrationNumber",
      header: "Registration",
      render: (_, doctor) => (
        <span className="text-sm text-muted-foreground">{doctor.registrationNumber}</span>
      ),
    },
    {
      key: "email",
      header: "Contact",
      render: (_, doctor) => (
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-sm">
            <Mail className="h-3 w-3 text-muted-foreground" />
            {doctor.email}
          </div>
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Phone className="h-3 w-3" />
            {doctor.phone}
          </div>
        </div>
      ),
    },
    {
      key: "city",
      header: "Location",
      render: (_, doctor) => (
        <div className="flex items-center gap-2 text-sm">
          <MapPin className="h-4 w-4 text-muted-foreground" />
          <div>
            <div>{doctor.city}</div>
            <div className="text-muted-foreground text-xs">{doctor.address}</div>
          </div>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (value) => (
        <Badge variant={getBadgeVariant(value)}>
          {String(value)}
        </Badge>
      ),
    },
  ];

  // Show form page if showAddForm is true
  // The add/edit form is a modal kept in the address (?form=new / ?form=edit&id=...), so a refresh keeps it open.
  const route = useRoutedForm({
    key: "doctor",
    isOpen: showAddForm,
    items: loading ? null : doctors,
    getId: (row: Doctor) => row.id,
    onOpenNew: () => {
      resetForm();
      setShowAddForm(true);
    },
    onOpenEdit: handleEdit,
    onClose: resetForm,
    values: formData,
    setValues: setFormData,
  });

  // Show list view
  return (
    <div className="space-y-6">
      <PageHeader
        title="Doctor Management"
        subtitle="Manage doctor profiles and registrations"
        icon={User}
        variant="slate"
      />

      {error && (
        <p className="text-sm text-destructive">{error}</p>
      )}

      <MasterDataTable
        title="All Doctors"
        description={`Total doctors: ${doctors.length}`}
        data={doctors}
        columns={columns}
        searchPlaceholder="Search doctors..."
        searchFields={["name", "code", "specialization", "registrationNumber", "email", "city"]}
        itemsPerPage={10}
        onAdd={route.openNew}
        onEdit={route.openEdit}
        onDelete={handleDelete}
        emptyMessage={loading ? "Loading doctors..." : "No doctors found"}
        showCode={true}
        codeKey="code"
      />
      <FormDialog
        open={showAddForm}
        onClose={route.close}
        onSubmit={handleAdd}
        icon={User}
        title={editMode ? "Edit Doctor" : "Add New Doctor"}
        description={editMode ? "Update doctor information" : "Create a new doctor profile"}
        submitLabel={editMode ? "Update Doctor" : "Create Doctor"}
        busy={saving}
        wide
      >
        <div className="space-y-4">
          {/* Code Field - Auto-generated */}
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="code">Doctor Code {requiredMark}</Label>
            <Input
              id="code"
              value={editMode && selectedDoctor?.code ? selectedDoctor.code : newDoctorCode}
              disabled
              className={cn(fieldClass, "font-mono")}
              placeholder="Auto-generated"
            />
            <p className="text-[11px] text-[#64748B]">Auto-generated code (cannot be changed)</p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="name">Doctor Name {requiredMark}</Label>
              <Input
                id="name"
                value={formData.name}
                onChange={(e) => handleChange("name", e.target.value)}
                placeholder="Dr. Full Name"
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="specialization">Specialization {requiredMark}</Label>
              <Input
                id="specialization"
                value={formData.specialization}
                onChange={(e) => handleChange("specialization", e.target.value)}
                placeholder="Cardiology, Pediatrics, etc."
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="registrationNumber">Registration Number {requiredMark}</Label>
              <Input
                id="registrationNumber"
                value={formData.registrationNumber}
                onChange={(e) => handleChange("registrationNumber", e.target.value)}
                placeholder="BMDC-XXXXX"
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="qualification">
                Qualification
              </Label>
              <Input
                id="qualification"
                value={formData.qualification}
                onChange={(e) => handleChange("qualification", e.target.value)}
                placeholder="MBBS, MD, FCPS, etc."
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="email">
                Email {requiredMark}</Label>
              <Input
                id="email"
                type="email"
                value={formData.email}
                onChange={(e) => handleChange("email", e.target.value)}
                placeholder="doctor@example.com"
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="phone">
                Phone {requiredMark}</Label>
              <Input
                id="phone"
                type="tel"
                value={formData.phone}
                onChange={(e) => handleChange("phone", e.target.value)}
                placeholder="+880 1712-345678"
                className={fieldClass}
              />
            </div>
            <div className={fieldWrapClass}>
              <Label className={labelClass} htmlFor="city">City</Label>
              <Input
                id="city"
                value={formData.city}
                onChange={(e) => handleChange("city", e.target.value)}
                placeholder="City"
                className={fieldClass}
              />
            </div>
          </div>
          <div className={fieldWrapClass}>
            <Label className={labelClass} htmlFor="address">
              Address
            </Label>
            <Textarea
              id="address"
              value={formData.address}
              onChange={(e) => handleChange("address", e.target.value)}
              placeholder="123 Medical Tower, Area"
              rows={2}
                className={cn(fieldClass, "h-auto")}
              />
          </div>
        </div>
      </FormDialog>
    </div>
  );
}

