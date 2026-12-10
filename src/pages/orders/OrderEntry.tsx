import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useToast } from "@/hooks/use-toast";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { cn } from "@/lib/utils";
import { masterData, type CustomerOption, type EmployeeOption, type ProductOption } from "@/lib/masterData";
import { pickPeople } from "@/lib/pickers";
import { useAuth } from "@/contexts/AuthContext";

/** Batch choice "Auto": no batch on the line; validation takes the depot's earliest-expiry stock (may span batches). */
const AUTO_BATCH = "AUTO";
const isAutoBatch = (batch?: string | null) => !batch || batch === AUTO_BATCH;
import { apiEndpoints } from "@/lib/api";
import { lineAmount, netUnitPrice } from "@/lib/pricing";
import {
  CalendarIcon,
  Check,
  ChevronsUpDown,
  ClipboardList,
  Hash,
  Loader2,
  MapPinned,
  Package,
  Pencil,
  Search,
  Trash2,
  UserRound,
} from "lucide-react";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useQueryClient } from "@tanstack/react-query";
import { NtDateField, dateTriggerClass } from "@/components/theme/NtDateField";
import { formatTaka } from "@/lib/format";
import { localDateString } from "@/lib/dates";
import {
  OrderPageHeading,
  OrderPageShell,
  OrderPanel,
  dialogContentClass,
  fieldClass,
  labelClass,
  numberInputClass,
} from "@/components/orders/orderMgmtUi";

interface ReferenceMemo {
  order_id: number;
  order_number?: string | null;
  memo_number?: string | null;
  customer_name: string;
  route_code?: string | null;
  route_name?: string | null;
  delivery_date: string;
}

interface ComboboxOption {
  value: string;
  label: string;
  description?: string;
  payload?: any;
}

type ComboboxKind = "person" | "route" | "product" | "batch" | "reference";

interface SearchableComboboxProps {
  label: string;
  placeholder: string;
  options: ComboboxOption[];
  value: string;
  onSelect: (value: ComboboxOption) => void;
  disabled?: boolean;
  emptyMessage?: string;
  error?: string;
  kind?: ComboboxKind;
  hideDescriptionWhenSelected?: boolean;  // New prop to hide description when selected
}

function optionInitials(label: string) {
  const parts = label
    .replace(/[^a-zA-Z0-9\s]/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function OptionGlyph({ kind, label, size = "md" }: { kind: ComboboxKind; label?: string; size?: "sm" | "md" }) {
  const box = size === "sm" ? "h-6 w-6 text-[9px]" : "h-8 w-8 text-[11px]";
  const icon = size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5";
  if (kind === "person") {
    const initials = label ? optionInitials(label) : "";
    return (
      <span
        className={cn(
          "inline-flex shrink-0 items-center justify-center rounded-full bg-[#0C4CA1]/10 font-semibold tracking-wide text-[#0C4CA1]",
          box,
        )}
        aria-hidden
      >
        {initials || <UserRound className={icon} />}
      </span>
    );
  }
  const Icon = kind === "route" ? MapPinned : kind === "product" ? Package : kind === "batch" ? Hash : ClipboardList;
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full bg-[#F1F5F9] text-[#0C4CA1] dark:bg-[#1B283B] dark:text-[#93C5FD]",
        box,
      )}
      aria-hidden
    >
      <Icon className={icon} />
    </span>
  );
}

interface ApiOrderItem {
  id: number;
  product_code: string;  // Renamed from old_code
  product_name: string;
  pack_size?: string | null;
  quantity: number | string;
  free_goods?: number | string | null;
  total_quantity?: number | string | null;
  trade_price: number | string;
  unit_price?: number | string | null;
  discount_percent?: number | string | null;
  batch_number?: string | null;  // Added
  current_stock?: number | string | null;  // Added
  delivery_date: string;
  selected?: boolean | null;
}

interface ApiOrder {
  id: number;
  order_number?: string | null;
  depot_code?: string | null;
  depot_name?: string | null;
  customer_id: string;
  customer_name: string;
  customer_code?: string | null;
  pso_id: string;
  pso_name: string;
  pso_code?: string | null;
  route_code?: string | null;
  delivery_date: string;
  status: "Draft" | "Submitted" | "Approved" | "Partially Approved";
  notes?: string | null;
  items: ApiOrderItem[];
}

interface DraftItem {
  key: string;
  id?: number;
  productCode: string;  // Renamed from oldCode
  productName: string;
  packSize?: string;
  quantity: number;
  freeGoods: number;
  totalQuantity: number;
  tradePrice: number;
  unitPrice: number;
  discountPercent: number;
  batchNumber?: string;  // Added
  currentStock?: number;  // Added
  deliveryDate: string;
  selected: boolean;
}

interface FormState {
  customerId: string;
  psoId: string;
  routeCode: string;  // Added route selection
  productCode: string;  // Renamed from oldCode
  productName: string;
  packSize: string;
  quantity: string;
  freeGoods: string;
  tradePrice: string;
  unitPrice: string;
  discountPercent: string;
  batchNumber: string;  // Added
  currentStock: string;  // Added (read-only)
  deliveryDate: string;
}

const createKey = () => Math.random().toString(36).substring(2, 8).toUpperCase() + Date.now().toString(36).toUpperCase();

const today = () => {
  const date = new Date();
  const offset = date.getTimezoneOffset();
  const local = new Date(date.getTime() - offset * 60 * 1000);
  return local.toISOString().split("T")[0];
};

const formatDate = (value?: string) => {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString();
};

