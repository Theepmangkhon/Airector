import base64
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.workflow import (
    CharacterImageInput,
    CharacterUpdateInput,
    ProjectConfigInput,
    ProjectUpdateInput,
    SceneUpdateInput,
    StoryUpdateInput,
)
from app.prompts.visual_styles import list_visual_styles
from app.services.ai_guard import (
    DailySpendingLimitExceededError,
    MaxRetriesExceededError,
    ai_usage_tracker,
)
from app.services.ai_orchestrator import ai_orchestrator
from app.services.auth import get_current_user
from app.services.config_builder import ConfigurationBuilder
from app.services.db_repository import MEDIA_DIR, db_repo
from app.services.media_storage_manager import delete_project_media, store_project_media
from app.services.prompt_builder import DynamicPromptGenerator
from app.services.storage_service import StorageConfigurationError

router = APIRouter(prefix="/api", tags=["projects-workflow"])

MIN_CHARACTER_IMAGES = 1
MAX_CHARACTER_IMAGES = 5
_MAX_IMAGE_BYTES = 25 * 1024 * 1024
_ALLOWED_IMAGE_MIMES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


def _require_owned_project(project_id: str, user_id: str) -> Dict[str, Any]:
    project = db_repo.get_project(project_id, user_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or access denied.",
        )
    return project


def _validate_image_bytes(raw_bytes: bytes, mime: str) -> None:
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(raw_bytes) > _MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Image exceeds the maximum allowed size of 25 MB.",
        )
    if mime == "image/png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=415, detail="Invalid PNG image header.")
    if mime == "image/jpeg" and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=415, detail="Invalid JPEG image header.")
    if mime == "image/gif" and not (
        raw_bytes.startswith(b"GIF87a") or raw_bytes.startswith(b"GIF89a")
    ):
        raise HTTPException(status_code=415, detail="Invalid GIF image header.")
    if mime == "image/webp" and not (
        len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    ):
        raise HTTPException(status_code=415, detail="Invalid WEBP image header.")


def _save_data_url_asset(
    project_id: str,
    user_id: str,
    media_type: str,
    prefix: str,
    data_url: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not data_url or not data_url.startswith("data:image/") or "," not in data_url:
        raise HTTPException(status_code=400, detail="Invalid image data URL.")
    header, b64 = data_url.split(",", 1)
    mime = header.split(";")[0].replace("data:", "").strip().lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in _ALLOWED_IMAGE_MIMES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported image format '{mime or 'unknown'}'. Allowed: PNG, JPEG, WEBP, GIF.",
        )
    try:
        raw_bytes = base64.b64decode(b64, validate=False)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Base64 image data.")
    _validate_image_bytes(raw_bytes, mime)

    ext = _ALLOWED_IMAGE_MIMES[mime]
    fname = f"{prefix}_{uuid.uuid4().hex[:8]}{ext}"

    try:
        return store_project_media(
            user_id=user_id,
            project_id=project_id,
            data=raw_bytes,
            original_filename=fname,
            mime_type=mime,
            asset_type=media_type,
            metadata=metadata,
        )
    except StorageConfigurationError:
        # Preserve local_storage fallback only when MinIO credentials are not yet configured
        proj_dir = MEDIA_DIR / project_id
        proj_dir.mkdir(parents=True, exist_ok=True)
        fpath = proj_dir / fname
        fpath.write_bytes(raw_bytes)
        file_url = f"/storage/media/{project_id}/{fname}"
        return db_repo.create_media_asset(
            project_id=project_id,
            media_type=media_type,
            asset_name=fname,
            mime_type=mime,
            object_key=f"media/{project_id}/{fname}",
            file_url=file_url,
            file_size_bytes=len(raw_bytes),
            metadata=metadata,
        )


