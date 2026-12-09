"""Phase 5: delivery app API, receivables + credit notes, Excel/CSV import, uploads. SQLite session."""
import io
from datetime import date, timedelta
from decimal import Decimal

from app.auth import get_password_hash
from app.core.business_date import business_today
from app.core.config import get_settings
from app.models import (
    CollectionTransaction,
    Customer,
    CustomerCreditNote,
    Depot,
    Employee,
    Order,
    Product,
    ProductItemStockDetail,
    ProductReceipt,
    ReceiptSourceEnum,
    StockLedger,
)
from app.services import receivable_service, stock_consistency_service
from app.services.status_service import Collection, Delivery, collection_code, delivery_code
from tests.test_delivery_approval import _ready_order

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _delivery_user(db, phone="01700000001"):
    user = Employee(
        employee_id="DA001", first_name="Delivery", last_name="Person", phone=phone,
        hashed_password=get_password_hash("delivery-pass-1"), role="delivery", is_active=True, is_blocked=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _login(client, phone="01700000001", password="delivery-pass-1"):
    resp = client.post("/api/auth/login", json={"phone": phone, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _my_order(db, user, **kwargs):
    parts = _ready_order(db, **kwargs)
    order = parts[5]
    order.assigned_to = user.id
    order.delivery_status = Delivery.ASSIGNED
    order.customer_code = "C1"
    order.loading_date = business_today()
    db.commit()
    return parts


# --------------------------------------------------------------------------- delivery app
def test_app_flow_partial_on_credit_then_depot_approval(client, db_session, auth_headers):
    da = _delivery_user(db_session)
    _depot, _product, _header, _detail, _ledger, order, item, _alloc = _my_order(db_session, da, qty="10")
    headers = _login(client)

    memos = client.get("/api/mobile/me/memos", headers=headers)
    assert memos.status_code == 200, memos.text
    [memo] = memos.json()["data"]
    assert memo["id"] == order.id and memo["total_amount"] == 100.0 and memo["items"][0]["total_quantity"] == 10.0

    assert client.post("/api/mobile/me/memos/accept", headers=headers, json={"order_ids": [order.id]}).json()["accepted"] == [order.id]
    checked = client.post(f"/api/mobile/me/memos/{order.id}/check-in", headers=headers, json={"latitude": 22.8, "longitude": 89.5})
    assert checked.status_code == 200, checked.text
    assert checked.json()["delivery_status"] == Delivery.DELIVERY_IN_PROGRESS

    due = (business_today() + timedelta(days=7)).isoformat()
    line = [{"order_item_id": item.id, "delivered_quantity": 7}]
    # Cash cannot exceed the value of what was handed over (7 x 10 = 70).
    too_much = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={
        "outcome": "PARTIAL", "reason": "short", "items": line, "collected_amount": 80})
    assert too_much.status_code == 400
    no_date = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={
        "outcome": "PARTIAL", "reason": "short", "items": line, "collected_amount": 50, "payment_mode": "credit"})
    assert no_date.status_code == 400
    report = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={
        "outcome": "PARTIAL", "reason": "short", "items": line, "collected_amount": 50,
        "payment_mode": "credit", "credit_due_date": due})
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["delivery_status"] == Delivery.PARTIALLY_DELIVERED
    assert body["delivered_amount"] == 70.0 and body["balance_due"] == 20.0
    # Nothing posted yet: stock still reserved, no money recorded.
    assert db_session.query(CollectionTransaction).count() == 0
    assert client.get("/api/mobile/me/wallet", headers=headers).json()["awaiting_approval_amount"] == 50.0

    # The depot sees the report and approves from it.
    listed = client.get("/api/orders/assigned", headers=auth_headers).json()
    row = next(r for r in listed if r["id"] == order.id)
    assert row["field_outcome"] == "PARTIAL" and row["items"][0]["reported_delivered_quantity"] == 7.0
    approved = client.post("/api/orders/assigned/approve-delivery", headers=auth_headers, json={
        "loading_number": "LD-1", "memos": [{"memo_number": "10000001", "items": line}]})
    assert approved.status_code == 200, approved.text

    db_session.expire_all()
    order = db_session.get(Order, order.id)
    assert collection_code(order) == Collection.CREDIT
    assert Decimal(str(order.collected_amount)) == Decimal("50.00")
    assert order.credit_due_date.isoformat() == due
    tx = db_session.query(CollectionTransaction).one()
    assert tx.collection_person_id == da.id and Decimal(str(tx.collected_amount)) == Decimal("50.00")
    assert stock_consistency_service.check(db_session)["ok"]

    # The credit shows in receivables and is cleared by a later collection from the app.
    owed = client.get("/api/receivables/customers", headers=auth_headers).json()["data"]
    assert owed[0]["customer_code"] == "C1" and owed[0]["credit_amount"] == 20.0
    over = client.post(f"/api/mobile/me/memos/{order.id}/collect", headers=headers, json={"amount": 25})
    assert over.status_code == 400
    zero = client.post(f"/api/mobile/me/memos/{order.id}/collect", headers=headers, json={"amount": 0})
    assert zero.status_code == 400
    later = (business_today() + timedelta(days=9)).isoformat()
    moved = client.post(f"/api/mobile/me/memos/{order.id}/collect", headers=headers,
                        json={"amount": 5, "credit_due_date": later})
    assert moved.status_code == 200, moved.text
    assert moved.json()["collection_status"] == Collection.CREDIT and moved.json()["credit_due_date"] == later
    assert moved.json()["balance_due"] == 15.0
    paid = client.post(f"/api/mobile/me/memos/{order.id}/collect", headers=headers, json={"amount": 15})
    assert paid.status_code == 200, paid.text
    assert paid.json()["collection_status"] == Collection.COLLECTED and paid.json()["balance_due"] == 0.0

    wallet = client.get("/api/mobile/me/wallet", headers=headers).json()
    assert wallet["undeposited_amount"] == 70.0 and wallet["awaiting_approval_amount"] == 0.0
    deposit = client.post("/api/mobile/me/deposits", headers=headers, json={
        "method": "Rocket", "amount": 60, "transaction_number": "RK-1"})
    assert deposit.status_code == 201, deposit.text
    assert deposit.json()["remaining_amount"] == 10.0 and deposit.json()["method"] == "Rocket"
    assert client.get("/api/mobile/me/wallet", headers=headers).json()["to_hand_in_at_depot"] == 10.0

    returns = client.get("/api/mobile/me/returns", headers=headers).json()["data"]
    assert [(r["status"], r["return_quantity"]) for r in returns] == [("WAITING_CHECK", 3.0)]
    assert returns[0]["return_value"] == 30.0
    activity = client.get("/api/mobile/me/activity", headers=headers).json()["data"]
    assert activity and all(a["order_id"] == order.id for a in activity)
    assert activity[0]["current_delivery_status"] == Delivery.PARTIALLY_DELIVERED
    assert activity[0]["balance_due"] == 0.0 and activity[0]["collected_amount"] == 70.0


