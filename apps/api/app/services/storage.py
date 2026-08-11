"""Object storage with presigned uploads, plus a local-filesystem fallback.

Files never travel through the API: the browser uploads straight to S3 with a
short-lived presigned URL, and downloads are presigned too, so nothing is
publicly addressable by default.
"""

from __future__ import annotations

import mimetypes
import re
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.errors import ValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_CONTENT_TYPES = {
    "image/jpeg", "image/png", "image/webp", "image/avif", "image/heic",
    "application/pdf",
    "application/json", "application/geo+json",
    "application/zip", "application/x-zip-compressed",
    "application/vnd.google-earth.kml+xml", "application/vnd.google-earth.kmz",
    "application/xml", "text/xml", "text/csv", "text/plain",
    "image/tiff",
}  # fmt: skip

DANGEROUS_EXTENSIONS = {
    ".exe", ".sh", ".bat", ".cmd", ".com", ".scr", ".msi", ".dll", ".so",
    ".js", ".jsx", ".php", ".py", ".rb", ".pl", ".jar", ".apk", ".htaccess",
}  # fmt: skip

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(slots=True)
class PresignedUpload:
    upload_url: str
    file_key: str
    fields: dict[str, str]
    expires_in: int
    method: str = "PUT"


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    name = _SAFE_NAME.sub("_", name).strip("._") or "file"
    return name[:180]


def validate_upload(filename: str, content_type: str | None, size_bytes: int | None) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix in DANGEROUS_EXTENSIONS:
        raise ValidationError(
            f"El tipo de archivo '{suffix}' no está permitido.", code="file_type_forbidden"
        )
    if content_type and content_type.split(";")[0].strip() not in ALLOWED_CONTENT_TYPES:
        raise ValidationError(
            f"El tipo de contenido '{content_type}' no está permitido.",
            code="content_type_forbidden",
        )
    if size_bytes is not None and size_bytes > settings.max_upload_bytes:
        raise ValidationError(
            f"El archivo supera el tamaño máximo de {settings.MAX_UPLOAD_MB} MB.",
            code="file_too_large",
        )


def build_key(organization_id: uuid.UUID, scope: str, filename: str) -> str:
    """Keys are tenant-prefixed so a misconfigured policy still isolates data."""
    today = date.today()
    safe = sanitize_filename(filename)
    return f"org/{organization_id}/{scope}/{today:%Y/%m}/{uuid.uuid4().hex}-{safe}"


class StorageBackend:
    def presign_upload(self, key: str, content_type: str | None) -> PresignedUpload:
        raise NotImplementedError

    def presign_download(self, key: str, filename: str | None = None) -> str:
        raise NotImplementedError

    def put_object(self, key: str, data: bytes, content_type: str | None = None) -> str:
        raise NotImplementedError

    def get_object(self, key: str) -> bytes:
        raise NotImplementedError

    def delete_object(self, key: str) -> None:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError


class S3Storage(StorageBackend):
    def __init__(self) -> None:
        import boto3
        from botocore.config import Config

        self._client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.S3_ACCESS_KEY or None,
            aws_secret_access_key=settings.S3_SECRET_KEY or None,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        self._bucket = settings.S3_BUCKET

    def presign_upload(self, key: str, content_type: str | None) -> PresignedUpload:
        params: dict[str, Any] = {"Bucket": self._bucket, "Key": key}
        if content_type:
            params["ContentType"] = content_type
        url = self._client.generate_presigned_url(
            "put_object", Params=params, ExpiresIn=settings.S3_PRESIGN_EXPIRE_SECONDS
        )
        return PresignedUpload(
            upload_url=url,
            file_key=key,
            fields={"Content-Type": content_type} if content_type else {},
            expires_in=settings.S3_PRESIGN_EXPIRE_SECONDS,
        )

    def presign_download(self, key: str, filename: str | None = None) -> str:
        params: dict[str, Any] = {"Bucket": self._bucket, "Key": key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return self._client.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=settings.S3_PRESIGN_EXPIRE_SECONDS
        )

    def put_object(self, key: str, data: bytes, content_type: str | None = None) -> str:
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return key

    def get_object(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return bytes(response["Body"].read())

    def delete_object(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError:
            return False
        return True


class LocalStorage(StorageBackend):
    """Development fallback. Uploads go through the API's /uploads/direct route."""

    def __init__(self) -> None:
        self._root = Path(settings.LOCAL_STORAGE_DIR).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        target = (self._root / key).resolve()
        # Defend against path traversal in a key coming from a request.
        if not str(target).startswith(str(self._root)):
            raise ValidationError("Ruta de archivo no válida.", code="invalid_key")
        return target

    def presign_upload(self, key: str, content_type: str | None) -> PresignedUpload:
        return PresignedUpload(
            upload_url=f"{settings.API_V1_PREFIX}/uploads/direct?key={key}",
            file_key=key,
            fields={"Content-Type": content_type} if content_type else {},
            expires_in=settings.S3_PRESIGN_EXPIRE_SECONDS,
            method="PUT",
        )

    def presign_download(self, key: str, filename: str | None = None) -> str:
        suffix = f"&filename={filename}" if filename else ""
        return f"{settings.API_V1_PREFIX}/uploads/download?key={key}{suffix}"

    def put_object(self, key: str, data: bytes, content_type: str | None = None) -> str:  # noqa: ARG002
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def get_object(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise ValidationError("El archivo no existe.", code="file_not_found")
        return path.read_bytes()

    def delete_object(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


_backend: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _backend
    if _backend is None:
        if settings.S3_ENDPOINT_URL or settings.S3_ACCESS_KEY:
            try:
                _backend = S3Storage()
                logger.info("storage_backend_selected", extra={"backend": "s3"})
            except Exception as exc:
                logger.warning("s3_unavailable_falling_back", extra={"error": str(exc)})
                _backend = LocalStorage()
        else:
            _backend = LocalStorage()
            logger.info("storage_backend_selected", extra={"backend": "local"})
    return _backend


def guess_content_type(filename: str) -> str:
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"