def _resolve_project_char_refs(project: Dict[str, Any], user_id: str) -> list[Dict[str, Any]]:
    refs = project.get("character_references") or []
    resolved: list[Dict[str, Any]] = []
    for idx, item in enumerate(refs):
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        aid = entry.get("asset_id")
        if aid:
            asset = db_repo.get_media_asset(aid, user_id, resolve_presigned=True)
            if asset and asset.get("project_id") == project["project_id"]:
                entry["image_url"] = asset.get("file_url") or entry.get("image_url")
        entry.setdefault("order", idx)
        resolved.append(entry)
    return resolved


@router.get("/visual-styles")
async def get_available_visual_styles():
    return {"visual_styles": list_visual_styles()}


@router.get("/ai/usage")
async def get_ai_usage_summary(current_user: dict = Depends(get_current_user)):
    return ai_usage_tracker.get_summary(user_id=current_user["user_id"])


@router.post("/config/preview-prompt")
async def preview_dynamic_prompt(payload: ProjectConfigInput):
    try:
        cfg = ConfigurationBuilder.build(payload.model_dump())
        prompt_bundle = DynamicPromptGenerator.build_story_prompt(cfg)
        return {
            "configuration": cfg,
            "prompt_preview": prompt_bundle,
        }
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))


@router.get("/projects")
async def list_user_projects(current_user: dict = Depends(get_current_user)):
    projects = db_repo.list_projects(current_user["user_id"])
    return {"projects": projects}


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectConfigInput,
    current_user: dict = Depends(get_current_user),
):
    if len(payload.character_images or []) > MAX_CHARACTER_IMAGES:
        raise HTTPException(
            status_code=422,
            detail=f"You can upload a maximum of {MAX_CHARACTER_IMAGES} character reference images per project.",
        )

    try:
        cfg = ConfigurationBuilder.build(payload.model_dump())
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))

    project = db_repo.create_project(current_user["user_id"], cfg)
    saved_refs: list[Dict[str, Any]] = []
    project_updates: Dict[str, Any] = {}

    if payload.character_images:
        for idx, char_img in enumerate(payload.character_images):
            char_name = (char_img.character_name or "").strip() or f"Character {idx + 1}"
            if char_img.image_data_url:
                asset = _save_data_url_asset(
                    project["project_id"],
                    current_user["user_id"],
                    "CHARACTER_REF",
                    f"i2v_char_{idx + 1}",
                    char_img.image_data_url,
                    metadata={"character_name": char_name, "reference_type": "character_reference", "order": idx},
                )
                saved_refs.append({
                    "id": char_img.id or str(uuid.uuid4()),
                    "character_name": char_name,
                    "asset_id": asset["asset_id"],
                    "image_url": asset["file_url"],
                    "order": idx,
                })
            elif char_img.asset_id:
                asset = db_repo.get_media_asset(char_img.asset_id, current_user["user_id"], resolve_presigned=True)
                if not asset or asset.get("project_id") != project["project_id"]:
                    raise HTTPException(status_code=404, detail=f"Reference asset not found for '{char_name}'.")
                saved_refs.append({
                    "id": char_img.id or str(uuid.uuid4()),
                    "character_name": char_name,
                    "asset_id": asset["asset_id"],
                    "image_url": asset.get("file_url"),
                    "order": idx,
                })
            elif char_img.image_url:
                saved_refs.append({
                    "id": char_img.id or str(uuid.uuid4()),
                    "character_name": char_name,
                    "asset_id": None,
                    "image_url": char_img.image_url,
                    "order": idx,
                })

        if saved_refs:
            project_updates["character_references"] = saved_refs
            first = saved_refs[0]
            if first.get("asset_id"):
                project_updates["source_image_asset_id"] = first["asset_id"]
            if first.get("image_url"):
                project_updates["thumbnail_url"] = first["image_url"]
    elif payload.source_image_data_url:
        asset = _save_data_url_asset(
            project["project_id"],
            current_user["user_id"],
            "SOURCE_IMAGE",
            "source",
            payload.source_image_data_url,
            metadata={"character_name": payload.main_character or "Character 1", "reference_type": "character_reference", "order": 0},
        )
        project_updates["source_image_asset_id"] = asset["asset_id"]
        project_updates["thumbnail_url"] = asset["file_url"]
        project_updates["character_references"] = [
            {
                "id": str(uuid.uuid4()),
                "character_name": (payload.main_character or "").strip() or "Character 1",
                "asset_id": asset["asset_id"],
                "image_url": asset["file_url"],
                "order": 0,
            }
        ]

    if project_updates:
        project = db_repo.update_project(
            project["project_id"],
            current_user["user_id"],
            project_updates,
        )

    return {"project": project}


