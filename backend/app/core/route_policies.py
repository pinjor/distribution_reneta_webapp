"""Central route access policy (RBAC) for every protected API route.

Every route mounted with the PROTECTED dependencies in main.py must have an
entry here, keyed by (HTTP method, path template). tests/test_route_policies.py
fails if a route is missing, so new endpoints cannot ship unguarded.

A policy value is a set of permission codes; the caller needs ANY one of them.
AUTH means any authenticated, active, unblocked user.

Endpoint code may still add stricter checks (ownership, depot, state). This
table is the minimum bar, mirroring the matrix in docs/SRS.md.
"""
from __future__ import annotations

import re
from typing import Optional

AUTH: frozenset[str] = frozenset({"__authenticated__"})


def _p(*codes: str) -> frozenset[str]:
    return frozenset(codes)


# Shorthands
MASTERS_W = _p("masters.write")
CATALOG_W = _p("catalog.write")  # company-wide catalogue: head office (admin) only
INV_R = _p("inventory.read")
INV_W = _p("inventory.write")
INV_A = _p("inventory.approve")
ORD_R = _p("orders.read")
ORD_W = _p("orders.write")
BILL_R = _p("billing.read")
BILL_W = _p("billing.write")
BILL_A = _p("billing.approve")
TR_R = _p("transport.read")
TR_W = _p("transport.write")

_POLICIES: dict[tuple[str, str], frozenset[str]] = {}


def _crud(base: str, item: str, write: frozenset[str], read: frozenset[str] = AUTH, *, get_item: bool = True,
          put: bool = True, delete: bool = True) -> None:
    _POLICIES[("GET", base)] = read
    if get_item:
        _POLICIES[("GET", f"{base}/{item}")] = read
    _POLICIES[("POST", base)] = write
    if put:
        _POLICIES[("PUT", f"{base}/{item}")] = write
    if delete:
        _POLICIES[("DELETE", f"{base}/{item}")] = write


def _add(method: str, path: str, perms: frozenset[str]) -> None:
    _POLICIES[(method, path)] = perms


# ---------------------------------------------------------------- auth (self)
_add("GET", "/api/auth/me", AUTH)
_add("GET", "/api/auth/permissions", AUTH)
_add("POST", "/api/auth/refresh", AUTH)
_add("POST", "/api/auth/logout", AUTH)
_add("POST", "/api/auth/signup", _p("admin.users"))
_add("POST", "/api/auth/change-password", AUTH)

# ------------------------------------------------------------- master data
_crud("/api/companies", "{company_id}", CATALOG_W)
_crud("/api/depots", "{depot_id}", MASTERS_W)
_crud("/api/employees", "{employee_id}", _p("admin.users"))
_add("POST", "/api/employees/{employee_id}/set-password", _p("admin.users"))
_add("GET", "/api/employees/roles", AUTH)
_crud("/api/customers", "{customer_id}", MASTERS_W)
_add("GET", "/api/customers/code/{code}", AUTH)
_crud("/api/vendors", "{vendor_id}", CATALOG_W)
_crud("/api/chemist-shops", "{shop_id}", _p("masters.write", "mobile.access"))
_crud("/api/doctors", "{doctor_id}", MASTERS_W)
_crud("/api/products", "{product_id}", CATALOG_W)
_add("GET", "/api/materials", AUTH)
_crud("/api/shipping-points", "{shipping_point_id}", MASTERS_W)
_crud("/api/route-shipping-points", "{route_shipping_point_id}", MASTERS_W)
_crud("/api/uoms", "{uom_id}", CATALOG_W)
_crud("/api/primary-packagings", "{packaging_id}", CATALOG_W)
_crud("/api/price-setups", "{setup_id}", CATALOG_W)
_crud("/api/role-masters", "{role_id}", _p("admin.roles"))
for _sub in ("{role_id}/hierarchy", "{role_id}/path-to-nsh", "{role_id}/subordinates",
             "by-employee/{employee_id}", "by-type/{role_type}"):
    _add("GET", f"/api/role-masters/{_sub}", AUTH)
