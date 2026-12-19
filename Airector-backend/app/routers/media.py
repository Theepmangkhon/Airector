import json
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.services.auth import get_current_user
from app.services.db_repository import db_repo
from app.services.media_storage_manager import (
    MediaOwnershipError,
    delete_project_media,
    replace_project_media,
    store_project_media,
)
from app.services.storage_paths import ALLOWED_CATEGORIES
from app.services.storage_service import (
    StorageConfigurationError,
    StorageConnectionError,
    StorageServiceError,
    storage_service,
)

router = APIRouter(prefix="/api", tags=["Media Storage"])

_ALLOWED_MIME_TYPES: Dict[str, tuple[set[str], int]] = {
    # Images (25 MB)
    "image/png": ({".png"}, 25 * 1024 * 1024),
    "image/jpeg": ({".jpg", ".jpeg"}, 25 * 1024 * 1024),
    "image/webp": ({".webp"}, 25 * 1024 * 1024),
    "image/gif": ({".gif"}, 25 * 1024 * 1024),
    # Videos (250 MB)
    "video/mp4": ({".mp4"}, 250 * 1024 * 1024),
    "video/webm": ({".webm"}, 250 * 1024 * 1024),
    "video/quicktime": ({".mov"}, 250 * 1024 * 1024),
    # Audio (50 MB)
    "audio/wav": ({".wav"}, 50 * 1024 * 1024),
    "audio/x-wav": ({".wav"}, 50 * 1024 * 1024),
    "audio/mpeg": ({".mp3"}, 50 * 1024 * 1024),
    "audio/ogg": ({".ogg"}, 50 * 1024 * 1024),
    "audio/mp4": ({".m4a"}, 50 * 1024 * 1024),
    # Documents / Subtitles / JSON (10 MB)
    "text/vtt": ({".vtt"}, 10 * 1024 * 1024),
    "text/plain": ({".txt", ".srt", ".vtt"}, 10 * 1024 * 1024),
    "application/json": ({".json"}, 10 * 1024 * 1024),
    "application/pdf": ({".pdf"}, 10 * 1024 * 1024),
}


def _require_owned_project(project_id: str, user_id: str) -> Dict[str, Any]:
    project = db_repo.get_project(project_id, user_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or access denied.",
        )
    return project


def _validate_upload(file: UploadFile, raw_bytes: bytes) -> tuple[str, str]:
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    mime_type = (file.content_type or "").split(";")[0].strip().lower()
    if mime_type not in _ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported MIME type: {mime_type or 'unknown'}.",
        )

    allowed_exts, max_bytes = _ALLOWED_MIME_TYPES[mime_type]
    filename = Path((file.filename or "upload").replace("\\", "/")).name
    ext = Path(filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File extension '{ext or '(none)'}' does not match MIME type '{mime_type}'.",
        )

    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
        )

    # Magic-byte / structural sanity checks to reject spoofed payloads
    if mime_type == "image/png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid PNG file header.")
    if mime_type == "image/jpeg" and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid JPEG file header.")
    if mime_type == "image/gif" and not (raw_bytes.startswith(b"GIF87a") or raw_bytes.startswith(b"GIF89a")):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid GIF file header.")
    if mime_type == "image/webp" and not (len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid WEBP file header.")
    if mime_type == "application/json":
        try:
            json.loads(raw_bytes.decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Malformed JSON payload.")

    return filename, mime_type


def _handle_storage_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (StorageConfigurationError, StorageConnectionError, StorageServiceError)):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Object storage unavailable: {exc}",
        )
    if isinstance(exc, MediaOwnershipError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    if isinstance(exc, ValueError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Media operation failed.",
    )


@router.get("/storage/health", summary="Check MinIO storage health")
async def get_storage_health():
    return storage_service.health_check()


@router.post(
    "/projects/{project_id}/media/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Upload media asset to project storage",
)
async def upload_project_media(
    project_id: str,
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    asset_type: Optional[str] = Form(None),
    aspect_ratio: str = Form("16:9"),
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])

    if category and category.strip().strip("/").lower() not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid storage category. Allowed: {', '.join(ALLOWED_CATEGORIES)}.",
        )

    raw_bytes = await file.read()
    filename, mime_type = _validate_upload(file, raw_bytes)

    try:
        asset = store_project_media(
            user_id=current_user["user_id"],
            project_id=project_id,
            data=raw_bytes,
            original_filename=filename,
            mime_type=mime_type,
            category=category,
            asset_type=asset_type,
            aspect_ratio=aspect_ratio,
        )
        return {"asset": asset}
    except Exception as exc:
        raise _handle_storage_error(exc) from exc