@router.get("/projects/{project_id}")
async def get_project_bundle(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    bundle = db_repo.get_full_project_bundle(project_id, current_user["user_id"])
    if not bundle:
        raise HTTPException(status_code=404, detail="Project not found or access denied.")
    return bundle


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: str,
    payload: ProjectUpdateInput,
    current_user: dict = Depends(get_current_user),
):
    existing = _require_owned_project(project_id, current_user["user_id"])
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}

    if "target_duration_minutes" in updates:
        merged = {**existing, **updates}
        cfg = ConfigurationBuilder.build(merged)
        updates["target_duration_minutes"] = cfg["target_duration_minutes"]
        updates["max_duration_minutes"] = cfg["max_duration_minutes"]

    updated = db_repo.update_project(project_id, current_user["user_id"], updates)
    return {"project": updated}


@router.delete("/projects/{project_id}")
async def delete_project(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    deleted = db_repo.delete_project(project_id, current_user["user_id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Project not found or access denied.")
    return {"deleted": True, "project_id": project_id}


# ----------------------------------------------------------------------
# PROJECT-LEVEL CHARACTER REFERENCE IMAGES (IMAGE TO VIDEO: 1-5 IMAGES)
# ----------------------------------------------------------------------
@router.get("/projects/{project_id}/character-references")
async def list_project_character_references(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    refs = _resolve_project_char_refs(project, current_user["user_id"])
    return {
        "project_id": project_id,
        "character_references": refs,
        "count": len(refs),
        "max_limit": MAX_CHARACTER_IMAGES,
        "min_required": MIN_CHARACTER_IMAGES,
    }


@router.post("/projects/{project_id}/character-references", status_code=status.HTTP_201_CREATED)
async def add_project_character_reference(
    project_id: str,
    payload: CharacterImageInput,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    existing_refs = list(project.get("character_references") or [])
    if len(existing_refs) >= MAX_CHARACTER_IMAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Maximum limit of {MAX_CHARACTER_IMAGES} character reference images reached for this project.",
        )

    idx = len(existing_refs)
    char_name = (payload.character_name or "").strip() or f"Character {idx + 1}"
    new_entry: Dict[str, Any] = {
        "id": payload.id or str(uuid.uuid4()),
        "character_name": char_name,
        "asset_id": None,
        "image_url": None,
        "order": idx,
    }

    if payload.image_data_url:
        asset = _save_data_url_asset(
            project_id,
            current_user["user_id"],
            "CHARACTER_REF",
            f"i2v_char_{idx + 1}",
            payload.image_data_url,
            metadata={"character_name": char_name, "reference_type": "character_reference", "order": idx},
        )
        new_entry["asset_id"] = asset["asset_id"]
        new_entry["image_url"] = asset["file_url"]
    elif payload.asset_id:
        asset = db_repo.get_media_asset(payload.asset_id, current_user["user_id"], resolve_presigned=True)
        if not asset or asset.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Reference media asset not found for this project.")
        new_entry["asset_id"] = asset["asset_id"]
        new_entry["image_url"] = asset.get("file_url")
    elif payload.image_url:
        new_entry["image_url"] = payload.image_url
    else:
        raise HTTPException(status_code=400, detail="An image file, asset_id, or image_url is required.")

    existing_refs.append(new_entry)
    updates: Dict[str, Any] = {"character_references": existing_refs}
    if not project.get("source_image_asset_id") and new_entry.get("asset_id"):
        updates["source_image_asset_id"] = new_entry["asset_id"]
    if not project.get("thumbnail_url") and new_entry.get("image_url"):
        updates["thumbnail_url"] = new_entry["image_url"]

    db_repo.update_project(project_id, current_user["user_id"], updates)
    return {
        "character_reference": new_entry,
        "character_references": existing_refs,
        "count": len(existing_refs),
        "max_limit": MAX_CHARACTER_IMAGES,
    }


@router.put("/projects/{project_id}/character-references/{ref_id}")
async def update_project_character_reference(
    project_id: str,
    ref_id: str,
    payload: CharacterImageInput,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    refs = list(project.get("character_references") or [])
    target_idx = next((i for i, r in enumerate(refs) if isinstance(r, dict) and r.get("id") == ref_id), None)
    if target_idx is None:
        raise HTTPException(status_code=404, detail="Character reference image not found.")

    entry = dict(refs[target_idx])
    old_asset_id = entry.get("asset_id")
    if payload.character_name is not None and payload.character_name.strip():
        entry["character_name"] = payload.character_name.strip()

    if payload.image_data_url:
        asset = _save_data_url_asset(
            project_id,
            current_user["user_id"],
            "CHARACTER_REF",
            f"i2v_char_{target_idx + 1}",
            payload.image_data_url,
            metadata={"character_name": entry.get("character_name"), "reference_type": "character_reference", "order": target_idx},
        )
        entry["asset_id"] = asset["asset_id"]
        entry["image_url"] = asset["file_url"]
        if old_asset_id and old_asset_id != asset["asset_id"]:
            try:
                delete_project_media(asset_id=old_asset_id, user_id=current_user["user_id"])
            except Exception:
                pass
    elif payload.asset_id and payload.asset_id != old_asset_id:
        asset = db_repo.get_media_asset(payload.asset_id, current_user["user_id"], resolve_presigned=True)
        if not asset or asset.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Reference media asset not found for this project.")
        entry["asset_id"] = asset["asset_id"]
        entry["image_url"] = asset.get("file_url")
    elif payload.image_url and not payload.image_data_url and not payload.asset_id:
        entry["image_url"] = payload.image_url

    refs[target_idx] = entry
    updates: Dict[str, Any] = {"character_references": refs}
    if target_idx == 0:
        if entry.get("asset_id"):
            updates["source_image_asset_id"] = entry["asset_id"]
        if entry.get("image_url"):
            updates["thumbnail_url"] = entry["image_url"]
    db_repo.update_project(project_id, current_user["user_id"], updates)
    return {
        "character_reference": entry,
        "character_references": refs,
        "count": len(refs),
    }


@router.delete("/projects/{project_id}/character-references/{ref_id}")
async def delete_project_character_reference(
    project_id: str,
    ref_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    refs = list(project.get("character_references") or [])
    target = next((r for r in refs if isinstance(r, dict) and r.get("id") == ref_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Character reference image not found.")

    remaining = [
        {**r, "order": idx}
        for idx, r in enumerate(r for r in refs if not (isinstance(r, dict) and r.get("id") == ref_id))
    ]
    updates: Dict[str, Any] = {"character_references": remaining}
    if remaining:
        updates["source_image_asset_id"] = remaining[0].get("asset_id")
        updates["thumbnail_url"] = remaining[0].get("image_url")
    else:
        updates["source_image_asset_id"] = None
        updates["thumbnail_url"] = None

    db_repo.update_project(project_id, current_user["user_id"], updates)
    if target.get("asset_id"):
        try:
            delete_project_media(asset_id=target["asset_id"], user_id=current_user["user_id"])
        except Exception:
            pass
    return {
        "deleted": True,
        "id": ref_id,
        "character_references": remaining,
        "count": len(remaining),
    }


# ----------------------------------------------------------------------
# WORKFLOW STEP 2 & 3: STORY GENERATION, EDITING & APPROVAL
# ----------------------------------------------------------------------
@router.post("/projects/{project_id}/story/generate", status_code=status.HTTP_202_ACCEPTED)
async def start_story_generation(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    if str(project.get("generation_mode") or "").strip().lower() in {"image to video", "image_to_video"}:
        refs = project.get("character_references") or []
        has_legacy = bool(project.get("source_image_asset_id") or project.get("thumbnail_url"))
        if not refs and not has_legacy:
            raise HTTPException(
                status_code=422,
                detail="Image to Video requires at least 1 character reference image.",
            )
    if str(project.get("project_status") or "").upper() == "GENERATING_STORY":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Story generation is already in progress for this project.",
        )
    try:
        job = ai_orchestrator.start_story_generation(project)
    except DailySpendingLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    return {"job": job, "project_status": "GENERATING_STORY"}


@router.put("/projects/{project_id}/story")
async def update_story(
    project_id: str,
    payload: StoryUpdateInput,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.update_story_and_chapters(project_id, payload.model_dump())
    if not story:
        raise HTTPException(status_code=404, detail="Story not found for this project.")
    return {"story": story}


@router.post("/projects/{project_id}/story/approve")
async def approve_story(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.approve_story(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found for this project.")
    return {"story": story, "approved": True}


# ----------------------------------------------------------------------
# WORKFLOW STEP 4: CHARACTER DESIGN, EDITING & APPROVAL
# ----------------------------------------------------------------------
@router.post("/projects/{project_id}/characters/generate", status_code=status.HTTP_202_ACCEPTED)
async def start_character_generation(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story or story.get("approval_status") != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Story must be approved before generating characters.",
        )
    if str(project.get("project_status") or "").upper() == "GENERATING_CHARACTERS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Character generation is already in progress for this project.",
        )
    try:
        job = ai_orchestrator.start_character_generation(project)
    except DailySpendingLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    return {"job": job, "project_status": "GENERATING_CHARACTERS"}


@router.post("/projects/{project_id}/characters/{character_id}/regenerate", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_single_character(
    project_id: str,
    character_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")
    chars = db_repo.get_characters(story["story_id"])
    if not any(c["character_id"] == character_id for c in chars):
        raise HTTPException(status_code=404, detail="Character not found.")
    job = ai_orchestrator.start_single_character_regeneration(project, character_id, target="both")
    return {"job": job, "target": "both", "character_id": character_id}


@router.post("/projects/{project_id}/characters/{character_id}/regenerate-image", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_character_reference_image(
    project_id: str,
    character_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")
    chars = db_repo.get_characters(story["story_id"])
    if not any(c["character_id"] == character_id for c in chars):
        raise HTTPException(status_code=404, detail="Character not found.")
    job = ai_orchestrator.start_single_character_regeneration(project, character_id, target="reference")
    return {"job": job, "target": "reference", "character_id": character_id}


@router.post("/projects/{project_id}/characters/{character_id}/regenerate-sprite-sheet", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_character_sprite_sheet(
    project_id: str,
    character_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")
    chars = db_repo.get_characters(story["story_id"])
    if not any(c["character_id"] == character_id for c in chars):
        raise HTTPException(status_code=404, detail="Character not found.")
    job = ai_orchestrator.start_single_character_regeneration(project, character_id, target="sprite_sheet")
    return {"job": job, "target": "sprite_sheet", "character_id": character_id}


@router.post(
    "/projects/{project_id}/characters/{character_id}/views/{view_key}/regenerate",
    status_code=status.HTTP_202_ACCEPTED,
)
async def regenerate_character_reference_view(
    project_id: str,
    character_id: str,
    view_key: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")
    chars = db_repo.get_characters(story["story_id"])
    if not any(c["character_id"] == character_id for c in chars):
        raise HTTPException(status_code=404, detail="Character not found.")
    try:
        job = ai_orchestrator.start_single_character_view_regeneration(project, character_id, view_key)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except DailySpendingLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    return {"job": job, "view_key": view_key, "character_id": character_id}


@router.put("/projects/{project_id}/characters/{character_id}")
async def update_character(
    project_id: str,
    character_id: str,
    payload: CharacterUpdateInput,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")

    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    ref_data_url = updates.pop("reference_image_data_url", None)
    ref_asset_id = updates.get("reference_asset_id")
    sprite_data_url = updates.pop("sprite_sheet_image_data_url", None)
    sprite_asset_id = updates.get("sprite_sheet_asset_id")
    if ref_data_url:
        asset = _save_data_url_asset(
            project_id,
            current_user["user_id"],
            "CHARACTER_REF",
            f"char_{character_id}",
            ref_data_url,
            metadata={"character_id": character_id, "reference_type": "character_reference"},
        )
        updates["reference_asset_id"] = asset["asset_id"]
        updates["reference_image_url"] = asset["file_url"]
    elif ref_asset_id:
        asset = db_repo.get_media_asset(ref_asset_id, current_user["user_id"], resolve_presigned=True)
        if not asset or asset.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Reference media asset not found for this project.")
        updates["reference_asset_id"] = asset["asset_id"]
        updates["reference_image_url"] = asset.get("file_url")

    if sprite_data_url:
        sprite_asset = _save_data_url_asset(
            project_id,
            current_user["user_id"],
            "CHARACTER_REF",
            f"char_{character_id}_sprite",
            sprite_data_url,
            metadata={"character_id": character_id, "reference_type": "sprite_sheet"},
        )
        updates["sprite_sheet_asset_id"] = sprite_asset["asset_id"]
        updates["sprite_sheet_image_url"] = sprite_asset["file_url"]
    elif sprite_asset_id:
        sprite_asset = db_repo.get_media_asset(sprite_asset_id, current_user["user_id"], resolve_presigned=True)
        if not sprite_asset or sprite_asset.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Sprite sheet media asset not found for this project.")
        updates["sprite_sheet_asset_id"] = sprite_asset["asset_id"]
        updates["sprite_sheet_image_url"] = sprite_asset.get("file_url")

    try:
        updated = db_repo.update_character(character_id, story["story_id"], updates)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="Character not found.")
    return {"character": updated}


@router.post("/projects/{project_id}/characters/approve")
async def approve_characters(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found.")
    chars = db_repo.approve_characters(story["story_id"])
    if not chars:
        raise HTTPException(status_code=409, detail="No characters found to approve.")
    return {"characters": chars, "approved": True}


# ----------------------------------------------------------------------
# WORKFLOW STEP 5: SCRIPT GENERATION & SCENE EDITING
# ----------------------------------------------------------------------
@router.post("/projects/{project_id}/script/generate", status_code=status.HTTP_202_ACCEPTED)
async def start_script_generation(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    story = db_repo.get_story_with_chapters(project_id)
    if not story or story.get("approval_status") != "APPROVED":
        raise HTTPException(status_code=409, detail="Story must be approved before script generation.")
    chars = db_repo.get_characters(story["story_id"])
    if not chars or any(c.get("approval_status") != "APPROVED" for c in chars):
        raise HTTPException(status_code=409, detail="All characters must be approved before script generation.")

    job = ai_orchestrator.start_script_generation(project)
    return {"job": job, "project_status": "GENERATING_SCRIPT"}


@router.put("/projects/{project_id}/scenes/{scene_id}")
async def update_scene(
    project_id: str,
    scene_id: str,
    payload: SceneUpdateInput,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    updates = {k: v for k, v in payload.model_dump().items() if v is not None and k != "revision_note"}

    if "duration_seconds" in updates:
        scenes = db_repo.get_scenes_with_dialogues(project_id)
        total = sum(
            float(updates["duration_seconds"]) if s["scene_id"] == scene_id else float(s["duration_seconds"])
            for s in scenes
        )
        max_sec = float(project.get("max_duration_minutes") or (project["target_duration_minutes"] * 1.15)) * 60.0
        if total > max_sec:
            raise HTTPException(
                status_code=422,
                detail=f"Total scene duration ({total:.0f}s) exceeds 115% limit ({max_sec:.0f}s).",
            )

    updated = db_repo.update_scene(scene_id, project_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Scene not found.")
    return {"scene": updated}


# ----------------------------------------------------------------------
# WORKFLOW STEP 6 & 7: SCENE PRODUCTION & VIDEO ASSEMBLY
# ----------------------------------------------------------------------
@router.post("/projects/{project_id}/scenes/produce", status_code=status.HTTP_202_ACCEPTED)
async def start_scene_production(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    scenes = db_repo.get_scenes_with_dialogues(project_id)
    if not scenes:
        raise HTTPException(status_code=409, detail="Generate script and scenes before producing scenes.")
    job = ai_orchestrator.start_scene_production(project)
    return {"job": job, "project_status": "GENERATING_SCENES"}


@router.post("/projects/{project_id}/scenes/{scene_id}/regenerate", status_code=status.HTTP_202_ACCEPTED)
async def regenerate_single_scene(
    project_id: str,
    scene_id: str,
    payload: Optional[SceneUpdateInput] = None,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    note = payload.revision_note if payload and payload.revision_note else ""
    job = ai_orchestrator.start_scene_production(project, scene_id=scene_id, revision_note=note)
    return {"job": job, "project_status": "GENERATING_SCENES"}


@router.post("/projects/{project_id}/scenes/{scene_id}/generate-video", status_code=status.HTTP_202_ACCEPTED)
async def generate_scene_video(
    project_id: str,
    scene_id: str,
    duration: int = 5,
    resolution: str = "768P",
    payload: Optional[SceneUpdateInput] = None,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    scenes = db_repo.get_scenes_with_dialogues(project_id)
    if not any(s["scene_id"] == scene_id for s in scenes):
        raise HTTPException(status_code=404, detail="Scene not found.")
    note = payload.revision_note if payload and payload.revision_note else ""
    try:
        job = ai_orchestrator.start_scene_video_generation(
            project,
            scene_id=scene_id,
            duration=duration,
            resolution=resolution,
            revision_note=note,
        )
    except DailySpendingLimitExceededError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    return {"job": job, "provider": "fal.ai", "scene_id": scene_id}


@router.post("/projects/{project_id}/assemble", status_code=status.HTTP_202_ACCEPTED)
async def assemble_final_video(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    scenes = db_repo.get_scenes_with_dialogues(project_id)
    if not scenes:
        raise HTTPException(status_code=409, detail="Scenes are required before assembling final video.")
    job = ai_orchestrator.start_video_assembly(project)
    return {"job": job, "project_status": "ASSEMBLING_VIDEO"}


# ----------------------------------------------------------------------
# ASYNC JOBS & RECOVERY
# ----------------------------------------------------------------------
@router.get("/jobs/{job_id}")
async def get_generation_job(
    job_id: str,
    current_user: dict = Depends(get_current_user),
):
    job = db_repo.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Generation job not found.")
    _require_owned_project(job["project_id"], current_user["user_id"])
    return {"job": job}


@router.post("/jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_generation_job(
    job_id: str,
    current_user: dict = Depends(get_current_user),
):
    job = db_repo.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Generation job not found.")
    project = _require_owned_project(job["project_id"], current_user["user_id"])
    try:
        new_job = ai_orchestrator.retry_failed_job(job, project)
    except (DailySpendingLimitExceededError, MaxRetriesExceededError) as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    return {"job": new_job}
