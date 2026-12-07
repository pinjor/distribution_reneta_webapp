from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from contextlib import asynccontextmanager
import logging
import uuid
import redis.asyncio as redis
from sqlalchemy.exc import IntegrityError

from app.database import engine, Base
from app.core.deps import enforce_route_policy, require_auth
from app.core.config import get_settings
from app.core.audit_middleware import AuditWriteMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("dms")

# Import platform models so create_all registers them
import app.models_platform  # noqa: F401

from app.routers import (
    auth, companies, depots, employees, customers, vendors,
    products, materials, shipping_points, route_shipping_points, uoms, primary_packagings, price_setups, chemist_shops, doctors,
    role_masters, orders, product_receipts, order_deliveries,
    vehicles, drivers, routes, picking_orders,
    stock_receipt, stock_issuance, vehicle_loading,
    stock_adjustment, stock_maintenance, product_item_stock,
    dashboard, invoices, depot_transfers, billing, mobile, transport,
    audit_logs, validation, status as status_router, promotions, reconciliation,
    integrations, devices, sync, refunds, reports, delivery_returns, stock_out, receivables, files, imports,
    performance, tracking,
)

# Every business route: authenticated user + central RBAC policy (app/core/route_policies.py)
PROTECTED = [Depends(require_auth), Depends(enforce_route_policy)]

redis_client = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    settings = get_settings()
    settings.validate_production()
    try:
        redis_client = redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
    except Exception:
        logger.warning("Redis client could not be created; continuing without cache")
        redis_client = None
    # The schema is owned by Alembic (alembic/versions; the container runs "alembic upgrade head"
    # before starting). Only throwaway SQLite databases (tests, quick local runs) are created here.
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
    # Seed permissions and validation rules
    from app.database import SessionLocal
    from app.core.permissions import PERMISSIONS
    from app.models_platform import Permission
    from app.services.order_validation_service import OrderValidationService
    db = SessionLocal()
    try:
        for code, name, module in PERMISSIONS:
            if not db.query(Permission).filter(Permission.code == code).first():
                db.add(Permission(code=code, name=name, module=module))
        OrderValidationService.ensure_default_rules(db)
        db.commit()
    except IntegrityError:
        # Several API workers start together in production; another worker seeded the same rows.
        db.rollback()
        logger.info("Permissions and rules already seeded by another worker")
    finally:
        db.close()
    yield
    if redis_client:
        await redis_client.aclose()

app = FastAPI(
    title="Swift Distribution Hub API",
    description="API for Warehouse Distribution System",
    version="2.0.0",
    lifespan=lifespan,
    # The API reference pages are for development only.
    docs_url=None if get_settings().is_production else "/docs",
    redoc_url=None if get_settings().is_production else "/redoc",
    openapi_url=None if get_settings().is_production else "/openapi.json",
)

_settings = get_settings()
_ALLOWED_ORIGINS = set(_settings.cors_origins)

app.add_middleware(AuditWriteMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
    max_age=3600,
)


def _cors_headers(request: Request) -> dict:
    """CORS headers for error responses: only for configured origins, never reflected blindly."""
    origin = request.headers.get("origin")
    if origin and origin in _ALLOWED_ORIGINS:
        return {"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true", "Vary": "Origin"}
    return {}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    error_id = uuid.uuid4().hex[:12]
    logger.exception("Unhandled error %s on %s %s", error_id, request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": f"An unexpected error occurred. Reference: {error_id}", "error_id": error_id},
        headers=_cors_headers(request),
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    headers = dict(getattr(exc, "headers", None) or {})
    headers.update(_cors_headers(request))
    if exc.status_code >= 500:
        # Many legacy handlers raise HTTPException(500, detail=str(e)); never send internals to the client.
        error_id = uuid.uuid4().hex[:12]
        logger.error("HTTP %s error %s on %s %s: %s", exc.status_code, error_id, request.method, request.url.path, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": f"An unexpected error occurred. Reference: {error_id}", "error_id": error_id},
            headers=headers,
        )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Do not echo the request body back (it can contain passwords).
    errors = [
        {k: v for k, v in err.items() if k in ("loc", "msg", "type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": errors},
        headers=_cors_headers(request),
    )

# Public routes
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])

