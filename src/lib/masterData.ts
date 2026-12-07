import { apiEndpoints } from "@/lib/api";

export interface DepotOption {
  code: string;
  name: string;
}

export interface CustomerOption {
  id: string;
  code: string;
  name: string;
  city?: string;
  phone?: string;
}

export interface EmployeeOption {
  id: string;
  code: string;
  name: string;
  designation?: string;
}

export interface ProductOption {
  id: string;
  oldCode: string;
  newCode: string;
  name: string;
  packSize: string;
  tradePrice: number;
  freeGoodsThreshold?: number;
  freeGoodsQuantity?: number;
}

const makeId = () => Math.random().toString(36).substring(2, 8).toUpperCase() + Date.now().toString(36).toUpperCase();

const asArray = (data: any): any[] => (Array.isArray(data) ? data : Array.isArray(data?.data) ? data.data : []);

/**
 * Master data for pickers. Errors are thrown to the caller, which shows them: never substitute
 * sample records (a sample customer or product could be ordered against by mistake).
 */
export const masterData = {
  async getDepots(): Promise<DepotOption[]> {
    const data = await apiEndpoints.depots.getAll();
    return asArray(data)
      .filter((item: any) => item?.code && item?.name)
      .map((item: any) => ({ code: String(item.code), name: String(item.name) }));
  },

  async getCustomers(): Promise<CustomerOption[]> {
    const data = await apiEndpoints.customers.getAll();
    return asArray(data)
      .filter((item: any) => item)
      .map((item: any) => ({
        id: String(item.id ?? item.code ?? item.customer_id ?? makeId()),
        code: String(item.code ?? item.customer_id ?? item.id ?? ""),
        name: String(item.name ?? item.customer_name ?? item.company ?? ""),
        city: item.city || item.town || "",
        phone: item.phone || "",
      }))
      .filter((customer: CustomerOption) => customer.code && customer.name);
  },

  async getEmployees(): Promise<EmployeeOption[]> {
    const data = await apiEndpoints.employees.getAll();
    return asArray(data)
      .filter((item: any) => item)
      .map((item: any) => ({
        id: String(item.id ?? item.employee_id ?? makeId()),
        code: String(item.employee_id ?? item.code ?? item.id ?? ""),
        name: `${item.first_name ?? ""} ${item.last_name ?? ""}`.trim() || item.name || item.full_name || "",
        designation: item.designation || item.role || item.title || "",
      }))
      .filter((emp: EmployeeOption) => emp.code && emp.name);
  },

  async getProducts(): Promise<ProductOption[]> {
    const data = await apiEndpoints.products.getAll();
    return asArray(data)
      .filter((item: any) => {
        // Active products with a name and some form of code.
        if (!item || item.is_active === false) return false;
        return (item.name || item.product_name) && (item.old_code || item.code || item.sku);
      })
      .map((item: any) => {
        // Use code as oldCode if old_code is not available (for new products)
        const oldCode = item.old_code || item.code || item.sku || "";
        const newCode = item.new_code || item.code || item.sku || "";
        return {
          id: String(item.id ?? item.sku ?? makeId()),
          oldCode: String(oldCode),
          newCode: String(newCode),
          name: String(item.name ?? item.product_name ?? ""),
          packSize: String(item.primary_packaging ?? item.unit_of_measure ?? item.pack_size ?? ""),
          tradePrice: Number(item.base_price ?? item.trade_price ?? 0),
          freeGoodsThreshold: Number(item.free_goods_threshold ?? 100),
          freeGoodsQuantity: Number(item.free_goods_quantity ?? 5),
        };
      });
  },
};
