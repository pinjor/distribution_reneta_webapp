"""Receivables: per-customer outstanding and overdue, open memos, and credit notes.

Rules live in app/services/receivable_service.py. Lists are limited to the user's depot (admins see all).
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_code_filter, ensure_order_visible, is_admin, user_depot_code
from app.database import get_db
from app.models import CustomerCreditNote, Employee, Order
from app.services import receivable_service as receivables
from app.services.audit_service import AuditService

router = APIRouter()


class CreditNoteAdjustRequest(BaseModel):
    note: str


def _memo_out(row: dict) -> dict:
    return {key: value for key, value in row.items() if key != "order"}


def _scoped_open_memos(db: Session, user: Employee, *, search: Optional[str] = None, customer_code: Optional[str] = None):
    query = apply_depot_code_filter(receivables.open_memo_query(db), user, Order.depot_code, db)
    if customer_code:
        query = query.filter(Order.customer_code == customer_code)
    query = receivables.customer_filter(query, search)
    return receivables.memo_rows(db, query.all())


@router.get("/customers")
def list_customer_receivables(
    search: Optional[str] = None,
    overdue_only: bool = False,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Outstanding per customer (approved deliveries not fully paid), net of open credit notes."""
    rows = receivables.customer_summaries(db, _scoped_open_memos(db, user, search=search))
    if overdue_only:
        rows = [r for r in rows if r["overdue_amount"] > 0]
    totals = {
        "customers": len(rows),
        "outstanding": sum((r["outstanding"] for r in rows), receivables.ZERO),
        "overdue_amount": sum((r["overdue_amount"] for r in rows), receivables.ZERO),
        "credit_note_balance": sum((r["credit_note_balance"] for r in rows), receivables.ZERO),
    }
    return {"data": rows, "totals": totals}


@router.get("/customers/{customer_code}/memos")
def list_customer_open_memos(
    customer_code: str,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    rows = _scoped_open_memos(db, user, customer_code=customer_code)
    return {"data": [_memo_out(r) for r in sorted(rows, key=lambda r: r["due_date"])]}


def _credit_note_out(note: CustomerCreditNote) -> dict:
    return {
        "id": note.id,
        "credit_note_number": note.credit_note_number,
        "credit_note_date": note.credit_note_date,
        "customer_code": note.customer_code,
        "customer_name": note.customer_name,
        "order_id": note.order_id,
        "memo_number": note.memo_number,
        "receipt_id": note.receipt_id,
        "amount": note.amount,
        "applied_amount": receivables.pricing.money(receivables.pricing.to_decimal(note.applied_amount)),
        "remaining_amount": receivables.note_remaining(note),
        "status": note.status,
        "reason": note.reason,
        "created_at": note.created_at,
    }


def _credit_note_query(db: Session, user: Employee):
    query = db.query(CustomerCreditNote)
    if not is_admin(user):
        depot_code = user_depot_code(db, user)
        query = query.outerjoin(Order, Order.id == CustomerCreditNote.order_id)
        query = query.filter(Order.depot_code == depot_code) if depot_code else query.filter(False)
    return query


@router.get("/credit-notes")
def list_credit_notes(
    customer_code: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(1000, ge=1, le=10000),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    query = _credit_note_query(db, user)
    if customer_code:
        query = query.filter(CustomerCreditNote.customer_code == customer_code)
    if status_filter:
        query = query.filter(CustomerCreditNote.status == status_filter.strip().upper())
    notes = query.order_by(CustomerCreditNote.id.desc()).limit(limit).all()
    return {"data": [_credit_note_out(n) for n in notes]}


@router.post("/credit-notes/{credit_note_id}/adjust")
def adjust_credit_note(
    credit_note_id: int,
    payload: CreditNoteAdjustRequest,
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    """Close the rest of an open credit note by hand (e.g. refunded in cash).

    Credit notes are set against the customer's memos automatically; this is for what is left over.
    """
    note_text = (payload.note or "").strip()
    if not note_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Say how the credit note was settled")
    note = _credit_note_query(db, user).filter(CustomerCreditNote.id == credit_note_id).with_for_update().first()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credit note not found")
    if note.order_id:
        order = db.query(Order).filter(Order.id == note.order_id).first()
        ensure_order_visible(db, user, order)
    if note.status != receivables.CN_OPEN:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Credit note is already adjusted")
    note.status = receivables.CN_ADJUSTED
    note.reason = f"{note.reason or ''}\n[Adjusted {datetime.utcnow():%Y-%m-%d}] {note_text}".strip()
    AuditService.log_action(
        db, entity_type="customer_credit_note", entity_id=str(note.id), action="ADJUST", user=user,
        old_value={"status": receivables.CN_OPEN}, new_value={"status": receivables.CN_ADJUSTED, "note": note_text},
    )
    db.commit()
    db.refresh(note)
    return _credit_note_out(note)
