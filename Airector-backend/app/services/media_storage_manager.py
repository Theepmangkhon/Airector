import threading
from pathlib import Path
from typing import Any, Dict, Optional

from app.services.db_repository import STORAGE_DIR, db_repo
from app.services.storage_paths import build_object_key, resolve_category
from app.services.storage_service import StorageServiceError, storage_service

_ASSET_LOCKS_GUARD = threading.Lock()
_ASSET_LOCKS: Dict[str, threading.Lock] = {}


def _get_asset_lock(asset_id: str) -> threading.Lock:
    with _ASSET_LOCKS_GUARD:
        lock = _ASSET_LOCKS.get(asset_id)
        if lock is None:
            lock = threading.Lock()
            _ASSET_LOCKS[asset_id] = lock
        return lock


class MediaOwnershipError(PermissionError):
    """Raised when the authenticated user does not own the target project or asset."""


def _infer_media_type(category: str, mime_type: str, explicit_media_type: Optional[str] = None) -> str:
    if explicit_media_type:
        return explicit_media_type
    if category == "audio" or (mime_type or "").startswith("audio/"):
        return "audio"
    if category == "videos" or (mime_type or "").startswith("video/"):
        return "video"
    if (mime_type or "") == "text/vtt":
        return "subtitle"
    if (mime_type or "") == "application/json":
        return "json"
    return "image"


def store_project_media(
    *,
    user_id: str,
    project_id: str,
    data: bytes,
    original_filename: str,
    mime_type: str,
    category: Optional[str] = None,
    asset_type: Optional[str] = None,
    media_type: Optional[str] = None,
    job_id: Optional[str] = None,
    duration_seconds: Optional[float] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    aspect_ratio: str = "16:9",
    metadata: Optional[Dict[str, Any]] = None,
    repo: Any = None,
    storage: Any = None,
) -> Dict[str, Any]:
    """
    Verify project ownership, upload bytes to MinIO under a strictly isolated key,
    and persist metadata in public.media_assets with orphan cleanup on DB failure.
    """
    db = repo or db_repo
    store = storage or storage_service

    project = db.get_project(project_id, user_id)
    if not project:
        raise MediaOwnershipError("Project not found or access denied.")

    resolved_cat = resolve_category(category=category, asset_type=asset_type)
    object_key = build_object_key(
        user_id=user_id,
        project_id=project_id,
        category=resolved_cat,
        original_filename=original_filename,
        version=1,
    )

    upload_meta = {
        "original_filename": Path(original_filename or "asset").name,
        "category": resolved_cat,
        "project_id": project_id,
    }
    upload_res = store.upload_bytes(
        object_key=object_key,
        data=data,
        content_type=mime_type,
        metadata=upload_meta,
    )

    db_meta = dict(metadata or {})
    db_meta.update(
        {
            "original_filename": Path(original_filename or "asset").name,
            "category": resolved_cat,
            "etag": upload_res.get("etag"),
        }
    )
    if asset_type:
        db_meta["asset_type"] = asset_type

    resolved_media_type = _infer_media_type(resolved_cat, mime_type, media_type)

    try:
        return db.create_media_asset(
            project_id=project_id,
            job_id=job_id,
            media_type=resolved_media_type,
            asset_name=Path(original_filename or "asset").name,
            mime_type=mime_type,
            object_key=upload_res["object_key"],
            file_url=None,
            file_size_bytes=upload_res["size_bytes"],
            duration_seconds=duration_seconds,
            width=width,
            height=height,
            aspect_ratio=aspect_ratio,
            metadata=db_meta,
            storage_provider="minio",
            bucket_name=upload_res["bucket_name"],
            checksum=upload_res["checksum"],
            asset_status="READY",
            version=1,
        )
    except Exception:
        # Compensating cleanup so failed DB inserts never leave orphaned MinIO objects
        try:
            store.delete_object(upload_res["object_key"])
        except Exception:
            pass
        raise


def replace_project_media(
    *,
    asset_id: str,
    user_id: str,
    data: bytes,
    original_filename: str,
    mime_type: str,
    metadata: Optional[Dict[str, Any]] = None,
    repo: Any = None,
    storage: Any = None,
) -> Optional[Dict[str, Any]]:
    """
    Safely replace an existing media asset with a new version:
    1. Verify ownership in DB.
    2. Upload new versioned object to MinIO.
    3. Update DB row (clean up new object if DB fails).
    4. Delete previous object only after DB commit succeeds.
    """
    db = repo or db_repo
    store = storage or storage_service

    with _get_asset_lock(asset_id):
        existing = db.get_media_asset(asset_id, user_id, resolve_presigned=False)
        if not existing:
            return None

        old_key = existing.get("object_key")
        old_provider = existing.get("storage_provider") or "local_storage"
        next_version = int(existing.get("version") or 1) + 1
        existing_meta = dict(existing.get("metadata") or {})
        category = existing_meta.get("category") or resolve_category(asset_type=existing_meta.get("asset_type"))

        new_key = build_object_key(
            user_id=user_id,
            project_id=existing["project_id"],
            category=category,
            original_filename=original_filename,
            version=next_version,
        )

        upload_res = store.upload_bytes(
            object_key=new_key,
            data=data,
            content_type=mime_type,
            metadata={
                "original_filename": Path(original_filename or "asset").name,
                "category": category,
                "version": next_version,
            },
        )

        merged_meta = {**existing_meta, **(metadata or {})}
        merged_meta["original_filename"] = Path(original_filename or "asset").name
        merged_meta["category"] = category
        merged_meta["etag"] = upload_res.get("etag")
        merged_meta["storage_provider"] = "minio"

        try:
            updated = db.update_media_asset(
                asset_id,
                user_id,
                {
                    "asset_name": Path(original_filename or "asset").name,
                    "mime_type": mime_type,
                    "bucket_name": upload_res["bucket_name"],
                    "object_key": upload_res["object_key"],
                    "public_url": None,
                    "file_size_bytes": upload_res["size_bytes"],
                    "checksum": upload_res["checksum"],
                    "storage_provider": "minio",
                    "asset_status": "READY",
                    "version": next_version,
                    "metadata_json": merged_meta,
                },
            )
            if not updated:
                raise RuntimeError("Asset ownership verification failed during update.")
        except Exception:
            try:
                store.delete_object(upload_res["object_key"])
            except Exception:
                pass
            raise

        if old_key and old_key != new_key:
            if old_provider == "minio":
                try:
                    store.delete_object(old_key)
                except StorageServiceError:
                    pass
            else:
                fpath = STORAGE_DIR / old_key
                if fpath.exists() and fpath.is_file():
                    try:
                        fpath.unlink()
                    except Exception:
                        pass

        return updated


def delete_project_media(
    *,
    asset_id: str,
    user_id: str,
    repo: Any = None,
    storage: Any = None,
) -> Optional[Dict[str, Any]]:
    """
    Safely delete a media asset:
    1. Confirm ownership and delete DB row first.
    2. Delete backing object from MinIO or local_storage only after DB confirmation.
    """
    db = repo or db_repo
    store = storage or storage_service

    with _get_asset_lock(asset_id):
        deleted = db.delete_media_asset(asset_id, user_id)
        if not deleted:
            return None

        key = deleted.get("object_key")
        provider = deleted.get("storage_provider") or "local_storage"
        if key:
            if provider == "minio":
                try:
                    store.delete_object(key)
                except StorageServiceError:
                    pass
            else:
                fpath = STORAGE_DIR / key
                if fpath.exists() and fpath.is_file():
                    try:
                        fpath.unlink()
                    except Exception:
                        pass
        return deleted