def test_app_token_refresh_works_without_email(client, db_session):
    _delivery_user(db_session)  # delivery staff sign in by phone and may have no email
    headers = _login(client)
    refreshed = client.post("/api/auth/refresh", headers=headers)
    assert refreshed.status_code == 200, refreshed.text
    again = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    assert client.get("/api/mobile/me", headers=again).json()["phone"] == "01700000001"


def test_app_only_sees_own_memos_and_cannot_use_web_lists(client, db_session, auth_headers):
    _delivery_user(db_session)
    other = _ready_order(db_session)[5]  # assigned to someone else
    headers = _login(client)
    assert client.get("/api/mobile/me/memos", headers=headers).json()["data"] == []
    assert client.get(f"/api/mobile/me/memos/{other.id}", headers=headers).status_code == 404
    assert client.post(f"/api/mobile/me/memos/{other.id}/check-in", headers=headers, json={}).status_code == 404
    assert client.get("/api/orders", headers=headers).status_code == 403
    assert client.get("/api/receivables/customers", headers=headers).status_code == 403


def test_reported_cash_above_approved_value_is_capped_with_warning(client, db_session, auth_headers):
    da = _delivery_user(db_session)
    order, item = _my_order(db_session, da, qty="10")[5:7]
    headers = _login(client)
    full = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={"outcome": "FULL", "collected_amount": 100})
    assert full.status_code == 200, full.text
    # The depot finds only 8 were handed over.
    approved = client.post("/api/orders/assigned/approve-delivery", headers=auth_headers, json={
        "loading_number": "LD-1", "memos": [{"memo_number": "10000001", "items": [{"order_item_id": item.id, "delivered_quantity": 8}]}]})
    assert approved.status_code == 200, approved.text
    assert "100.00 collected in the app" in approved.json()["message"]
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    assert Decimal(str(order.collected_amount)) == Decimal("80.00")
    assert collection_code(order) == Collection.COLLECTED


