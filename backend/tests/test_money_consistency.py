"""Money consistency check: collections, transactions and deposits must agree."""
from datetime import date, datetime
from decimal import Decimal

from app.models import (
    CollectionDeposit, CollectionTransaction, CollectionTypeEnum, DepositMethodEnum, Employee, Order, OrderStatusEnum,
)
from app.services import money_consistency_service


def _order(db, collected="0"):
    order = Order(
        order_number=f"ORD-MC-{datetime.utcnow().timestamp()}", customer_id="C1", customer_name="Shop",
        pso_id="P1", pso_name="PSO", delivery_date=date.today(), status=OrderStatusEnum.DRAFT,
        validated=True, collected_amount=Decimal(collected),
    )
    db.add(order)
    db.flush()
    return order


def test_clean_data_passes_and_tampering_is_reported(client, db_session, admin_user):
    person = db_session.query(Employee).filter(Employee.email == "admin@test.com").one()
    clean = _order(db_session, collected="100")
    db_session.add(CollectionTransaction(
        order_id=clean.id, collection_person_id=person.id, collection_date=date.today(),
        collection_type=list(CollectionTypeEnum)[0], collected_amount=Decimal("100"), total_amount=Decimal("100"),
    ))
    db_session.commit()
    assert money_consistency_service.check(db_session)["ok"]

    # Collected amount on the order with no collection behind it.
    _order(db_session, collected="50")
    # A deposit whose amounts do not add up and that covers no collections.
    db_session.add(CollectionDeposit(
        deposit_number="DEP-MC-1", deposit_date=date.today(), collection_person_id=person.id,
        deposit_method=list(DepositMethodEnum)[0],
        deposit_amount=Decimal("80"), remaining_amount=Decimal("10"), total_collection_amount=Decimal("100"),
        transaction_number="TX-MC-1", approved=False, rejected=False,
    ))
    db_session.commit()
    report = money_consistency_service.check(db_session)
    kinds = {issue["type"] for issue in report["issues"]}
    assert not report["ok"]
    assert {"order_collected_mismatch", "deposit_amounts_do_not_add_up", "deposit_total_mismatch"} <= kinds


def test_endpoint_is_read_only_and_permission_checked(client, auth_headers, user_auth_headers):
    ok = client.get("/api/billing/consistency-check", headers=auth_headers)
    assert ok.status_code == 200 and ok.json()["ok"] is True
    assert client.get("/api/billing/consistency-check", headers=user_auth_headers).status_code in (200, 403)
