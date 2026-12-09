from typing import List, Optional
from datetime import datetime, date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.services import numbering_service as numbering
from app.database import get_db
from app import models, schemas
from app.core.deps import require_permission
from app.core.depot_scope import apply_depot_id_filter, apply_depot_code_filter, hide_foreign_depot, is_admin
from app.core.deps import require_auth
from app.core.depot_scope import apply_depot_id_filter, apply_depot_code_filter, ensure_depot_id_visible, ensure_order_visible
from app.services import collection_service
from app.services import deposit_service
from app.services import pricing_service as pricing

router = APIRouter()


def _guard_deposit(db: Session, user: models.Employee, deposit: models.CollectionDeposit) -> None:
    person = db.query(models.Employee).filter(models.Employee.id == deposit.collection_person_id).first()
    hide_foreign_depot(user, person.depot_id if person else None)


def generate_deposit_number(db: Session) -> str:
    """Next deposit number DEP-YYYYMMDD-NNNN (collision-free)."""
    return numbering.next_deposit_number(db)


def _undeposited_transactions(db: Session, collection_person_id: int, lock: bool = False):
    return deposit_service.undeposited_transactions(db, collection_person_id, lock=lock)


@router.get("/consistency-check")
def money_consistency_check(
    depot_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Compare order collections, collection transactions and deposits. Read-only."""
    from app.core.depot_scope import coerce_depot_id_param
    from app.services import money_consistency_service

    return money_consistency_service.check(db, depot_id=coerce_depot_id_param(user, depot_id))


@router.get("/undeposited-summary")
def get_undeposited_summary(
    collection_person_id: int = Query(...),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Cash a collection person has collected but not yet accounted for in a deposit."""
    person = db.query(models.Employee).filter(models.Employee.id == collection_person_id).first()
    if not person:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection person not found")
    ensure_depot_id_visible(user, person.depot_id, "Collection person not found")
    rows = _undeposited_transactions(db, collection_person_id)
    total = sum((pricing.to_decimal(t.collected_amount) for t in rows), Decimal("0"))
    return {
        "collection_person_id": collection_person_id,
        "undeposited_amount": float(pricing.money(total)),
        "transaction_count": len(rows),
    }


def _check_deposit_amounts(deposit_amount, total_amount) -> Decimal:
    """Deposit + remaining cash = total collection. Returns the remaining cash."""
    return deposit_service.check_amounts(deposit_amount, total_amount)


@router.post("/deposits", response_model=schemas.CollectionDeposit, status_code=status.HTTP_201_CREATED)
def create_collection_deposit(
    deposit_data: schemas.CollectionDepositCreate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.write")),
):
    """Create a deposit for all of a collection person's undeposited cash (deposited + remaining in hand)."""
    # Verify collection person exists
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit_data.collection_person_id
    ).first()

    if not collection_person:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection person not found"
        )
    ensure_depot_id_visible(user, collection_person.depot_id, "Collection person not found")

    deposit = deposit_service.create_deposit(
        db,
        person=collection_person,
        deposit_date=deposit_data.deposit_date,
        deposit_method=deposit_data.deposit_method,
        deposit_amount=deposit_data.deposit_amount,
        transaction_number=deposit_data.transaction_number,
        total_collection_amount=deposit_data.total_collection_amount,
        attachment_url=deposit_data.attachment_url,
        notes=deposit_data.notes,
    )
    db.commit()
    db.refresh(deposit)
    
    # Return with related data
    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip(),
        "approver_name": None
    }
    
    return deposit_dict


@router.get("/deposits", response_model=List[schemas.CollectionDeposit])
def list_collection_deposits(
    collection_person_id: Optional[int] = Query(None),
    approved: Optional[bool] = Query(None),
    rejected: Optional[bool] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.read")),
):
    """List all collection deposits with filters"""
    query = db.query(models.CollectionDeposit)
    query = query.join(
        models.Employee,
        models.CollectionDeposit.collection_person_id == models.Employee.id,
    )
    query = apply_depot_id_filter(query, user, models.Employee.depot_id)
    
    if collection_person_id:
        query = query.filter(models.CollectionDeposit.collection_person_id == collection_person_id)
    
    if rejected is True:
        query = query.filter(models.CollectionDeposit.rejected == True)
    elif approved is True:
        query = query.filter(models.CollectionDeposit.approved == True)
    elif approved is False:
        query = query.filter(
            models.CollectionDeposit.approved == False,
            models.CollectionDeposit.rejected == False,
        )
    
    if start_date:
        query = query.filter(models.CollectionDeposit.deposit_date >= start_date)
    
    if end_date:
        query = query.filter(models.CollectionDeposit.deposit_date <= end_date)
    
    deposits = query.order_by(models.CollectionDeposit.created_at.desc()).all()
    
    result = []
    for deposit in deposits:
        collection_person = db.query(models.Employee).filter(
            models.Employee.id == deposit.collection_person_id
        ).first()
        
        approver = None
        if deposit.approved_by:
            approver = db.query(models.Employee).filter(
                models.Employee.id == deposit.approved_by
            ).first()
        
        deposit_dict = {
            **deposit.__dict__,
            "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
            "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else None
        }
        result.append(deposit_dict)
    
    return result