_crud("/api/vehicles", "{vehicle_id}", _p("masters.write", "transport.write"), get_item=False, delete=False)
_crud("/api/drivers", "{driver_id}", _p("masters.write", "transport.write"), get_item=False)
_crud("/api/routes", "{route_id}", _p("masters.write", "transport.write"), get_item=False)
# new-version routes router names its item parameter route_pk
_crud("/api/routes", "{route_pk}", _p("masters.write", "transport.write"))

# ------------------------------------------------------------------ orders
_add("GET", "/api/orders", ORD_R)
_add("GET", "/api/orders/{order_id}", ORD_R)
_add("POST", "/api/orders", ORD_W)
_add("PUT", "/api/orders/{order_id}", ORD_W)
_add("DELETE", "/api/orders/{order_id}", ORD_W)
_add("GET", "/api/orders/remaining-cash-list", _p("billing.read", "orders.read"))
_add("GET", "/api/orders/collection-approval", _p("billing.read", "orders.read"))
_add("GET", "/api/orders/assigned", ORD_R)
_add("GET", "/api/orders/mis-report", _p("orders.read", "reports.read"))
_add("GET", "/api/orders/mis-report/{memo_id}", _p("orders.read", "reports.read"))
_add("POST", "/api/orders/validate", _p("orders.validate"))
_add("POST", "/api/orders/route-wise/validate", _p("orders.validate"))
_add("GET", "/api/orders/route-wise/all", ORD_R)
_add("GET", "/api/orders/route-wise/{route_code}", ORD_R)
_add("POST", "/api/orders/route-wise/print", _p("orders.print"))
_add("POST", "/api/orders/route-wise/assign", _p("orders.assign"))
_add("POST", "/api/orders/assigned/from-barcodes", _p("orders.assign"))
_add("GET", "/api/orders/loading-report/{loading_number}", ORD_R)
_add("GET", "/api/orders/money-receipt/{loading_number}", _p("orders.read", "billing.read"))
_add("POST", "/api/orders/assigned/approve-delivery", _p("delivery.approve"))
_add("POST", "/api/orders/assigned/reject-delivery", _p("delivery.approve"))
_add("POST", "/api/orders/remaining-cash/collect/{loading_number}", BILL_W)
_add("POST", "/api/orders/collection-approval/approve-loading/{loading_number}", BILL_A)
_add("POST", "/api/orders/{order_id}/approve-collection", BILL_A)
_add("POST", "/api/orders/{order_id}/mark-partial-collection", BILL_W)
_add("POST", "/api/orders/{order_id}/mark-postponed-collection", BILL_W)
# validation router
_add("POST", "/api/orders/{order_id}/validate", _p("orders.validate"))
_add("POST", "/api/orders/batch-validate", _p("orders.validate"))
_add("GET", "/api/orders/{order_id}/validation-result", ORD_R)
_add("GET", "/api/orders/validation-pending", ORD_R)
_add("POST", "/api/orders/{order_id}/approve-exception", _p("orders.approve_exception"))
_add("POST", "/api/orders/{order_id}/reject-validation", _p("orders.validate"))
_add("GET", "/api/orders/validation-rules", ORD_R)
_add("PUT", "/api/orders/validation-rules/{rule_code}", _p("admin.roles"))
# status router (event-level permissions are enforced inside StatusTransitionService)
_add("POST", "/api/orders/{order_id}/transition-status", _p("orders.status", "mobile.access"))
_add("GET", "/api/orders/{order_id}/status-history", _p("orders.read", "mobile.access"))
_add("GET", "/api/orders/status/config", AUTH)

# --------------------------------------------------------- order deliveries
_add("GET", "/api/order-deliveries", ORD_R)
_add("GET", "/api/order-deliveries/{delivery_id}", ORD_R)
_add("GET", "/api/order-deliveries/tracking/{identifier}", ORD_R)
_add("POST", "/api/order-deliveries", _p("orders.status"))
_add("POST", "/api/order-deliveries/from-order/{identifier}", _p("orders.status"))
_add("PUT", "/api/order-deliveries/{delivery_id}", _p("orders.status"))
_add("DELETE", "/api/order-deliveries/{delivery_id}", _p("orders.status"))
_add("POST", "/api/order-deliveries/{delivery_id}/advance", _p("orders.status"))

