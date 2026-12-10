// Prefer same-origin /api (nginx). Absolute URLs still work when set via VITE_API_URL.
const API_URL = import.meta.env.VITE_API_URL || '/api';

const buildQuery = (params?: Record<string, any>): string => {
  if (!params || Object.keys(params).length === 0) return "";
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    searchParams.append(key, String(value));
  });
  const queryString = searchParams.toString();
  return queryString ? `?${queryString}` : "";
};

/** FastAPI returns `detail` as a string, or as a list of {loc, msg} for validation (422) errors. */
const formatErrorDetail = (detail: unknown): string | undefined => {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item: any) => {
        if (!item || typeof item !== "object") return String(item ?? "");
        const field = Array.isArray(item.loc) ? item.loc.filter((p: unknown) => p !== "body" && p !== "query").join(".") : "";
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .filter(Boolean);
    return parts.length ? parts.join("; ") : undefined;
  }
  return undefined;
};

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private getAuthHeaders(): HeadersInit {
    const token = localStorage.getItem("token") || sessionStorage.getItem("token");
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
    };
    
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    
    return headers;
  }

  /** Send a request and throw a readable Error for any non-2xx response. Returns the raw Response. */
  private async send(endpoint: string, options: RequestInit = {}): Promise<Response> {
    const url = `${this.baseUrl}${endpoint}`;
    const headers: Record<string, string> = {
      ...(this.getAuthHeaders() as Record<string, string>),
      ...((options.headers as Record<string, string>) || {}),
    };
    // The browser sets the multipart boundary itself.
    if (typeof FormData !== "undefined" && options.body instanceof FormData) delete headers["Content-Type"];
    const config: RequestInit = { ...options, headers };

    try {
      const response = await fetch(url, config);
      
      if (!response.ok) {
        if (response.status === 401) {
          let authMessage = "Authentication required";
          try {
            const contentType = response.headers.get("Content-Type") || "";
            if (contentType.includes("application/json")) {
              const body = await response.json();
              if (typeof body?.detail === "string" && body.detail.trim()) {
                authMessage = body.detail;
              }
            }
          } catch {
            // keep default message
          }

          const onAuthPage =
            typeof window !== "undefined" &&
            (window.location.pathname.includes("/login") ||
              window.location.pathname.includes("/signup"));

          // Don't wipe / bounce mid-login; still clear stale session elsewhere
          if (!onAuthPage) {
            localStorage.removeItem("token");
            sessionStorage.removeItem("token");
            localStorage.removeItem("user");
            window.location.href = "/login";
          }

          const authError = new Error(authMessage);
          (authError as any).status = 401;
          throw authError;
        }
        if (response.status === 403) {
          const error = new Error("You do not have permission to perform this action");
          (error as any).status = 403;
          throw error;
        }
        if (response.status === 409) {
          let conflict = "This document cannot be updated";
          try {
            const body = await response.json();
            const detail = body?.detail;
            conflict =
              typeof detail === "string"
                ? detail
                : typeof detail?.message === "string"
                  ? detail.message
                  : conflict;
            const error = new Error(conflict);
            (error as any).status = 409;
            (error as any).details = body;
            throw error;
          } catch (inner: any) {
            if (inner?.status === 409) throw inner;
            const error = new Error(conflict);
            (error as any).status = 409;
            throw error;
          }
        }

        let message = `Request failed with status ${response.status}`;
        let errorDetails: any = null;
        try {
          const contentType = response.headers.get("Content-Type") || "";
          if (contentType.includes("application/json")) {
            const body = await response.json();
            errorDetails = body;
            const detail = body?.detail;
            const formatValidationMsg = (entry: any) =>
              String(entry?.msg || "")
                .replace(/^Value error,\s*/i, "")
                .trim();
            message =
              typeof detail === "string"
                ? detail
                : typeof detail?.message === "string"
                  ? detail.message
                  : Array.isArray(detail)
                    ? detail.map(formatValidationMsg).filter(Boolean).join("; ") || JSON.stringify(detail)
                    : body?.message || body?.error || (detail ? JSON.stringify(detail) : JSON.stringify(body)) || message;
          } else {
            const text = await response.text();
            if (text && /<\s*html/i.test(text)) {
              message =
                response.status === 502 || response.status === 503 || response.status === 504
                  ? "This service is unavailable (bad gateway). Retry after the Opening Stock API is running."
                  : `Request failed with status ${response.status}`;
            } else if (text) {
              message = text;
            }
          }
        } catch (parseError) {
          console.warn("Failed to parse error response", parseError);
        }

        const error = new Error(message);
        (error as any).status = response.status;
        (error as any).details = errorDetails;
        console.error(`API Error [${response.status}]:`, errorDetails || message);
        throw error;
      }
      return response;
    } catch (error: any) {
      console.error('API request failed:', error);
      
      throw error;
    }
  }

  private async request(endpoint: string, options: RequestInit = {}): Promise<any> {
    const response = await this.send(endpoint, options);
    const contentType = response.headers.get("Content-Type") || "";
    if (contentType.includes("application/json")) {
      return await response.json();
    }
    return await response.text();
  }

  /**
   * Download a file (PDF, CSV) through the same auth and error handling as every other call,
   * and save it with `filename` (the server's Content-Disposition name wins when present).
   */
  async download(
    endpoint: string,
    filename: string,
    options: { method?: "GET" | "POST"; body?: any } = {},
  ): Promise<void> {
    const response = await this.send(endpoint, {
      method: options.method || "GET",
      ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
    });
    const disposition = response.headers.get("Content-Disposition") || "";
    const match = /filename*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
    const name = match ? decodeURIComponent(match[1]) : filename;
    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  }

  /** Upload one file as multipart form data (field "file"). */
  async upload(endpoint: string, file: File): Promise<any> {
    const form = new FormData();
    form.append("file", file);
    return this.request(endpoint, { method: "POST", body: form });
  }

  /** Open a signed-in-only file (e.g. a deposit slip at /api/files/...) in a new tab. */
  async openFile(url: string): Promise<void> {
    const endpoint = url.startsWith("/api/") ? url.slice(4) : url;
    const response = await this.send(endpoint, { method: "GET" });
    const blob = await response.blob();
    const objectUrl = window.URL.createObjectURL(blob);
    window.open(objectUrl, "_blank", "noopener");
    window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 60_000);
  }

  async get(endpoint: string): Promise<any> {
    return this.request(endpoint, { method: 'GET' });
  }

  async post(endpoint: string, data: any): Promise<any> {
    return this.request(endpoint, {
      method: 'POST',
      body: JSON.stringify(data),
    });
  }

  async patch(endpoint: string, data: any): Promise<any> {
    return this.request(endpoint, { method: "PATCH", body: JSON.stringify(data) });
  }

  async put(endpoint: string, data: any): Promise<any> {
    return this.request(endpoint, {
      method: 'PUT',
      body: JSON.stringify(data),
    });
  }

  async delete(endpoint: string): Promise<any> {
    return this.request(endpoint, { method: 'DELETE' });
  }
}

