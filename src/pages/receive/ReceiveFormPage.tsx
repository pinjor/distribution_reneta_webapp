// @ts-nocheck
/// <reference types="react" />
/// <reference types="react-dom" />
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { apiEndpoints } from "@/lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Trash2, PackagePlus } from "lucide-react";
import { PageHeader } from "@/components/layout/PageHeader";
import { NtDateField, dateTriggerClass } from "@/components/theme/NtDateField";
import { useAuth } from "@/contexts/AuthContext";

// Product and Depot option types
type ProductOption = {
  id: string;
  code: string;
  oldCode: string;
  newCode: string;
  name: string;
  packSize: string;
};

type DepotOption = {
  id: number | string;
  code: string;
  name: string;
};

type ReceiptSource = "FACTORY" | "DEPOT" | "RETURN";

type DraftItem = {
  key: string;
  id?: number;
  legacyCode: string;
  itemCode: string;
  itemName: string;
  packSize: string;
  uom: string;
  expiryDate: string;
  batchNumber: string;
  numberOfIfc: string;
  depotQuantity: string;
  ifcPerFullMc: string;
  numberOfFullMc: string;
  ifcInLooseMc: string;
};

interface ReceiveFormPageProps {
  sourceType: ReceiptSource;
  title: string;
}

const createKey = () => Math.random().toString(36).substring(2, 8).toUpperCase() + Date.now().toString(36).toUpperCase();

const isNumericBatch = (batchNo: string | null | undefined) => /^\d+$/.test(String(batchNo || "").trim());

const today = () => {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  const local = new Date(now.getTime() - offset * 60 * 1000);
  return local.toISOString().split("T")[0];
};