# --------------------------------------------------------------- inventory
_add("GET", "/api/product-receipts", INV_R)
_add("GET", "/api/product-receipts/{receipt_id}", INV_R)
_add("GET", "/api/product-receipts/{receipt_id}/report", INV_R)
_add("POST", "/api/product-receipts", INV_W)
_add("PUT", "/api/product-receipts/{receipt_id}", INV_W)
_add("DELETE", "/api/product-receipts/{receipt_id}", INV_W)
_add("POST", "/api/product-receipts/{receipt_id}/approve", INV_A)
_add("GET", "/api/delivery-returns", INV_R)
# Counting undelivered goods back into stock: warehouse staff (inventory.write) or a manager (owner decision 2026-12-10).
_add("POST", "/api/delivery-returns/{verification_id}/verify", _p("inventory.approve", "inventory.write"))
_add("GET", "/api/picking-orders", INV_R)
_add("GET", "/api/picking-orders/{order_id}", INV_R)
_add("GET", "/api/picking-orders/{order_id}/report", INV_R)
_add("POST", "/api/picking-orders", INV_W)
_add("POST", "/api/picking-orders/{order_id}/approve", INV_A)
_add("GET", "/api/stock/receipts", INV_R)
_add("GET", "/api/stock/issuances", INV_R)
_add("GET", "/api/vehicle/loadings", INV_R)
_add("GET", "/api/stock/adjustments", INV_R)
_add("GET", "/api/stock/adjustments/{adjustment_id}", INV_R)
_add("POST", "/api/stock/adjustments", INV_W)
_add("DELETE", "/api/stock/adjustments/{adjustment_id}", INV_W)
_add("POST", "/api/stock/adjustments/{adjustment_id}/approve", INV_A)
# Order entry needs batch/stock lookups, so orders.write may read these too.
_STOCK_LOOKUP = _p("inventory.read", "orders.write")
_add("GET", "/api/stock/maintenance", INV_R)
_add("GET", "/api/stock/maintenance/product/{product_id}/batches", _STOCK_LOOKUP)
_add("GET", "/api/stock/maintenance/products/validation", INV_R)
_add("GET", "/api/stock/maintenance/consistency-check", INV_R)
_add("GET", "/api/stock/maintenance/product/{product_id}/current-stock", _STOCK_LOOKUP)
_add("GET", "/api/product-item-stock", INV_R)
_add("GET", "/api/product-item-stock/{stock_id}", INV_R)
_add("GET", "/api/product-item-stock/{stock_id}/details", INV_R)
_add("GET", "/api/product-item-stock/product/{product_id}/summary", _STOCK_LOOKUP)
# Direct stock writes bypass the ledger (DATA-14); restricted until Phase 2 routes them through the service.
_add("POST", "/api/product-item-stock", INV_A)
_add("PUT", "/api/product-item-stock/{stock_id}", INV_A)
_add("POST", "/api/product-item-stock/{stock_id}/details", INV_A)
_add("GET", "/api/depot-transfers", INV_R)
_add("GET", "/api/depot-transfers/{transfer_id}", INV_R)
_add("POST", "/api/depot-transfers", INV_W)
_add("POST", "/api/depot-transfers/{transfer_id}/approve", INV_A)
_add("POST", "/api/depot-transfers/{transfer_id}/receive", INV_W)
# Sample/gift and export: stock out with no sale. Approval moves stock.
_add("GET", "/api/stock-out", INV_R)
_add("GET", "/api/stock-out/{delivery_id}", INV_R)
_add("POST", "/api/stock-out", INV_W)
_add("POST", "/api/stock-out/{delivery_id}/approve", INV_A)
_add("POST", "/api/stock-out/{delivery_id}/deliver", INV_W)
_add("POST", "/api/stock-out/{delivery_id}/cancel", INV_W)

