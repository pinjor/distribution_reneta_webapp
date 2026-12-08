"""Phase 2 data-integrity rules: FEFO, state guards, numbering, collections, deposits, reconciliation."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException

from tests.helpers import TEST_DEPOT_CODE, make_test_depot
from app.models import (
    CollectionDeposit,
    CollectionTransaction,
    Customer,
    Order,
    OrderItem,
    OrderStatusEnum,
    Product,
    ProductItemStock,
    ProductItemStockDetail,
)
from app.models_platform import OrderBatchAllocation, ReconciliationStatusEnum
from app.services import collection_service, numbering_service
from app.services.order_validation_service import OrderValidationService
from app.services.reconciliation_service import ReconciliationService
from app.services.status_service import Collection, Delivery, StatusTransitionService, delivery_code

TODAY = date.today()


def _product_with_batches(db, code, batches):
    """batches: list of (batch_no, expiry_date, qty)."""
    db.merge(Customer(name="Chemist", code="C900", is_active=True, credit_limit=0))
    product = Product(name=f"Med {code}", code=code, sku=f"SKU-{code}", is_active=True, base_price=100)
    db.add(product)
    db.flush()
    header = ProductItemStock(
        product_id=product.id, product_code=product.code, sku_code=product.sku,
        depot_id=make_test_depot(db).id,
    )
    db.add(header)
    db.flush()
    details = {}
    for batch_no, expiry, qty in batches:
        detail = ProductItemStockDetail(
            item_code=header.id, batch_no=batch_no, expiry_date=expiry,
            quantity=qty, available_quantity=qty, reserved_quantity=0, status="Unrestricted",
        )
        db.add(detail)
        details[batch_no] = detail
    db.flush()
    return product, details


def _order(db, product_code, qty=10, batch=None, depot_code=TEST_DEPOT_CODE, number="T-P2"):
    order = Order(
        order_number=number, customer_id="C900", customer_name="Chemist", customer_code="C900",
        pso_id="P1", pso_name="PSO", delivery_date=TODAY, status=OrderStatusEnum.DRAFT,
        order_type="COD", depot_code=depot_code, route_code="R1",
    )
    db.add(order)
    db.flush()
    db.add(OrderItem(
        order_id=order.id, product_code=product_code, product_name="Med", quantity=qty,
        trade_price=100, unit_price=100, batch_number=batch, delivery_date=TODAY, selected=True,
    ))
    db.commit()
    db.refresh(order)
    return order


def _allocations(db, order):
    return db.query(OrderBatchAllocation).filter(
        OrderBatchAllocation.order_id == order.id, OrderBatchAllocation.allocation_status == "RESERVED",
    ).all()


# ----------------------------------------------------------------------------- FEFO
def test_fefo_skips_expired_batches(db_session, admin_user):
    product, details = _product_with_batches(db_session, "FEFO1", [
        ("1001", TODAY - timedelta(days=1), 100),        # expired: never allocated
        ("1002", TODAY + timedelta(days=30), 5),
        ("1003", TODAY + timedelta(days=300), 100),
    ])
    order = _order(db_session, "FEFO1", qty=10)
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "VALIDATED"
    by_batch = {a.batch_no: Decimal(str(a.allocated_qty)) for a in _allocations(db_session, order)}
    assert by_batch == {"1002": Decimal("5"), "1003": Decimal("5")}
    db_session.refresh(details["1001"])
    assert Decimal(str(details["1001"].reserved_quantity)) == 0


def test_order_line_with_the_client_product_code_validates(db_session, admin_user):
    # Imported products keep the client's code in old_code (code is PRD-NNNN); the order screen sends old_code.
    product, _ = _product_with_batches(db_session, "PRD-0901", [("9001", TODAY + timedelta(days=300), 100)])
    product.old_code = "0500737"
    db_session.flush()
    order = _order(db_session, "0500737", qty=10)
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "VALIDATED", [m.message for m in run.messages]
    assert [a.batch_no for a in _allocations(db_session, order)] == ["9001"]


def test_over_credit_limit_needs_approval_then_approve_exception(client, db_session, auth_headers):
    _product_with_batches(db_session, "CRD1", [("8001", TODAY + timedelta(days=300), 100)])
    customer = db_session.query(Customer).filter(Customer.code == "C900").one()
    customer.credit_limit = 500  # the order is worth 1,000
    db_session.flush()
    order = _order(db_session, "CRD1", qty=10)

    response = client.post("/api/orders/validate", headers=auth_headers, json={"order_ids": [order.id]})
    assert response.status_code == 200, response.text
    row = response.json()["orders"][0]
    assert row["validation_status"] == "PENDING_APPROVAL" and row["requires_approval"] is True
    assert _allocations(db_session, order) == []

    assert client.post(f"/api/orders/{order.id}/approve-exception", headers=auth_headers,
                       json={"reason": ""}).status_code in (400, 422)
    approved = client.post(f"/api/orders/{order.id}/approve-exception", headers=auth_headers,
                           json={"reason": "Old dues cleared today"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "VALIDATED"
    db_session.expire_all()
    assert [a.batch_no for a in _allocations(db_session, order)] == ["8001"]


def test_overdue_customer_needs_approval(db_session, admin_user):
    _product_with_batches(db_session, "CRD2", [("8101", TODAY + timedelta(days=300), 100)])
    customer = db_session.query(Customer).filter(Customer.code == "C900").one()
    customer.payment_days = 7
    # An older memo, delivered 20 days ago and still unpaid.
    old = _order(db_session, "CRD2", qty=1, number="T-OLD")
    old.memo_number = "77000001"
    old.delivery_approved_at = datetime.utcnow() - timedelta(days=20)
    old.delivery_status = "DELIVERED"
    old.collection_status = "DUE"
    old.items[0].delivered_quantity = 1
    db_session.commit()

    order = _order(db_session, "CRD2", qty=2, number="T-NEW")
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "PENDING_APPROVAL"
    assert any("overdue" in m.message and "77000001" in m.message for m in run.messages)


def test_chosen_batch_is_used_strictly(db_session, admin_user):
    product, details = _product_with_batches(db_session, "FEFO2", [
        ("2001", TODAY + timedelta(days=30), 100),
        ("2002", TODAY + timedelta(days=300), 100),
    ])
    order = _order(db_session, "FEFO2", qty=10, batch="2002")
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "VALIDATED"
    assert [a.batch_no for a in _allocations(db_session, order)] == ["2002"]


def test_chosen_expired_batch_fails_with_reason(db_session, admin_user):
    _product_with_batches(db_session, "FEFO3", [("3001", TODAY - timedelta(days=2), 100)])
    order = _order(db_session, "FEFO3", qty=10, batch="3001")
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "FAILED"
    assert any("expires" in m.message for m in run.messages)
    assert _allocations(db_session, order) == []
    assert order.memo_number is None


def test_order_without_depot_fails(db_session, admin_user):
    _product_with_batches(db_session, "FEFO4", [("4001", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "FEFO4", depot_code=None)
    run = OrderValidationService.validate_order(db_session, order, admin_user)
    assert run.validation_status.value == "FAILED"
    assert any("no valid depot" in m.message for m in run.messages)


def test_revalidation_never_double_reserves(db_session, admin_user):
    _, details = _product_with_batches(db_session, "FEFO5", [("5001", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "FEFO5", qty=10)
    OrderValidationService.validate_order(db_session, order, admin_user)
    OrderValidationService.validate_order(db_session, order, admin_user)
    db_session.refresh(details["5001"])
    assert Decimal(str(details["5001"].reserved_quantity)) == Decimal("10")
    assert Decimal(str(details["5001"].available_quantity)) == Decimal("90")


def test_validation_issues_memo_number_once(db_session, admin_user):
    _product_with_batches(db_session, "FEFO6", [("6001", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "FEFO6")
    OrderValidationService.validate_order(db_session, order, admin_user)
    memo = order.memo_number
    assert memo and len(memo) == 8 and memo.isdigit()
    OrderValidationService.validate_order(db_session, order, admin_user)
    assert order.memo_number == memo


# ----------------------------------------------------------------------------- state guards
def test_print_and_assign_need_the_previous_step(db_session, admin_user):
    _product_with_batches(db_session, "GRD1", [("7001", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "GRD1")
    with pytest.raises(HTTPException):
        StatusTransitionService.ensure_allowed(order, "PRINT_MEMO")
    OrderValidationService.validate_order(db_session, order, admin_user)
    with pytest.raises(HTTPException):
        StatusTransitionService.ensure_allowed(order, "ASSIGN")
    StatusTransitionService.transition(db_session, order, "PRINT_MEMO", admin_user, force=True)
    assert delivery_code(order) == Delivery.MEMO_PRINTED
    with pytest.raises(HTTPException):
        StatusTransitionService.ensure_allowed(order, "VALIDATE")  # printed memos are frozen


def test_cancel_releases_reservations(db_session, admin_user):
    _, details = _product_with_batches(db_session, "GRD2", [("7101", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "GRD2", qty=10)
    OrderValidationService.validate_order(db_session, order, admin_user)
    StatusTransitionService.transition(db_session, order, "CANCEL", admin_user, force=True)
    db_session.commit()
    db_session.refresh(details["7101"])
    assert Decimal(str(details["7101"].available_quantity)) == Decimal("100")
    assert order.collection_status == Collection.CANCELLED


def test_order_edit_after_validation_requires_revalidation(client, auth_headers, db_session, admin_user):
    _, details = _product_with_batches(db_session, "GRD3", [("7201", TODAY + timedelta(days=90), 100)])
    order = _order(db_session, "GRD3", qty=10, batch="7201")
    OrderValidationService.validate_order(db_session, order, admin_user)
    item = order.items[0]
    resp = client.put(f"/api/orders/{order.id}", headers=auth_headers, json={"items": [{
        "id": item.id, "product_code": "GRD3", "product_name": "Med", "quantity": 20, "free_goods": 0,
        "trade_price": 100, "unit_price": 100, "batch_number": "7201",
        "delivery_date": TODAY.isoformat(), "selected": True,
    }]})
    assert resp.status_code == 200, resp.text
    db_session.refresh(order)
    db_session.refresh(details["7201"])
    assert delivery_code(order) == Delivery.ORDER_CREATED
    assert Decimal(str(details["7201"].reserved_quantity)) == 0


# ----------------------------------------------------------------------------- numbering
def test_sequences_continue_from_existing_numbers(db_session, admin_user):
    day = TODAY
    prefix = f"DEP-{day.strftime('%Y%m%d')}-"
    db_session.add(CollectionDeposit(
        deposit_number=f"{prefix}0007", deposit_date=day, collection_person_id=admin_user.id,
        deposit_method="bKash", deposit_amount=1, transaction_number="X", total_collection_amount=1,
    ))
    db_session.flush()
    assert numbering_service.next_deposit_number(db_session, day) == f"{prefix}0008"
    assert numbering_service.next_deposit_number(db_session, day) == f"{prefix}0009"


def test_memo_numbers_skip_existing_values(db_session, admin_user):
    yy = f"{TODAY.year % 100:02d}"
    db_session.add(Order(
        order_number="OLD", customer_id="C", customer_name="C", pso_id="P", pso_name="P",
        delivery_date=TODAY, status=OrderStatusEnum.DRAFT, memo_number=f"{yy}000001",
    ))
    db_session.flush()
    first = numbering_service.next_memo_number(db_session, TODAY)
    second = numbering_service.next_memo_number(db_session, TODAY)
    assert first == f"{yy}000002" and second == f"{yy}000003"


# ----------------------------------------------------------------------------- collections
def _delivered_order(db, admin_user, number="T-COL", loading="LD-P2"):
    order = Order(
        order_number=number, customer_id="C900", customer_name="Chemist", customer_code="C900",
        pso_id="P1", pso_name="PSO", delivery_date=TODAY, status=OrderStatusEnum.APPROVED,
        depot_code=TEST_DEPOT_CODE, loading_number=loading, loaded=True, assigned_to=admin_user.id,
        delivery_status=Delivery.DELIVERED, collection_status=Collection.DUE,
        delivery_approved_at=datetime.utcnow(), collected_amount=0,
    )
    db.add(order)
    db.flush()
    db.add(OrderItem(
        order_id=order.id, product_code="X", product_name="Med", quantity=10, free_goods=2,
        trade_price=100, unit_price=100, delivery_date=TODAY, selected=True,
    ))
    db.commit()
    db.refresh(order)
    return order


def test_collections_add_up_and_cannot_exceed_due(db_session, admin_user):
    make_test_depot(db_session)
    order = _delivered_order(db_session, admin_user)          # due 1000 (free goods not charged)
    collection_service.add_collection(db_session, order, Decimal("400"), admin_user)
    collection_service.add_collection(db_session, order, Decimal("100"), admin_user)
    assert Decimal(str(order.collected_amount)) == Decimal("500")
    assert Decimal(str(order.pending_amount)) == Decimal("500")
    assert order.collection_status == Collection.PARTIALLY_COLLECTED
    with pytest.raises(HTTPException):
        collection_service.add_collection(db_session, order, Decimal("600"), admin_user)
    total = sum(Decimal(str(t.collected_amount)) for t in db_session.query(CollectionTransaction).all())
    assert total == Decimal("500")


def test_collection_needs_approved_delivery(db_session, admin_user):
    make_test_depot(db_session)
    order = _delivered_order(db_session, admin_user)
    order.delivery_approved_at = None
    with pytest.raises(HTTPException):
        collection_service.add_collection(db_session, order, Decimal("10"), admin_user)


def test_deposit_links_and_rejection_unlinks_collections(client, auth_headers, db_session, admin_user):
    make_test_depot(db_session)
    order = _delivered_order(db_session, admin_user)
    collection_service.set_collected_total(db_session, order, Decimal("1000"), admin_user)
    db_session.commit()

    summary = client.get(f"/api/billing/undeposited-summary?collection_person_id={admin_user.id}", headers=auth_headers)
    assert summary.json()["undeposited_amount"] == 1000

    bad = client.post("/api/billing/deposits", headers=auth_headers, json={
        "deposit_date": TODAY.isoformat(), "collection_person_id": admin_user.id, "deposit_method": "bKash",
        "deposit_amount": 900, "transaction_number": "T1", "remaining_amount": 0, "total_collection_amount": 900,
    })
    assert bad.status_code == 400

    ok = client.post("/api/billing/deposits", headers=auth_headers, json={
        "deposit_date": TODAY.isoformat(), "collection_person_id": admin_user.id, "deposit_method": "bKash",
        "deposit_amount": 800, "transaction_number": "T2", "remaining_amount": 999, "total_collection_amount": 1000,
    })
    assert ok.status_code == 201, ok.text
    assert Decimal(str(ok.json()["remaining_amount"])) == Decimal("200")  # always total - deposit
    deposit_id = ok.json()["id"]
    assert db_session.query(CollectionTransaction).filter(CollectionTransaction.deposit_id == deposit_id).count() == 1

    rejected = client.post(f"/api/billing/deposits/{deposit_id}/reject", headers=auth_headers)
    assert rejected.status_code == 200
    db_session.expire_all()
    assert db_session.query(CollectionTransaction).filter(CollectionTransaction.deposit_id.isnot(None)).count() == 0


# ----------------------------------------------------------------------------- reconciliation
def test_reconciliation_flags_unexplained_shortfall(db_session, admin_user):
    make_test_depot(db_session)
    order = _delivered_order(db_session, admin_user, loading="LD-R1")
    collection_service.set_collected_total(db_session, order, Decimal("700"), admin_user)
    db_session.commit()
    run = ReconciliationService.create_from_assignment(db_session, "LD-R1", admin_user)
    assert Decimal(str(run.variance_amount)) == Decimal("300")
    assert run.status == ReconciliationStatusEnum.PENDING_VERIFICATION
    with pytest.raises(HTTPException):
        ReconciliationService.create_from_assignment(db_session, "LD-R1", admin_user)  # one run per loading


def test_reconciliation_accepts_approved_receivable(db_session, admin_user):
    make_test_depot(db_session)
    order = _delivered_order(db_session, admin_user, loading="LD-R2")
    collection_service.set_collected_total(db_session, order, Decimal("700"), admin_user)
    collection_service.approve(order, admin_user)  # depot accepted the 300 as outstanding
    db_session.commit()
    run = ReconciliationService.create_from_assignment(db_session, "LD-R2", admin_user)
    assert Decimal(str(run.variance_amount)) == Decimal("0")
    assert Decimal(str(run.total_adjustment_value)) == Decimal("300")
    with pytest.raises(HTTPException):
        ReconciliationService.approve(db_session, run, admin_user)  # must be verified first
    ReconciliationService.verify(db_session, run, admin_user)
    assert ReconciliationService.approve(db_session, run, admin_user).status == ReconciliationStatusEnum.APPROVED
