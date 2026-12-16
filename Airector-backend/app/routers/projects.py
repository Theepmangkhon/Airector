import base64
import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.workflow import (
    CharacterUpdateInput,
    ProjectConfigInput,
    ProjectUpdateInput,
    SceneUpdateInput,
    StoryUpdateInput,
)
from app.services.ai_orchestrator import ai_orchestrator
from app.services.auth import get_current_user
from app.services.config_builder import ConfigurationBuilder
from app.services.db_repository import MEDIA_DIR, db_repo
from app.services.media_storage_manager import store_project_media
from app.services.prompt_builder import DynamicPromptGenerator
from app.services.storage_service import StorageConfigurationError

router = APIRouter(prefix="/api", tags=["projects-workflow"])


def _require_owned_project(project_id: str, user_id: str) -> Dict[str, Any]:
    project = db_repo.get_project(project_id, user_id)
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found or access denied.",
        )
    return project


def _save_data_url_asset(
    project_id: str,
    user_id: str,
    media_type: str,
    prefix: str,
    data_url: str,
) -> Dict[str, Any]:
    if not data_url.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Invalid image data URL.")
    header, b64 = data_url.split(",", 1)
    mime = header.split(";")[0].replace("data:", "") or "image/png"
    ext = ".jpg" if "jpeg" in mime else ".webp" if "webp" in mime else ".png"
    raw_bytes = base64.b64decode(b64)
    fname = f"{prefix}_{uuid.uuid4().hex[:8]}{ext}"

    try:
        return store_project_media(
            user_id=user_id,
            project_id=project_id,
            data=raw_bytes,
            original_filename=fname,
            mime_type=mime,
            asset_type=media_type,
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
        )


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
    try:
        cfg = ConfigurationBuilder.build(payload.model_dump())
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err))

    project = db_repo.create_project(current_user["user_id"], cfg)

    if payload.source_image_data_url:
        asset = _save_data_url_asset(
            project["project_id"],
            current_user["user_id"],
            "SOURCE_IMAGE",
            "source",
            payload.source_image_data_url,
        )
        project = db_repo.update_project(
            project["project_id"],
            current_user["user_id"],
            {
                "source_image_asset_id": asset["asset_id"],
                "thumbnail_url": asset["file_url"],
            },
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
# WORKFLOW STEP 2 & 3: STORY GENERATION, EDITING & APPROVAL
# ----------------------------------------------------------------------
@router.post("/projects/{project_id}/story/generate", status_code=status.HTTP_202_ACCEPTED)
async def start_story_generation(
    project_id: str,
    current_user: dict = Depends(get_current_user),
):
    project = _require_owned_project(project_id, current_user["user_id"])
    job = ai_orchestrator.start_story_generation(project)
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
    job = ai_orchestrator.start_character_generation(project)
    return {"job": job, "project_status": "GENERATING_CHARACTERS"}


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
    if ref_data_url:
        asset = _save_data_url_asset(
            project_id,
            current_user["user_id"],
            "CHARACTER_REF",
            f"char_{character_id}",
            ref_data_url,
        )
        updates["reference_asset_id"] = asset["asset_id"]
        updates["reference_image_url"] = asset["file_url"]
    elif ref_asset_id:
        asset = db_repo.get_media_asset(ref_asset_id, current_user["user_id"], resolve_presigned=True)
        if not asset or asset.get("project_id") != project_id:
            raise HTTPException(status_code=404, detail="Reference media asset not found for this project.")
        updates["reference_asset_id"] = asset["asset_id"]
        updates["reference_image_url"] = asset.get("file_url")

    updated = db_repo.update_character(character_id, story["story_id"], updates)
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
    new_job = ai_orchestrator.retry_failed_job(job, project)
    return {"job": new_job}