function SearchableCombobox({
  label,
  placeholder,
  options,
  value,
  onSelect,
  disabled,
  emptyMessage,
  error,
  kind = "reference",
}: SearchableComboboxProps) {
  const [open, setOpen] = useState(false);
  const selected = options.find((option) => option.value === value);

  return (
    <div className="min-w-0 space-y-1">
      <Label className={cn(labelClass, "text-xs")}>{label}</Label>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild disabled={disabled}>
          <Button
            variant="ntSecondary"
            role="combobox"
            title={selected ? [selected.label, selected.description].filter(Boolean).join(" · ") : undefined}
            className={cn(
              "h-9 w-full justify-between !rounded-lg px-2 font-normal",
              !selected && "text-[#64748B]",
              error && "border-[#DC2626]",
            )}
          >
            <span className="flex min-w-0 flex-1 items-center gap-2">
              <OptionGlyph kind={kind} label={selected?.label} size="sm" />
              <span className={cn("min-w-0 truncate text-left text-sm", selected && "font-medium text-foreground")}>
                {selected ? selected.label : placeholder}
              </span>
            </span>
            <ChevronsUpDown className="ml-1.5 h-3.5 w-3.5 shrink-0 opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="nt-select-panel z-[200] w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-xl border p-0" align="start">
          <Command>
            <CommandInput placeholder={`Search ${label?.toLowerCase() || "item"}...`} />
            <CommandList>
              <CommandEmpty>
                <span className="flex flex-col items-center gap-1.5 py-2 text-[#64748B]">
                  <Search className="h-4 w-4" />
                  <span>{emptyMessage || "No results found."}</span>
                </span>
              </CommandEmpty>
              <CommandGroup>
                {options.map((option) => {
                  const isActive = option.value === value;
                  return (
                    <CommandItem
                      key={option.value}
                      value={`${option.label} ${option.description ?? ""}`}
                      onSelect={() => {
                        onSelect(option);
                        setOpen(false);
                      }}
                      className="flex items-center gap-2.5 rounded-lg px-2 py-1.5"
                    >
                      <OptionGlyph kind={kind} label={option.label} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-foreground">{option.label}</span>
                        {option.description && (
                          <span className="block truncate text-[11px] text-[#64748B] dark:text-[#A9B8CC]">
                            {option.description}
                          </span>
                        )}
                      </span>
                      <Check className={cn("h-4 w-4 shrink-0 text-[#0C4CA1]", isActive ? "opacity-100" : "opacity-0")} />
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export default function OrderEntry() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const [loadingMasters, setLoadingMasters] = useState(true);
  const [loadingOrder, setLoadingOrder] = useState(false);
  const [saving, setSaving] = useState(false);
  const [customers, setCustomers] = useState<CustomerOption[]>([]);
  const [employees, setEmployees] = useState<EmployeeOption[]>([]);
  const [products, setProducts] = useState<ProductOption[]>([]);
  const [shippingPoints, setShippingPoints] = useState<Array<{id: number; code: string; name: string; city?: string; depotId?: number | null}>>([]);
  const [batches, setBatches] = useState<Array<{batch_number: string; available_quantity: number; expiry_date?: string}>>([]);
  const [items, setItems] = useState<DraftItem[]>([]);
  const [orderId, setOrderId] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [orderType, setOrderType] = useState<"without" | "with">("without");
  const [referenceOrders, setReferenceOrders] = useState<ApiOrder[]>([]);
  const [referenceLoading, setReferenceLoading] = useState(false);
  // Past memos to copy from: validated orders of the user's depot (the MIS report list).
  const [referenceMemos, setReferenceMemos] = useState<ReferenceMemo[]>([]);
  const [referenceId, setReferenceId] = useState("");
  const [editingItem, setEditingItem] = useState<DraftItem | null>(null);
  const [editForm, setEditForm] = useState<Partial<DraftItem>>({});

  const [form, setForm] = useState<FormState>({
    customerId: "",
    psoId: "",
    routeCode: "",  // Added
    productCode: "",  // Renamed from oldCode
    productName: "",
    packSize: "",
    quantity: "",
    freeGoods: "0",
    tradePrice: "",
    unitPrice: "",
    discountPercent: "0",
    batchNumber: "",  // Added
    currentStock: "",  // Added
    deliveryDate: today(),
  });

  const clearError = (field: string) => {
    setErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  useEffect(() => {
    document.title = "Create Order | Renata";
  }, []);

  // Loaded once per visit. (It used to depend on its own loading state, so an empty list or an error
  // made it reload in a loop and the field kept flipping to "Loading reference orders...".)
  const referenceRequested = useRef(false);
  const loadReferenceOrders = useCallback(async () => {
    if (referenceRequested.current) return;
    referenceRequested.current = true;
    try {
      setReferenceLoading(true);
      // GET /orders only lists orders not yet validated, so past memos come from the MIS report list.
      const data = await apiEndpoints.orders.getMISReport();
      const memos: ReferenceMemo[] = (Array.isArray(data) ? data : data?.items || [])
        .filter((memo: ReferenceMemo) => memo.order_id)
        .sort((a: ReferenceMemo, b: ReferenceMemo) => b.order_id - a.order_id);
      setReferenceMemos(memos);
    } catch (error: any) {
      console.error("Failed to load reference orders", error);
      toast({
        title: "Unable to load reference orders",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setReferenceLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        setLoadingMasters(true);
        const [customerData, employeeData, productData, routesData] = await Promise.all([
          masterData.getCustomers(),  // Use masterData for proper transformation
          masterData.getEmployees(),
          masterData.getProducts(),
          apiEndpoints.routes.getAll(),  // Use routes API instead of shipping points
        ]);
        if (!mounted) return;
        setCustomers(customerData);
        setEmployees(employeeData);
        setProducts(productData);
        // Transform routes data (stored in shippingPoints state for compatibility)
        const transformedRoutes = Array.isArray(routesData) 
          ? routesData
              .filter((route: any) => route && (route.code || route.route_id))
              .map((route: any) => ({
                id: route.id,
                code: route.code || route.route_id || String(route.id),
                name: route.name || route.code || route.route_id || `Route ${route.id}`,
                city: route.city || "",
                depotId: route.depot_id ?? null,
              }))
          : [];
        setShippingPoints(transformedRoutes);
      } catch (error) {
        console.error("Failed to load master data", error);
        if (mounted) {
          setCustomers([]);
          setEmployees([]);
          setProducts([]);
          setShippingPoints([]);
        }
        toast({
          title: "Master data unavailable",
          description: "Customers, employees, or products could not be loaded. Dropdowns will stay empty until you retry.",
          variant: "destructive",
        });
      } finally {
        if (mounted) setLoadingMasters(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, [toast]);

  useEffect(() => {
    if (orderType === "with") {
      setOrderId(null);
      loadReferenceOrders();
    } else {
      setReferenceId("");
      clearError("reference");
    }
  }, [orderType, loadReferenceOrders]);

  const selectedCustomer = customers.find((cust) => cust.id === form.customerId);
  const selectedEmployee = employees.find((emp) => emp.id === form.psoId);

  const selectedProduct = useMemo(
    () => products.find((product) => product.oldCode === form.productCode),
    [products, form.productCode],
  );

  // Batches come from the order's depot: the route's depot, or a depot user's own depot.
  // (They used to come from every depot, so a Chattogram batch could be put on a Dhaka order and the save failed.)
  const { user } = useAuth();
  const orderDepotId: number | null =
    shippingPoints.find((route) => route.code === form.routeCode)?.depotId ?? user?.depot_id ?? null;

  // Load batches and current stock when product is selected
  useEffect(() => {
    // Clear batches immediately when product changes or is cleared, or while the depot is not known yet
    if (!selectedProduct || !form.productCode || orderDepotId == null) {
      setBatches([]);
      setForm((prev) => ({
        ...prev,
        batchNumber: "",
        currentStock: "",
      }));
      return;
    }

    const loadProductStock = async () => {
      try {
        // Try to get product ID - first from selectedProduct.id, or find by code
        // No depot filtering - use central stock
        let productId = Number(selectedProduct.id);
        
        // If product ID is invalid, try to find product by code
        if (isNaN(productId) || productId === 0) {
          console.warn("Invalid product ID, trying to find product by code:", selectedProduct.oldCode);
          try {
            const allProducts = await apiEndpoints.products.getAll();
            const foundProduct = allProducts.find((p: any) => 
              p.code === selectedProduct.oldCode || 
              p.old_code === selectedProduct.oldCode ||
              p.sku === selectedProduct.oldCode
            );
            if (foundProduct) {
              productId = Number(foundProduct.id);
            } else {
              console.error("Could not find product with code:", selectedProduct.oldCode);
              setBatches([]);
              setForm((prev) => ({
                ...prev,
                batchNumber: "",
                currentStock: "0",
              }));
              return;
            }
          } catch (err) {
            console.error("Failed to fetch products to find ID:", err);
            setBatches([]);
            setForm((prev) => ({
              ...prev,
              batchNumber: "",
              currentStock: "0",
            }));
            return;
          }
        }

        // Batches of the order's depot, earliest expiry first (FEFO), with stock and not expired
        const batchesData = await apiEndpoints.stockMaintenance.getProductBatches(productId, orderDepotId);
        const today = localDateString(new Date());

        if (Array.isArray(batchesData) && batchesData.length > 0) {
          const validBatches = batchesData.filter(
            (batch) =>
              batch.batch_number &&
              (batch.available_quantity || 0) > 0 &&
              (!batch.expiry_date || String(batch.expiry_date).slice(0, 10) > today)
          );
          
          if (validBatches.length > 0) {
            setBatches(validBatches);
            
            // Auto (earliest expiry) is the default; a specific batch can still be picked.
            const depotStock = validBatches.reduce((sum, batch) => sum + Number(batch.available_quantity || 0), 0);
            setForm((prev) => ({
              ...prev,
              batchNumber: AUTO_BATCH,
              currentStock: String(depotStock),
            }));
          } else {
            // No batches with stock available
            setBatches([]);
            setForm((prev) => ({
              ...prev,
              batchNumber: "",
              currentStock: "0",
            }));
            toast({
              title: "No stock available",
              description: "This product has no unexpired stock in this order's depot.",
              variant: "destructive",
            });
          }
        } else {
          console.warn("No batches found for product ID:", productId);
          setBatches([]);
          setForm((prev) => ({
            ...prev,
            batchNumber: "",
            currentStock: "0",
          }));
          toast({
            title: "No batches available",
            description: "This product has no batch numbers. Products without batch numbers have no stock.",
            variant: "destructive",
          });
        }
      } catch (error) {
        console.error("Failed to load product stock", error);
        setBatches([]);
        setForm((prev) => ({
          ...prev,
          batchNumber: "",
          currentStock: "0",
        }));
      }
    };

    loadProductStock();
  }, [selectedProduct, orderDepotId, toast]);

  // Calculate free goods based on product threshold
  useEffect(() => {
    if (!selectedProduct || !form.quantity) {
      setForm((prev) => ({
        ...prev,
        freeGoods: "0",
      }));
      return;
    }

    const quantity = Number(form.quantity) || 0;
    const threshold = selectedProduct.freeGoodsThreshold || 100;
    const freeGoodsQty = selectedProduct.freeGoodsQuantity || 5;

    // Calculate free goods: (quantity / threshold) * freeGoodsQuantity
    const calculatedFreeGoods = Math.floor(quantity / threshold) * freeGoodsQty;

    setForm((prev) => ({
      ...prev,
      freeGoods: String(calculatedFreeGoods),
    }));
  }, [selectedProduct, form.quantity]);

  // Product selection effect - auto-populate all fields from database
  useEffect(() => {
    if (!selectedProduct) {
      setForm((prev) => ({
        ...prev,
        productName: "",
        packSize: "",
        tradePrice: "",
        unitPrice: "",
      }));
      return;
    }
    // Auto-populate all fields from selected product
    const tradePrice = selectedProduct.tradePrice || 0;
    setForm((prev) => ({
      ...prev,
      productName: selectedProduct.name || "",
      packSize: selectedProduct.packSize || "",
      tradePrice: String(tradePrice),
      unitPrice: String(tradePrice), // Default unit price to trade price
    }));
    clearError("productCode");
  }, [selectedProduct]);

  const mapApiItemToDraft = (item: ApiOrderItem, clone: boolean = false): DraftItem => {
    const qty = Number(item.quantity ?? 0);
    const freeGoods = Number(item.free_goods ?? 0);
    const totalQty = Number(item.total_quantity ?? qty + freeGoods);
    const unitPrice = Number(item.unit_price ?? item.trade_price ?? 0);
    const discountPercent = Number(item.discount_percent ?? 0);
    
    return {
      key: createKey(),
      id: clone ? undefined : item.id,
      productCode: item.product_code || (item as any).old_code || "",  // Support both old and new field names
      productName: item.product_name,
      packSize: item.pack_size || "",
      quantity: qty,
      freeGoods: freeGoods,
      totalQuantity: totalQty,
      tradePrice: Number(item.trade_price ?? 0),
      unitPrice: unitPrice,
      discountPercent: discountPercent,
      batchNumber: item.batch_number || AUTO_BATCH,
      currentStock: item.current_stock ? Number(item.current_stock) : undefined,  // Added
      deliveryDate: item.delivery_date,
      selected: item.selected !== false,
    };
  };

  const loadOrder = async (id: number) => {
    setLoadingOrder(true);
    try {
      // Clear previous state first
      setBatches([]);
      setForm((prev) => ({
        ...prev,
        productCode: "",
        batchNumber: "",
        currentStock: "",
        productName: "",
        packSize: "",
        quantity: "",
        freeGoods: "0",
        tradePrice: "",
        unitPrice: "",
        discountPercent: "0",
      }));
      
      const data: ApiOrder = await apiEndpoints.orders.getById(id);
      setOrderType("without");
      setReferenceId("");
      setOrderId(data.id);
      setItems(data.items.map((item) => mapApiItemToDraft(item)));
      setForm((prev) => ({
        ...prev,
        customerId: data.customer_id,
        psoId: data.pso_id,
        routeCode: data.route_code || "",
        deliveryDate: data.delivery_date,
        productCode: "",
        batchNumber: "",
        currentStock: "",
        productName: "",
        packSize: "",
        quantity: "",
        freeGoods: "0",
        tradePrice: "",
        unitPrice: "",
        discountPercent: "0",
      }));
    } catch (error: any) {
      console.error("Failed to load order", error);
      toast({
        title: "Unable to load order",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setLoadingOrder(false);
    }
  };

  useEffect(() => {
    const editParam = searchParams.get("orderId");
    if (!editParam) {
      // Clear all state when no orderId in URL (new order)
      setOrderId(null);
      setItems([]);
      setBatches([]);
      setForm((prev) => ({
        ...prev,
        productCode: "",
        batchNumber: "",
        currentStock: "",
        productName: "",
        packSize: "",
        quantity: "",
        freeGoods: "0",
        tradePrice: "",
        unitPrice: "",
        discountPercent: "0",
      }));
      return;
    }
    const parsedId = Number(editParam);
    if (Number.isNaN(parsedId)) {
      toast({
        title: "Invalid order reference",
        description: "The requested order id is not valid.",
        variant: "destructive",
      });
      return;
    }
    loadOrder(parsedId);
  }, [searchParams]);

  const customerOptions: ComboboxOption[] = customers.map((cust) => ({
    value: cust.id,
    label: cust.name,
    description: `${cust.phone || cust.code}${cust.city ? ` • ${cust.city}` : ""}`,
    payload: cust,
  }));

  // PSO picker: active sales officers of the route's depot (not billing, accounts, store or delivery staff).
  const routeDepotId = shippingPoints.find((route) => route.code === form.routeCode)?.depotId ?? null;
  const employeeOptions: ComboboxOption[] = pickPeople(employees, "sales", routeDepotId, form.psoId).map((emp) => ({
    value: emp.id,
    label: emp.name,
    description: `${emp.code}${emp.designation ? ` • ${emp.designation}` : ""}`,
    payload: emp,
  }));


  const productOptions: ComboboxOption[] = products.map((product) => ({
    value: product.oldCode,
    label: product.oldCode,  // Show only the code when selected
    description: `${product.name}${product.packSize ? ` • ${product.packSize}` : ""}${product.tradePrice ? ` • Tk ${product.tradePrice}` : ""}`,  // Show in dropdown for selection
    payload: product,
  }));

  const routeOptions: ComboboxOption[] = shippingPoints.map((route: any) => ({
    value: route.code || route.route_id || String(route.id),
    label: route.name || route.code || route.route_id || `Route ${route.id}`,
    description: route.code || route.route_id || "",
    payload: route,
  }));


  // Helper function to check if batch number is numeric
  const isNumericBatch = (batchNo: string | null | undefined): boolean => {
    if (!batchNo) return false;
    const cleaned = String(batchNo).trim();
    return /^\d+$/.test(cleaned); // Only digits
  };

  const autoStock = batches.reduce((sum, batch) => sum + Number(batch.available_quantity || 0), 0);
  const batchOptions: ComboboxOption[] = [
    ...(batches.length
      ? [{ value: AUTO_BATCH, label: "Auto (earliest expiry)", description: `Stock: ${autoStock} • batches are picked at validation` }]
      : []),
    ...batches
    .filter((batch) => {
      // Only show batches with stock AND numeric batch numbers
      return batch && 
             batch.batch_number && 
             (batch.available_quantity || 0) > 0 &&
             isNumericBatch(batch.batch_number);
    })
    .map((batch) => ({
      value: String(batch.batch_number || ""),
      label: String(batch.batch_number || "Unknown Batch"),
      description: `Stock: ${batch.available_quantity || 0}${batch.expiry_date ? ` • Exp: ${new Date(batch.expiry_date).toLocaleDateString()}` : ""}`,
      payload: batch,
    })),
  ];

  // Update stock when batch is selected
  useEffect(() => {
    if (form.batchNumber === AUTO_BATCH && batches.length > 0) {
      const total = batches.reduce((sum, batch) => sum + Number(batch.available_quantity || 0), 0);
      setForm((prev) => ({ ...prev, currentStock: String(total) }));
      return;
    }
    if (form.batchNumber && batches.length > 0) {
      const selectedBatch = batches.find((b) => b.batch_number === form.batchNumber);
      if (selectedBatch) {
        setForm((prev) => ({
          ...prev,
          currentStock: String(selectedBatch.available_quantity || 0),
        }));
      }
    }
  }, [form.batchNumber, batches]);

  const referenceOptions: ComboboxOption[] = referenceMemos.map((memo) => ({
    value: String(memo.order_id),
    label: `${memo.memo_number || memo.order_number || `order-${memo.order_id}`} · ${memo.customer_name}`,
    description: `${formatDate(memo.delivery_date)} • ${memo.route_name || memo.route_code || ""}`,
  }));

  /** Copy a past order: load it in full (items included), then fill the form from it. */
  const pickReferenceOrder = async (orderIdToCopy: string) => {
    setReferenceId(orderIdToCopy);
    try {
      setReferenceLoading(true);
      const order: ApiOrder = await apiEndpoints.orders.getById(orderIdToCopy);
      setReferenceOrders([order]);
      applyReferenceOrder(order);
      clearError("reference");
    } catch (error: any) {
      toast({ title: "Unable to load that order", description: error?.message || "Please try again.", variant: "destructive" });
    } finally {
      setReferenceLoading(false);
    }
  };

  const applyReferenceOrder = (order: ApiOrder) => {
    setReferenceId(String(order.id));
    setOrderId(null);
    // Clear batches when applying reference order
    setBatches([]);
    setForm((prev) => ({
      ...prev,
      customerId: order.customer_id,
      psoId: order.pso_id,
      routeCode: order.route_code || "",
      deliveryDate: order.delivery_date,
      productCode: "",
      batchNumber: "",
      currentStock: "",
      productName: "",
      packSize: "",
      quantity: "",
      freeGoods: "0",
      tradePrice: "",
      unitPrice: "",
      discountPercent: "0",
    }));
    ["customerId", "psoId", "productCode", "quantity", "items"].forEach(clearError);
    setItems(order.items.map((item) => mapApiItemToDraft(item, true)));
  };

  const handleAddItem = () => {
    const newErrors: Record<string, string> = {};
    if (!form.customerId) newErrors.customerId = "Select a customer";
    if (!form.psoId) newErrors.psoId = "Select a PSO/employee";
    if (!form.routeCode || form.routeCode.trim() === '') {
      newErrors.routeCode = "Route is required. Please select a route before adding items.";
    }
    if (!form.productCode) newErrors.productCode = "Select a product code";
    if (!form.batchNumber) {
      newErrors.batchNumber = "Choose a batch, or Auto (earliest expiry).";
    } else if (form.batchNumber !== AUTO_BATCH) {
      // Validate batch number is numeric only
      const batchNo = form.batchNumber.trim();
      if (!/^\d+$/.test(batchNo)) {
        newErrors.batchNumber = "Batch number must be numeric only (digits only).";
      }
    }

    const quantity = Number(form.quantity);
    if (!quantity || quantity <= 0) {
      newErrors.quantity = "Quantity must be greater than zero";
    } else {
      // Check if quantity exceeds available stock for selected batch
      const availableStock = Number(form.currentStock || 0);
      if (quantity > availableStock) {
        newErrors.quantity = form.batchNumber === AUTO_BATCH
          ? `Quantity cannot exceed the depot's stock (${availableStock})`
          : `Quantity cannot exceed available stock (${availableStock}) for this batch`;
      }
    }
    const discountValue = Number(form.discountPercent || 0);
    if (Number.isNaN(discountValue) || discountValue < 0 || discountValue > 100) {
      newErrors.discountPercent = "Discount must be between 0 and 100";
    }
    if (Number(form.freeGoods || 0) < 0) newErrors.freeGoods = "Free goods cannot be negative";

    setErrors((prev) => ({ ...prev, ...newErrors }));
    if (Object.keys(newErrors).length > 0) {
      toast({
        title: "Validation error",
        description: "Please fix the errors before adding the item.",
        variant: "destructive",
      });
      return;
    }

    const tradePrice = Number(form.tradePrice || 0);
    const freeGoods = Number(form.freeGoods || 0);
    const totalQuantity = quantity + freeGoods;
    const unitPrice = Number(form.unitPrice || tradePrice || 0);
    const discountPercent = Number(form.discountPercent || 0);
    const newItem: DraftItem = {
      key: createKey(),
      productCode: form.productCode,
      productName: form.productName,
      packSize: form.packSize,
      quantity,
      freeGoods,
      totalQuantity,
      tradePrice,
      unitPrice,
      discountPercent,
      batchNumber: form.batchNumber || undefined,
      currentStock: form.currentStock ? Number(form.currentStock) : undefined,
      deliveryDate: form.deliveryDate,
      selected: true,
    };

    setItems((prev) => [...prev, newItem]);
    clearError("items");
    toast({
      title: "Line item added",
      description: `${form.productName || form.productCode} was added to the order list.`,
    });

    setForm((prev) => ({
      ...prev,
      productCode: "",
      productName: "",
      packSize: "",
      quantity: "",
      freeGoods: "0",
      tradePrice: "",
      unitPrice: "",
      discountPercent: "0",
      batchNumber: "",
      currentStock: "",
    }));
  };

  const removeItem = (key: string) => {
    setItems((prev) => prev.filter((item) => item.key !== key));
  };

  const startEditItem = (item: DraftItem) => {
    setEditingItem(item);
    setEditForm({
      ...item,
    });
  };

  const cancelEditItem = () => {
    setEditingItem(null);
    setEditForm({});
  };

  const saveEditItem = () => {
    if (!editingItem) return;
    
    // `??` (not `||`): an edited 0 must not silently fall back to the old value.
    const updatedQuantity = Number(editForm.quantity ?? editingItem.quantity);
    const updatedFreeGoods = Number(editForm.freeGoods ?? editingItem.freeGoods);
    const updatedTotalQuantity = updatedQuantity + updatedFreeGoods;
    const updatedUnitPrice = Number(editForm.unitPrice ?? editingItem.unitPrice);
    const updatedDiscountPercent = Number(editForm.discountPercent ?? editingItem.discountPercent);
    const editError =
      !(updatedQuantity > 0)
        ? "Quantity must be greater than zero. Remove the line instead of setting it to 0."
        : Number.isNaN(updatedFreeGoods) || updatedFreeGoods < 0
          ? "Free goods cannot be negative."
          : Number.isNaN(updatedUnitPrice) || updatedUnitPrice < 0
            ? "Unit price cannot be negative."
            : Number.isNaN(updatedDiscountPercent) || updatedDiscountPercent < 0 || updatedDiscountPercent > 100
              ? "Discount must be between 0 and 100."
              : "";
    if (editError) {
      toast({ title: "Invalid line", description: editError, variant: "destructive" });
      return;
    }

    setItems((prev) =>
      prev.map((item) =>
        item.key === editingItem.key
          ? {
              ...item,
              quantity: updatedQuantity,
              freeGoods: updatedFreeGoods,
              totalQuantity: updatedTotalQuantity,
              unitPrice: updatedUnitPrice,
              discountPercent: updatedDiscountPercent,
            }
          : item
      )
    );

    toast({
      title: "Item updated",
      description: `${editingItem.productName} has been updated.`,
    });

    cancelEditItem();
  };

  const mapDraftItemsToPayload = () =>
    items.map((item) => ({
      id: item.id,
      product_code: item.productCode,
      product_name: item.productName,
      pack_size: item.packSize || null,
      quantity: item.quantity,
      free_goods: item.freeGoods || 0,
      total_quantity: item.totalQuantity || item.quantity + item.freeGoods,
      trade_price: item.tradePrice,
      unit_price: item.unitPrice || item.tradePrice,
      discount_percent: item.discountPercent || 0,
      batch_number: isAutoBatch(item.batchNumber) ? null : item.batchNumber,
      current_stock: item.currentStock || null,
      delivery_date: item.deliveryDate,
      selected: item.selected,
    }));

  const canSave = Boolean(form.customerId && form.psoId && form.routeCode && items.length > 0);

  const handleSave = async (navigateAfter: boolean) => {
    // MANDATORY: Route validation - Route is required for all orders
    if (!form.routeCode || form.routeCode.trim() === '') {
      setErrors((prev) => ({ ...prev, routeCode: "Route is required. Please select a route before saving the order." }));
      toast({
        title: "Route Missing",
        description: "Route selection is mandatory. Please select a route to continue.",
        variant: "destructive",
      });
      return;
    }

    if (!canSave) {
      const newErrors: Record<string, string> = {};
      if (!form.customerId) newErrors.customerId = "Select a customer";
      if (!form.psoId) newErrors.psoId = "Select a PSO/employee";
      if (!form.routeCode) newErrors.routeCode = "Route is required. Please select a route before saving the order.";
      if (items.length === 0) newErrors.items = "Add at least one item";
      setErrors((prev) => ({ ...prev, ...newErrors }));
      toast({
        title: "Incomplete order",
        description: "Select customer, PSO, route, and add at least one item before saving.",
        variant: "destructive",
      });
      return;
    }

    // Validate route is selected
    if (!form.routeCode || form.routeCode.trim() === '') {
      setErrors((prev) => ({ ...prev, routeCode: "Route is required. Please select a route before saving the order." }));
      toast({
        title: "Route Missing",
        description: "Route selection is mandatory. Please select a route to continue.",
        variant: "destructive",
      });
      return;
    }

    if (!selectedCustomer || !selectedEmployee) {
      toast({
        title: "Missing master data",
        description: "Ensure selected values exist in master data.",
        variant: "destructive",
      });
      return;
    }

    if (orderType === "with" && !referenceId) {
      setErrors((prev) => ({ ...prev, reference: "Select a reference order" }));
      toast({
        title: "Reference required",
        description: "Choose an existing order to reference or switch back to the without-reference flow.",
        variant: "destructive",
      });
      return;
    }

    // Get route name from selected route
    const selectedRoute = shippingPoints.find((route: any) => 
      (route.code || route.route_id || String(route.id)) === form.routeCode
    );
    const routeName = selectedRoute?.name || form.routeCode || null;
    const routeCode = form.routeCode || null;

    const payload = {
      customer_id: selectedCustomer.id,
      customer_name: selectedCustomer.name,
      customer_code: selectedCustomer.code,
      pso_id: selectedEmployee.id,
      pso_name: selectedEmployee.name,
      pso_code: selectedEmployee.code,
      route_code: routeCode,
      route_name: routeName,
      delivery_date: form.deliveryDate,
      notes:
        referenceId && referenceOrders.length
          ? `Reference order ${
              referenceOrders.find((order) => String(order.id) === referenceId)?.order_number || `order-${referenceId}`
            }`
          : undefined,
      items: mapDraftItemsToPayload(),
    };

    try {
      setSaving(true);
      const response: ApiOrder = orderId
        ? await apiEndpoints.orders.update(orderId, payload)
        : await apiEndpoints.orders.create(payload);
      setOrderId(response.id);
      setItems(response.items.map((item) => mapApiItemToDraft(item)));
      
      // Invalidate cache to refresh related pages
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['route-wise-orders'] });
      queryClient.invalidateQueries({ queryKey: ['assigned-orders'] });
      
      toast({
        title: "Order saved",
        description: navigateAfter
          ? "Draft order saved and ready for review."
          : "Draft order saved. You can continue adding items or navigate away.",
      });
      if (navigateAfter) {
        navigate("/orders", { replace: true });
      }
    } catch (error: any) {
      console.error("Failed to save order", error);
      toast({
        title: "Unable to save order",
        description: error?.message || "Please try again later.",
        variant: "destructive",
      });
    } finally {
      setSaving(false);
    }
  };

  const isBusy = saving || loadingOrder;

  return (
    <OrderPageShell>
      <OrderPageHeading
        title="Sales Order"
        description="Create a customer order, add multiple items, and review the draft before saving."
        icon={ClipboardList}
      />

      <OrderPanel className="p-4">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <h2 className="text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Order type</h2>
          <RadioGroup
            value={orderType}
            onValueChange={(value) => setOrderType(value as "without" | "with")}
            className="flex gap-5"
          >
            <div className="flex items-center gap-2">
              <RadioGroupItem value="with" id="order-type-with" />
              <Label htmlFor="order-type-with" className="text-sm text-[#64748B] dark:text-[#A9B8CC]">
                With reference
              </Label>
            </div>
            <div className="flex items-center gap-2">
              <RadioGroupItem value="without" id="order-type-without" />
              <Label htmlFor="order-type-without" className="text-sm font-medium text-[#0B1B33] dark:text-[#F1F5F9]">
                Without reference
              </Label>
            </div>
          </RadioGroup>
        </div>
        {orderType === "with" && (
          <div className="mt-3 max-w-xl">
            <SearchableCombobox
              kind="reference"
              label="Reference order"
              placeholder={referenceLoading ? "Loading..." : "Search a past memo by shop, memo no. or date"}
              options={referenceOptions}
              value={referenceId}
              onSelect={(option) => pickReferenceOrder(option.value)}
              disabled={referenceLoading}
              emptyMessage={referenceMemos.length ? "No matching memo" : "No validated orders yet to copy from"}
              error={errors.reference}
            />
          </div>
        )}
        <Separator className="my-3" />
        <div className="grid grid-cols-2 gap-x-3 gap-y-2.5 lg:grid-cols-3 xl:grid-cols-6">
          <SearchableCombobox
            kind="person"
            label="Customer *"
            placeholder="Select customer"
            options={customerOptions}
            value={form.customerId}
            onSelect={(option) => {
              setForm((prev) => ({ ...prev, customerId: option.value }));
              clearError("customerId");
            }}
            disabled={loadingMasters || loadingOrder}
            error={errors.customerId}
          />
          <SearchableCombobox
            kind="person"
            label="PSO (sales officer) *"
            placeholder="Select employee"
            options={employeeOptions}
            value={form.psoId}
            onSelect={(option) => {
              setForm((prev) => ({ ...prev, psoId: option.value }));
              clearError("psoId");
            }}
            disabled={loadingMasters || loadingOrder}
            error={errors.psoId}
          />
          <SearchableCombobox
            kind="route"
            label="Route *"
            placeholder="Select route (Required)"
            options={routeOptions}
            value={form.routeCode}
            onSelect={(option) => {
              // A route of another depot: its PSO list differs, so a PSO from the old depot is cleared.
              const depotId = shippingPoints.find((route) => route.code === option.value)?.depotId ?? null;
              setForm((prev) => {
                const pso = employees.find((emp) => emp.id === prev.psoId);
                const keepPso = !pso || depotId == null || pso.depot_id === depotId;
                return { ...prev, routeCode: option.value, psoId: keepPso ? prev.psoId : "" };
              });
              clearError("routeCode");
            }}
            emptyMessage={shippingPoints.length ? "No route matches" : "No routes available"}
            disabled={loadingMasters || loadingOrder}
            error={errors.routeCode}
          />
          <SearchableCombobox
            kind="product"
            label="Product code *"
            placeholder="Select product"
            options={productOptions}
            value={form.productCode}
            onSelect={(option) => {
              setForm((prev) => ({ ...prev, productCode: option.value }));
              clearError("productCode");
            }}
            emptyMessage={products.length ? "No product matches" : "No products available"}
            disabled={loadingMasters || loadingOrder}
            error={errors.productCode}
          />
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Product name</Label>
            <Input value={form.productName} readOnly placeholder="Auto-filled" className={cn(fieldClass, "h-9 border-dashed bg-[#F8FAFC] dark:bg-[#1B283B]")} />
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Pack size</Label>
            <Input value={form.packSize} readOnly placeholder="Auto-filled" className={cn(fieldClass, "h-9 border-dashed bg-[#F8FAFC] dark:bg-[#1B283B]")} />
          </div>
          <SearchableCombobox
            kind="batch"
            label="Batch"
            placeholder={orderDepotId == null ? "Choose the route first" : !form.productCode ? "Select product first" : batchOptions.length === 0 ? "No stock in this depot" : "Auto (earliest expiry)"}
            options={batchOptions}
            value={form.batchNumber}
            onSelect={(option) => {
              if (option.value === AUTO_BATCH) {
                setForm((prev) => ({ ...prev, batchNumber: AUTO_BATCH, currentStock: String(autoStock) }));
                clearError("batchNumber");
                return;
              }
              if (!/^\d+$/.test(option.value.trim())) {
                toast({
                  title: "Invalid batch number",
                  description: "Batch numbers must be numeric only (digits only).",
                  variant: "destructive",
                });
                return;
              }
              const selectedBatch = batches.find((b) => b.batch_number === option.value);
              setForm((prev) => ({
                ...prev,
                batchNumber: option.value.trim(),
                currentStock: selectedBatch ? String(selectedBatch.available_quantity || 0) : prev.currentStock
              }));
              clearError("batchNumber");
            }}
            emptyMessage={batchOptions.length ? "No batch matches" : form.productCode ? "No numeric batches with stock available for this product" : "Select a product first"}
            disabled={loadingMasters || loadingOrder || !form.productCode}
            error={errors.batchNumber}
          />
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Available stock (Batch)</Label>
            <Input
              value={form.currentStock || "0"}
              readOnly
              placeholder="Select batch to see stock"
              title={form.batchNumber && form.currentStock ? (form.batchNumber === AUTO_BATCH ? "Stock of this product in the order's depot" : `Stock for batch ${form.batchNumber}`) : undefined}
              className={cn(fieldClass, "h-9 border-dashed bg-[#F8FAFC] dark:bg-[#1B283B]")}
              disabled
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Quantity *</Label>
            <Input
              type="number"
              min={1}
              max={Number(form.currentStock || 0)}
              value={form.quantity}
              onChange={(event) => {
                const value = event.target.value;
                const numValue = Number(value);
                const maxStock = Number(form.currentStock || 0);

                if (value && numValue > maxStock) {
                  toast({
                    title: "Quantity exceeds stock",
                    description: `Maximum available stock is ${maxStock} for this batch.`,
                    variant: "destructive",
                  });
                  return;
                }

                setForm((prev) => ({ ...prev, quantity: value }));
                clearError("quantity");
              }}
              placeholder="Enter quantity"
              title={form.currentStock ? `Max: ${form.currentStock} (available stock for selected batch)` : undefined}
              className={cn(fieldClass, numberInputClass, "h-9", errors.quantity && "border-[#DC2626]")}
            />
            {errors.quantity && <p className="text-xs text-destructive">{errors.quantity}</p>}
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Free goods</Label>
            <Input
              type="number"
              min={0}
              value={form.freeGoods}
              onChange={(event) => setForm((prev) => ({ ...prev, freeGoods: event.target.value }))}
              placeholder="0"
              className={cn(fieldClass, numberInputClass, "h-9")}
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Unit Price</Label>
            <Input
              type="number"
              min={0}
              step="0.01"
              value={form.unitPrice}
              onChange={(event) => setForm((prev) => ({ ...prev, unitPrice: event.target.value }))}
              placeholder="Unit price"
              className={cn(fieldClass, numberInputClass, "h-9")}
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Trade price</Label>
            <Input
              type="number"
              min={0}
              step="0.01"
              value={form.tradePrice}
              onChange={(event) => setForm((prev) => ({ ...prev, tradePrice: event.target.value }))}
              placeholder="Trade price"
              className={cn(fieldClass, numberInputClass, "h-9")}
            />
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Discount %</Label>
            <Input
              type="number"
              min={0}
              max={100}
              step="0.01"
              value={form.discountPercent}
              onChange={(event) => {
                setForm((prev) => ({ ...prev, discountPercent: event.target.value }));
                clearError("discountPercent");
              }}
              placeholder="0"
              className={cn(fieldClass, numberInputClass, "h-9", errors.discountPercent && "border-[#DC2626]")}
            />
            {errors.discountPercent && <p className="text-xs text-destructive">{errors.discountPercent}</p>}
          </div>
          <div className="min-w-0 space-y-1">
            <Label className={cn(labelClass, "text-xs")}>Delivery date</Label>
            <div className="relative">
              <NtDateField value={form.deliveryDate} onChange={(value) => setForm((prev) => ({ ...prev, deliveryDate: value }))} triggerClassName={dateTriggerClass} />
              <CalendarIcon className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
            </div>
          </div>
          <div className="col-span-2 flex items-end justify-end lg:col-span-1 xl:col-span-4">
            <Button type="button" variant="ntPrimary" onClick={handleAddItem} className="h-9 w-full min-w-[8.5rem] xl:w-auto" disabled={loadingMasters || isBusy}>
              {isBusy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              Add item
            </Button>
          </div>
        </div>
        {form.productCode && batchOptions.length === 0 && batches.length > 0 && (
          <p className="mt-2 text-xs text-muted-foreground">
            Note: Only numeric batch numbers are shown. This product has {batches.length} batch(s) but none are numeric.
          </p>
        )}
      </OrderPanel>

      <OrderPanel className="p-5">
        <h2 className="mb-3 text-sm font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Draft items ({items.length})</h2>
        <div className="space-y-4">
          <div className="grid gap-4 rounded-lg bg-[#F8FAFC] p-4 text-sm text-[#64748B] dark:bg-[#1B283B] dark:text-[#A9B8CC] md:grid-cols-4">
            <div>
              <span className="block font-medium text-[#0B1B33] dark:text-[#F1F5F9]">Customer</span>
              <span>{selectedCustomer ? `${selectedCustomer.name} (${selectedCustomer.code})` : "—"}</span>
            </div>
            <div>
              <span className="block font-medium text-[#0B1B33] dark:text-[#F1F5F9]">PSO / Employee</span>
              <span>{selectedEmployee ? `${selectedEmployee.name} (${selectedEmployee.code})` : "—"}</span>
            </div>
            <div>
              <span className="block font-medium text-[#0B1B33] dark:text-[#F1F5F9]">Delivery date</span>
              <span>{form.deliveryDate || "—"}</span>
            </div>
          </div>

          <div className="border rounded-lg overflow-hidden">
            <Table>
              <TableHeader className="bg-[#F8FAFC] dark:bg-[#1B283B]">
                <TableRow className="uppercase text-[11px] tracking-wide text-[#64748B] dark:text-[#A9B8CC]">
                  <TableHead className="w-12">SL</TableHead>
                  <TableHead className="w-32">Product code</TableHead>
                  <TableHead className="w-24">Batch</TableHead>
                  <TableHead className="w-24">Size</TableHead>
                  <TableHead className="w-24 text-right">Free goods</TableHead>
                  <TableHead className="w-24 text-right">Total Qty</TableHead>
                  <TableHead className="w-28 text-right">Unit Price</TableHead>
                  <TableHead className="w-28 text-right">Price - Dis.%</TableHead>
                  <TableHead className="w-32 text-right">Total Price</TableHead>
                  <TableHead className="w-16 text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={10} className="py-6 text-center text-sm text-muted-foreground">
                      No items added yet. Use the form above to add lines.
                    </TableCell>
                  </TableRow>
                ) : (
                  items.map((item, index) => {
                    const priceAfterDiscount = netUnitPrice(item.unitPrice, item.discountPercent);
                    const totalPrice = lineAmount(item.quantity, item.unitPrice, item.discountPercent);
                    return (
                      <TableRow key={item.key} className="text-sm">
                        <TableCell>{index + 1}</TableCell>
                        <TableCell className="font-mono text-xs text-muted-foreground">{item.productCode}</TableCell>
                        <TableCell className="font-mono text-xs">{isAutoBatch(item.batchNumber) ? "Auto" : item.batchNumber}</TableCell>
                        <TableCell>{item.packSize || "—"}</TableCell>
                        <TableCell className="text-right">{item.freeGoods}</TableCell>
                        <TableCell className="text-right">{item.totalQuantity}</TableCell>
                        <TableCell className="text-right">{formatTaka(item.unitPrice)}</TableCell>
                        <TableCell className="text-right">{formatTaka(priceAfterDiscount)} ({item.discountPercent}%)</TableCell>
                        <TableCell className="text-right font-medium">{formatTaka(totalPrice)}</TableCell>
                        <TableCell className="text-right">
                          <div className="flex items-center justify-end gap-1">
                            <Button variant="ghost" size="icon" onClick={() => startEditItem(item)} disabled={isBusy}>
                              <Pencil className="h-4 w-4" />
                            </Button>
                            <Button variant="ghost" size="icon" onClick={() => removeItem(item.key)} disabled={isBusy}>
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    );
                  })
                )}
              </TableBody>
            </Table>
          </div>
          {errors.items && <p className="text-xs text-[#DC2626]">{errors.items}</p>}

          <div className="flex items-center justify-between text-sm text-[#64748B] dark:text-[#A9B8CC]">
            <span>
              Total quantity: <span className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{items.reduce((sum, item) => sum + item.totalQuantity, 0)}</span>
            </span>
            <span>
              Total value: <span className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{formatTaka(items
                .filter((item) => item.selected !== false)
                .reduce((sum, item) => sum + lineAmount(item.quantity, item.unitPrice, item.discountPercent), 0)
                )}</span>
            </span>
          </div>
        </div>
      </OrderPanel>

      <div className="flex items-center justify-end gap-3">
        <Button type="button" variant="ntSecondary" disabled={!canSave || isBusy} onClick={() => handleSave(false)}>
          {isBusy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
          Save draft
        </Button>
        <Button type="button" variant="ntPrimary" onClick={() => handleSave(true)} disabled={!canSave || isBusy}>
          {isBusy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
          Save & Continue
        </Button>
      </div>

      {/* Edit Item Dialog */}
      <Dialog open={!!editingItem} onOpenChange={(open) => !open && cancelEditItem()}>
        <DialogContent className={cn(dialogContentClass, "max-w-2xl")}>
          <DialogHeader>
            <DialogTitle>Edit Product Item</DialogTitle>
          </DialogHeader>
          {editingItem && (
            <div className="space-y-4 py-4">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Product Code</Label>
                  <Input value={editingItem.productCode} readOnly className="bg-muted" />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Product Name</Label>
                  <Input value={editingItem.productName} readOnly className="bg-muted" />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Batch Number</Label>
                  <Input value={isAutoBatch(editingItem.batchNumber) ? "Auto (earliest expiry)" : editingItem.batchNumber || ""} readOnly className="bg-muted" />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Available Stock</Label>
                  <Input value={editingItem.currentStock || "0"} readOnly className="bg-muted" />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Quantity *</Label>
                  <Input
                    type="number"
                    min={1}
                    max={editingItem.currentStock || 0}
                    value={editForm.quantity ?? editingItem.quantity}
                    onChange={(e) => {
                      const value = Number(e.target.value);
                      const maxStock = Number(editingItem.currentStock || 0);
                      if (value > maxStock) {
                        toast({
                          title: "Quantity exceeds stock",
                          description: `Maximum available stock is ${maxStock}.`,
                          variant: "destructive",
                        });
                        return;
                      }
                      setEditForm((prev) => ({
                        ...prev,
                        quantity: value,
                        totalQuantity: value + (prev.freeGoods ?? editingItem.freeGoods),
                      }));
                    }}
                  />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Free Goods</Label>
                  <Input
                    type="number"
                    min={0}
                    value={editForm.freeGoods ?? editingItem.freeGoods}
                    onChange={(e) => {
                      const value = Number(e.target.value);
                      setEditForm((prev) => ({
                        ...prev,
                        freeGoods: value,
                        totalQuantity: (prev.quantity ?? editingItem.quantity) + value,
                      }));
                    }}
                  />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Total Quantity</Label>
                  <Input
                    value={editForm.totalQuantity ?? editingItem.totalQuantity}
                    readOnly
                    className="bg-muted"
                  />
                </div>
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Unit Price *</Label>
                  <Input
                    type="number"
                    min={0}
                    step="0.01"
                    value={editForm.unitPrice ?? editingItem.unitPrice}
                    onChange={(e) =>
                      setEditForm((prev) => ({
                        ...prev,
                        unitPrice: Number(e.target.value),
                      }))
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Discount (%)</Label>
                  <Input
                    type="number"
                    min={0}
                    max={100}
                    step="0.01"
                    value={editForm.discountPercent ?? editingItem.discountPercent}
                    onChange={(e) =>
                      setEditForm((prev) => ({
                        ...prev,
                        discountPercent: Number(e.target.value),
                      }))
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label className="text-sm font-medium">Price After Discount</Label>
                  <Input
                    value={netUnitPrice(
                      editForm.unitPrice ?? editingItem.unitPrice,
                      editForm.discountPercent ?? editingItem.discountPercent,
                    ).toFixed(2)}
                    readOnly
                    className="bg-muted"
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label className="text-sm font-medium">Total Price</Label>
                <Input
                  value={lineAmount(
                    editForm.quantity ?? editingItem.quantity,
                    editForm.unitPrice ?? editingItem.unitPrice,
                    editForm.discountPercent ?? editingItem.discountPercent,
                  ).toFixed(2)}
                  readOnly
                  className="bg-muted font-medium"
                />
              </div>
            </div>
          )}
          <DialogFooter className="border-t border-[#D5E1F2] px-5 py-3 dark:border-[#2C3B50]">
            <Button type="button" variant="ntSecondary" onClick={cancelEditItem}>
              Cancel
            </Button>
            <Button type="button" variant="ntPrimary" onClick={saveEditItem}>Save Changes</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </OrderPageShell>
  );
}