# ---------------------------------------------------------------- dashboard
_add("GET", "/api/dashboard/kpis", AUTH)

# ----------------------------------------------------------------- billing
_add("GET", "/api/invoices", _p("billing.read", "orders.read"))
_add("GET", "/api/invoices/{invoice_id}", _p("billing.read", "orders.read"))
_add("GET", "/api/invoices/{invoice_id}/download", _p("billing.read", "orders.read"))
_add("POST", "/api/invoices", BILL_W)
_add("POST", "/api/invoices/generate-bulk/{challan_id}", BILL_W)
_add("GET", "/api/billing/deposits", BILL_R)
_add("GET", "/api/billing/undeposited-summary", BILL_R)
_add("GET", "/api/billing/deposits/{deposit_id}", BILL_R)
_add("POST", "/api/billing/deposits", BILL_W)
_add("PUT", "/api/billing/deposits/{deposit_id}", BILL_W)
_add("POST", "/api/billing/deposits/{deposit_id}/approve", BILL_A)
_add("POST", "/api/billing/deposits/{deposit_id}/reject", BILL_A)
_add("POST", "/api/billing/deposits/{deposit_id}/receive-remaining", BILL_W)
_add("GET", "/api/billing/transactions", BILL_R)
_add("POST", "/api/billing/transactions", BILL_W)
_add("GET", "/api/billing/reports/collection-person/{collection_person_id}", BILL_R)
_add("GET", "/api/billing/reports/all", BILL_R)
_add("GET", "/api/refunds/liabilities", BILL_R)
_add("POST", "/api/refunds/liabilities", BILL_A)
_add("GET", "/api/refunds/customers/{customer_id}/credit-balance", BILL_R)
_add("POST", "/api/refunds/liabilities/{liability_id}/settle", BILL_A)
_add("GET", "/api/refunds/settlements", BILL_R)
_add("GET", "/api/receivables/customers", _p("billing.read", "orders.read"))
_add("GET", "/api/receivables/customers/{customer_code}/memos", _p("billing.read", "orders.read"))
_add("GET", "/api/receivables/credit-notes", _p("billing.read", "orders.read"))
_add("POST", "/api/receivables/credit-notes/{credit_note_id}/adjust", BILL_A)

# ------------------------------------------------------------------ mobile
for _m, _path in (("GET", "/api/mobile/assigned-memos"), ("POST", "/api/mobile/accept-memo"),
                  ("GET", "/api/mobile/loading-number/{loading_number}/status"),
                  ("GET", "/api/mobile/my-accepted-memos"),
                  ("GET", "/api/mobile/me"), ("PUT", "/api/mobile/me"),
                  ("GET", "/api/mobile/me/memos"), ("GET", "/api/mobile/me/memos/{order_id}"),
                  ("POST", "/api/mobile/me/memos/accept"), ("POST", "/api/mobile/me/memos/{order_id}/check-in"),
                  ("POST", "/api/mobile/me/memos/{order_id}/delivery"), ("POST", "/api/mobile/me/memos/{order_id}/collect"),
                  ("GET", "/api/mobile/me/wallet"), ("GET", "/api/mobile/me/deposits"), ("POST", "/api/mobile/me/deposits"),
                  ("GET", "/api/mobile/me/route"), ("GET", "/api/mobile/me/returns"), ("GET", "/api/mobile/me/activity"),
                  ("GET", "/api/mobile/me/credit-chemists"), ("GET", "/api/mobile/chemists"),
                  ("POST", "/api/mobile/chemists"), ("PUT", "/api/mobile/chemists/{customer_id}"),
                  ("POST", "/api/mobile/chemists/{customer_id}/active"),
                  ("POST", "/api/mobile/me/location"), ("GET", "/api/mobile/me/performance")):
    _add(_m, _path, _p("mobile.access"))

