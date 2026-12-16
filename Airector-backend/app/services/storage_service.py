import hashlib
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger("airector.storage")

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_ROOT / ".env"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_MAX_PRESIGNED_EXPIRY_SECONDS = 7 * 24 * 3600


class StorageServiceError(Exception):
    """Base exception for object storage failures."""


class StorageConfigurationError(StorageServiceError):
    """Raised when required MinIO configuration or credentials are missing."""


class StorageConnectionError(StorageServiceError):
    """Raised when MinIO is unreachable or refuses connections."""


class StorageObjectNotFoundError(StorageServiceError):
    """Raised when the requested object or bucket does not exist."""


def _read_env_file_value(key: str) -> str:
    if not ENV_PATH.exists():
        return ""
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip('"').strip("'")
    return ""


def _get_env(key: str, default: str = "") -> str:
    val = os.getenv(key)
    if val is not None and val != "":
        return val.strip()
    file_val = _read_env_file_value(key)
    return file_val if file_val != "" else default


def _normalize_endpoint(raw_endpoint: str, raw_secure: str) -> tuple[str, bool]:
    secure = raw_secure.strip().lower() in _TRUE_VALUES
    endpoint = (raw_endpoint or "localhost:9000").strip()
    if endpoint.startswith("http://") or endpoint.startswith("https://"):
        parsed = urlparse(endpoint)
        if parsed.scheme == "https":
            secure = True
        endpoint = parsed.netloc or parsed.path
    return endpoint.rstrip("/"), secure


def _validate_object_key(object_key: str) -> str:
    if not object_key or not isinstance(object_key, str):
        raise ValueError("Object key must be a non-empty string.")
    if "\x00" in object_key or "\\" in object_key:
        raise ValueError("Object key contains invalid characters.")
    cleaned = object_key.strip().lstrip("/")
    if not cleaned:
        raise ValueError("Object key cannot be empty.")
    parts = cleaned.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Object key contains invalid path segments.")
    return cleaned


def _sanitize_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if not metadata:
        return {}
    sanitized: Dict[str, str] = {}
    for key, value in metadata.items():
        if value is None:
            continue
        safe_key = "".join(c if c.isalnum() or c in "-_" else "-" for c in str(key).lower()).strip("-")
        if not safe_key:
            continue
        # S3 user metadata values must be ASCII strings
        safe_val = str(value).encode("ascii", errors="ignore").decode("ascii").strip()
        if safe_val:
            sanitized[safe_key] = safe_val[:256]
    return sanitized


def _error_code(exc: ClientError) -> str:
    return str(exc.response.get("Error", {}).get("Code", ""))


def _is_not_found(exc: ClientError) -> bool:
    code = _error_code(exc)
    status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"NoSuchKey", "NoSuchBucket", "NotFound", "404"} or status_code == 404


@dataclass(frozen=True)
class MinIOConfig:
    endpoint: str
    access_key: str
    secret_key: str
    bucket_name: str
    secure: bool
    presigned_url_expiry: int

    @property
    def endpoint_url(self) -> str:
        scheme = "https" if self.secure else "http"
        return f"{scheme}://{self.endpoint}"

    @classmethod
    def from_env(cls) -> "MinIOConfig":
        raw_endpoint = _get_env("MINIO_ENDPOINT", "localhost:9000")
        raw_secure = _get_env("MINIO_SECURE", "false")
        endpoint, secure = _normalize_endpoint(raw_endpoint, raw_secure)
        bucket_name = _get_env("MINIO_BUCKET_NAME", "airector-media") or "airector-media"
        try:
            expiry = int(_get_env("MINIO_PRESIGNED_URL_EXPIRY", "3600"))
        except ValueError:
            expiry = 3600
        expiry = max(1, min(expiry, _MAX_PRESIGNED_EXPIRY_SECONDS))
        return cls(
            endpoint=endpoint,
            access_key=_get_env("MINIO_ACCESS_KEY", ""),
            secret_key=_get_env("MINIO_SECRET_KEY", ""),
            bucket_name=bucket_name,
            secure=secure,
            presigned_url_expiry=expiry,
        )