@router.get("/deposits/{deposit_id}", response_model=schemas.CollectionDeposit)
def get_collection_deposit(
    deposit_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.read")),
):
    """Get a specific collection deposit"""
    deposit = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.id == deposit_id
    ).first()
    if deposit:
        from app.core.depot_scope import ensure_depot_id_visible
        person = db.query(models.Employee).filter(models.Employee.id == deposit.collection_person_id).first()
        ensure_depot_id_visible(user, person.depot_id if person else None, "Deposit not found")
    
    if not deposit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit not found"
        )
    _guard_deposit(db, user, deposit)
    
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit.collection_person_id
    ).first()
    
    approver = None
    if deposit.approved_by:
        approver = db.query(models.Employee).filter(
            models.Employee.id == deposit.approved_by
        ).first()
    
    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
        "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else None
    }
    
    return deposit_dict


@router.put("/deposits/{deposit_id}", response_model=schemas.CollectionDeposit)
def update_collection_deposit(
    deposit_id: int,
    deposit_data: schemas.CollectionDepositUpdate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.write")),
):
    """Update a collection deposit"""
    deposit = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.id == deposit_id
    ).first()
    
    if not deposit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit not found"
        )
    _guard_deposit(db, user, deposit)
    
    if deposit.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot update approved deposit"
        )

    if getattr(deposit, "rejected", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot update rejected deposit"
        )
    
    # Update fields (remaining cash is always total - deposit)
    update_data = deposit_data.dict(exclude_unset=True)
    if "collection_person_id" in update_data:
        person = db.query(models.Employee).filter(models.Employee.id == update_data["collection_person_id"]).first()
        if not person:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection person not found")
        hide_foreign_depot(user, person.depot_id)
    update_data.pop("remaining_amount", None)
    for field, value in update_data.items():
        setattr(deposit, field, value)
    deposit.remaining_amount = _check_deposit_amounts(deposit.deposit_amount, deposit.total_collection_amount)

    deposit.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(deposit)
    
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit.collection_person_id
    ).first()
    
    approver = None
    if deposit.approved_by:
        approver = db.query(models.Employee).filter(
            models.Employee.id == deposit.approved_by
        ).first()
    
    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
        "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else None
    }
    
    return deposit_dict


@router.post("/deposits/{deposit_id}/approve", response_model=schemas.CollectionDeposit)
def approve_collection_deposit(
    deposit_id: int,
    db: Session = Depends(get_db),
    current_user: models.Employee = Depends(require_auth),
):
    """Approve a collection deposit. The approver is the logged-in user (from the JWT)."""
    approver_id = current_user.id
    deposit = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.id == deposit_id
    ).first()
    
    if not deposit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit not found"
        )
    _guard_deposit(db, current_user, deposit)
    
    if deposit.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deposit already approved"
        )

    if getattr(deposit, "rejected", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve a rejected deposit"
        )
    
    deposit.approved = True
    deposit.approved_by = approver_id
    deposit.approved_at = datetime.utcnow()
    deposit.updated_at = datetime.utcnow()
    
    db.commit()
    db.refresh(deposit)
    
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit.collection_person_id
    ).first()
    
    approver = db.query(models.Employee).filter(
        models.Employee.id == approver_id
    ).first()
    
    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
        "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else ""
    }
    
    return deposit_dict


@router.post("/deposits/{deposit_id}/reject", response_model=schemas.CollectionDeposit)
def reject_collection_deposit(
    deposit_id: int,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_auth),
):
    """Reject a pending collection deposit without removing it."""
    deposit = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.id == deposit_id
    ).with_for_update().first()

    if not deposit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit not found"
        )
    # Same depot rule as approval: another depot's deposit is "not found".
    _guard_deposit(db, user, deposit)

    if deposit.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reject an approved deposit"
        )

    if getattr(deposit, "rejected", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Deposit already rejected"
        )

    deposit.rejected = True
    deposit.rejected_at = datetime.utcnow()
    deposit.updated_at = datetime.utcnow()
    # The collections it covered are undeposited again and go into the next deposit.
    db.query(models.CollectionTransaction).filter(
        models.CollectionTransaction.deposit_id == deposit.id
    ).update({"deposit_id": None}, synchronize_session=False)
    db.commit()
    db.refresh(deposit)

    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit.collection_person_id
    ).first()

    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
        "approver_name": None
    }

    return deposit_dict