# ------------------------------------------------- performance targets, tracking map
_add("GET", "/api/performance/targets", _p("reports.read", "performance.write"))
_add("PUT", "/api/performance/targets", _p("performance.write"))
_add("GET", "/api/tracking/live", _p("transport.read", "delivery.approve"))
_add("GET", "/api/tracking/trail/{employee_id}", _p("transport.read", "delivery.approve"))

# --------------------------------------------------------------- transport
_crud("/api/transport/vehicles", "{vehicle_id}", TR_W, read=TR_R)
_crud("/api/transport/drivers", "{driver_id}", TR_W, read=TR_R)
_add("GET", "/api/transport/routes/{route_id}/stops", AUTH)
_add("POST", "/api/transport/routes/{route_id}/stops", _p("transport.write", "masters.write"))
_add("DELETE", "/api/transport/routes/stops/{stop_id}", _p("transport.write", "masters.write"))
_add("GET", "/api/transport/routes/{route_id}/distance", AUTH)
_add("POST", "/api/transport/trips/backfill-from-orders", TR_W)
_add("GET", "/api/transport/trips", TR_R)
_add("GET", "/api/transport/trips/{trip_id}", TR_R)
_add("POST", "/api/transport/trips/assign", TR_W)
_add("PUT", "/api/transport/trips/{trip_id}", TR_W)
_add("DELETE", "/api/transport/trips/{trip_id}", TR_W)
_add("GET", "/api/transport/expenses", TR_R)
_add("GET", "/api/transport/trips/{trip_id}/expenses", TR_R)
_add("POST", "/api/transport/expenses", TR_W)
_add("POST", "/api/transport/trips/{trip_id}/expenses", TR_W)
_add("PUT", "/api/transport/expenses/{expense_id}", TR_W)
_add("DELETE", "/api/transport/expenses/{expense_id}", TR_W)
for _r in ("", "/vehicle-expenses", "/driver-expenses", "/pdf"):
    _add("GET", f"/api/transport/reports{_r}", TR_R)

# ---------------------------------------------------------------- platform
_add("GET", "/api/audit-logs", _p("audit.read"))
_add("GET", "/api/audit-logs/{entity_type}/{entity_id}", _p("audit.read"))
_add("GET", "/api/promotions", _p("promotions.read"))
_add("GET", "/api/promotions/utilization", _p("promotions.read"))
_add("POST", "/api/promotions", _p("promotions.write"))
_add("POST", "/api/promotions/{promotion_id}/submit", _p("promotions.write"))
_add("POST", "/api/promotions/{promotion_id}/approve", _p("promotions.approve"))
_add("POST", "/api/promotions/{promotion_id}/reject", _p("promotions.approve"))
_add("POST", "/api/reconciliation/create-from-assignment/{loading_number}", _p("reconciliation.write"))
_add("GET", "/api/reconciliation/pending", _p("reconciliation.read"))
_add("GET", "/api/reconciliation/{reconciliation_id}", _p("reconciliation.read"))
_add("POST", "/api/reconciliation/{reconciliation_id}/verify", _p("reconciliation.write"))
_add("POST", "/api/reconciliation/{reconciliation_id}/variances/{variance_id}/resolve", _p("reconciliation.write"))
_add("POST", "/api/reconciliation/{reconciliation_id}/approve", _p("reconciliation.approve"))
_add("POST", "/api/reconciliation/{reconciliation_id}/reject", _p("reconciliation.approve"))
_add("POST", "/api/reconciliation/day-end-closing/create", _p("reconciliation.write"))
_add("POST", "/api/reconciliation/day-end-closing/{closing_id}/approve", _p("reconciliation.approve"))
_add("GET", "/api/reconciliation/day-end-closing/status", _p("reconciliation.read"))
for _path in ("/api/integrations/oracle/inventory/pull", "/api/integrations/oracle/revenue/push",
              "/api/integrations/field-force/orders/import", "/api/integrations/rmc/sales/push",
              "/api/integrations/hr/employees/sync", "/api/integrations/jobs/{job_id}/retry"):
    _add("POST", _path, _p("integrations.write"))
