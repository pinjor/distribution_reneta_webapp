"""Permission codes and default role mappings.

The role -> permission matrix mirrors docs/SRS.md section 1. Route-level
enforcement lives in app/core/route_policies.py.
"""

# Module.action permission codes
PERMISSIONS: list[tuple[str, str, str]] = [
    ("orders.read", "View Orders", "orders"),
    ("orders.write", "Create/Edit Orders", "orders"),
    ("orders.validate", "Validate Orders", "orders"),
    ("orders.approve_exception", "Approve Validation Exceptions", "orders"),
    ("orders.assign", "Assign Orders", "orders"),
    ("orders.print", "Print Memos", "orders"),
    ("orders.status", "Change Order Status", "orders"),
    ("delivery.approve", "Approve/Reject Delivery Loadings", "orders"),
    ("inventory.read", "View Inventory", "inventory"),
    ("inventory.write", "Manage Inventory", "inventory"),
    ("inventory.approve", "Approve Receipts/Adjustments/Transfers", "inventory"),
    ("masters.write", "Manage Master Data", "masters"),
    # Company-wide catalogue (products, prices, units, packaging, companies, vendors): head office only
    # (user decision 2026-12-09). Administrators get every permission; no other role has this one.
    ("catalog.write", "Manage Company-wide Catalogue", "masters"),
    ("transport.read", "View Transport", "transport"),
    ("transport.write", "Manage Transport", "transport"),
    ("billing.read", "View Billing", "billing"),
    ("billing.write", "Manage Collections/Deposits", "billing"),
    ("billing.approve", "Approve Deposits/Collections", "billing"),
    ("reconciliation.read", "View Reconciliation", "finance"),
    ("reconciliation.write", "Manage Reconciliation", "finance"),
    ("reconciliation.approve", "Approve Reconciliation", "finance"),
    ("promotions.read", "View Promotions", "promotions"),
    ("promotions.write", "Manage Promotions", "promotions"),
    ("promotions.approve", "Approve Promotions", "promotions"),
    ("reports.read", "View Reports", "reports"),
    ("reports.export", "Export Reports", "reports"),
    ("performance.write", "Set Performance Targets", "reports"),
    ("audit.read", "View Audit Logs", "audit"),
    ("integrations.read", "View Integrations", "integrations"),
    ("integrations.write", "Run Integrations", "integrations"),
    ("devices.read", "View Devices", "devices"),
    ("devices.manage", "Block/Unblock Devices", "devices"),
    ("sync.read", "View Sync Status", "sync"),
    ("sync.write", "Push Sync Events", "sync"),
    ("admin.users", "Manage Users", "admin"),
    ("admin.roles", "Manage Roles & Settings", "admin"),
    ("mobile.access", "Mobile App Access", "mobile"),
]

ALL_PERMISSION_CODES: frozenset[str] = frozenset(p[0] for p in PERMISSIONS)

# Role -> permission codes (admin gets all). Keep in sync with docs/SRS.md.
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": [p[0] for p in PERMISSIONS],
    # Depot manager: runs the depot, approves operations, no user/role admin.
    "manager": [
        "orders.read", "orders.write", "orders.validate", "orders.assign", "orders.print",
        "orders.status", "orders.approve_exception", "delivery.approve",
        "inventory.read", "inventory.write", "inventory.approve",
        "transport.read", "transport.write", "masters.write",
        "billing.read", "billing.write", "billing.approve",
        "reconciliation.read", "reconciliation.write", "reconciliation.approve",
        "promotions.read", "promotions.write", "promotions.approve",
        "reports.read", "reports.export", "audit.read", "performance.write",
        "integrations.read", "integrations.write",
        "devices.read", "devices.manage", "sync.read", "sync.write",
    ],
    # Order desk / PSO data entry.
    "user": [
        "orders.read", "orders.write", "inventory.read", "billing.read", "reports.read",
    ],
    # Warehouse staff: receive, adjust, transfer, pick/pack.
    "warehouse": [
        "orders.read", "inventory.read", "inventory.write", "reports.read",
    ],
    # Transport desk: print memos, assign loadings, vehicles/drivers/trips/expenses.
    "transport": [
        "orders.read", "orders.assign", "orders.print", "orders.status",
        "inventory.read", "transport.read", "transport.write", "reports.read",
    ],
    "billing": [
        "orders.read", "orders.validate", "orders.approve_exception",
        "billing.read", "billing.write", "billing.approve",
        "reconciliation.read", "reconciliation.write",
        "promotions.read", "reports.read", "reports.export", "audit.read",
    ],
    "finance": [
        "orders.read", "billing.read", "billing.approve",
        "reconciliation.read", "reconciliation.write", "reconciliation.approve",
        "transport.read", "reports.read", "reports.export", "audit.read",
    ],
    # Delivery person: mobile app only. Mobile endpoints restrict data to the
    # caller's own memos, collections and deposits.
    "delivery": [
        "mobile.access",
    ],
}

ASSIGNABLE_ROLES: tuple[str, ...] = tuple(ROLE_PERMISSIONS.keys())


def permissions_for_role(role: str) -> set[str]:
    """Permissions for a role. Missing role means 'user'; an unknown role gets none."""
    role_key = (role or "user").strip().lower()
    return set(ROLE_PERMISSIONS.get(role_key, ()))