@router.get(
    "/projects/{project_id}/media",
    summary="List media assets for a project with pagination and filtering",
)
async def list_project_media(
    project_id: str,
    media_type: Optional[str] = Query(None, description="Filter by media type (image, video, audio, subtitle, json)"),
    category: Optional[str] = Query(None, description="Filter by storage category"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    assets = db_repo.list_project_assets(
        project_id=project_id,
        media_type=media_type,
        category=category,
        resolve_presigned=True,
        limit=limit,
        offset=offset,
    )
    total = db_repo.count_project_assets(
        project_id=project_id,
        media_type=media_type,
        category=category,
    )
    return {
        "assets": assets,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/media/{asset_id}", summary="Get media asset metadata")
async def get_media_metadata(
    asset_id: str,
    current_user: dict = Depends(get_current_user),
):
    asset = db_repo.get_media_asset(asset_id, current_user["user_id"], resolve_presigned=True)
    if not asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media asset not found or access denied.",
        )
    return {"asset": asset}


@router.get("/media/{asset_id}/download-url", summary="Generate short-lived download URL")
async def get_media_download_url(
    asset_id: str,
    expires_in: Optional[int] = Query(None, ge=60, le=3600),
    download: bool = Query(False),
    current_user: dict = Depends(get_current_user),
):
    asset = db_repo.get_media_asset(asset_id, current_user["user_id"], resolve_presigned=False)
    if not asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media asset not found or access denied.",
        )

    provider = asset.get("storage_provider") or "local_storage"
    if provider == "minio":
        disposition = None
        if download:
            safe_name = Path(asset.get("asset_name") or "download").name.replace('"', "")
            disposition = f'attachment; filename="{safe_name}"'
        try:
            url = storage_service.generate_presigned_get_url(
                asset["object_key"],
                expires_seconds=expires_in,
                response_content_disposition=disposition,
            )
        except Exception as exc:
            raise _handle_storage_error(exc) from exc
        resolved_expiry = expires_in or storage_service.config.presigned_url_expiry
        return {
            "asset_id": asset_id,
            "download_url": url,
            "expires_in": min(resolved_expiry, 3600),
            "storage_provider": "minio",
        }

    # Legacy local_storage compatibility
    return {
        "asset_id": asset_id,
        "download_url": asset.get("public_url") or asset.get("file_url"),
        "expires_in": None,
        "storage_provider": "local_storage",
    }


@router.put("/media/{asset_id}/replace", summary="Replace an existing media asset safely")
async def replace_media_asset(
    asset_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    raw_bytes = await file.read()
    filename, mime_type = _validate_upload(file, raw_bytes)

    try:
        updated = replace_project_media(
            asset_id=asset_id,
            user_id=current_user["user_id"],
            data=raw_bytes,
            original_filename=filename,
            mime_type=mime_type,
        )
    except Exception as exc:
        raise _handle_storage_error(exc) from exc

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media asset not found or access denied.",
        )
    return {"asset": updated}


@router.delete("/media/{asset_id}", summary="Delete media asset from database and storage")
async def delete_media_asset(
    asset_id: str,
    current_user: dict = Depends(get_current_user),
):
    try:
        deleted = delete_project_media(
            asset_id=asset_id,
            user_id=current_user["user_id"],
        )
    except Exception as exc:
        raise _handle_storage_error(exc) from exc

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media asset not found or access denied.",
        )
    return {"deleted": True, "asset_id": asset_id}


@router.get(
    "/projects/{project_id}/references/characters",
    summary="Retrieve character reference images for a project",
)
async def get_character_references(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    characters = db_repo.get_characters(story["story_id"]) if story else []
    assets = db_repo.list_project_assets(
        project_id=project_id,
        category="references/characters",
        resolve_presigned=True,
    )
    asset_map = {a["asset_id"]: a for a in assets}

    char_refs = []
    for ch in characters:
        ref_asset_id = ch.get("reference_asset_id")
        linked = asset_map.get(ref_asset_id) if ref_asset_id else None
        if not linked and ref_asset_id:
            linked = db_repo.get_media_asset(ref_asset_id, current_user["user_id"], resolve_presigned=True)
        resolved_url = (linked.get("file_url") if linked else None) or ch.get("reference_image_url")

        sprite_asset_id = ch.get("sprite_sheet_asset_id")
        linked_sprite = asset_map.get(sprite_asset_id) if sprite_asset_id else None
        if not linked_sprite and sprite_asset_id:
            linked_sprite = db_repo.get_media_asset(sprite_asset_id, current_user["user_id"], resolve_presigned=True)
        resolved_sprite_url = (linked_sprite.get("file_url") if linked_sprite else None) or ch.get("sprite_sheet_image_url")

        char_refs.append(
            {
                "character_id": ch["character_id"],
                "character_name": ch["character_name"],
                "role": ch.get("role"),
                "approval_status": ch.get("approval_status"),
                "reference_asset_id": ref_asset_id,
                "reference_image_url": resolved_url,
                "sprite_sheet_asset_id": sprite_asset_id,
                "sprite_sheet_image_url": resolved_sprite_url,
            }
        )

    return {
        "project_id": project_id,
        "characters": char_refs,
        "assets": assets,
    }


@router.get(
    "/projects/{project_id}/references/scenes",
    summary="Retrieve scene reference images for a project",
)
async def get_scene_references(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    ref_assets = db_repo.list_project_assets(
        project_id=project_id,
        category="references/scenes",
        resolve_presigned=True,
    )
    scenes = db_repo.get_scenes_with_dialogues(project_id)
    scene_items = [
        {
            "scene_id": sc["scene_id"],
            "scene_number": sc["scene_number"],
            "title": sc["title"],
            "image_asset_id": sc.get("image_asset_id"),
            "image_url": sc.get("image_url"),
            "generation_status": sc.get("generation_status"),
        }
        for sc in scenes
    ]
    return {
        "project_id": project_id,
        "scenes": scene_items,
        "assets": ref_assets,
    }