@router.post("/transactions", response_model=schemas.CollectionTransaction, status_code=status.HTTP_201_CREATED)
def create_collection_transaction(
    transaction_data: schemas.CollectionTransactionCreate,
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.write")),
):
    """Record a payment received for a delivered memo (adds to what was collected before)."""
    # Verify order exists
    order = db.query(models.Order).filter(
        models.Order.id == transaction_data.order_id
    ).with_for_update().first()
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )
    
    ensure_order_visible(db, user, order)

    # A delivery person always records their own collections.
    person_id = user.id if (user.role or "").lower() == "delivery" else transaction_data.collection_person_id
    collection_person = db.query(models.Employee).filter(models.Employee.id == person_id).first()

    if not collection_person:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection person not found"
        )

    if transaction_data.deposit_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collections are linked to a deposit when the deposit is created",
        )
    postponed = transaction_data.collection_type == models.CollectionTypeEnum.POSTPONED
    # Amounts due/pending are computed on the server; the client's total/pending are ignored.
    transaction = collection_service.add_collection(
        db, order, transaction_data.collected_amount, user,
        postponed=postponed,
        collection_person_id=collection_person.id,
        collection_date=transaction_data.collection_date,
        remarks=transaction_data.remarks,
        reason="Collection recorded",
    )
    if transaction is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nothing to record")
    order.collection_source = order.collection_source or "Web"

    db.commit()
    db.refresh(transaction)
    
    # Return with related data
    transaction_dict = {
        **transaction.__dict__,
        "order_number": order.order_number,
        "memo_number": order.memo_number,
        "customer_name": order.customer_name,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip()
    }
    
    return transaction_dict


@router.get("/transactions", response_model=List[schemas.CollectionTransaction])
def list_collection_transactions(
    collection_person_id: Optional[int] = Query(None),
    order_id: Optional[int] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.read")),
):
    """List all collection transactions with filters"""
    query = db.query(models.CollectionTransaction)
    query = query.join(models.Order, models.CollectionTransaction.order_id == models.Order.id)
    query = apply_depot_code_filter(query, user, models.Order.depot_code, db)
    
    if collection_person_id:
        query = query.filter(models.CollectionTransaction.collection_person_id == collection_person_id)
    
    if order_id:
        query = query.filter(models.CollectionTransaction.order_id == order_id)
    
    if start_date:
        query = query.filter(models.CollectionTransaction.collection_date >= start_date)
    
    if end_date:
        query = query.filter(models.CollectionTransaction.collection_date <= end_date)
    
    transactions = query.order_by(models.CollectionTransaction.created_at.desc()).all()
    
    result = []
    for transaction in transactions:
        order = db.query(models.Order).filter(
            models.Order.id == transaction.order_id
        ).first()
        
        collection_person = db.query(models.Employee).filter(
            models.Employee.id == transaction.collection_person_id
        ).first()
        
        transaction_dict = {
            **transaction.__dict__,
            "order_number": order.order_number if order else None,
            "memo_number": order.memo_number if order else None,
            "customer_name": order.customer_name if order else None,
            "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else ""
        }
        result.append(transaction_dict)
    
    return result