_add("GET", "/api/integrations/jobs", _p("integrations.read"))
_add("GET", "/api/integrations/failures", _p("integrations.read"))
_IMPORT = _p("masters.write", "catalog.write", "admin.users", "inventory.approve")  # each import kind checks its own permission
_add("GET", "/api/imports", _IMPORT)
_add("GET", "/api/imports/{kind}/template", _IMPORT)
_add("POST", "/api/imports/{kind}/preview", _IMPORT)
_add("POST", "/api/imports/{kind}/commit", _IMPORT)
_add("POST", "/api/files/{kind}", AUTH)
_add("GET", "/api/files/{kind}/{name}", AUTH)
_add("POST", "/api/devices/register", AUTH)
_add("POST", "/api/devices/verify", AUTH)
_add("POST", "/api/devices/{device_id}/block", _p("devices.manage"))
_add("POST", "/api/devices/{device_id}/unblock", _p("devices.manage"))
_add("GET", "/api/devices", _p("devices.read"))
_add("GET", "/api/devices/login-attempts", _p("devices.read"))
_add("POST", "/api/sync/push", _p("sync.write"))
_add("POST", "/api/sync/failures/{queue_id}/retry", _p("sync.write"))
for _path in ("/api/sync/pull", "/api/sync/status", "/api/sync/failures"):
    _add("GET", _path, _p("sync.read"))
_add("GET", "/api/dashboard/notifications", AUTH)
_add("GET", "/api/billing/consistency-check", _p("billing.read", "reconciliation.read"))
_add("GET", "/api/reports/registry", _p("reports.read"))
_add("GET", "/api/reports/{report_id}", _p("reports.read"))
_add("GET", "/api/reports/{report_id}/export", _p("reports.export"))

# ------------------------------------------- new-version modules (drafts; no stock moves)
# Sample/gift and export drafts. The routers also require the admin or manager role for writes.
for _base in ("/api/sample-gift-deliveries", "/api/export-deliveries"):
    _add("GET", _base, INV_R)
    _add("GET", f"{_base}/{{delivery_id}}", INV_R)
    _add("POST", _base, INV_W)
    _add("PUT", f"{_base}/{{delivery_id}}", INV_W)
    # Workflow: the service also requires admin/manager and forbids approving one's own document.
    for _action in ("submit", "deliver", "cancel"):
        _add("POST", f"{_base}/{{delivery_id}}/{_action}", INV_W)
    for _action in ("approve", "reject"):
        _add("POST", f"{_base}/{{delivery_id}}/{_action}", INV_A)
_add("GET", "/api/draft-modules/capabilities", AUTH)
# Opening stock requests: review only; posting to stock is disabled in the service.
# The service checks the role for each action (create, submit, approve, reject).
for _method, _path in (
    ("GET", "/api/opening-stock/summary"), ("GET", "/api/opening-stock"), ("POST", "/api/opening-stock"),
    ("GET", "/api/opening-stock/{request_id}"), ("GET", "/api/opening-stock/{request_id}/history"),
    ("PATCH", "/api/opening-stock/{request_id}"), ("POST", "/api/opening-stock/{request_id}/submit"),
    ("POST", "/api/opening-stock/{request_id}/approve"), ("POST", "/api/opening-stock/{request_id}/reject"),
):
    _add(_method, _path, INV_R)


_CONVERTOR = re.compile(r"\{(\w+):\w+\}")


def normalize_path(path: str) -> str:
    """'/api/orders/{order_id:int}/' -> '/api/orders/{order_id}'."""
    return _CONVERTOR.sub(r"{\1}", path).rstrip("/") or "/"


def policy_for(method: str, path_template: str) -> Optional[frozenset[str]]:
    """Return the permission set for a route, or None when no policy exists."""
    method = "GET" if method.upper() == "HEAD" else method.upper()
    return _POLICIES.get((method, normalize_path(path_template)))


def all_policies() -> dict[tuple[str, str], frozenset[str]]:
    return dict(_POLICIES)