export const api = new ApiClient(API_URL);

// API endpoints
export const apiEndpoints = {
  // Authentication
  auth: {
    login: (data: any) => api.post('/auth/login', data),
    demoAccounts: () => api.get('/auth/demo-accounts'),
    demoLogin: (data: { role: string; employee_id?: number; remember_me?: boolean }) =>
      api.post('/auth/demo-login', data),
    signup: (data: any) => api.post('/auth/signup', data),
    me: () => api.get('/auth/me'),
    logout: () => api.post('/auth/logout', {}),
    refresh: () => api.post('/auth/refresh', {}),
    permissions: () => api.get('/auth/permissions'),
    changePassword: (data: { current_password: string; new_password: string }) => api.post('/auth/change-password', data),
  },
  
  // Dashboard
  dashboard: {
    kpis: () => api.get('/dashboard/kpis'),
    // What the signed-in user should act on now (role- and depot-scoped).
    notifications: () => api.get('/dashboard/notifications'),
  },
  
  // Masters
  companies: {
    getAll: () => api.get('/companies'),
    getById: (id: number) => api.get(`/companies/${id}`),
    create: (data: any) => api.post('/companies', data),
    update: (id: number, data: any) => api.put(`/companies/${id}`, data),
    delete: (id: number) => api.delete(`/companies/${id}`),
  },
  
  depots: {
    getAll: () => api.get('/depots'),
    getById: (id: number) => api.get(`/depots/${id}`),
    create: (data: any) => api.post('/depots', data),
    update: (id: number, data: any) => api.put(`/depots/${id}`, data),
    delete: (id: number) => api.delete(`/depots/${id}`),
  },
  
  employees: {
    getAll: () => api.get('/employees'),
    getById: (id: number) => api.get(`/employees/${id}`),
    create: (data: any) => api.post('/employees', data),
    update: (id: number, data: any) => api.put(`/employees/${id}`, data),
    delete: (id: number) => api.delete(`/employees/${id}`),
    setPassword: (id: number, newPassword: string) => api.post(`/employees/${id}/set-password`, { new_password: newPassword }),
    roles: () => api.get('/employees/roles'),
  },
  
  customers: {
    getAll: () => api.get('/customers'),
    getById: (id: number) => api.get(`/customers/${id}`),
    getByCode: (code: string) => api.get(`/customers/code/${code}`),
    create: (data: any) => api.post('/customers', data),
    update: (id: number, data: any) => api.put(`/customers/${id}`, data),
    delete: (id: number) => api.delete(`/customers/${id}`),
  },
  
  vendors: {
    getAll: () => api.get('/vendors'),
    getById: (id: number) => api.get(`/vendors/${id}`),
    create: (data: any) => api.post('/vendors', data),
    update: (id: number, data: any) => api.put(`/vendors/${id}`, data),
    delete: (id: number) => api.delete(`/vendors/${id}`),
  },

  doctors: {
    getAll: (params?: Record<string, any>) => api.get(`/doctors${buildQuery(params)}`),
    getById: (id: number) => api.get(`/doctors/${id}`),
    create: (data: any) => api.post('/doctors', data),
    update: (id: number, data: any) => api.put(`/doctors/${id}`, data),
    delete: (id: number) => api.delete(`/doctors/${id}`),
  },

  chemistShops: {
    getAll: (params?: Record<string, any>) => api.get(`/chemist-shops${buildQuery(params)}`),
    getById: (id: number) => api.get(`/chemist-shops/${id}`),
    create: (data: any) => api.post('/chemist-shops', data),
    update: (id: number, data: any) => api.put(`/chemist-shops/${id}`, data),
    delete: (id: number) => api.delete(`/chemist-shops/${id}`),
  },
  
  products: {
    getAll: (params?: Record<string, any>) => api.get(`/products${buildQuery(params)}`),
    getById: (id: number) => api.get(`/products/${id}`),
    create: (data: any) => api.post('/products', data),
    update: (id: number, data: any) => api.put(`/products/${id}`, data),
    delete: (id: number) => api.delete(`/products/${id}`),
  },
  
  shippingPoints: {
    getAll: (params?: Record<string, any>) => api.get(`/shipping-points${buildQuery(params)}`),
    getById: (id: number) => api.get(`/shipping-points/${id}`),
    create: (data: any) => api.post('/shipping-points', data),
    update: (id: number, data: any) => api.put(`/shipping-points/${id}`, data),
    delete: (id: number) => api.delete(`/shipping-points/${id}`),
  },
  
  routeShippingPoints: {
    getAll: (routeId?: number) => {
      const params = routeId ? `?route_id=${routeId}` : '';
      return api.get(`/route-shipping-points${params}`);
    },
    getById: (id: number) => api.get(`/route-shipping-points/${id}`),
    create: (data: any) => api.post('/route-shipping-points', data),
    update: (id: number, data: any) => api.put(`/route-shipping-points/${id}`, data),
    delete: (id: number) => api.delete(`/route-shipping-points/${id}`),
  },
  
  uoms: {
    getAll: (params?: Record<string, any>) => api.get(`/uoms${buildQuery(params)}`),
    getById: (id: number) => api.get(`/uoms/${id}`),
    create: (data: any) => api.post('/uoms', data),
    update: (id: number, data: any) => api.put(`/uoms/${id}`, data),
    delete: (id: number) => api.delete(`/uoms/${id}`),
  },
  
  primaryPackagings: {
    getAll: (params?: Record<string, any>) => api.get(`/primary-packagings${buildQuery(params)}`),
    getById: (id: number) => api.get(`/primary-packagings/${id}`),
    create: (data: any) => api.post('/primary-packagings', data),
    update: (id: number, data: any) => api.put(`/primary-packagings/${id}`, data),
    delete: (id: number) => api.delete(`/primary-packagings/${id}`),
  },
  
  priceSetups: {
    getAll: (params?: Record<string, any>) => api.get(`/price-setups${buildQuery(params)}`),
    getById: (id: number) => api.get(`/price-setups/${id}`),
    create: (data: any) => api.post('/price-setups', data),
    update: (id: number, data: any) => api.put(`/price-setups/${id}`, data),
    delete: (id: number) => api.delete(`/price-setups/${id}`),
  },
  
  roleMasters: {
    getAll: (roleTypeOrParams?: string | Record<string, any>) => {
      if (typeof roleTypeOrParams === "string") {
        return api.get(`/role-masters/${buildQuery({ role_type: roleTypeOrParams })}`);
      }
      return api.get(`/role-masters/${buildQuery(roleTypeOrParams)}`);
    },
    getById: (id: number) => api.get(`/role-masters/${id}`),
    create: (data: any) => api.post('/role-masters/', data),
    update: (id: number, data: any) => api.put(`/role-masters/${id}`, data),
    delete: (id: number) => api.delete(`/role-masters/${id}`),
    getHierarchy: (id: number) => api.get(`/role-masters/${id}/hierarchy`),
    getPathToNSH: (id: number) => api.get(`/role-masters/${id}/path-to-nsh`),
    getSubordinates: (id: number) => api.get(`/role-masters/${id}/subordinates`),
    getByEmployee: (employeeId: number) => api.get(`/role-masters/by-employee/${employeeId}`),
    getByType: (roleType: string) => api.get(`/role-masters/by-type/${roleType}`),
  },

  orders: {
    getAll: () => api.get('/orders'),
    getById: (id: number | string) => api.get(`/orders/${id}`),
    create: (data: any) => api.post('/orders', data),
    update: (id: number | string, data: any) => api.put(`/orders/${id}`, data),
    cancel: (id: number | string, reason: string) =>
      api.post(`/orders/${id}/transition-status`, { event_code: 'CANCEL', reason }),
    validate: (data: any) => api.post('/orders/validate', data),
    delete: (id: number | string) => api.delete(`/orders/${id}`),
    getRouteWise: (routeCode: string) => api.get(`/orders/route-wise/${routeCode}`),
    getAllRouteWise: () => api.get('/orders/route-wise/all'),
    printRouteWise: (data: any) => api.post('/orders/route-wise/print', data),
    getCollectionApprovalList: (params?: Record<string, any>) => api.get(`/orders/collection-approval${buildQuery(params)}`),
    approveCollection: (id: number) => api.post(`/orders/${id}/approve-collection`, {}),
    markPartialCollection: (id: number) => api.post(`/orders/${id}/mark-partial-collection`, {}),
    markPostponedCollection: (id: number) => api.post(`/orders/${id}/mark-postponed-collection`, {}),
    assignRouteWise: (data: any) => api.post('/orders/route-wise/assign', data),
    validateRouteWise: (data: any) => api.post('/orders/route-wise/validate', data),
    getAssigned: (params?: Record<string, any>) => api.get(`/orders/assigned${buildQuery(params)}`),
    createAssignedFromBarcodes: (data: { memo_numbers: string[]; employee_id: number; vehicle_id: number }) => 
      api.post('/orders/assigned/from-barcodes', data),
    approveDelivery: (data: {
      loading_number: string;
      memos: Array<{
        memo_number: string;
        delivered_quantity: number;
        returned_quantity: number;
        items?: Array<{ order_item_id: number; delivered_quantity: number }>;
        outcome?: "POSTPONED" | "NOT_DELIVERED";
        reason?: string;
      }>;
    }) => 
      api.post('/orders/assigned/approve-delivery', data),
    rejectDelivery: (data: { loading_number: string; reason: string }) =>
      api.post('/orders/assigned/reject-delivery', data),
    getMISReport: (params?: Record<string, any>) => api.get(`/orders/mis-report${buildQuery(params)}`),
    getMISReportDetail: (memoId: number | string) => api.get(`/orders/mis-report/${memoId}`),
    getRemainingCashList: (params?: Record<string, any>) => api.get(`/orders/remaining-cash-list${buildQuery(params)}`),
    collectRemainingCash: (loadingNumber: string, payload?: any) => api.post(`/orders/remaining-cash/collect/${loadingNumber}`, payload || {}),
    approveCollectionByLoading: (loadingNumber: string) => api.post(`/orders/collection-approval/approve-loading/${loadingNumber}`, {}),
  },

  openingStock: {
    summary: () => api.get("/opening-stock/summary"),
    getAll: (params?: Record<string, any>) => api.get(`/opening-stock${buildQuery(params)}`),
    getById: (id: number | string) => api.get(`/opening-stock/${id}`),
    history: (id: number | string) => api.get(`/opening-stock/${id}/history`),
    create: (data: any) => api.post("/opening-stock", data),
    update: (id: number | string, data: any) => api.patch(`/opening-stock/${id}`, data),
    submit: (id: number | string) => api.post(`/opening-stock/${id}/submit`, {}),
    approve: (id: number | string) => api.post(`/opening-stock/${id}/approve`, {}),
    reject: (id: number | string, reason: string) => api.post(`/opening-stock/${id}/reject`, { reason }),
  },

  productReceipts: {
    getAll: (params?: Record<string, any>) => api.get(`/product-receipts${buildQuery(params)}`),
    getById: (id: number | string) => api.get(`/product-receipts/${id}`),
    create: (data: any) => api.post('/product-receipts', data),
    update: (id: number | string, data: any) => api.put(`/product-receipts/${id}`, data),
    approve: (id: number | string) => api.post(`/product-receipts/${id}/approve`, {}),
    delete: (id: number | string) => api.delete(`/product-receipts/${id}`),
    report: (id: number | string) => api.get(`/product-receipts/${id}/report`),
  },

  draftModules: {
    capabilities: () => api.get("/draft-modules/capabilities"),
  },

  sampleGiftDeliveries: {
    getAll: (params?: Record<string, any>) => api.get(`/sample-gift-deliveries${buildQuery(params)}`),
    getById: (id: number | string) => api.get(`/sample-gift-deliveries/${id}`),
    create: (data: any) => api.post('/sample-gift-deliveries', data),
    update: (id: number | string, data: any) => api.put(`/sample-gift-deliveries/${id}`, data),
    // Workflow: Draft -> Submitted -> Approved (stock leaves the depot) -> Delivered; Rejected / Cancelled with a reason.
    submit: (id: number | string) => api.post(`/sample-gift-deliveries/${id}/submit`, {}),
    approve: (id: number | string) => api.post(`/sample-gift-deliveries/${id}/approve`, {}),
    deliver: (id: number | string) => api.post(`/sample-gift-deliveries/${id}/deliver`, {}),
    reject: (id: number | string, reason: string) => api.post(`/sample-gift-deliveries/${id}/reject`, { reason }),
    cancel: (id: number | string, reason: string) => api.post(`/sample-gift-deliveries/${id}/cancel`, { reason }),
  },

  exportDeliveries: {
    getAll: (params?: Record<string, any>) => api.get(`/export-deliveries${buildQuery(params)}`),
    getById: (id: number | string) => api.get(`/export-deliveries/${id}`),
    create: (data: any) => api.post('/export-deliveries', data),
    update: (id: number | string, data: any) => api.put(`/export-deliveries/${id}`, data),
    // Workflow: Draft -> Submitted -> Approved (stock leaves the depot) -> Delivered; Rejected / Cancelled with a reason.
    submit: (id: number | string) => api.post(`/export-deliveries/${id}/submit`, {}),
    approve: (id: number | string) => api.post(`/export-deliveries/${id}/approve`, {}),
    deliver: (id: number | string) => api.post(`/export-deliveries/${id}/deliver`, {}),
    reject: (id: number | string, reason: string) => api.post(`/export-deliveries/${id}/reject`, { reason }),
    cancel: (id: number | string, reason: string) => api.post(`/export-deliveries/${id}/cancel`, { reason }),
  },

  deliveryReturns: {
    getAll: (params?: Record<string, any>) => api.get(`/delivery-returns${buildQuery(params)}`),
    verify: (id: number | string, data: { received_quantity?: number; remarks?: string }) =>
      api.post(`/delivery-returns/${id}/verify`, data),
  },

  // Sample/gift and export: stock out with no sale. Approve moves the stock (earliest expiry first).
  stockOut: {
    getAll: (deliveryType: "SAMPLE_GIFT" | "EXPORT", params?: Record<string, any>) =>
      api.get(`/stock-out${buildQuery({ ...(params || {}), delivery_type: deliveryType })}`),
    getById: (id: number | string) => api.get(`/stock-out/${id}`),
    create: (data: any) => api.post('/stock-out', data),
    approve: (id: number | string) => api.post(`/stock-out/${id}/approve`, {}),
    deliver: (id: number | string) => api.post(`/stock-out/${id}/deliver`, {}),
    cancel: (id: number | string, reason: string) => api.post(`/stock-out/${id}/cancel`, { reason }),
  },

  orderDeliveries: {
    getAll:(params?: Record<string, any>) => api.get(`/order-deliveries${buildQuery(params)}`),
    getById: (id: number | string) => api.get(`/order-deliveries/${id}`),
    create: (data: any) => api.post('/order-deliveries', data),
    createFromOrder: (orderId: number | string, params?: Record<string, any>) =>
      api.post(`/order-deliveries/from-order/${orderId}${buildQuery(params)}`, {}),
    update: (id: number | string, data: any) => api.put(`/order-deliveries/${id}`, data),
    delete: (id: number | string) => api.delete(`/order-deliveries/${id}`),
    track: (orderId: number | string) => api.get(`/order-deliveries/tracking/${orderId}`),
  },

  pickingOrders: {
    getAll: () => api.get('/picking-orders'),
    getById: (id: number | string) => api.get(`/picking-orders/${id}`),
    create: (data: any) => api.post('/picking-orders', data),
    approve: (id: number | string) => api.post(`/picking-orders/${id}/approve`, {}),
    report: (id: number | string) => api.get(`/picking-orders/${id}/report`),
  },

  vehicles: {
    getAll: () => api.get('/vehicles'),
    create: (data: any) => api.post('/vehicles', data),
    update: (id: number | string, data: any) => api.put(`/vehicles/${id}`, data),
  },
  
  drivers: {
    getAll: (params?: Record<string, any>) => api.get(`/drivers${buildQuery(params)}`),
    create: (data: any) => api.post('/drivers', data),
    update: (id: number, data: any) => api.put(`/drivers/${id}`, data),
    delete: (id: number) => api.delete(`/drivers/${id}`),
  },
  
  routes: {
    getAll: () => api.get('/routes'),
    getById: (id: number) => api.get(`/routes/${id}`),
    create: (data: any) => api.post('/routes', data),
    update: (id: number, data: any) => api.put(`/routes/${id}`, data),
    delete: (id: number) => api.delete(`/routes/${id}`),
  },

  masterData: {
    employees: () => api.get('/employees'),
    vehicles: () => api.get('/vehicles'),
    routes: () => api.get('/routes'),
  },
  
  // Stock operations
  stockReceipts: {
    getAll: () => api.get('/stock/receipts'),
  },
  
  stockIssuances: {
    getAll: () => api.get('/stock/issuances'),
  },
  
  stockAdjustments: {
    getAll: () => api.get('/stock/adjustments'),
    create: (data: any) => api.post('/stock/adjustments', data),
    getById: (id: number) => api.get(`/stock/adjustments/${id}`),
    delete: (id: number) => api.delete(`/stock/adjustments/${id}`),
    approve: (id: number) => api.post(`/stock/adjustments/${id}/approve`, {}),
  },
  
  stockMaintenance: {
    getLedger: () => api.get('/stock/maintenance'),
    getProductBatches: (productId: number, depotId?: number) => {
      const params = depotId ? `?depot_id=${depotId}` : '';
      return api.get(`/stock/maintenance/product/${productId}/batches${params}`);
    },
    getProductCurrentStock: (productId: number, depotId?: number) => {
      const params = depotId ? `?depot_id=${depotId}` : '';
      return api.get(`/stock/maintenance/product/${productId}/current-stock${params}`);
    },
  },
  
  productItemStock: {
    getAll: (params?: Record<string, any>) => api.get(`/product-item-stock${buildQuery(params)}`),
    getById: (id: number) => api.get(`/product-item-stock/${id}`),
    create: (data: any) => api.post('/product-item-stock', data),
    update: (id: number, data: any) => api.put(`/product-item-stock/${id}`, data),
    getDetails: (stockId: number) => api.get(`/product-item-stock/${stockId}/details`),
    createDetail: (stockId: number, data: any) => api.post(`/product-item-stock/${stockId}/details`, data),
    getProductSummary: (productId: number, depotId?: number) => {
      const params = depotId ? `?depot_id=${depotId}` : '';
      return api.get(`/product-item-stock/product/${productId}/summary${params}`);
    },
  },
  
  vehicleLoadings: {
    getAll: () => api.get('/vehicle/loadings'),
  },
  
  invoices: {
    getAll: () => api.get('/invoices'),
    getById: (id: number | string) => api.get(`/invoices/${id}`),
    create: (data: any) => api.post('/invoices', data),
    generateBulk: (challanId: number) => api.post(`/invoices/generate-bulk/${challanId}`, {}),
    download: (id: number | string) => api.get(`/invoices/${id}/download`),
  },
  
  depotTransfers: {
    getAll: (params?: Record<string, any>) => api.get(`/depot-transfers${buildQuery(params)}`),
    getById: (id: number) => api.get(`/depot-transfers/${id}`),
    create: (data: any) => api.post('/depot-transfers', data),
    // The approver / receiver is the logged-in user (taken from the token by the backend).
    approve: (id: number) => api.post(`/depot-transfers/${id}/approve`, {}),
    receive: (id: number) => api.post(`/depot-transfers/${id}/receive`, {}),
  },
  
  billing: {
    deposits: {
      getAll: (params?: Record<string, any>) => api.get(`/billing/deposits${buildQuery(params)}`),
      getById: (id: number) => api.get(`/billing/deposits/${id}`),
      create: (data: any) => api.post('/billing/deposits', data),
      update: (id: number, data: any) => api.put(`/billing/deposits/${id}`, data),
      // The approver is the logged-in user (taken from the token by the backend).
      approve: (id: number) => api.post(`/billing/deposits/${id}/approve`, {}),
      reject: (id: number) => api.post(`/billing/deposits/${id}/reject`, {}),
      // Cash this person collected that is not in any deposit yet (the deposit total must equal it).
      undepositedSummary: (collectionPersonId: number) =>
        api.get(`/billing/undeposited-summary${buildQuery({ collection_person_id: collectionPersonId })}`),
      receiveRemaining: (id: number, amount: number, notes?: string) =>
        api.post(`/billing/deposits/${id}/receive-remaining${buildQuery({ received_amount: amount, receipt_notes: notes })}`, {}),
    },
    transactions: {
      getAll: (params?: Record<string, any>) => api.get(`/billing/transactions${buildQuery(params)}`),
      create: (data: any) => api.post('/billing/transactions', data),
    },
    reports: {
      getByPerson: (personId: number, params?: Record<string, any>) => api.get(`/billing/reports/collection-person/${personId}${buildQuery(params)}`),
      getAll: (params?: Record<string, any>) => api.get(`/billing/reports/all${buildQuery(params)}`),
    },
  },

  transport: {
    vehicles: {
      getAll: (params?: Record<string, any>) => api.get(`/transport/vehicles${buildQuery(params)}`),
      getById: (id: number) => api.get(`/transport/vehicles/${id}`),
      create: (data: any) => api.post('/transport/vehicles', data),
      update: (id: number, data: any) => api.put(`/transport/vehicles/${id}`, data),
      delete: (id: number) => api.delete(`/transport/vehicles/${id}`),
    },
    drivers: {
      getAll: (params?: Record<string, any>) => api.get(`/transport/drivers${buildQuery(params)}`),
      getById: (id: number) => api.get(`/transport/drivers/${id}`),
      create: (data: any) => api.post('/transport/drivers', data),
      update: (id: number, data: any) => api.put(`/transport/drivers/${id}`, data),
      delete: (id: number) => api.delete(`/transport/drivers/${id}`),
    },
    routes: {
      getStops: (routeId: number) => api.get(`/transport/routes/${routeId}/stops`),
      createStop: (routeId: number, data: any) => api.post(`/transport/routes/${routeId}/stops`, data),
      deleteStop: (stopId: number) => api.delete(`/transport/routes/stops/${stopId}`),
      getDistance: (routeId: number) => api.get(`/transport/routes/${routeId}/distance`),
    },
    trips: {
      getAll: (params?: Record<string, any>) => api.get(`/transport/trips${buildQuery(params)}`),
      getById: (id: number) => api.get(`/transport/trips/${id}`),
      assign: (data: any) => api.post('/transport/trips/assign', data),
      update: (id: number, data: any) => api.put(`/transport/trips/${id}`, data),
      delete: (id: number) => api.delete(`/transport/trips/${id}`),
      backfillFromOrders: () => api.post('/transport/trips/backfill-from-orders', {}),
    },
    expenses: {
      getAll: (params?: { route_id?: number; trip_number?: string }) => {
        const query = new URLSearchParams();
        if (params?.route_id) query.append('route_id', params.route_id.toString());
        if (params?.trip_number) query.append('trip_number', params.trip_number);
        const queryString = query.toString();
        return api.get(`/transport/expenses${queryString ? `?${queryString}` : ''}`);
      },
      getByTrip: (tripId: number) => api.get(`/transport/trips/${tripId}/expenses`),
      create: (data: any) => api.post('/transport/expenses', data),
      update: (id: number, data: any) => api.put(`/transport/expenses/${id}`, data),
      delete: (id: number) => api.delete(`/transport/expenses/${id}`),
    },
    reports: {
      getReport: (params?: Record<string, any>) => api.get(`/transport/reports${buildQuery(params)}`),
      getVehicleExpenses: (params?: Record<string, any>) => api.get(`/transport/reports/vehicle-expenses${buildQuery(params)}`),
      getDriverExpenses: (params?: Record<string, any>) => api.get(`/transport/reports/driver-expenses${buildQuery(params)}`),
      getPDF: (params?: Record<string, any>) => {
        const query = buildQuery(params);
        return fetch(`${API_URL}/transport/reports/pdf${query}`, {
          method: 'GET',
          headers: {
            'Authorization': `Bearer ${localStorage.getItem("token") || sessionStorage.getItem("token")}`,
          },
        }).then(res => {
          if (!res.ok) throw new Error('Failed to generate PDF');
          return res.blob();
        });
      },
    },
  },

  auditLogs: {
    list: (params?: Record<string, any>) => api.get(`/audit-logs${buildQuery(params)}`),
    forEntity: (entityType: string, entityId: string) => api.get(`/audit-logs/${entityType}/${entityId}`),
  },

  validation: {
    validateOrder: (orderId: number) => api.post(`/orders/${orderId}/validate`, {}),
    batchValidate: (orderIds: number[]) => api.post('/orders/batch-validate', { order_ids: orderIds }),
    getResult: (orderId: number) => api.get(`/orders/${orderId}/validation-result`),
    approveException: (orderId: number, reason: string) => api.post(`/orders/${orderId}/approve-exception`, { reason }),
    getRules: () => api.get('/orders/validation-rules'),
  },

  reconciliation: {
    pending: () => api.get('/reconciliation/pending'),
    get: (id: number) => api.get(`/reconciliation/${id}`),
    createFromAssignment: (loadingNumber: string) => api.post(`/reconciliation/create-from-assignment/${loadingNumber}`, {}),
    verify: (id: number) => api.post(`/reconciliation/${id}/verify`, {}),
    resolveVariance: (id: number, varianceId: number, note: string) =>
      api.post(`/reconciliation/${id}/variances/${varianceId}/resolve`, { note }),
    approve: (id: number) => api.post(`/reconciliation/${id}/approve`, {}),
    reject: (id: number, reason: string) => api.post(`/reconciliation/${id}/reject`, { reason }),
    dayEndStatus: (depotId?: number) => api.get(`/reconciliation/day-end-closing/status${depotId ? `?depot_id=${depotId}` : ''}`),
  },

  promotions: {
    list: () => api.get('/promotions'),
    create: (data: any) => api.post('/promotions', data),
    submit: (id: number) => api.post(`/promotions/${id}/submit`, {}),
    approve: (id: number) => api.post(`/promotions/${id}/approve`, {}),
    utilization: () => api.get('/promotions/utilization'),
  },

  integrations: {
    jobs: () => api.get('/integrations/jobs'),
    failures: () => api.get('/integrations/failures'),
    retry: (jobId: number) => api.post(`/integrations/jobs/${jobId}/retry`, {}),
  },

  devices: {
    list: () => api.get('/devices'),
    loginAttempts: () => api.get('/devices/login-attempts'),
    block: (id: number, reason: string) => api.post(`/devices/${id}/block`, { reason }),
    unblock: (id: number) => api.post(`/devices/${id}/unblock`, {}),
  },

  sync: {
    status: () => api.get('/sync/status'),
    failures: () => api.get('/sync/failures'),
    retry: (queueId: number) => api.post(`/sync/failures/${queueId}/retry`, {}),
  },

  receivables: {
    // Outstanding per customer (approved deliveries not fully paid), net of open credit notes.
    customers: (params?: Record<string, any>) => api.get(`/receivables/customers${buildQuery(params)}`),
    customerMemos: (customerCode: string) => api.get(`/receivables/customers/${encodeURIComponent(customerCode)}/memos`),
    creditNotes: (params?: Record<string, any>) => api.get(`/receivables/credit-notes${buildQuery(params)}`),
    adjustCreditNote: (id: number, note: string) => api.post(`/receivables/credit-notes/${id}/adjust`, { note }),
  },

  performance: {
    // Delivery persons' monthly targets with actuals for the month (month = "YYYY-MM").
    targets: (params?: Record<string, any>) => api.get(`/performance/targets${buildQuery(params)}`),
    saveTarget: (data: Record<string, any>) => api.put("/performance/targets", data),
  },

  tracking: {
    // Last position of each delivery person today, and one person's trail for a day.
    live: (params?: Record<string, any>) => api.get(`/tracking/live${buildQuery(params)}`),
    trail: (employeeId: number, params?: Record<string, any>) => api.get(`/tracking/trail/${employeeId}${buildQuery(params)}`),
  },

  imports: {
    // Excel/CSV go-live data: validate -> preview -> commit (all-or-nothing).
    kinds: () => api.get('/imports'),
    template: (kind: string) => api.download(`/imports/${kind}/template`, `${kind}_template.csv`),
    preview: (kind: string, file: File) => api.upload(`/imports/${kind}/preview`, file),
    commit: (kind: string, file: File) => api.upload(`/imports/${kind}/commit`, file),
  },

  files: {
    // Deposit slips and photos; returns { url } to store on the record.
    upload: (kind: "deposit" | "chemist" | "profile", file: File) => api.upload(`/files/${kind}`, file),
    open: (url: string) => api.openFile(url),
  },

  platformReports: {
    registry: () => api.get('/reports/registry'),
    run: (reportId: string, params?: Record<string, any>) => api.get(`/reports/${reportId}${buildQuery(params)}`),
    exportCsv: (reportId: string, params?: Record<string, any>) =>
      api.download(`/reports/${reportId}/export${buildQuery(params)}`, `${reportId}.csv`),
  },

  authPermissions: () => api.get('/auth/permissions'),
  
};