@router.get("/reports/collection-person/{collection_person_id}", response_model=schemas.CollectionReportResponse)
def get_collection_person_report(
    collection_person_id: int,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.read")),
):
    """Get collection report for a specific collection person"""
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == collection_person_id
    ).first()
    
    if not collection_person:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection person not found"
        )
    hide_foreign_depot(user, collection_person.depot_id)
    
    # Get all transactions for this person
    transaction_query = db.query(models.CollectionTransaction).filter(
        models.CollectionTransaction.collection_person_id == collection_person_id
    )
    
    if start_date:
        transaction_query = transaction_query.filter(
            models.CollectionTransaction.collection_date >= start_date
        )
    
    if end_date:
        transaction_query = transaction_query.filter(
            models.CollectionTransaction.collection_date <= end_date
        )
    
    transactions = transaction_query.all()
    
    # Get all deposits for this person
    deposit_query = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.collection_person_id == collection_person_id
    )
    
    if start_date:
        deposit_query = deposit_query.filter(
            models.CollectionDeposit.deposit_date >= start_date
        )
    
    if end_date:
        deposit_query = deposit_query.filter(
            models.CollectionDeposit.deposit_date <= end_date
        )
    
    deposits = deposit_query.all()
    
    # Calculate totals
    total_collected = sum(t.collected_amount for t in transactions)
    total_deposited = sum(d.deposit_amount for d in deposits)
    total_pending = sum(t.pending_amount for t in transactions)
    
    # Format deposits
    deposits_list = []
    for deposit in deposits:
        approver = None
        if deposit.approved_by:
            approver = db.query(models.Employee).filter(
                models.Employee.id == deposit.approved_by
            ).first()
        
        deposit_dict = {
            **deposit.__dict__,
            "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip(),
            "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else None
        }
        deposits_list.append(deposit_dict)
    
    # Format transactions
    transactions_list = []
    for transaction in transactions:
        order = db.query(models.Order).filter(
            models.Order.id == transaction.order_id
        ).first()
        
        transaction_dict = {
            **transaction.__dict__,
            "order_number": order.order_number if order else None,
            "memo_number": order.memo_number if order else None,
            "customer_name": order.customer_name if order else None,
            "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip()
        }
        transactions_list.append(transaction_dict)
    
    return {
        "collection_person_id": collection_person_id,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip(),
        "total_collected": total_collected,
        "total_deposited": total_deposited,
        "total_pending": total_pending,
        "transaction_count": len(transactions),
        "deposits": deposits_list,
        "transactions": transactions_list
    }


@router.get("/reports/all", response_model=List[schemas.CollectionReportResponse])
def get_all_collection_reports(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    user: models.Employee = Depends(require_permission("billing.read")),
):
    """Get collection reports for all collection persons"""
    # Get all unique collection person IDs from transactions
    collection_person_ids = db.query(
        models.CollectionTransaction.collection_person_id
    ).distinct().all()
    
    collection_person_ids = [cp_id[0] for cp_id in collection_person_ids]
    
    reports = []
    for person_id in collection_person_ids:
        person = db.query(models.Employee).filter(models.Employee.id == person_id).first()
        if not person:
            continue
        if not is_admin(user) and (not user.depot_id or person.depot_id != user.depot_id):
            continue
        report = get_collection_person_report(person_id, start_date, end_date, db, user)
        reports.append(report)
    
    return reports


@router.post("/deposits/{deposit_id}/receive-remaining", response_model=schemas.CollectionDeposit)
def receive_remaining_cash(
    deposit_id: int,
    received_amount: Decimal = Query(...),
    receipt_notes: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.Employee = Depends(require_auth),
):
    """Receive remaining cash from collection person at depot. The receiver is the logged-in user."""
    received_by = current_user.id
    if received_amount <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Received amount must be greater than zero"
        )
    deposit = db.query(models.CollectionDeposit).filter(
        models.CollectionDeposit.id == deposit_id
    ).first()
    
    if not deposit:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit not found"
        )
    _guard_deposit(db, current_user, deposit)
    
    if getattr(deposit, "rejected", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot receive remaining cash for a rejected deposit"
        )

    if deposit.remaining_amount == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No remaining amount to receive"
        )
    
    # Update remaining amount (reduce by received amount)
    if received_amount > deposit.remaining_amount:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Received amount ({received_amount}) exceeds remaining amount ({deposit.remaining_amount})"
        )
    
    deposit.remaining_amount = deposit.remaining_amount - received_amount
    
    # Add receipt notes
    if receipt_notes:
        deposit.notes = (deposit.notes or "") + f"\n[Remaining Cash Received] {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}: {received_amount} BDT received by employee ID {received_by}. Notes: {receipt_notes}"
    else:
        deposit.notes = (deposit.notes or "") + f"\n[Remaining Cash Received] {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}: {received_amount} BDT received by employee ID {received_by}."
    
    deposit.updated_at = datetime.utcnow()
    
    db.commit()
    db.refresh(deposit)
    
    collection_person = db.query(models.Employee).filter(
        models.Employee.id == deposit.collection_person_id
    ).first()
    
    approver = None
    if deposit.approved_by:
        approver = db.query(models.Employee).filter(
            models.Employee.id == deposit.approved_by
        ).first()
    
    receiver = db.query(models.Employee).filter(
        models.Employee.id == received_by
    ).first()
    
    deposit_dict = {
        **deposit.__dict__,
        "collection_person_name": f"{collection_person.first_name} {collection_person.last_name or ''}".strip() if collection_person else "",
        "approver_name": f"{approver.first_name} {approver.last_name or ''}".strip() if approver else None,
        "receiver_name": f"{receiver.first_name} {receiver.last_name or ''}".strip() if receiver else ""
    }
    
    return deposit_dict