class StorageService:
    """Reusable MinIO AIStor S3-compatible object storage service."""

    def __init__(
        self,
        config: Optional[MinIOConfig] = None,
        client: Optional[Any] = None,
    ) -> None:
        self._explicit_config = config
        self._client = client
        self._bucket_verified = False

    @property
    def config(self) -> MinIOConfig:
        return self._explicit_config or MinIOConfig.from_env()

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        cfg = self.config
        if not cfg.access_key or not cfg.secret_key:
            raise StorageConfigurationError(
                "MinIO credentials are not configured (MINIO_ACCESS_KEY / MINIO_SECRET_KEY)."
            )
        self._client = boto3.client(
            "s3",
            endpoint_url=cfg.endpoint_url,
            aws_access_key_id=cfg.access_key,
            aws_secret_access_key=cfg.secret_key,
            region_name="us-east-1",
            config=BotoConfig(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )
        return self._client

    def reset_client(self) -> None:
        """Reset cached client and bucket verification state."""
        self._client = None
        self._bucket_verified = False

    def ensure_bucket_exists(self) -> bool:
        """Ensure the configured private bucket exists without setting any public policy."""
        client = self._get_client()
        bucket = self.config.bucket_name
        try:
            client.head_bucket(Bucket=bucket)
            self._bucket_verified = True
            return True
        except ClientError as exc:
            if _is_not_found(exc):
                try:
                    client.create_bucket(Bucket=bucket)
                    self._bucket_verified = True
                    return True
                except ClientError as create_exc:
                    raise StorageServiceError(
                        f"MinIO S3 error creating bucket '{bucket}': {_error_code(create_exc)}"
                    ) from create_exc
            raise StorageServiceError(
                f"MinIO S3 error verifying bucket '{bucket}': {_error_code(exc)}"
            ) from exc
        except (BotoCoreError, Exception) as exc:
            raise StorageConnectionError(
                f"Unable to connect to MinIO at {self.config.endpoint}: {type(exc).__name__}"
            ) from exc

    def health_check(self) -> Dict[str, Any]:
        """Check MinIO connectivity and private bucket availability without exposing secrets."""
        cfg = self.config
        base = {
            "provider": "minio",
            "endpoint": cfg.endpoint,
            "bucket": cfg.bucket_name,
            "secure": cfg.secure,
        }
        try:
            self.ensure_bucket_exists()
            return {**base, "status": "healthy", "bucket_exists": True}
        except StorageConfigurationError as exc:
            return {**base, "status": "unconfigured", "bucket_exists": False, "error": str(exc)}
        except StorageServiceError as exc:
            return {**base, "status": "unhealthy", "bucket_exists": False, "error": str(exc)}
        except Exception as exc:
            return {**base, "status": "unhealthy", "bucket_exists": False, "error": f"{type(exc).__name__}: {exc}"}

    def upload_bytes(
        self,
        object_key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Upload raw bytes to MinIO under a validated object key."""
        clean_key = _validate_object_key(object_key)
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("Upload data must be bytes.")
        payload = bytes(data)
        client = self._get_client()
        if not self._bucket_verified:
            self.ensure_bucket_exists()

        bucket = self.config.bucket_name
        checksum = hashlib.sha256(payload).hexdigest()
        safe_meta = _sanitize_metadata(metadata)
        try:
            put_kwargs: Dict[str, Any] = {
                "Bucket": bucket,
                "Key": clean_key,
                "Body": payload,
                "ContentType": content_type or "application/octet-stream",
            }
            if safe_meta:
                put_kwargs["Metadata"] = safe_meta
            result = client.put_object(**put_kwargs)
            etag = result.get("ETag", "")
            if isinstance(etag, str):
                etag = etag.strip('"')
            return {
                "storage_provider": "minio",
                "bucket_name": bucket,
                "object_key": clean_key,
                "etag": etag or None,
                "size_bytes": len(payload),
                "checksum": checksum,
                "content_type": content_type or "application/octet-stream",
            }
        except ClientError as exc:
            logger.warning("MinIO upload failed: bucket=%s code=%s", bucket, _error_code(exc))
            raise StorageServiceError(f"MinIO upload failed ({_error_code(exc)}).") from exc
        except StorageServiceError:
            raise
        except Exception as exc:
            logger.warning("MinIO upload connection error: endpoint=%s err=%s", self.config.endpoint, type(exc).__name__)
            raise StorageConnectionError(f"MinIO upload connection error: {type(exc).__name__}") from exc

    def download_bytes(self, object_key: str) -> bytes:
        """Download object bytes from MinIO."""
        clean_key = _validate_object_key(object_key)
        client = self._get_client()
        bucket = self.config.bucket_name
        body = None
        try:
            response = client.get_object(Bucket=bucket, Key=clean_key)
            body = response["Body"]
            return body.read()
        except ClientError as exc:
            if _is_not_found(exc):
                raise StorageObjectNotFoundError(f"Object not found: {clean_key}") from exc
            raise StorageServiceError(f"MinIO download failed ({_error_code(exc)}).") from exc
        except Exception as exc:
            raise StorageConnectionError(f"MinIO download connection error: {type(exc).__name__}") from exc
        finally:
            if body is not None and hasattr(body, "close"):
                body.close()

    def delete_object(self, object_key: str) -> bool:
        """Delete an object from MinIO."""
        clean_key = _validate_object_key(object_key)
        client = self._get_client()
        bucket = self.config.bucket_name
        try:
            client.delete_object(Bucket=bucket, Key=clean_key)
            return True
        except ClientError as exc:
            if _is_not_found(exc):
                return False
            raise StorageServiceError(f"MinIO delete failed ({_error_code(exc)}).") from exc
        except Exception as exc:
            raise StorageConnectionError(f"MinIO delete connection error: {type(exc).__name__}") from exc

    def object_exists(self, object_key: str) -> bool:
        """Return True if object exists in MinIO, False otherwise."""
        clean_key = _validate_object_key(object_key)
        client = self._get_client()
        bucket = self.config.bucket_name
        try:
            client.head_object(Bucket=bucket, Key=clean_key)
            return True
        except ClientError as exc:
            if _is_not_found(exc):
                return False
            raise StorageServiceError(f"MinIO stat failed ({_error_code(exc)}).") from exc
        except Exception as exc:
            raise StorageConnectionError(f"MinIO stat connection error: {type(exc).__name__}") from exc

    def stat_object(self, object_key: str) -> Dict[str, Any]:
        """Return object metadata from MinIO."""
        clean_key = _validate_object_key(object_key)
        client = self._get_client()
        bucket = self.config.bucket_name
        try:
            stat = client.head_object(Bucket=bucket, Key=clean_key)
            etag = stat.get("ETag", "")
            if isinstance(etag, str):
                etag = etag.strip('"')
            return {
                "bucket_name": bucket,
                "object_key": clean_key,
                "size_bytes": int(stat.get("ContentLength") or 0),
                "content_type": stat.get("ContentType"),
                "etag": etag or None,
                "last_modified": stat.get("LastModified"),
                "metadata": stat.get("Metadata") or {},
            }
        except ClientError as exc:
            if _is_not_found(exc):
                raise StorageObjectNotFoundError(f"Object not found: {clean_key}") from exc
            raise StorageServiceError(f"MinIO stat failed ({_error_code(exc)}).") from exc
        except Exception as exc:
            raise StorageConnectionError(f"MinIO stat connection error: {type(exc).__name__}") from exc

    def generate_presigned_get_url(
        self,
        object_key: str,
        expires_seconds: Optional[int] = None,
        response_content_disposition: Optional[str] = None,
    ) -> str:
        """Generate a short-lived presigned GET URL for a private MinIO object."""
        clean_key = _validate_object_key(object_key)
        expiry = expires_seconds if expires_seconds is not None else self.config.presigned_url_expiry
        if expiry < 1 or expiry > _MAX_PRESIGNED_EXPIRY_SECONDS:
            raise ValueError(f"Expiry must be between 1 and {_MAX_PRESIGNED_EXPIRY_SECONDS} seconds.")
        client = self._get_client()
        bucket = self.config.bucket_name
        params: Dict[str, Any] = {"Bucket": bucket, "Key": clean_key}
        if response_content_disposition:
            params["ResponseContentDisposition"] = response_content_disposition
        try:
            return client.generate_presigned_url(
                "get_object",
                Params=params,
                ExpiresIn=int(expiry),
            )
        except ClientError as exc:
            raise StorageServiceError(f"MinIO presigned URL generation failed ({_error_code(exc)}).") from exc
        except Exception as exc:
            raise StorageConnectionError(f"MinIO presigned URL error: {type(exc).__name__}") from exc


storage_service = StorageService()
