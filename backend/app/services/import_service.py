"""Bulk import of go-live data from Excel (.xlsx) or CSV: validate -> preview -> commit.

One file = one kind of record. Preview checks every row and says what would happen
(create / update) or what is wrong. Commit re-checks the same file and writes it
all-or-nothing: one bad row and nothing is saved.

Kinds: products, customers, routes, route_stops, employees, opening_stock.
Opening stock goes in through StockMovementService.receive (same as an approved receipt),
so batch, depot totals and the stock ledger stay consistent.
Callers own the transaction (this service flushes, never commits).
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth import get_password_hash, normalize_phone
from app.core.business_date import business_today
from app.core.config import get_settings
from app.core.permissions import ASSIGNABLE_ROLES
from app.models import Customer, Depot, Employee, Product, ProductItemStock, ProductItemStockDetail, Route, RouteStop
from app.services import master_code_service
from app.services import opening_balance_service
from app.services.audit_service import AuditService
from app.services.stock_movement_service import StockMovementService

MAX_ROWS = 20000


# --------------------------------------------------------------------------- columns
@dataclass
class Column:
    name: str
    kind: str = "text"  # text, int, decimal, date, bool
    required: bool = False
    example: str = ""
    help: str = ""
    aliases: tuple = ()


@dataclass
class Kind:
    key: str
    label: str
    permission: str
    columns: list
    describe: str
    check: Callable = None  # (db, rows, ctx) -> None ; fills row["errors"], row["action"]
    apply: Callable = None  # (db, rows, user) -> None
    notes: list = field(default_factory=list)


def _norm(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header or "").strip().lower()).strip("_")


def _cell(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _pick_sheet(book, expected: Optional[list]):
    """The first sheet whose header row holds most of the expected columns (so the go-live workbook,
    with its Read me and other sheets, can be uploaded as it is); otherwise the first sheet."""
    if not expected:
        return book.worksheets[0]
    wanted = {_norm(name) for name in expected}
    for sheet in book.worksheets:
        header = next(sheet.iter_rows(max_row=1, values_only=True), ())
        found = {_norm(h) for h in header if h is not None}
        if len(wanted & found) >= max(1, (len(wanted) + 1) // 2):
            return sheet
    return book.worksheets[0]


def read_rows(filename: str, data: bytes, expected: Optional[list] = None) -> list[dict]:
    """Rows as {normalised header: value}; blank rows are skipped. Row numbers match the sheet.
    For a workbook with several sheets, the sheet matching `expected` column names is read."""
    name = (filename or "").lower()
    rows: list[dict] = []
    if name.endswith(".xlsx") or data[:2] == b"PK":
        from openpyxl import load_workbook

        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file is not a readable .xlsx workbook")
        sheet = _pick_sheet(book, expected)
        values = sheet.iter_rows(values_only=True)
        headers = [_norm(h) for h in next(values, [])]
        for number, raw in enumerate(values, start=2):
            row = {h: _cell(v) for h, v in zip(headers, raw) if h}
            if any(v not in (None, "") for v in row.values()):
                row["__row"] = number
                rows.append(row)
            if len(rows) > MAX_ROWS:
                break
        book.close()
    elif name.endswith(".csv") or name.endswith(".txt"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
        reader = csv.reader(io.StringIO(text))
        headers = [_norm(h) for h in next(reader, [])]
        for number, raw in enumerate(reader, start=2):
            row = {h: _cell(v) for h, v in zip(headers, raw) if h}
            if any(v not in (None, "") for v in row.values()):
                row["__row"] = number
                rows.append(row)
            if len(rows) > MAX_ROWS:
                break
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload an .xlsx or .csv file")
    if len(rows) > MAX_ROWS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"At most {MAX_ROWS} rows per file")
    return rows


def _parse(column: Column, raw: Any, errors: list) -> Any:
    if raw is None or raw == "":
        if column.required:
            errors.append(f"{column.name} is required")
        return None
    try:
        if column.kind == "text":
            if isinstance(raw, float) and raw.is_integer():
                raw = int(raw)  # Excel stores codes like 0500737 as numbers
            return str(raw).strip()
        if column.kind == "int":
            value = Decimal(str(raw))
            if value != value.to_integral_value():
                raise ValueError
            return int(value)
        if column.kind == "decimal":
            return Decimal(str(raw).replace(",", "").strip())
        if column.kind == "bool":
            text = str(raw).strip().lower()
            if text in ("1", "yes", "y", "true", "active"):
                return True
            if text in ("0", "no", "n", "false", "inactive"):
                return False
            raise ValueError
        if column.kind == "date":
            if isinstance(raw, datetime):
                return raw.date()
            if isinstance(raw, date):
                return raw
            text = str(raw).strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%m/%d/%Y"):
                try:
                    return datetime.strptime(text, fmt).date()
                except ValueError:
                    continue
            raise ValueError
    except (ValueError, InvalidOperation):
        hint = {"int": "a whole number", "decimal": "a number", "bool": "yes or no", "date": "a date (YYYY-MM-DD or DD/MM/YYYY)"}
        errors.append(f"{column.name}: '{raw}' is not {hint.get(column.kind, 'valid')}")
        return None
    return raw


def parse_rows(kind: Kind, raw_rows: list[dict]) -> list[dict]:
    headers = set().union(*(r.keys() for r in raw_rows)) if raw_rows else set()
    missing = [c.name for c in kind.columns if c.required and c.name not in headers and not any(a in headers for a in c.aliases)]
    if raw_rows and missing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Missing column(s): {', '.join(missing)}")
    rows = []
    for raw in raw_rows:
        errors: list[str] = []
        data = {}
        for column in kind.columns:
            value = raw.get(column.name)
            for alias in column.aliases:
                if value is None:
                    value = raw.get(alias)
            data[column.name] = _parse(column, value, errors)
        rows.append({"row": raw["__row"], "data": data, "errors": errors, "action": None, "ref": {}})
    return rows


def _duplicates(rows: list[dict], key: Callable[[dict], Any], label: str) -> None:
    seen: dict = {}
    for row in rows:
        value = key(row["data"])
        if value in (None, ""):
            continue
        if value in seen:
            row["errors"].append(f"{label} {value} is also on row {seen[value]}")
        else:
            seen[value] = row["row"]


def _non_negative(row: dict, *names: str) -> None:
    for name in names:
        value = row["data"].get(name)
        if value is not None and value < 0:
            row["errors"].append(f"{name} cannot be negative")


def _depots(db: Session) -> dict[str, Depot]:
    return {d.code.strip().upper(): d for d in db.query(Depot).all() if d.code}


# --------------------------------------------------------------------------- products
def _product_lookup(db: Session) -> dict[str, Product]:
    found = {}
    for product in db.query(Product).all():
        for code in (product.old_code, product.code):
            if code:
                found.setdefault(code.strip().upper(), product)
    return found


def _check_products(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(rows, lambda d: (d["product_code"] or "").upper(), "Product code")
    existing = _product_lookup(db)
    for row in rows:
        d = row["data"]
        _non_negative(row, "trade_price")
        product = existing.get((d["product_code"] or "").upper())
        row["action"] = "update" if product else "create"
        row["ref"]["product"] = product


def _apply_products(db: Session, rows: list[dict], user: Employee) -> None:
    from app.routers.products import generate_product_sku

    for row in rows:
        d = row["data"]
        product = row["ref"]["product"]
        if product is None:
            sku = generate_product_sku(db)
            product = Product(sku=sku, code=sku, old_code=d["product_code"], name=d["name"], is_active=True)
            db.add(product)
        product.name = d["name"]
        for column in ("generic_name", "business_unit", "unit_of_measure", "primary_packaging", "category"):
            if d.get(column) is not None:
                setattr(product, column, d[column])
        if d.get("trade_price") is not None:
            product.base_price = d["trade_price"]
        if d.get("cold_chain") is not None:
            product.cold_chain_available = d["cold_chain"]
        if d.get("is_active") is not None:
            product.is_active = d["is_active"]
        db.flush()


# --------------------------------------------------------------------------- customers
def _check_customers(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(rows, lambda d: (d["customer_code"] or "").upper(), "Customer code")
    existing = {c.code.strip().upper(): c for c in db.query(Customer).all() if c.code}
    for row in rows:
        d = row["data"]
        _non_negative(row, "credit_limit", "payment_days")
        customer = existing.get((d["customer_code"] or "").upper()) if d["customer_code"] else None
        row["action"] = "update" if customer else "create"
        row["ref"]["customer"] = customer


def _apply_customers(db: Session, rows: list[dict], user: Employee) -> None:
    for row in rows:
        d = row["data"]
        customer = row["ref"]["customer"]
        if customer is None:
            code = master_code_service.assign_code(db, Customer.code, "CUST", d["customer_code"], "Customer")
            customer = Customer(code=code, name=d["name"], is_active=True, credit_limit=0)
            db.add(customer)
        customer.name = d["name"]
        for column in ("type", "phone", "email", "owner_name", "address", "city", "division", "district", "thana",
                       "credit_limit", "payment_days", "is_active"):
            if d.get(column) is not None:
                setattr(customer, column, d[column])
        if d.get("credit_allowed") is not None:
            customer.credit_status_credit = d["credit_allowed"]
            customer.credit_status_cash = not d["credit_allowed"]
        db.flush()


# --------------------------------------------------------------------------- routes and stops
def _check_routes(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(rows, lambda d: (d["route_code"] or "").upper(), "Route code")
    existing = {r.route_id.strip().upper(): r for r in db.query(Route).all() if r.route_id}
    depots = _depots(db)
    for row in rows:
        d = row["data"]
        depot = depots.get((d["depot_code"] or "").upper())
        if d["depot_code"] and depot is None:
            row["errors"].append(f"Depot {d['depot_code']} not found")
        route = existing.get((d["route_code"] or "").upper())
        row["action"] = "update" if route else "create"
        row["ref"].update(route=route, depot=depot)


def _apply_routes(db: Session, rows: list[dict], user: Employee) -> None:
    for row in rows:
        d = row["data"]
        route = row["ref"]["route"]
        if route is None:
            route = Route(route_id=d["route_code"], name=d["name"], status="Active")
            db.add(route)
        route.name = d["name"]
        route.depot_id = row["ref"]["depot"].id
        for column in ("distance", "avg_time", "status"):
            if d.get(column) is not None:
                setattr(route, column, d[column])
        db.flush()


def _check_route_stops(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(rows, lambda d: ((d["route_code"] or "").upper(), (d["customer_code"] or "").upper()), "Route + customer")
    routes = {r.route_id.strip().upper(): r for r in db.query(Route).all() if r.route_id}
    customers = {c.code.strip().upper(): c for c in db.query(Customer).all() if c.code}
    for row in rows:
        d = row["data"]
        route = routes.get((d["route_code"] or "").upper())
        customer = customers.get((d["customer_code"] or "").upper())
        if d["route_code"] and route is None:
            row["errors"].append(f"Route {d['route_code']} not found (import routes first)")
        if d["customer_code"] and customer is None:
            row["errors"].append(f"Customer {d['customer_code']} not found (import customers first)")
        if d["sequence"] is not None and d["sequence"] < 1:
            row["errors"].append("sequence must be 1 or more")
        for name, low, high in (("latitude", -90, 90), ("longitude", -180, 180)):
            if d.get(name) is not None and not (low <= d[name] <= high):
                row["errors"].append(f"{name} must be between {low} and {high}")
        stop = None
        if route and customer:
            stop = db.query(RouteStop).filter(RouteStop.route_id == route.id, RouteStop.customer_id == customer.id).first()
        row["action"] = "update" if stop else "create"
        row["ref"].update(route=route, customer=customer, stop=stop)


def _apply_route_stops(db: Session, rows: list[dict], user: Employee) -> None:
    touched = set()
    for row in rows:
        d = row["data"]
        route, customer, stop = row["ref"]["route"], row["ref"]["customer"], row["ref"]["stop"]
        if stop is None:
            stop = RouteStop(route_id=route.id, customer_id=customer.id, stop_sequence=d["sequence"])
            db.add(stop)
        stop.stop_sequence = d["sequence"]
        stop.customer_name = customer.name
        stop.address = d.get("address") or customer.address
        stop.city = customer.city
        if d.get("latitude") is not None:
            stop.latitude = d["latitude"]
        if d.get("longitude") is not None:
            stop.longitude = d["longitude"]
        touched.add(route.id)
        db.flush()
    for route in db.query(Route).filter(Route.id.in_(touched or {0})).all():
        route.stops = db.query(func.count(RouteStop.id)).filter(RouteStop.route_id == route.id).scalar()
    db.flush()


# --------------------------------------------------------------------------- employees
def _check_employees(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(rows, lambda d: (d["employee_id"] or "").upper(), "Employee ID")
    _duplicates(rows, lambda d: normalize_phone(d["phone"]) if d["phone"] else None, "Phone")
    _duplicates(rows, lambda d: (d["email"] or "").lower(), "Email")
    depots = _depots(db)
    staff = db.query(Employee).all()
    by_id = {e.employee_id.strip().upper(): e for e in staff if e.employee_id}
    by_phone = {normalize_phone(e.phone): e for e in staff if e.phone}
    by_email = {e.email.lower(): e for e in staff if e.email}
    min_len = get_settings().min_password_length
    for row in rows:
        d = row["data"]
        phone = normalize_phone(d["phone"]) if d["phone"] else None
        employee = by_id.get((d["employee_id"] or "").upper()) if d["employee_id"] else None
        if employee is None and phone:
            employee = by_phone.get(phone)
        role = (d["role"] or "user").strip().lower()
        if role not in ASSIGNABLE_ROLES:
            row["errors"].append(f"role must be one of: {', '.join(ASSIGNABLE_ROLES)}")
        if role == "admin":
            row["errors"].append("admin accounts are created one by one in Users, not by import")
        if role == "delivery" and not phone:
            row["errors"].append("delivery staff need a phone number (they log in with it)")
        if phone and by_phone.get(phone) not in (None, employee):
            row["errors"].append(f"phone {d['phone']} belongs to another user")
        if d["email"] and by_email.get(d["email"].lower()) not in (None, employee):
            row["errors"].append(f"email {d['email']} belongs to another user")
        depot = depots.get((d["depot_code"] or "").upper()) if d["depot_code"] else None
        if d["depot_code"] and depot is None:
            row["errors"].append(f"Depot {d['depot_code']} not found")
        if d["password"] and len(d["password"]) < min_len:
            row["errors"].append(f"password must be at least {min_len} characters")
        if employee is not None and (employee.role or "").lower() == "admin":
            row["errors"].append("this person is an administrator; change them in Users")
        row["action"] = "update" if employee else "create"
        row["ref"].update(employee=employee, depot=depot, role=role, phone=phone)


def _apply_employees(db: Session, rows: list[dict], user: Employee) -> None:
    for row in rows:
        d, ref = row["data"], row["ref"]
        employee = ref["employee"]
        if employee is None:
            code = master_code_service.assign_code(db, Employee.employee_id, "EMP", d["employee_id"], "Employee")
            employee = Employee(employee_id=code, first_name=d["first_name"], is_active=True, is_blocked=False)
            db.add(employee)
        employee.first_name = d["first_name"]
        employee.role = ref["role"]
        if ref["phone"]:
            employee.phone = ref["phone"]
        if ref["depot"] is not None:
            employee.depot_id = ref["depot"].id
        for column in ("last_name", "email", "designation", "department"):
            if d.get(column) is not None:
                setattr(employee, column, d[column])
        if d.get("is_active") is not None:
            employee.is_active = d["is_active"]
        if d.get("password"):
            employee.hashed_password = get_password_hash(d["password"])
        db.flush()


# --------------------------------------------------------------------------- opening stock
def _check_opening_stock(db: Session, rows: list[dict], ctx: dict) -> None:
    _duplicates(
        rows,
        lambda d: ((d["depot_code"] or "").upper(), (d["product_code"] or "").upper(), (d["batch_number"] or "").upper()),
        "Depot + product + batch",
    )
    depots = _depots(db)
    products = _product_lookup(db)
    today = business_today()
    for row in rows:
        d = row["data"]
        depot = depots.get((d["depot_code"] or "").upper())
        product = products.get((d["product_code"] or "").upper())
        if d["depot_code"] and depot is None:
            row["errors"].append(f"Depot {d['depot_code']} not found")
        if d["product_code"] and product is None:
            row["errors"].append(f"Product {d['product_code']} not found (import products first)")
        if d["quantity"] is not None and d["quantity"] <= 0:
            row["errors"].append("quantity must be more than 0")
        if d["batch_number"] and not d["batch_number"].strip().isdigit():
            # Same rule as receipts, orders and adjustments: other batches never show in the pickers.
            row["errors"].append(f"batch_number {d['batch_number']} must be digits only")
        if d["expiry_date"] and d["expiry_date"] <= today:
            row["errors"].append(f"batch expired on {d['expiry_date']}; do not load expired stock")
        if d.get("manufacturing_date") and d["expiry_date"] and d["manufacturing_date"] >= d["expiry_date"]:
            row["errors"].append("manufacturing date must be before expiry date")
        if depot and product:
            # Shared guard with the Opening Stock screens: one opening per depot and product.
            from app.services.opening_stock import pending_or_approved_request_number
            request_number = pending_or_approved_request_number(db, depot.id, product.id)
            if request_number:
                row["errors"].append(f"opening stock for this product is already in request {request_number}")
        if depot and product and d["batch_number"]:
            held = (
                db.query(ProductItemStockDetail.id)
                .join(ProductItemStock, ProductItemStock.id == ProductItemStockDetail.item_code)
                .filter(
                    ProductItemStock.product_id == product.id,
                    ProductItemStock.depot_id == depot.id,
                    func.upper(func.trim(ProductItemStockDetail.batch_no)) == d["batch_number"].strip().upper(),
                    or_(ProductItemStockDetail.quantity > 0, ProductItemStockDetail.available_quantity > 0),
                )
                .first()
            )
            if held:
                row["errors"].append("this batch already has stock in the depot; use a stock adjustment instead")
        row["action"] = "create"
        row["ref"].update(depot=depot, product=product)


def _apply_opening_stock(db: Session, rows: list[dict], user: Employee) -> None:
    for row in rows:
        d, ref = row["data"], row["ref"]
        opening_balance_service.post(
            db, user,
            product_id=ref["product"].id,
            product_code=d["product_code"],
            depot_id=ref["depot"].id,
            batch_number=d["batch_number"],
            quantity=d["quantity"],
            expiry_date=d["expiry_date"],
            manufacturing_date=d.get("manufacturing_date"),
            reference="Data Import",
        )


# --------------------------------------------------------------------------- registry
KINDS: dict[str, Kind] = {
    "products": Kind(
        "products", "Products and prices", "catalog.write",
        [
            Column("product_code", required=True, example="0500737", help="Code used on memos; an existing code updates that product"),
            Column("name", required=True, example="Atorvastatin 10 mg Tablet"),
            Column("generic_name", example="Atorvastatin"),
            Column("business_unit", example="Pharma"),
            Column("category", example="Cardiology"),
            Column("unit_of_measure", example="PCS", aliases=("uom", "unit")),
            Column("primary_packaging", example="Blister"),
            Column("trade_price", "decimal", required=True, example="8.50", help="Price per unit on memos (no VAT)", aliases=("price", "tp")),
            Column("cold_chain", "bool", example="no", help="yes = keep cold"),
            Column("is_active", "bool", example="yes"),
        ],
        "Creates new products or updates existing ones (matched by product code).",
        _check_products, _apply_products,
    ),
    "customers": Kind(
        "customers", "Customers / chemists", "masters.write",
        [
            Column("customer_code", example="0520501", help="Blank = a new code is made; an existing code updates that customer", aliases=("code",)),
            Column("name", required=True, example="M/S Jononi Medical Hall"),
            Column("type", example="Retailer"),
            Column("owner_name", example="Abdul Karim"),
            Column("phone", example="01811111113"),
            Column("email", example=""),
            Column("address", example="113 Nazimuddin Road"),
            Column("city", example="Dhaka"),
            Column("division", example="Dhaka"),
            Column("district", example="Dhaka"),
            Column("thana", example="Lalbagh"),
            Column("credit_limit", "decimal", example="50000", help="0 = no limit check"),
            Column("payment_days", "int", example="15", help="Days to pay after delivery"),
            Column("credit_allowed", "bool", example="yes"),
            Column("is_active", "bool", example="yes"),
        ],
        "Creates new customers or updates existing ones (matched by customer code).",
        _check_customers, _apply_customers,
    ),
    "routes": Kind(
        "routes", "Routes", "masters.write",
        [
            Column("route_code", required=True, example="DHK-N-01"),
            Column("name", required=True, example="Dhaka North Loop"),
            Column("depot_code", required=True, example="DEPOT-0001"),
            Column("distance", example="35 km"),
            Column("avg_time", example="6 h"),
            Column("status", example="Active"),
        ],
        "Creates or updates routes (matched by route code).",
        _check_routes, _apply_routes,
    ),
    "route_stops": Kind(
        "route_stops", "Route stops (customer order on a route)", "masters.write",
        [
            Column("route_code", required=True, example="DHK-N-01"),
            Column("sequence", "int", required=True, example="1", help="Visit order on the route"),
            Column("customer_code", required=True, example="0520501"),
            Column("latitude", "decimal", example="23.7806"),
            Column("longitude", "decimal", example="90.4074"),
            Column("address", example=""),
        ],
        "Sets the visit order of customers on each route (import routes and customers first).",
        _check_route_stops, _apply_route_stops,
    ),
    "employees": Kind(
        "employees", "Users and staff", "admin.users",
        [
            Column("employee_id", example="EMP-0101", help="Blank = a new ID is made; an existing ID (or phone) updates that person"),
            Column("first_name", required=True, example="Rahim"),
            Column("last_name", example="Uddin"),
            Column("phone", example="01712345678", help="Delivery staff log in with this"),
            Column("email", example=""),
            Column("role", required=True, example="delivery", help="user, manager, billing, finance, transport, warehouse, delivery ..."),
            Column("depot_code", example="DEPOT-0001"),
            Column("designation", example="Delivery Assistant"),
            Column("department", example="Distribution"),
            Column("password", example="", help="First password (new users); leave blank to set it later in Users"),
            Column("is_active", "bool", example="yes"),
        ],
        "Creates or updates staff accounts. Administrators are not imported.",
        _check_employees, _apply_employees,
    ),
    "opening_stock": Kind(
        "opening_stock", "Opening stock by depot and batch", "inventory.approve",
        [
            Column("depot_code", required=True, example="DEPOT-0001"),
            Column("product_code", required=True, example="0500737"),
            Column("batch_number", required=True, example="24019", help="Digits only", aliases=("batch",)),
            Column("expiry_date", "date", required=True, example="2027-06-30"),
            Column("manufacturing_date", "date", example="2025-06-30"),
            Column("quantity", "decimal", required=True, example="1200"),
        ],
        "Loads the stock each depot holds on day one. A batch that already has stock is refused.",
        _check_opening_stock, _apply_opening_stock,
    ),
}


def get_kind(key: str) -> Kind:
    kind = KINDS.get((key or "").strip().lower())
    if kind is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown import type")
    return kind


def template_csv(kind: Kind) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([c.name for c in kind.columns])
    writer.writerow([c.example for c in kind.columns])
    return out.getvalue()


def describe(kind: Kind) -> dict:
    return {
        "key": kind.key,
        "label": kind.label,
        "description": kind.describe,
        "permission": kind.permission,
        "columns": [
            {"name": c.name, "type": c.kind, "required": c.required, "example": c.example, "help": c.help}
            for c in kind.columns
        ],
    }


def validate(db: Session, kind: Kind, raw_rows: list[dict]) -> list[dict]:
    rows = parse_rows(kind, raw_rows)
    kind.check(db, rows, {})
    return rows


def _json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def preview(rows: list[dict]) -> dict:
    bad = [r for r in rows if r["errors"]]
    return {
        "total": len(rows),
        "valid": len(rows) - len(bad),
        "invalid": len(bad),
        "creates": sum(1 for r in rows if not r["errors"] and r["action"] == "create"),
        "updates": sum(1 for r in rows if not r["errors"] and r["action"] == "update"),
        "rows": [
            {
                "row": r["row"],
                "action": r["action"],
                "errors": r["errors"],
                "data": {k: _json(v) for k, v in r["data"].items() if k != "password"},
            }
            for r in rows
        ],
    }


def commit(db: Session, kind: Kind, rows: list[dict], user: Employee, filename: str) -> dict:
    bad = [r for r in rows if r["errors"]]
    if bad:
        first = "; ".join(f"row {r['row']}: {', '.join(r['errors'])}" for r in bad[:5])
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{len(bad)} row(s) have errors; nothing was saved. {first}",
        )
    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file has no rows")
    kind.apply(db, rows, user)
    summary = {
        "type": kind.key,
        "file": filename,
        "rows": len(rows),
        "created": sum(1 for r in rows if r["action"] == "create"),
        "updated": sum(1 for r in rows if r["action"] == "update"),
    }
    AuditService.log_action(db, entity_type="import", entity_id=kind.key, action="IMPORT", user=user, new_value=summary)
    db.flush()
    return summary
