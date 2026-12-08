"""Upload and view files (deposit slips, chemist and profile photos). Rules: app/services/upload_service.py."""
from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse

from app.core.deps import require_auth
from app.models import Employee
from app.services import upload_service

router = APIRouter()


@router.post("/{kind}")
def upload_file(kind: str, file: UploadFile = File(...), user: Employee = Depends(require_auth)):
    url = upload_service.save(file, kind, images_only=kind != "deposit")
    return {"url": url}


@router.get("/{kind}/{name}")
def get_file(kind: str, name: str, user: Employee = Depends(require_auth)):
    path, media_type = upload_service.path_of(kind, name)
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"})