export default function ReceiveFormPage({ sourceType, title }: ReceiveFormPageProps) {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const receiptId = searchParams.get("receiptId");
  const { user } = useAuth();
  // A depot user receives into their own depot only (the API enforces the same rule).
  const ownDepotId = (user?.role || "").toLowerCase() !== "admin" && user?.depot_id ? String(user.depot_id) : "";

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [depots, setDepots] = useState<DepotOption[]>([]);
  const [products, setProducts] = useState<ProductOption[]>([]);
  const [items, setItems] = useState<DraftItem[]>([]);

  const [form, setForm] = useState({
    receiptNumber: "",
    targetDepotId: "",
    toAddress: "",
    tfaNumber: "",
    isoNumber: "",
    shipmentMode: "",
    deliveryPerson: "",
    vehicleInfo: "",
    issuedDate: today(),
    vatNumber: "",
    remarks: "",
  });

  const [itemDraft, setItemDraft] = useState({
    productCode: "",
    legacyCode: "",
    itemName: "",
    packSize: "",
    uom: "",
    expiryDate: "",
    batchNumber: "",
    numberOfIfc: "",
    depotQuantity: "",
    ifcPerFullMc: "1",
    numberOfFullMc: "",
    ifcInLooseMc: "",
  });

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        setLoading(true);
        const [depotData, productData] = await Promise.all([
          apiEndpoints.depots.getAll(),
          apiEndpoints.products.getAll(),
        ]);
        if (!mounted) return;
        // Handle different response structures
        const depotsArray = Array.isArray(depotData) ? depotData : (depotData.data || []);
        const productsArray = Array.isArray(productData) ? productData : (productData.data || []);
        
        // Map to expected format
        setDepots(depotsArray.map((d: any) => ({
          id: d.id,
          code: d.code || String(d.id),
          name: d.name,
        })));
        
        setProducts(productsArray.map((p: any) => ({
          id: String(p.id),
          code: p.code || p.new_code || p.old_code || String(p.id),
          oldCode: p.old_code || "",
          newCode: p.new_code || p.code || "",
          name: p.name || "",
          packSize: p.primary_packaging || p.unit_of_measure || "",
        })));
      } catch (error) {
        console.error("Failed to load master data", error);
        toast({ title: "Unable to load master data", variant: "destructive" });
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, [toast]);

  useEffect(() => {
    if (!receiptId) {
      setItems([]);
      return;
    }

    let mounted = true;
    (async () => {
      try {
        setLoading(true);
        const data = await apiEndpoints.productReceipts.getById(receiptId);
        if (!mounted) return;
        setForm({
          receiptNumber: data.receipt_number,
          targetDepotId: data.target_depot_id ? String(data.target_depot_id) : "",
          toAddress: data.to_address || "",
          tfaNumber: data.tfa_number || "",
          isoNumber: data.iso_number || "",
          shipmentMode: data.shipment_mode || "",
          deliveryPerson: data.delivery_person || "",
          vehicleInfo: data.vehicle_info || "",
          issuedDate: data.issued_date || today(),
          vatNumber: data.vat_number || "",
          remarks: data.remarks || "",
        });
        setItems(
          data.items.map((item: any) => ({
            key: createKey(),
            id: item.id,
            legacyCode: item.legacy_code || "",
            itemCode: item.item_code || "",
            itemName: item.item_name || "",
            packSize: item.pack_size || "",
            uom: item.uom || "",
            expiryDate: item.expiry_date || "",
            batchNumber: item.batch_number || "",
            numberOfIfc: String(item.number_of_ifc ?? ""),
            depotQuantity: String(item.depot_quantity ?? ""),
            ifcPerFullMc: String(item.ifc_per_full_mc ?? ""),
            numberOfFullMc: String(item.number_of_full_mc ?? ""),
            ifcInLooseMc: String(item.ifc_in_loose_mc ?? ""),
          }))
        );
      } catch (error) {
        console.error("Failed to load receipt", error);
        toast({ title: "Unable to load receipt", variant: "destructive" });
      } finally {
        if (mounted) setLoading(false);
      }
    })();

    return () => {
      mounted = false;
    };
  }, [receiptId, toast]);

  const selectedDepot = useMemo(
    () => depots.find((depot) => String(depot.code) === form.targetDepotId || String(depot.id) === form.targetDepotId),
    [depots, form.targetDepotId],
  );

  const selectedProduct = useMemo(
    () => products.find((product) => product.id === itemDraft.productCode || product.oldCode === itemDraft.productCode || product.newCode === itemDraft.productCode),
    [itemDraft.productCode, products],
  );

  useEffect(() => {
    if (!selectedProduct) return;
    setItemDraft((prev) => ({
      ...prev,
      productCode: selectedProduct.id,
      legacyCode: selectedProduct.oldCode || "",
      itemCode: selectedProduct.newCode || selectedProduct.code || "",
      itemName: selectedProduct.name,
      packSize: selectedProduct.packSize || "",
      uom: "IFC",
    }));
  }, [selectedProduct]);

  useEffect(() => {
    if (ownDepotId && !receiptId) setForm((prev) => (prev.targetDepotId ? prev : { ...prev, targetDepotId: ownDepotId }));
  }, [ownDepotId, receiptId]);

  const handleHeaderChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleAddItem = () => {
    if (!itemDraft.productCode) {
      toast({ title: "Select a product first", variant: "destructive" });
      return;
    }
    const quantity = Number(itemDraft.depotQuantity);
    if (!itemDraft.depotQuantity || !Number.isFinite(quantity) || quantity <= 0) {
      toast({ title: "Enter a depot quantity greater than 0", variant: "destructive" });
      return;
    }
    if (!itemDraft.expiryDate) {
      toast({ title: "Enter the expiry date", variant: "destructive" });
      return;
    }
    if (!isNumericBatch(itemDraft.batchNumber)) {
      toast({
        title: "Invalid batch number",
        description: "Batch number must be numeric only (digits only).",
        variant: "destructive",
      });
      return;
    }
    setItems((prev) => [
      ...prev,
      {
        key: createKey(),
        legacyCode: itemDraft.legacyCode,
        itemCode: selectedProduct?.newCode || selectedProduct?.code || "",
        itemName: itemDraft.itemName,
        packSize: itemDraft.packSize,
        uom: itemDraft.uom || "IFC",
        expiryDate: itemDraft.expiryDate,
        batchNumber: itemDraft.batchNumber,
        numberOfIfc: itemDraft.numberOfIfc || itemDraft.depotQuantity,
        depotQuantity: itemDraft.depotQuantity,
        ifcPerFullMc: itemDraft.ifcPerFullMc || "1",
        numberOfFullMc: itemDraft.numberOfFullMc || "",
        ifcInLooseMc: itemDraft.ifcInLooseMc || "",
      },
    ]);
    setItemDraft({
      productCode: "",
      legacyCode: "",
      itemName: "",
      packSize: "",
      uom: "",
      expiryDate: "",
      batchNumber: "",
      numberOfIfc: "",
      depotQuantity: "",
      ifcPerFullMc: "1",
      numberOfFullMc: "",
      ifcInLooseMc: "",
    });
  };

  const handleRemoveItem = (key: string) => {
    setItems((prev) => prev.filter((item) => item.key !== key));
  };

  const buildPayload = () => ({
    receipt_number: form.receiptNumber || undefined,
    source_type: sourceType,
    target_depot_id: selectedDepot ? selectedDepot.id : undefined,
    to_address: form.toAddress || undefined,
    tfa_number: form.tfaNumber || undefined,
    iso_number: form.isoNumber || undefined,
    shipment_mode: form.shipmentMode || undefined,
    delivery_person: form.deliveryPerson || undefined,
    vehicle_info: form.vehicleInfo || undefined,
    issued_date: form.issuedDate || undefined,
    vat_number: form.vatNumber || undefined,
    remarks: form.remarks || undefined,
    items: items.map((item) => ({
      id: item.id,
      legacy_code: item.legacyCode || undefined,
      item_code: item.itemCode || undefined,
      item_name: item.itemName,
      pack_size: item.packSize || undefined,
      uom: item.uom || undefined,
      expiry_date: item.expiryDate || undefined,
      batch_number: item.batchNumber || undefined,
      number_of_ifc: Number(item.numberOfIfc || 0),
      depot_quantity: Number(item.depotQuantity || 0),
      ifc_per_full_mc: Number(item.ifcPerFullMc || 0),
      number_of_full_mc: Number(item.numberOfFullMc || 0),
      ifc_in_loose_mc: Number(item.ifcInLooseMc || 0),
    })),
  });

  const handleSave = async (navigateAfter: boolean) => {
    if (!form.targetDepotId) {
      toast({ title: "Choose the depot that receives the goods", variant: "destructive" });
      return;
    }
    if (!items.length) {
      toast({ title: "Add at least one item", variant: "destructive" });
      return;
    }
    const invalidBatch = items.find((item) => !isNumericBatch(item.batchNumber));
    if (invalidBatch) {
      toast({
        title: "Invalid batch number",
        description: `“${invalidBatch.batchNumber || "blank"}” on ${invalidBatch.itemName || "an item"} must be numeric only (digits only). Remove that row or use digits only.`,
        variant: "destructive",
      });
      return;
    }
    try {
      setSaving(true);
      const payload = buildPayload();
      const response = receiptId
        ? await apiEndpoints.productReceipts.update(receiptId, payload)
        : await apiEndpoints.productReceipts.create(payload);
      toast({ title: "Receipt saved" });
      if (navigateAfter) {
        navigate("/receive/list");
      } else if (!receiptId) {
        navigate(`/receive/${sourceType.toLowerCase()}?receiptId=${response.id}`, { replace: true });
      }
    } catch (error: any) {
      console.error("Failed to save receipt", error);
      toast({ title: "Unable to save receipt", description: error?.message, variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!receiptId) {
      toast({ title: "Save the receipt before approval", variant: "destructive" });
      return;
    }
    if (!items.length) {
      toast({ title: "Add at least one item", variant: "destructive" });
      return;
    }
    if (saving) return;
    try {
      setSaving(true);
      // Save what is on screen first, so approval posts exactly what the user sees.
      await apiEndpoints.productReceipts.update(receiptId, buildPayload());
      await apiEndpoints.productReceipts.approve(receiptId);
      toast({ title: "Receipt approved" });
      navigate("/receive/list");
    } catch (error: any) {
      toast({ title: "Unable to approve receipt", description: error?.message, variant: "destructive" });
    } finally {
      setSaving(false);
    }
  };

  const useDashboardChrome = sourceType === "FACTORY" || sourceType === "DEPOT" || sourceType === "RETURN";
  const fieldClass = useDashboardChrome
    ? "border-[#D5E1F2] bg-white text-[#0B1B33] placeholder:text-[#8AA0BE] focus-visible:ring-[#0C4CA1]/30"
    : "";
  const cardClass = useDashboardChrome
    ? "card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]"
    : "";
  const labelClass = useDashboardChrome ? "text-[#2C4A73]" : "";
  const outlineBtn = useDashboardChrome
    ? "border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
    : "";
  const primaryBtn = useDashboardChrome ? "bg-[#0C4CA1] text-white hover:bg-[#08357A]" : "";

  useEffect(() => {
    if (useDashboardChrome) {
      document.title = `${title} | Renata`;
    }
  }, [useDashboardChrome, title]);

  return (
    <main className="p-6 space-y-6">
      <PageHeader
        title={title}
        subtitle="Record product receipts and generate printable reports."
        icon={PackagePlus}
        variant="blue"
      />

      <Card className={cardClass}>
        <CardHeader className="pb-4">
          <CardTitle className={useDashboardChrome ? "flex items-center gap-3 text-lg font-semibold" : "text-base font-semibold"}>
            {useDashboardChrome ? (
              <>
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white shadow-[0_8px_16px_-10px_rgba(12,76,161,0.9)]">
                  <PackagePlus className="h-4 w-4" />
                </div>
                <div>
                  <span className="block text-[#0C4CA1]">Receipt details</span>
                  <span className="text-sm font-normal text-[#2C4A73]">
                    Where the goods came from, when, and how they arrived.
                  </span>
                </div>
              </>
            ) : (
              "Receipt details"
            )}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          {sourceType === "FACTORY" && (
            <>
              <div className="grid gap-4 md:grid-cols-4">
                <div className="space-y-2">
                  <Label className={labelClass}>Receipt number</Label>
                  <Input value={form.receiptNumber} onChange={(e) => handleHeaderChange("receiptNumber", e.target.value)} placeholder="Auto-generated" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Issued date</Label>
                  <NtDateField value={form.issuedDate} onChange={(value) => handleHeaderChange("issuedDate", value)} triggerClassName={dateTriggerClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Factory Name</Label>
                  <Input value={form.tfaNumber} onChange={(e) => handleHeaderChange("tfaNumber", e.target.value)} placeholder="Enter factory name" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Factory Code</Label>
                  <Input value={form.isoNumber} onChange={(e) => handleHeaderChange("isoNumber", e.target.value)} placeholder="Enter factory code" className={fieldClass} />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="space-y-2">
                  <Label className={labelClass}>Receiving depot <span className="text-[#DC2626]">*</span></Label>
                  <Select value={form.targetDepotId} onValueChange={(value) => handleHeaderChange("targetDepotId", value)} disabled={loading || !!ownDepotId}>
                    <SelectTrigger className={fieldClass}>
                      <SelectValue placeholder="Select depot" />
                    </SelectTrigger>
                    <SelectContent>
                      {depots.map((depot) => (
                        <SelectItem key={depot.code} value={String(depot.id ?? depot.code)}>
                          {depot.name} ({depot.code})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Shipment mode</Label>
                  <Input value={form.shipmentMode} onChange={(e) => handleHeaderChange("shipmentMode", e.target.value)} className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Delivery person</Label>
                  <Input value={form.deliveryPerson} onChange={(e) => handleHeaderChange("deliveryPerson", e.target.value)} className={fieldClass} />
                </div>
              </div>
            </>
          )}
          {sourceType === "DEPOT" && (
            <>
              <div className="grid gap-4 md:grid-cols-4">
                <div className="space-y-2">
                  <Label className={labelClass}>Receipt number</Label>
                  <Input value={form.receiptNumber} onChange={(e) => handleHeaderChange("receiptNumber", e.target.value)} placeholder="Auto-generated" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Issued date</Label>
                  <NtDateField value={form.issuedDate} onChange={(value) => handleHeaderChange("issuedDate", value)} triggerClassName={dateTriggerClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Source Depot</Label>
                  <Select value={form.tfaNumber} onValueChange={(value) => handleHeaderChange("tfaNumber", value)} disabled={loading}>
                    <SelectTrigger className={fieldClass}>
                      <SelectValue placeholder="Select source depot" />
                    </SelectTrigger>
                    <SelectContent>
                      {depots.map((depot) => (
                        <SelectItem key={depot.code} value={String(depot.id ?? depot.code)}>
                          {depot.name} ({depot.code})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Transfer Note</Label>
                  <Input value={form.isoNumber} onChange={(e) => handleHeaderChange("isoNumber", e.target.value)} placeholder="Enter transfer note number" className={fieldClass} />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="space-y-2">
                  <Label className={labelClass}>Receiving depot <span className="text-[#DC2626]">*</span></Label>
                  <Select value={form.targetDepotId} onValueChange={(value) => handleHeaderChange("targetDepotId", value)} disabled={loading || !!ownDepotId}>
                    <SelectTrigger className={fieldClass}>
                      <SelectValue placeholder="Select target depot" />
                    </SelectTrigger>
                    <SelectContent>
                      {depots.map((depot) => (
                        <SelectItem key={depot.code} value={String(depot.id ?? depot.code)}>
                          {depot.name} ({depot.code})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Vehicle / Truck no.</Label>
                  <Input value={form.vehicleInfo} onChange={(e) => handleHeaderChange("vehicleInfo", e.target.value)} className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Driver Name</Label>
                  <Input value={form.deliveryPerson} onChange={(e) => handleHeaderChange("deliveryPerson", e.target.value)} className={fieldClass} />
                </div>
              </div>
            </>
          )}
          {sourceType === "RETURN" && (
            <>
              <div className="grid gap-4 md:grid-cols-4">
                <div className="space-y-2">
                  <Label className={labelClass}>Receipt number</Label>
                  <Input value={form.receiptNumber} onChange={(e) => handleHeaderChange("receiptNumber", e.target.value)} placeholder="Auto-generated" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Return date</Label>
                  <NtDateField value={form.issuedDate} onChange={(value) => handleHeaderChange("issuedDate", value)} triggerClassName={dateTriggerClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Return From</Label>
                  <Input value={form.tfaNumber} onChange={(e) => handleHeaderChange("tfaNumber", e.target.value)} placeholder="Enter return source" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Invoice Number</Label>
                  <Input value={form.isoNumber} onChange={(e) => handleHeaderChange("isoNumber", e.target.value)} placeholder="Enter original invoice number" className={fieldClass} />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="space-y-2">
                  <Label className={labelClass}>Receiving depot <span className="text-[#DC2626]">*</span></Label>
                  <Select value={form.targetDepotId} onValueChange={(value) => handleHeaderChange("targetDepotId", value)} disabled={loading || !!ownDepotId}>
                    <SelectTrigger className={fieldClass}>
                      <SelectValue placeholder="Select depot" />
                    </SelectTrigger>
                    <SelectContent>
                      {depots.map((depot) => (
                        <SelectItem key={depot.code} value={String(depot.id ?? depot.code)}>
                          {depot.name} ({depot.code})
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Return Reason</Label>
                  <Input value={form.shipmentMode} onChange={(e) => handleHeaderChange("shipmentMode", e.target.value)} placeholder="Enter return reason" className={fieldClass} />
                </div>
                <div className="space-y-2">
                  <Label className={labelClass}>Received By</Label>
                  <Input value={form.deliveryPerson} onChange={(e) => handleHeaderChange("deliveryPerson", e.target.value)} className={fieldClass} />
                </div>
              </div>
            </>
          )}
          <div className="grid gap-4 md:grid-cols-3">
            <div className="space-y-2">
              <Label className={labelClass}>Vehicle / Truck no.</Label>
              <Input value={form.vehicleInfo} onChange={(e) => handleHeaderChange("vehicleInfo", e.target.value)} className={fieldClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>VAT number</Label>
              <Input value={form.vatNumber} onChange={(e) => handleHeaderChange("vatNumber", e.target.value)} className={fieldClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>Remarks</Label>
              <Input value={form.remarks} onChange={(e) => handleHeaderChange("remarks", e.target.value)} className={fieldClass} />
            </div>
          </div>

          <div className="space-y-2">
            <Label className={labelClass}>Address / To</Label>
            <Textarea value={form.toAddress} onChange={(e) => handleHeaderChange("toAddress", e.target.value)} rows={3} className={fieldClass} />
          </div>
        </CardContent>
      </Card>

      <Card className={cardClass}>
        <CardHeader className="pb-4">
          <CardTitle className={useDashboardChrome ? "flex items-center gap-3 text-lg font-semibold" : "text-base font-semibold"}>
            {useDashboardChrome ? (
              <>
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white shadow-[0_8px_16px_-10px_rgba(12,76,161,0.9)]">
                  <PackagePlus className="h-4 w-4" />
                </div>
                <span className="block text-[#0C4CA1]">Add items</span>
              </>
            ) : (
              "Add items"
            )}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 md:grid-cols-4">
            <div className="space-y-2">
              <Label className={labelClass}>Product <span className="text-[#DC2626]">*</span></Label>
              <Select value={itemDraft.productCode} onValueChange={(value) => setItemDraft((prev) => ({ ...prev, productCode: value }))} disabled={loading}>
                <SelectTrigger className={fieldClass}>
                  <SelectValue placeholder="Select product" />
                </SelectTrigger>
                <SelectContent>
                  {products.map((product) => (
                    <SelectItem key={product.id} value={product.id}>
                      {product.oldCode || ""} / {product.newCode || product.code || ""} — {product.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>Batch number <span className="text-[#DC2626]">*</span></Label>
              <Input
                value={itemDraft.batchNumber}
                onChange={(e) => {
                  const value = e.target.value.trim();
                  if (value && !/^\d+$/.test(value)) {
                    toast({
                      title: "Invalid batch number",
                      description: "Batch number must be numeric only (digits only).",
                      variant: "destructive",
                    });
                    return;
                  }
                  setItemDraft((prev) => ({ ...prev, batchNumber: value }));
                }}
                placeholder="Digits only"
                className={fieldClass}
              />
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>Expiry date <span className="text-[#DC2626]">*</span></Label>
              <NtDateField value={itemDraft.expiryDate} onChange={(value) => setItemDraft((prev) => ({ ...prev, expiryDate: value }))} triggerClassName={dateTriggerClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>Quantity received <span className="text-[#DC2626]">*</span></Label>
              <Input value={itemDraft.depotQuantity} onChange={(e) => setItemDraft((prev) => ({ ...prev, depotQuantity: e.target.value }))} placeholder="0" className={fieldClass} />
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-4">
            <div className="space-y-2">
              <Label className={labelClass} title="IFC = inner box">No. of inner boxes (IFC)</Label>
              <Input value={itemDraft.numberOfIfc} onChange={(e) => setItemDraft((prev) => ({ ...prev, numberOfIfc: e.target.value }))} placeholder="0" className={fieldClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass} title="MC = master carton">Inner boxes per carton (IFC per MC)</Label>
              <Input value={itemDraft.ifcPerFullMc} onChange={(e) => setItemDraft((prev) => ({ ...prev, ifcPerFullMc: e.target.value }))} placeholder="1" className={fieldClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass} title="MC = master carton">Full cartons (MC)</Label>
              <Input value={itemDraft.numberOfFullMc} onChange={(e) => setItemDraft((prev) => ({ ...prev, numberOfFullMc: e.target.value }))} placeholder="0" className={fieldClass} />
            </div>
            <div className="space-y-2">
              <Label className={labelClass}>Inner boxes in the loose carton</Label>
              <Input value={itemDraft.ifcInLooseMc} onChange={(e) => setItemDraft((prev) => ({ ...prev, ifcInLooseMc: e.target.value }))} placeholder="0" className={fieldClass} />
            </div>
          </div>

          <div className="flex justify-end">
            <Button type="button" onClick={handleAddItem} className={primaryBtn}>Add item</Button>
          </div>

          <div className={useDashboardChrome ? "overflow-hidden rounded-lg border border-[#D5E1F2]" : "border rounded-md overflow-hidden"}>
            <Table>
              <TableHeader className="bg-muted/60">
                <TableRow className="uppercase text-xs text-muted-foreground">
                  <TableHead className="w-12">SL</TableHead>
                  <TableHead>Legacy code</TableHead>
                  <TableHead>Item code</TableHead>
                  <TableHead>Item name</TableHead>
                  <TableHead>Pack size</TableHead>
                  <TableHead>UOM</TableHead>
                  <TableHead>Expiry date</TableHead>
                  <TableHead>Batch no.</TableHead>
                  <TableHead className="text-right">Depot qty</TableHead>
                  <TableHead className="text-right">No. of IFC</TableHead>
                  <TableHead className="text-right">IFC/Full MC</TableHead>
                  <TableHead className="text-right">Full MC</TableHead>
                  <TableHead className="text-right">Loose MC</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={14} className="py-6 text-center text-sm text-muted-foreground">
                      No items added yet.
                    </TableCell>
                  </TableRow>
                ) : (
                  items.map((item, index) => (
                    <TableRow key={item.key} className="text-sm">
                      <TableCell>{index + 1}</TableCell>
                      <TableCell>{item.legacyCode}</TableCell>
                      <TableCell>{item.itemCode}</TableCell>
                      <TableCell className="font-medium text-foreground">{item.itemName}</TableCell>
                      <TableCell>{item.packSize}</TableCell>
                      <TableCell>{item.uom}</TableCell>
                      <TableCell>{item.expiryDate || "—"}</TableCell>
                      <TableCell>{item.batchNumber || "—"}</TableCell>
                      <TableCell className="text-right">{item.depotQuantity}</TableCell>
                      <TableCell className="text-right">{item.numberOfIfc}</TableCell>
                      <TableCell className="text-right">{item.ifcPerFullMc}</TableCell>
                      <TableCell className="text-right">{item.numberOfFullMc}</TableCell>
                      <TableCell className="text-right">{item.ifcInLooseMc}</TableCell>
                      <TableCell className="text-right">
                        <Button variant="ghost" size="icon" onClick={() => handleRemoveItem(item.key)}>
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      <div className="flex items-center justify-end gap-3">
        <Button variant="outline" disabled={saving || loading} onClick={() => handleSave(false)} className={outlineBtn}>
          Save draft
        </Button>
        <Button variant="outline" disabled={saving || loading} onClick={() => handleSave(true)} className={outlineBtn}>
          Save & Close
        </Button>
        <Button disabled={!receiptId || saving || loading} onClick={handleApprove} className={primaryBtn}>
          Approve
        </Button>
      </div>
    </main>
  );
}
