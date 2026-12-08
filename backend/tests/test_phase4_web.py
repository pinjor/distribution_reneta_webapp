"""Phase 4: master-data codes and order line input rules. SQLite session."""
from datetime import date

import pytest
from pydantic import ValidationError

from app.models import Company, Depot
from app.schemas import OrderItemCreate


def _line(**extra):
    body = {"product_code": "M1", "product_name": "P", "quantity": 5, "delivery_date": date(2026, 12, 8)}
    body.update(extra)
    return OrderItemCreate(**body)


def test_order_line_rules():
    assert _line(discount_percent=100).discount_percent == 100
    for bad in ({"discount_percent": 101}, {"discount_percent": -1}, {"quantity": 0}, {"free_goods": -2}, {"unit_price": -1}):
        with pytest.raises(ValidationError):
            _line(**bad)


def test_taken_auto_code_gets_next_free_code(client, db_session, auth_headers):
    company = Company(name="Renata", code="COMP-0001")
    db_session.add(company)
    db_session.flush()
    db_session.add(Depot(name="Existing", code="DEPOT-0001", company_id=company.id))
    db_session.commit()
    base = {"company_id": company.id}
    created = client.post("/api/depots/", headers=auth_headers, json={**base, "name": "Second", "code": "DEPOT-0001"})
    assert created.status_code == 200, created.text
    assert created.json()["code"] == "DEPOT-0002"

    custom = client.post("/api/depots/", headers=auth_headers, json={**base, "name": "Typed", "code": "107"})
    assert custom.status_code == 200 and custom.json()["code"] == "107"
    clash = client.post("/api/depots/", headers=auth_headers, json={**base, "name": "Typed again", "code": "107"})
    assert clash.status_code == 400
    assert "already exists" in clash.json()["detail"]


def test_launch_reports_listed_and_sales_use_delivered_quantities(client, db_session, auth_headers):
    from app.services import pricing_service
    from tests.test_delivery_approval import _ready_order
    from tests.test_phase3_delivery import _approve_items

    registry = client.get("/api/reports/registry", headers=auth_headers).json()
    ids = {row["id"] for row in registry}
    assert {"daily_sales_by_depot", "outstanding_by_customer", "collections_by_person", "delivery_success_rate"} <= ids
    assert "target_vs_achievement" not in ids
    assert client.get("/api/reports/target_vs_achievement", headers=auth_headers).status_code == 404

    _depot, _product, _header, _detail, _ledger, order, item, _alloc = _ready_order(db_session, qty="100")
    approved = _approve_items(client, auth_headers, "LD-1", "10000001", [{"order_item_id": item.id, "delivered_quantity": 70}])
    assert approved.status_code == 200, approved.text
    db_session.expire_all()
    expected = float(pricing_service.money(pricing_service.due_amount(db_session.get(type(order), order.id))))

    sales = client.get("/api/reports/daily_sales_by_depot", headers=auth_headers).json()["rows"]
    assert len(sales) == 1 and sales[0]["memos"] == 1 and sales[0]["partial_memos"] == 1
    assert sales[0]["delivered_value"] == expected
    owed = client.get("/api/reports/outstanding_by_customer", headers=auth_headers).json()["rows"]
    assert owed and owed[0]["outstanding"] == expected
    perf = client.get("/api/reports/delivery_success_rate", headers=auth_headers).json()["rows"]
    assert perf[0]["partially_delivered"] == 1 and perf[0]["success_rate_percent"] == 100


def test_receipt_numbers_are_daily_sequence(db_session):
    from app.models import ProductReceipt, ReceiptSourceEnum
    from app.services import numbering_service as numbering

    day = date(2026, 12, 7)
    # An older timestamp-style suffix must not push the sequence to a huge number.
    db_session.add(ProductReceipt(receipt_number="RCV-20261207-153045123", source_type=ReceiptSourceEnum.FACTORY))
    db_session.flush()
    first = numbering.next_receipt_number(db_session, today=day)
    second = numbering.next_receipt_number(db_session, today=day)
    assert first == "RCV-20261207-0001"
    assert second == "RCV-20261207-0002"
