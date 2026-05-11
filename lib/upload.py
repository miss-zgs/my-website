import os
from pathlib import Path

from fastapi import UploadFile

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
MAX_SIZE = 2 * 1024 * 1024  # 2MB


class UploadError(Exception):
    pass


def validate_image(file: UploadFile):
    if file.content_type not in ALLOWED_TYPES:
        raise UploadError("Only JPEG, PNG, GIF, WebP images are allowed")


async def upload_avatar(user_id: str, file: UploadFile) -> dict:
    validate_image(file)

    content = await file.read()
    if len(content) > MAX_SIZE:
        raise UploadError("File size exceeds 2MB limit")

    ext = Path(file.filename).suffix if file.filename else ".jpg"
    filename = f"{user_id}{ext}"

    upload_dir = Path(os.getcwd()) / "public" / "uploads" / "avatars"
    upload_dir.mkdir(parents=True, exist_ok=True)

    filepath = upload_dir / filename
    filepath.write_bytes(content)

    url = f"/uploads/avatars/{filename}"
    return {"url": url, "filename": filename}