# Protected business routes
app.include_router(companies.router, prefix="/api/companies", tags=["Companies"], dependencies=PROTECTED)
app.include_router(depots.router, prefix="/api/depots", tags=["Depots"], dependencies=PROTECTED)
app.include_router(employees.router, prefix="/api/employees", tags=["Employees"], dependencies=PROTECTED)
app.include_router(customers.router, prefix="/api/customers", tags=["Customers"], dependencies=PROTECTED)
app.include_router(vendors.router, prefix="/api/vendors", tags=["Vendors"], dependencies=PROTECTED)
app.include_router(chemist_shops.router, prefix="/api/chemist-shops", tags=["Chemist Shops"], dependencies=PROTECTED)
app.include_router(doctors.router, prefix="/api/doctors", tags=["Doctors"], dependencies=PROTECTED)
app.include_router(products.router, prefix="/api/products", tags=["Products"], dependencies=PROTECTED)
app.include_router(materials.router, prefix="/api/materials", tags=["Materials"], dependencies=PROTECTED)
app.include_router(shipping_points.router, prefix="/api/shipping-points", tags=["Shipping Points"], dependencies=PROTECTED)
app.include_router(route_shipping_points.router, prefix="/api/route-shipping-points", tags=["Route Shipping Points"], dependencies=PROTECTED)
app.include_router(uoms.router, prefix="/api/uoms", tags=["UOMs"], dependencies=PROTECTED)
app.include_router(primary_packagings.router, prefix="/api/primary-packagings", tags=["Primary Packagings"], dependencies=PROTECTED)
app.include_router(price_setups.router, prefix="/api/price-setups", tags=["Price Setups"], dependencies=PROTECTED)
app.include_router(role_masters.router, prefix="/api/role-masters", tags=["Role Masters"], dependencies=PROTECTED)
app.include_router(orders.router, prefix="/api/orders", tags=["Orders"], dependencies=PROTECTED)
app.include_router(validation.router, prefix="/api/orders", tags=["Order Validation"], dependencies=PROTECTED)
app.include_router(status_router.router, prefix="/api/orders", tags=["Order Status"], dependencies=PROTECTED)
app.include_router(product_receipts.router, prefix="/api/product-receipts", tags=["Product Receipts"], dependencies=PROTECTED)
app.include_router(delivery_returns.router, prefix="/api/delivery-returns", tags=["Delivery Returns"], dependencies=PROTECTED)
app.include_router(stock_out.router, prefix="/api/stock-out", tags=["Sample/Gift and Export"], dependencies=PROTECTED)
app.include_router(order_deliveries.router, prefix="/api/order-deliveries", tags=["Order Deliveries"], dependencies=PROTECTED)
app.include_router(picking_orders.router, prefix="/api/picking-orders", tags=["Picking Orders"], dependencies=PROTECTED)
app.include_router(vehicles.router, prefix="/api/vehicles", tags=["Vehicles"], dependencies=PROTECTED)
app.include_router(drivers.router, prefix="/api/drivers", tags=["Drivers"], dependencies=PROTECTED)
app.include_router(routes.router, prefix="/api/routes", tags=["Routes"], dependencies=PROTECTED)
app.include_router(stock_receipt.router, prefix="/api/stock/receipts", tags=["Stock Receipts"], dependencies=PROTECTED)
app.include_router(stock_issuance.router, prefix="/api/stock/issuances", tags=["Stock Issuances"], dependencies=PROTECTED)
app.include_router(vehicle_loading.router, prefix="/api/vehicle/loadings", tags=["Vehicle Loadings"], dependencies=PROTECTED)
app.include_router(stock_adjustment.router, prefix="/api/stock/adjustments", tags=["Stock Adjustments"], dependencies=PROTECTED)
app.include_router(stock_maintenance.router, prefix="/api/stock/maintenance", tags=["Stock Maintenance"], dependencies=PROTECTED)
app.include_router(product_item_stock.router, prefix="/api/product-item-stock", tags=["Product Item Stock"], dependencies=PROTECTED)
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"], dependencies=PROTECTED)
app.include_router(invoices.router, prefix="/api/invoices", tags=["Invoices"], dependencies=PROTECTED)
app.include_router(depot_transfers.router, prefix="/api", tags=["Depot Transfers"], dependencies=PROTECTED)
app.include_router(billing.router, prefix="/api/billing", tags=["Billing"], dependencies=PROTECTED)
app.include_router(receivables.router, prefix="/api/receivables", tags=["Receivables"], dependencies=PROTECTED)
app.include_router(performance.router, prefix="/api/performance", tags=["Performance Targets"], dependencies=PROTECTED)
app.include_router(tracking.router, prefix="/api/tracking", tags=["Delivery Tracking"], dependencies=PROTECTED)
app.include_router(files.router, prefix="/api/files", tags=["Files"], dependencies=PROTECTED)
app.include_router(imports.router, prefix="/api/imports", tags=["Data Import"], dependencies=PROTECTED)
app.include_router(mobile.router, prefix="/api/mobile", tags=["Mobile App"], dependencies=PROTECTED)
app.include_router(transport.router, prefix="/api/transport", tags=["Transport Management"], dependencies=PROTECTED)
app.include_router(audit_logs.router, prefix="/api/audit-logs", tags=["Audit Logs"], dependencies=PROTECTED)
app.include_router(promotions.router, prefix="/api/promotions", tags=["Promotions"], dependencies=PROTECTED)
app.include_router(reconciliation.router, prefix="/api/reconciliation", tags=["Reconciliation"], dependencies=PROTECTED)
app.include_router(integrations.router, prefix="/api/integrations", tags=["Integrations"], dependencies=PROTECTED)
app.include_router(devices.router, prefix="/api/devices", tags=["Devices"], dependencies=PROTECTED)
app.include_router(sync.router, prefix="/api/sync", tags=["Sync"], dependencies=PROTECTED)
app.include_router(refunds.router, prefix="/api/refunds", tags=["Refunds"], dependencies=PROTECTED)
app.include_router(reports.router, prefix="/api/reports", tags=["Reports"], dependencies=PROTECTED)

@app.get("/")
async def root():
    return {"message": "Swift Distribution Hub API", "status": "running", "version": "2.0.0"}

def _health_payload() -> tuple[int, dict]:
    """Check the database (required) and Redis (optional cache)."""
    from sqlalchemy import text
    from app.database import SessionLocal

    checks = {"database": "ok", "redis": "ok"}
    try:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
        finally:
            db.close()
    except Exception:
        logger.exception("Health check: database unavailable")
        checks["database"] = "unavailable"
    try:
        import redis as redis_sync
        redis_sync.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=1).ping()
    except Exception:
        checks["redis"] = "unavailable"
    healthy = checks["database"] == "ok"
    return (200 if healthy else 503), {"status": "healthy" if healthy else "unhealthy", "checks": checks}


@app.get("/health")
@app.get("/api/health")
def health_check():
    code, body = _health_payload()
    return JSONResponse(status_code=code, content=body)