def test_app_collections_paid_in_full_or_on_credit_reach_collection_approval(client, db_session, auth_headers):
    """Cash taken in full at the door, and part cash + credit, both wait for the depot's collection approval."""
    from app.services.order_lifecycle_service import _completion_flags

    da = _delivery_user(db_session)
    order, item = _my_order(db_session, da, qty="10")[5:7]
    headers = _login(client)
    full = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers,
                       json={"outcome": "FULL", "collected_amount": 100})
    assert full.status_code == 200, full.text
    approved = client.post("/api/orders/assigned/approve-delivery", headers=auth_headers, json={
        "loading_number": "LD-1", "memos": [{"memo_number": "10000001", "items": [{"order_item_id": item.id, "delivered_quantity": 10}]}]})
    assert approved.status_code == 200, approved.text

    waiting = client.get("/api/orders/collection-approval", headers=auth_headers)
    assert waiting.status_code == 200, waiting.text
    assert [(r["id"], r["collection_status"]) for r in waiting.json()] == [(order.id, "Fully Collected")]
    ok = client.post("/api/orders/collection-approval/approve-loading/LD-1", headers=auth_headers)
    assert ok.status_code == 200, ok.text
    assert client.get("/api/orders/collection-approval", headers=auth_headers).json() == []
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    assert order.collection_approved is True
    assert _completion_flags(order, db_session)["collection"] is True


def test_app_credit_collection_reaches_collection_approval(client, db_session, auth_headers):
    da = _delivery_user(db_session)
    order, item = _my_order(db_session, da, qty="10")[5:7]
    headers = _login(client)
    due = (business_today() + timedelta(days=7)).isoformat()
    report = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={
        "outcome": "FULL", "collected_amount": 40, "payment_mode": "credit", "credit_due_date": due})
    assert report.status_code == 200, report.text
    approved = client.post("/api/orders/assigned/approve-delivery", headers=auth_headers, json={
        "loading_number": "LD-1", "memos": [{"memo_number": "10000001", "items": [{"order_item_id": item.id, "delivered_quantity": 10}]}]})
    assert approved.status_code == 200, approved.text

    waiting = client.get("/api/orders/collection-approval", headers=auth_headers).json()
    assert [(r["id"], r["collection_status"]) for r in waiting] == [(order.id, "Credit")]
    ok = client.post("/api/orders/collection-approval/approve-loading/LD-1", headers=auth_headers)
    assert ok.status_code == 200, ok.text
    db_session.expire_all()
    assert db_session.get(Order, order.id).collection_approved is True


def test_postponed_report_is_cleared_when_memo_leaves_the_loading(client, db_session, auth_headers):
    da = _delivery_user(db_session)
    order = _my_order(db_session, da, qty="10")[5]
    headers = _login(client)
    assert client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers,
                       json={"outcome": "POSTPONED", "collected_amount": 5, "reason": "closed"}).status_code == 400
    ok = client.post(f"/api/mobile/me/memos/{order.id}/delivery", headers=headers, json={"outcome": "POSTPONED", "reason": "Shop closed"})
    assert ok.status_code == 200, ok.text
    approved = client.post("/api/orders/assigned/approve-delivery", headers=auth_headers, json={
        "loading_number": "LD-1", "memos": [{"memo_number": "10000001", "delivered_quantity": 0, "returned_quantity": 10}]})
    assert approved.status_code == 200, approved.text
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    assert delivery_code(order) == Delivery.POSTPONED and order.loading_number is None
    assert order.field_outcome is None and order.items[0].reported_delivered_quantity is None


