"""Credit notes are set against the customer's open memos automatically, and are never cash."""
from datetime import date
from decimal import Decimal

from app.models import CollectionTransaction, CreditNoteApplication, CustomerCreditNote, Order
from app.services import collection_service, receivable_service
from app.services.status_service import Collection, collection_code
from tests.test_delivery_approval import _approve, _ready_order


def _note(db, amount, number="CN-1", code="C1"):
    note = CustomerCreditNote(
        credit_note_number=number, credit_note_date=date(2026, 12, 1), customer_code=code,
        amount=Decimal(amount), status="OPEN",
    )
    db.add(note)
    db.commit()
    return note


def _order(db):
    parts = _ready_order(db)  # 10 units at 10 = 100
    order = parts[5]
    order.customer_code = "C1"
    db.commit()
    return order


def _cash(db, order_id):
    rows = db.query(CollectionTransaction).filter(CollectionTransaction.order_id == order_id).all()
    return sum((Decimal(r.collected_amount) for r in rows), Decimal("0"))


def test_delivery_approval_applies_open_credit_note(client, db_session, auth_headers):
    order = _order(db_session)
    note = _note(db_session, "30")

    resp = _approve(client, auth_headers, "LD-1", "10000001", 10, 0)
    assert resp.status_code == 200, resp.text
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    note = db_session.get(CustomerCreditNote, note.id)

    assert order.credit_note_amount == Decimal("30.00")
    assert order.pending_amount == Decimal("70.00")
    assert collection_code(order) == Collection.DUE
    assert note.status == "ADJUSTED" and note.applied_amount == Decimal("30.00")
    assert db_session.query(CreditNoteApplication).filter_by(order_id=order.id).one().amount == Decimal("30.00")
    assert receivable_service.credit_note_balances(db_session, ["C1"]) == {}
    rows = receivable_service.memo_rows(db_session, [order])
    assert rows[0]["outstanding"] == Decimal("70.00") and rows[0]["delivered_value"] == Decimal("100.00")

    # The rest is paid in cash; the credit note never shows up as cash.
    with_cash = collection_service.add_collection(db_session, order, Decimal("70"), None, collection_person_id=1)
    assert with_cash is not None
    assert collection_code(order) == Collection.COLLECTED
    assert _cash(db_session, order.id) == Decimal("70.00")
    # More than what is owed is refused.
    try:
        collection_service.add_collection(db_session, order, Decimal("1"), None, collection_person_id=1)
        raise AssertionError("over-collection accepted")
    except Exception as exc:  # HTTPException 400
        assert getattr(exc, "status_code", None) == 400


def test_credit_note_larger_than_the_memo_settles_it_and_keeps_the_rest(client, db_session, auth_headers):
    order = _order(db_session)
    note = _note(db_session, "150")

    assert _approve(client, auth_headers, "LD-1", "10000001", 10, 0).status_code == 200
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    note = db_session.get(CustomerCreditNote, note.id)

    assert order.credit_note_amount == Decimal("100.00")
    assert collection_code(order) == Collection.COLLECTED  # settled by the credit note, not cancelled
    assert _cash(db_session, order.id) == Decimal("0")
    assert note.status == "OPEN" and receivable_service.note_remaining(note) == Decimal("50.00")
    assert receivable_service.credit_note_balances(db_session, ["C1"]) == {"C1": Decimal("50.00")}


def test_cash_already_collected_is_not_touched(client, db_session, auth_headers, admin_user):
    order = _order(db_session)
    assert _approve(client, auth_headers, "LD-1", "10000001", 10, 0).status_code == 200
    db_session.expire_all()
    order = db_session.get(Order, order.id)
    collection_service.add_collection(db_session, order, Decimal("80"), admin_user, collection_person_id=1)
    db_session.commit()

    note = _note(db_session, "50")
    applied = receivable_service.apply_credit_notes(db_session, "C1", admin_user)
    db_session.commit()

    assert applied == Decimal("20.00")
    assert order.credit_note_amount == Decimal("20.00")
    assert collection_code(order) == Collection.COLLECTED
    assert _cash(db_session, order.id) == Decimal("80.00")
    assert receivable_service.note_remaining(note) == Decimal("30.00") and note.status == "OPEN"
    # Nothing left to set it against: applying again changes nothing.
    assert receivable_service.apply_credit_notes(db_session, "C1", admin_user) == Decimal("0")


def test_credit_notes_list_shows_applied_and_remaining(client, db_session, auth_headers):
    order = _order(db_session)
    _note(db_session, "40")
    assert _approve(client, auth_headers, "LD-1", "10000001", 10, 0).status_code == 200
    data = client.get("/api/receivables/credit-notes", headers=auth_headers).json()["data"]
    assert data[0]["applied_amount"] == "40.00" or float(data[0]["applied_amount"]) == 40.0
    assert float(data[0]["remaining_amount"]) == 0.0
    assert data[0]["status"] == "ADJUSTED"
    assert order.id
