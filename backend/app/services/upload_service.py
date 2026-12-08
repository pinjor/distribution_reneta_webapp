"""Uploaded files: deposit slips, chemist photos and profile photos.

Files are checked by their content (not the name the client sends), limited in size,
stored under ``settings.upload_dir/<kind>/`` with a random name, and served only to
signed-in users through ``GET /api/files/<kind>/<name>``.
"""
from __future__ import annotations

import os
import re
import uuid

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

KINDS = ("deposit", "chemist", "profile")
_NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp|pdf)$")
_MEDIA = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "pdf": "application/pdf"}


def _sniff(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"%PDF-"):
        return "pdf"
    return None


def _folder(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown file type")
    return os.path.join(get_settings().upload_dir, kind)


def save(file: UploadFile, kind: str, *, images_only: bool = False) -> str:
    """Store the upload and return its URL (``/api/files/<kind>/<name>``)."""
    folder = _folder(kind)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The file is empty")
    if len(data) > limit:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"The file is larger than {get_settings().max_upload_mb} MB")
    ext = _sniff(data[:16])
    if ext is None or (images_only and ext == "pdf"):
        allowed = "JPG, PNG or WEBP image" if images_only else "JPG, PNG or WEBP image, or a PDF"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Upload a {allowed}")
    os.makedirs(folder, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(folder, name), "wb") as out:
        out.write(data)
    return f"/api/files/{kind}/{name}"


def path_of(kind: str, name: str) -> tuple[str, str]:
    """Absolute path and media type of a stored file (404 if the name is not one we issued)."""
    folder = _folder(kind)
    if not _NAME.match(name or ""):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return path, _MEDIA[name.rsplit(".", 1)[1]]


def is_our_url(url: str | None, kind: str) -> bool:
    if not url:
        return False
    prefix = f"/api/files/{kind}/"
    return url.startswith(prefix) and bool(_NAME.match(url[len(prefix):]))
