"""Codes for master data (customer, depot, company, vendor, employee, driver ...).

The web form shows the next code (PREFIX-NNNN) as a preview. If two people save at the same time
the preview can already be taken: an auto-format code is then replaced by the next free one
instead of failing. A code the user typed in another format must be unique, or the save is refused.
"""
import re
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.services.numbering_service import max_numeric_suffix


def assign_code(db: Session, column, prefix: str, requested: Optional[str], label: str) -> str:
    code = (requested or "").strip()
    auto = not code or re.fullmatch(rf"{re.escape(prefix)}-\d+", code) is not None
    if code and not db.query(column).filter(column == code).first():
        return code
    if not auto:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{label} code {code} already exists")
    number = max_numeric_suffix(db, column, f"{prefix}-") + 1
    candidate = f"{prefix}-{number:04d}"
    while db.query(column).filter(column == candidate).first():
        number += 1
        candidate = f"{prefix}-{number:04d}"
    return candidate