def test_chemist_create_and_edit_from_app(client, db_session):
    _delivery_user(db_session)
    headers = _login(client)
    made = client.post("/api/mobile/chemists", headers=headers, json={
        "name": "New Pharmacy", "phone": "01911111111", "division": "Dhaka", "district": "Dhaka", "thana": "Mirpur"})
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["code"].startswith("CUST-") and body["credit_allowed"] is False and body["owner_name"] is None
    bad_photo = client.put(f"/api/mobile/chemists/{body['id']}", headers=headers, json={"name": "X", "image_url": "http://evil/x.png"})
    assert bad_photo.status_code == 400
    edited = client.put(f"/api/mobile/chemists/{body['id']}", headers=headers, json={"name": "New Pharmacy Ltd", "owner_name": "Karim"})
    assert edited.status_code == 200 and edited.json()["owner_name"] == "Karim"
    renamed = client.put(f"/api/mobile/chemists/{body['id']}", headers=headers, json={"name": "X", "code": "OTHER-1"})
    assert renamed.status_code == 400
    legacy = client.post("/api/mobile/chemists", headers=headers, json={"name": "Old Shop", "code": "0500726"})
    assert legacy.status_code == 201 and legacy.json()["code"] == "0500726"
    again = client.post("/api/mobile/chemists", headers=headers, json={"name": "Old Shop 2", "code": "0500726"})
    assert again.status_code == 409
    off = client.post(f"/api/mobile/chemists/{body['id']}/active", headers=headers, json={"active": False})
    assert off.status_code == 200 and off.json()["is_active"] is False
    listed = client.get("/api/mobile/chemists", headers=headers).json()["data"]
    assert all(c["id"] != body["id"] for c in listed)
    listed = client.get("/api/mobile/chemists?include_inactive=true", headers=headers).json()["data"]
    assert any(c["id"] == body["id"] and not c["is_active"] for c in listed)


