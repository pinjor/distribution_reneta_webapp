"""Excel/CSV import: list kinds, download a template, preview a file, commit it (all-or-nothing).

Rules live in app/services/import_service.py. Each kind needs its own permission
(masters.write, admin.users or inventory.approve).
"""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.deps import require_auth
from app.core.permissions import permissions_for_role
from app.database import get_db
from app.models import Employee
from app.services import import_service as imports

router = APIRouter()
MAX_FILE_MB = 10


def _kind_for(user: Employee, key: str) -> imports.Kind:
    kind = imports.get_kind(key)
    if kind.permission not in permissions_for_role(user.role or "user"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"You cannot import {kind.label.lower()}")
    return kind


def _read(file: UploadFile, kind: imports.Kind) -> list[dict]:
    data = file.file.read(MAX_FILE_MB * 1024 * 1024 + 1)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file is empty")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"The file is larger than {MAX_FILE_MB} MB")
    return imports.read_rows(file.filename or "", data, expected=[c.name for c in kind.columns])


@router.get("")
def list_import_kinds(user: Employee = Depends(require_auth)):
    allowed = permissions_for_role(user.role or "user")
    return {"data": [imports.describe(k) for k in imports.KINDS.values() if k.permission in allowed]}


@router.get("/{kind}/template")
def download_template(kind: str, user: Employee = Depends(require_auth)):
    spec = _kind_for(user, kind)
    return Response(
        content="﻿" + imports.template_csv(spec),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{spec.key}_template.csv"'},
    )


@router.post("/{kind}/preview")
def preview_import(
    kind: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    spec = _kind_for(user, kind)
    rows = imports.validate(db, spec, _read(file, spec))
    db.rollback()  # preview never writes
    return {"type": spec.key, "file": file.filename, **imports.preview(rows)}


@router.post("/{kind}/commit")
def commit_import(
    kind: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: Employee = Depends(require_auth),
):
    spec = _kind_for(user, kind)
    try:
        rows = imports.validate(db, spec, _read(file, spec))
        summary = imports.commit(db, spec, rows, user, file.filename or "")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return summary