def test_upload_checks_content(client, db_session, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    fake = client.post("/api/files/profile", headers=auth_headers, files={"file": ("x.png", b"not an image", "image/png")})
    assert fake.status_code == 400
    pdf_as_photo = client.post("/api/files/chemist", headers=auth_headers, files={"file": ("x.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert pdf_as_photo.status_code == 400
    ok = client.post("/api/files/deposit", headers=auth_headers, files={"file": ("slip.jpg", PNG, "image/jpeg")})
    assert ok.status_code == 200, ok.text
    url = ok.json()["url"]
    assert url.startswith("/api/files/deposit/") and url.endswith(".png")
    assert client.get(url, headers=auth_headers).content == PNG
    assert client.get(url).status_code == 401
    assert client.get("/api/files/deposit/..%2F..%2Fetc%2Fpasswd", headers=auth_headers).status_code == 404


# --------------------------------------------------------------------------- credit notes
def test_customer_return_creates_credit_note_for_paid_goods_only(db_session, admin_user):
    _depot, product, _h, _d, _l, order, item, _a = _ready_order(db_session, qty="10")
    order.customer_code = "C1"
    item.quantity = Decimal("8")  # 8 paid + 2 free at 10 each
    item.free_goods = Decimal("2")
    item.delivered_quantity = Decimal("10")
    db_session.commit()
    # Real receipt rows: Postgres checks the credit note foreign key.
    receipt = ProductReceipt(receipt_number="RCV-1", source_type=ReceiptSourceEnum.RETURN)
    receipt2 = ProductReceipt(receipt_number="RCV-2", source_type=ReceiptSourceEnum.RETURN)
    db_session.add_all([receipt, receipt2])
    db_session.flush()

    # 3 back: the 2 free goods first, then 1 paid unit -> credit 10.
    note = receivable_service.create_return_credit_note(
        db_session, receipt=receipt, order=order, postings=[(product.id, 1, "B", Decimal("3"), None)],
        returned_before={}, user=admin_user,
    )
    assert note.amount == Decimal("10.00") and note.status == "OPEN"
    note2 = receivable_service.create_return_credit_note(
        db_session, receipt=receipt2, order=order, postings=[(product.id, 1, "B", Decimal("2"), None)],
        returned_before={(product.id, "B"): Decimal("3")}, user=admin_user,
    )
    assert note2.amount == Decimal("20.00")
    assert receivable_service.credit_note_balances(db_session, ["C1"]) == {"C1": Decimal("30.00")}


def test_credit_note_adjust_needs_note_and_happens_once(client, db_session, auth_headers):
    note = CustomerCreditNote(credit_note_number="CN-1", credit_note_date=date(2026, 12, 7), customer_code="C9", amount=Decimal("15"), status="OPEN")
    db_session.add(note)
    db_session.commit()
    assert client.post(f"/api/receivables/credit-notes/{note.id}/adjust", headers=auth_headers, json={"note": " "}).status_code == 400
    ok = client.post(f"/api/receivables/credit-notes/{note.id}/adjust", headers=auth_headers, json={"note": "Refunded in cash"})
    assert ok.status_code == 200 and ok.json()["status"] == "ADJUSTED"
    assert client.post(f"/api/receivables/credit-notes/{note.id}/adjust", headers=auth_headers, json={"note": "again"}).status_code == 400


# --------------------------------------------------------------------------- import
def _xlsx(rows):
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_import_products_from_xlsx_and_all_or_nothing(client, db_session, auth_headers):
    good = _xlsx([["Product Code", "Name", "Trade Price", "Cold Chain"], [500737, "Atorva 10", 8.5, "yes"], ["X-2", "Napa", 1.2, "no"]])
    preview = client.post("/api/imports/products/preview", headers=auth_headers,
                          files={"file": ("p.xlsx", good, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert preview.status_code == 200, preview.text
    assert preview.json()["creates"] == 2 and db_session.query(Product).count() == 0
    done = client.post("/api/imports/products/commit", headers=auth_headers, files={"file": ("p.xlsx", good, "application/octet-stream")})
    assert done.status_code == 200, done.text
    product = db_session.query(Product).filter(Product.old_code == "500737").one()
    assert product.base_price == Decimal("8.50") and product.cold_chain_available is True and product.code.startswith("PRD-")

    bad = b"product_code,name,trade_price\nY-1,Fine,3\nY-2,,oops\n"
    refused = client.post("/api/imports/products/commit", headers=auth_headers, files={"file": ("p.csv", bad, "text/csv")})
    assert refused.status_code == 400 and "nothing was saved" in refused.json()["detail"]
    assert db_session.query(Product).filter(Product.old_code == "Y-1").count() == 0


def test_import_opening_stock_posts_through_the_ledger(client, db_session, auth_headers):
    depot = Depot(name="Dhaka", code="D1")
    product = Product(name="Napa", code="PRD-0001", sku="PRD-0001", old_code="N1", is_active=True)
    db_session.add_all([depot, product])
    db_session.commit()
    expiry = (business_today() + timedelta(days=400)).isoformat()
    csv_data = f"depot_code,product_code,batch_number,expiry_date,quantity\nD1,N1,24001,{expiry},250\n".encode()
    done = client.post("/api/imports/opening_stock/commit", headers=auth_headers, files={"file": ("s.csv", csv_data, "text/csv")})
    assert done.status_code == 200, done.text
    detail = db_session.query(ProductItemStockDetail).one()
    assert detail.available_quantity == Decimal("250") and detail.source_type == "OPENING"
    assert db_session.query(StockLedger).one().quantity == Decimal("250")
    assert stock_consistency_service.check(db_session)["ok"]
    again = client.post("/api/imports/opening_stock/preview", headers=auth_headers, files={"file": ("s.csv", csv_data, "text/csv")})
    assert "already has stock" in again.json()["rows"][0]["errors"][0]
    expired = b"depot_code,product_code,batch_number,expiry_date,quantity\nD1,N1,24002,2020-01-01,5\n"
    assert client.post("/api/imports/opening_stock/preview", headers=auth_headers,
                       files={"file": ("s.csv", expired, "text/csv")}).json()["invalid"] == 1
    # Batch numbers are digits only everywhere (receipts, orders, adjustments, pickers).
    lettered = f"depot_code,product_code,batch_number,expiry_date,quantity\nD1,N1,B24003,{expiry},5\n".encode()
    errors = client.post("/api/imports/opening_stock/preview", headers=auth_headers,
                         files={"file": ("s.csv", lettered, "text/csv")}).json()["rows"][0]["errors"]
    assert any("digits only" in e for e in errors)


def test_import_employees_refuses_admins_and_needs_permission(client, db_session, auth_headers, user_auth_headers):
    db_session.add(Depot(name="Dhaka", code="D1"))
    db_session.commit()
    staff = b"first_name,phone,role,depot_code,password\nRahim,01711000000,delivery,D1,first-pass-1\nBoss,01711000001,admin,D1,\n"
    preview = client.post("/api/imports/employees/preview", headers=auth_headers, files={"file": ("e.csv", staff, "text/csv")}).json()
    assert preview["valid"] == 1 and "admin accounts" in preview["rows"][1]["errors"][0]
    assert "password" not in preview["rows"][0]["data"]
    ok = client.post("/api/imports/employees/commit", headers=auth_headers,
                     files={"file": ("e.csv", staff.split(b"\nBoss")[0] + b"\n", "text/csv")})
    assert ok.status_code == 200, ok.text
    assert _login(client, phone="01711000000", password="first-pass-1")
    forbidden = client.post("/api/imports/employees/preview", headers=user_auth_headers, files={"file": ("e.csv", staff, "text/csv")})
    assert forbidden.status_code == 403


def test_import_customers_routes_and_stops(client, db_session, auth_headers):
    db_session.add(Depot(name="Dhaka", code="D1"))
    db_session.commit()
    assert client.post("/api/imports/customers/commit", headers=auth_headers, files={"file": (
        "c.csv", b"customer_code,name,credit_limit,payment_days,credit_allowed\nC100,Shop A,5000,10,yes\n", "text/csv")}).status_code == 200
    assert client.post("/api/imports/routes/commit", headers=auth_headers, files={"file": (
        "r.csv", b"route_code,name,depot_code\nR1,North,D1\n", "text/csv")}).status_code == 200
    stops = client.post("/api/imports/route_stops/commit", headers=auth_headers, files={"file": (
        "s.csv", b"route_code,sequence,customer_code,latitude,longitude\nR1,1,C100,23.8,90.4\n", "text/csv")})
    assert stops.status_code == 200, stops.text
    customer = db_session.query(Customer).filter(Customer.code == "C100").one()
    assert customer.payment_days == 10 and customer.credit_status_credit is True
    unknown = client.post("/api/imports/route_stops/preview", headers=auth_headers, files={"file": (
        "s.csv", b"route_code,sequence,customer_code\nR9,1,C100\n", "text/csv")}).json()
    assert "Route R9 not found" in unknown["rows"][0]["errors"][0]


def test_import_opening_stock_refuses_a_product_held_by_an_opening_request(client, db_session, auth_headers):
    """Data Import and the Opening Stock screens share one guard: one opening per depot and product."""
    from datetime import date as _date

    from app.models_opening_stock import OpeningStockRequest, OpeningStockRequestItem

    depot = Depot(name="Dhaka", code="D1")
    product = Product(name="Napa", code="PRD-0001", sku="PRD-0001", old_code="N1", is_active=True)
    db_session.add_all([depot, product])
    db_session.flush()
    admin = db_session.query(Employee).filter(Employee.email == "admin@test.com").one()
    expiry = business_today() + timedelta(days=400)
    request = OpeningStockRequest(
        request_number="OS-TEST-0001", depot_id=depot.id, opening_date=_date.today(), status="Pending Approval",
        posting_status="not_posted", requested_by=admin.id,
    )
    db_session.add(request)
    db_session.flush()
    db_session.add(OpeningStockRequestItem(
        request_id=request.id, product_id=product.id, batch_number="24001", expiry_date=expiry, quantity=10,
    ))
    db_session.commit()
    csv_data = f"depot_code,product_code,batch_number,expiry_date,quantity\nD1,N1,24001,{expiry.isoformat()},250\n".encode()
    preview = client.post("/api/imports/opening_stock/preview", headers=auth_headers,
                          files={"file": ("s.csv", csv_data, "text/csv")}).json()
    assert any("OS-TEST-0001" in e for e in preview["rows"][0]["errors"])


def test_go_live_workbook_can_be_uploaded_whole(client, auth_headers, tmp_path):
    """The importer reads the sheet whose header matches the import type (not the Read me sheet)."""
    from db.golive_workbook import build
    from app.services.import_service import KINDS

    path = tmp_path / "go-live.xlsx"
    build(str(path))
    data = path.read_bytes()
    for key in ("products", "routes", "opening_stock"):
        preview = client.post(f"/api/imports/{key}/preview", headers=auth_headers,
                              files={"file": ("go-live.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
        assert preview.status_code == 200, preview.text
        rows = preview.json()["rows"]
        assert len(rows) == 1, key  # the example row of that sheet
        first_column = KINDS[key].columns[0]
        assert str(rows[0]["data"][first_column.name]) == str(first_column.example), key
