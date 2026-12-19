import asyncio
import base64
import hashlib
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.prompts.act_illustration import build_act_storyboard_prompt
from app.prompts.visual_styles import (
    REFERENCE_VIEW_PROMPTS,
    build_character_portrait_prompt,
    build_character_reference_view_prompt,
    build_character_sprite_sheet_prompt,
    normalize_visual_style,
)
from app.services.ai_guard import ai_usage_tracker, is_dry_run
from app.services.fal_service import bytes_to_data_uri, fal_service
from app.services.reference_sheet_composer import (
    SHEET_VIEW_ORDER,
    VIEW_KEY_TO_ASSET_ROLE,
    VIEW_KEY_TO_LABEL,
    compose_reference_sheet,
)
from app.services.ai_agents import (
    AICharacterDesigner,
    AIEditor,
    AIScriptwriter,
    AIStoryDirector,
)
from app.services.db_repository import db_repo, utc_now
from app.services.gemini_service import gemini_service
from app.services.media_storage_manager import replace_project_media, store_project_media
from app.services.provider_adapters import get_provider_adapter
from app.services.reference_media_service import reference_media_service


class AIOrchestrator:
    """
    Central coordinator for all asynchronous AI generation stages:
    Story -> Character Design -> Scriptwriter -> Scene Production -> Video Assembly.
    """

    def __init__(self) -> None:
        self._tasks: Dict[str, asyncio.Task] = {}

    def _spawn(self, job_id: str, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks[job_id] = task
        task.add_done_callback(lambda _t: self._tasks.pop(job_id, None))

    def _get_active_job(self, project_id: str, job_type: str) -> Optional[Dict[str, Any]]:
        """Return an in-flight job of the given type to prevent duplicate concurrent requests."""
        try:
            jobs = db_repo.list_project_jobs(project_id)
        except Exception:
            return None
        for j in jobs or []:
            if j.get("job_type") == job_type and str(j.get("job_status") or "").upper() in {"QUEUED", "PROCESSING"}:
                return j
        return None

    # ------------------------------------------------------------------
    # 1. STORY GENERATION
    # ------------------------------------------------------------------
    def start_story_generation(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        active = self._get_active_job(project_id, "STORY_GENERATION")
        if active:
            return active
        db_repo.update_project(project_id, None, {
            "project_status": "GENERATING_STORY",
            "failed_stage": None,
            "error_message": None,
        })
        job = db_repo.create_job(
            project_id=project_id,
            job_type="STORY_GENERATION",
            provider_name="gemini",
            input_payload={"generation_mode": project["generation_mode"], "visual_style": project["visual_style"]},
            retry_count=retry_count,
        )
        self._spawn(job["job_id"], self._run_story_job(job["job_id"], project_id))
        return job

    async def _run_story_job(self, job_id: str, project_id: str) -> None:
        try:
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                progress_percent=35,
                started_at=utc_now(),
                event_message="AI Story Director analyzing configuration and generating plot",
            )
            project = db_repo.get_project_internal(project_id)
            if not project:
                raise RuntimeError("Project not found.")

            project_char_refs = reference_media_service.get_project_character_references(
                project_id=project_id,
                user_id=project["user_id"],
            )
            gemini_adapter = get_provider_adapter("gemini")
            ref_payload = gemini_adapter.prepare_reference_payload(
                project_char_refs,
                include_labels=True,
            )
            if ref_payload.get("warning"):
                db_repo.update_job(
                    job_id,
                    event_message=f"Warning: {ref_payload['warning']}",
                )

            story_data = await AIStoryDirector.generate(
                project,
                reference_parts=ref_payload["parts"] or None,
                character_ref_labels=ref_payload["included_labels"] or None,
            )
            saved_story = db_repo.save_generated_story(project_id, story_data)

            db_repo.update_project(project_id, None, {
                "project_status": "STORY_REVIEW",
                "failed_stage": None,
                "error_message": None,
            })
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"story_id": saved_story["story_id"], "title": saved_story["title"]},
                event_message="Story generated and ready for review",
            )
        except Exception as exc:
            msg = str(exc) or "Story generation failed."
            db_repo.update_project(project_id, None, {
                "project_status": "FAILED",
                "failed_stage": "STORY_GENERATION",
                "error_message": msg,
            })
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="STORY_ERROR",
                error_message=msg,
                event_message=f"Story generation failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 2. CHARACTER DESIGN
    # ------------------------------------------------------------------
    def start_character_generation(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        active = self._get_active_job(project_id, "CHARACTER_DESIGN")
        if active:
            return active
        db_repo.update_project(project_id, None, {
            "project_status": "GENERATING_CHARACTERS",
            "failed_stage": None,
            "error_message": None,
        })
        job = db_repo.create_job(
            project_id=project_id,
            job_type="CHARACTER_DESIGN",
            provider_name="gemini",
            retry_count=retry_count,
        )
        self._spawn(job["job_id"], self._run_character_job(job["job_id"], project_id))
        return job

    async def _run_character_job(self, job_id: str, project_id: str) -> None:
        try:
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                progress_percent=40,
                started_at=utc_now(),
                event_message="AI Character Designer building character profiles and visual traits",
            )
            project = db_repo.get_project_internal(project_id)
            story = db_repo.get_story_with_chapters(project_id)
            if not project or not story:
                raise RuntimeError("Approved story is required before character design.")

            project_char_refs = reference_media_service.get_project_character_references(
                project_id=project_id,
                user_id=project["user_id"],
            )
            gemini_adapter = get_provider_adapter("gemini")
            ref_payload = gemini_adapter.prepare_reference_payload(
                project_char_refs,
                include_labels=True,
            )
            if ref_payload.get("warning"):
                db_repo.update_job(
                    job_id,
                    event_message=f"Warning: {ref_payload['warning']}",
                )

            chars = await AICharacterDesigner.generate(
                project,
                story,
                reference_parts=ref_payload["parts"] or None,
                character_ref_labels=ref_payload["included_labels"] or None,
            )

            # Preserve uploaded Image-to-Video character reference images by name or order.
            # Otherwise generate real Character Reference Images via Gemini image API.
            uploaded_list = project.get("character_references") or []
            uploaded_by_name = {
                str(item.get("character_name") or "").strip().lower(): item
                for item in uploaded_list
                if isinstance(item, dict) and item.get("character_name")
            }
            normalized_style = normalize_visual_style(project.get("visual_style"))
            image_errors: List[str] = []

            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                event_message="Generating Character Images",
            )

            for idx, c in enumerate(chars):
                name_key = str(c.get("character_name") or "").strip().lower()
                matched_upload = uploaded_by_name.get(name_key)
                if not matched_upload and idx < len(uploaded_list):
                    matched_upload = uploaded_list[idx]

                if matched_upload and (matched_upload.get("asset_id") or matched_upload.get("image_url")):
                    c["reference_asset_id"] = matched_upload.get("asset_id")
                    c["reference_image_url"] = matched_upload.get("image_url")
                    continue

                try:
                    portrait_prompt = build_character_portrait_prompt(
                        visual_style=normalized_style,
                        character=c,
                    )
                    img_bytes, mime, model_used = await fal_service.generate_image(
                        prompt=portrait_prompt,
                        aspect_ratio="1:1",
                        user_id=project["user_id"],
                        project_id=project_id,
                        job_id=job_id,
                    )
                    ext = ".jpg" if "jpeg" in mime else ".png"
                    fname = f"char_{idx + 1}_{uuid.uuid4().hex[:8]}{ext}"
                    asset = store_project_media(
                        user_id=project["user_id"],
                        project_id=project_id,
                        data=img_bytes,
                        original_filename=fname,
                        mime_type=mime,
                        asset_type="CHARACTER_REF",
                        job_id=job_id,
                        aspect_ratio="1:1",
                        metadata={
                            "character_name": c["character_name"],
                            "reference_type": "character_portrait",
                            "visual_style": normalized_style,
                            "model": model_used,
                        },
                    )
                    c["reference_asset_id"] = asset["asset_id"]
                    c["reference_image_url"] = asset.get("file_url")
                except Exception as img_exc:
                    c["reference_asset_id"] = None
                    c["reference_image_url"] = None
                    image_errors.append(f"{c['character_name']} portrait: {img_exc}")

            # Default workflow: generate ONE canonical Character Master Portrait per character.
            # Do NOT automatically generate 6 reference views or mandatory sprite sheets.
            # Existing optional/legacy reference-view endpoints remain available on demand.
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                event_message="Character Master Portraits ready",
            )

            saved_chars = db_repo.save_characters(story["story_id"], chars)
            db_repo.update_project(project_id, None, {
                "project_status": "CHARACTER_REVIEW",
                "failed_stage": None,
                "error_message": "; ".join(image_errors) if image_errors else None,
            })
            completion_msg = (
                f"Designed {len(saved_chars)} characters with master portrait(s) ready for review"
                if not image_errors
                else f"Designed {len(saved_chars)} characters with {len(image_errors)} portrait error(s): {image_errors[0]}"
            )
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={
                    "character_count": len(saved_chars),
                    "image_errors": image_errors,
                    "sprite_sheet_auto_generated": False,
                },
                event_message=completion_msg,
            )
        except Exception as exc:
            msg = str(exc) or "Character design failed."
            db_repo.update_project(project_id, None, {
                "project_status": "FAILED",
                "failed_stage": "CHARACTER_DESIGN",
                "error_message": msg,
            })
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="CHARACTER_ERROR",
                error_message=msg,
                event_message=f"Character design failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 2b. 6-VIEW TURNAROUND GENERATION & PROGRAMMATIC 3x2 SHEET COMPOSER
    # ------------------------------------------------------------------
    def _load_existing_view_bytes(
        self,
        *,
        project_id: str,
        user_id: str,
        character_id: Optional[str],
        character_name: str,
    ) -> Dict[str, bytes]:
        """Load any already-saved individual view bytes from MinIO for reuse during retry/recompose."""
        result: Dict[str, bytes] = {}
        try:
            assets = db_repo.list_project_assets(
                project_id=project_id,
                category="references/characters",
                resolve_presigned=False,
            )
        except Exception:
            return result

        cname = str(character_name or "").strip().lower()
        latest_by_view: Dict[str, Dict[str, Any]] = {}
        for a in assets or []:
            meta = a.get("metadata") or {}
            if not isinstance(meta, dict):
                continue
            vkey = meta.get("view_key")
            if vkey not in VIEW_KEY_TO_ASSET_ROLE:
                continue
            mcid = meta.get("character_id")
            mcname = str(meta.get("character_name") or "").strip().lower()
            if (mcid and character_id and mcid == character_id) or (not mcid and cname and mcname == cname):
                prev = latest_by_view.get(vkey)
                if not prev or str(a.get("created_at") or "") >= str(prev.get("created_at") or ""):
                    latest_by_view[vkey] = a

        for vkey, asset in latest_by_view.items():
            try:
                ref = reference_media_service.get_reference_by_asset_id(
                    asset_id=asset["asset_id"],
                    user_id=user_id,
                    project_id=project_id,
                    label=f"{character_name} ({vkey})",
                    role="character",
                )
                result[vkey] = ref.data
            except Exception:
                continue
        return result

    async def _generate_character_views_and_sheet(
        self,
        *,
        project: Dict[str, Any],
        character: Dict[str, Any],
        normalized_style: str,
        job_id: str,
        file_prefix: str,
        character_id: Optional[str] = None,
        only_view: Optional[str] = None,
        reuse_existing: bool = True,
    ) -> tuple[Optional[Dict[str, Any]], Dict[str, Dict[str, Any]], List[str]]:
        """
        Generate the 6 individual turnaround views (or a single view when `only_view` is set),
        store each view separately in MinIO, compose a clean 3x2 reference sheet with Pillow,
        and save `character_reference_sheet` to MinIO + PostgreSQL.
        """
        project_id = project["project_id"]
        user_id = project["user_id"]
        char_name = character.get("character_name") or "Character"

        portrait_data_uri = None
        portrait_hash = None
        if character.get("reference_asset_id"):
            try:
                portrait_ref = reference_media_service.get_reference_by_asset_id(
                    asset_id=character["reference_asset_id"],
                    user_id=user_id,
                    project_id=project_id,
                    label=char_name,
                    role="character",
                )
                portrait_data_uri = bytes_to_data_uri(portrait_ref.data, portrait_ref.mime_type)
                portrait_hash = hashlib.sha256(portrait_ref.data).hexdigest()
            except Exception:
                portrait_data_uri = None
                portrait_hash = None

        existing_bytes: Dict[str, bytes] = {}
        if reuse_existing:
            existing_bytes = self._load_existing_view_bytes(
                project_id=project_id,
                user_id=user_id,
                character_id=character_id,
                character_name=char_name,
            )

        view_bytes_map: Dict[str, Optional[bytes]] = {k: existing_bytes.get(k) for k in SHEET_VIEW_ORDER}
        view_assets: Dict[str, Dict[str, Any]] = {}
        view_errors: List[str] = []

        target_views = (only_view,) if only_view else SHEET_VIEW_ORDER

        for vkey in target_views:
            if only_view is None and reuse_existing and view_bytes_map.get(vkey):
                continue

            role_name = VIEW_KEY_TO_ASSET_ROLE[vkey]
            spec = REFERENCE_VIEW_PROMPTS[vkey]
            view_strength = float(spec.get("strength", 0.85))
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                event_message=f"Generating {VIEW_KEY_TO_LABEL[vkey]} ({char_name})",
            )

            print(
                f"[Airector][ref-view] project={project_id} char={character_id or char_name} "
                f"view={vkey} job={job_id} status=generating strength={view_strength}"
            )

            try:
                view_prompt = build_character_reference_view_prompt(
                    visual_style=normalized_style,
                    character=character,
                    view_key=vkey,
                    has_reference_image=bool(portrait_data_uri),
                )
                if portrait_data_uri:
                    img_bytes, mime, model_used = await fal_service.generate_reference_view(
                        prompt=view_prompt,
                        image_url=portrait_data_uri,
                        view_key=vkey,
                        user_id=user_id,
                        project_id=project_id,
                        job_id=job_id,
                    )
                else:
                    img_bytes, mime, model_used = await fal_service.generate_image(
                        prompt=view_prompt,
                        aspect_ratio=spec.get("aspect_ratio", "3:4"),
                        user_id=user_id,
                        project_id=project_id,
                        job_id=job_id,
                    )

                # Reject outputs that are byte-identical to the input portrait (never mark Ready)
                output_hash = hashlib.sha256(img_bytes).hexdigest()
                if not is_dry_run() and portrait_hash and output_hash == portrait_hash:
                    raise RuntimeError(
                        f"Generated {vkey} image is identical to the original character portrait."
                    )

                ext = ".jpg" if "jpeg" in mime else ".png"
                fname = f"{file_prefix}_{vkey}_{uuid.uuid4().hex[:8]}{ext}"
                meta: Dict[str, Any] = {
                    "character_name": char_name,
                    "reference_type": role_name,
                    "view_key": vkey,
                    "visual_style": normalized_style,
                    "model": model_used,
                    "strength": view_strength,
                    "sha256": output_hash,
                }
                if character_id:
                    meta["character_id"] = character_id

                asset = store_project_media(
                    user_id=user_id,
                    project_id=project_id,
                    data=img_bytes,
                    original_filename=fname,
                    mime_type=mime,
                    asset_type="CHARACTER_REF",
                    job_id=job_id,
                    aspect_ratio=spec.get("aspect_ratio", "3:4"),
                    metadata=meta,
                )
                print(
                    f"[Airector][ref-view] project={project_id} char={character_id or char_name} "
                    f"view={vkey} job={job_id} status=completed object_key={asset.get('object_key')}"
                )
                view_bytes_map[vkey] = img_bytes
                view_assets[vkey] = asset
            except Exception as vexc:
                print(
                    f"[Airector][ref-view] project={project_id} char={character_id or char_name} "
                    f"view={vkey} job={job_id} status=failed error={vexc}"
                )
                view_errors.append(f"{char_name} {vkey} view: {vexc}")

        # Compose 3x2 sheet programmatically with Pillow if at least one view image exists
        sheet_asset = None
        if any(view_bytes_map.get(k) for k in SHEET_VIEW_ORDER):
            sheet_bytes = await asyncio.to_thread(compose_reference_sheet, view_bytes_map)
            sheet_fname = f"{file_prefix}_reference_sheet_{uuid.uuid4().hex[:8]}.png"
            sheet_meta: Dict[str, Any] = {
                "character_name": char_name,
                "reference_type": "character_reference_sheet",
                "visual_style": normalized_style,
                "model": "pillow-composer-3x2",
                "views_present": [k for k in SHEET_VIEW_ORDER if view_bytes_map.get(k)],
            }
            if character_id:
                sheet_meta["character_id"] = character_id

            sheet_asset = store_project_media(
                user_id=user_id,
                project_id=project_id,
                data=sheet_bytes,
                original_filename=sheet_fname,
                mime_type="image/png",
                asset_type="CHARACTER_REF",
                job_id=job_id,
                aspect_ratio="16:9",
                metadata=sheet_meta,
            )

        return sheet_asset, view_assets, view_errors

    def start_single_character_view_regeneration(
        self,
        project: Dict[str, Any],
        character_id: str,
        view_key: str,
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        """Regenerate ONE specific turnaround view and re-compose the 3x2 sheet."""
        if view_key == "three_quarter_front":
            view_key = "three_quarter"
        if view_key not in VIEW_KEY_TO_ASSET_ROLE:
            raise ValueError(
                f"Invalid view_key '{view_key}'. Allowed: {', '.join(SHEET_VIEW_ORDER)}."
            )
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        # Prevent duplicate concurrent requests for the same character + view
        try:
            jobs = db_repo.list_project_jobs(project_id)
        except Exception:
            jobs = []
        for j in jobs or []:
            if (
                j.get("job_type") == "CHARACTER_VIEW_REGEN"
                and str(j.get("job_status") or "").upper() in {"QUEUED", "PROCESSING"}
            ):
                inp = j.get("input_payload") or {}
                if inp.get("character_id") == character_id and inp.get("view_key") == view_key:
                    return j
        job = db_repo.create_job(
            project_id=project_id,
            job_type="CHARACTER_VIEW_REGEN",
            provider_name="fal.ai",
            input_payload={"character_id": character_id, "view_key": view_key},
            retry_count=retry_count,
        )
        self._spawn(
            job["job_id"],
            self._run_single_character_view_regen_job(job["job_id"], project_id, character_id, view_key),
        )
        return job

    async def _run_single_character_view_regen_job(
        self,
        job_id: str,
        project_id: str,
        character_id: str,
        view_key: str,
    ) -> None:
        try:
            project = db_repo.get_project_internal(project_id)
            story = db_repo.get_story_with_chapters(project_id)
            if not project or not story:
                raise RuntimeError("Project or story not found.")

            characters = db_repo.get_characters(story["story_id"])
            char = next((c for c in characters if c["character_id"] == character_id), None)
            if not char:
                raise RuntimeError("Character not found.")

            normalized_style = normalize_visual_style(project.get("visual_style"))
            sheet_asset, view_assets, view_errors = await self._generate_character_views_and_sheet(
                project=project,
                character=char,
                normalized_style=normalized_style,
                job_id=job_id,
                file_prefix=f"char_{character_id[:8]}",
                character_id=character_id,
                only_view=view_key,
                reuse_existing=True,
            )
            if view_errors and view_key not in view_assets:
                raise RuntimeError(view_errors[0])

            if sheet_asset:
                db_repo.update_character(
                    character_id,
                    story["story_id"],
                    {
                        "sprite_sheet_asset_id": sheet_asset["asset_id"],
                        "sprite_sheet_image_url": sheet_asset.get("file_url"),
                    },
                )

            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={
                    "character_id": character_id,
                    "view_key": view_key,
                    "view_asset_id": view_assets[view_key]["asset_id"] if view_key in view_assets else None,
                    "sprite_sheet_asset_id": sheet_asset["asset_id"] if sheet_asset else None,
                },
                event_message=f"Updated {VIEW_KEY_TO_LABEL[view_key]} and 3x2 sheet for {char['character_name']}",
            )
        except Exception as exc:
            msg = str(exc) or "Reference view regeneration failed."
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="CHARACTER_VIEW_ERROR",
                error_message=msg,
                event_message=f"Failed ({view_key}): {msg}",
            )

    # ------------------------------------------------------------------
    # 2c. SINGLE-CHARACTER IMAGE / SPRITE SHEET / CHARACTER REGENERATION
    # ------------------------------------------------------------------
    def start_single_character_regeneration(
        self,
        project: Dict[str, Any],
        character_id: str,
        target: str = "reference",
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        """
        Regenerate ONLY one character's reference image, sprite sheet, or both
        without modifying any other character in the project.
        target: 'reference' | 'sprite_sheet' | 'both'
        """
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        job_type_map = {
            "reference": "CHARACTER_IMAGE_REGEN",
            "sprite_sheet": "CHARACTER_SPRITE_REGEN",
            "both": "CHARACTER_REGEN",
        }
        job_type = job_type_map.get(target, "CHARACTER_IMAGE_REGEN")
        job = db_repo.create_job(
            project_id=project_id,
            job_type=job_type,
            provider_name="gemini",
            input_payload={"character_id": character_id, "target": target},
            retry_count=retry_count,
        )
        self._spawn(
            job["job_id"],
            self._run_single_character_regen_job(job["job_id"], project_id, character_id, target),
        )
        return job

    async def _run_single_character_regen_job(
        self,
        job_id: str,
        project_id: str,
        character_id: str,
        target: str,
    ) -> None:
        try:
            project = db_repo.get_project_internal(project_id)
            story = db_repo.get_story_with_chapters(project_id)
            if not project or not story:
                raise RuntimeError("Project or story not found.")

            characters = db_repo.get_characters(story["story_id"])
            char = next((c for c in characters if c["character_id"] == character_id), None)
            if not char:
                raise RuntimeError("Character not found.")

            normalized_style = normalize_visual_style(project.get("visual_style"))
            gemini_adapter = get_provider_adapter("gemini")
            updates: Dict[str, Any] = {}

            if target in {"reference", "both"}:
                db_repo.update_job(
                    job_id,
                    job_status="PROCESSING",
                    started_at=utc_now(),
                    event_message=f"Generating Character Images ({char['character_name']})",
                )
                portrait_prompt = build_character_portrait_prompt(
                    visual_style=normalized_style,
                    character=char,
                )
                img_bytes, mime, model_used = await fal_service.generate_image(
                    prompt=portrait_prompt,
                    aspect_ratio="1:1",
                    user_id=project["user_id"],
                    project_id=project_id,
                    job_id=job_id,
                )
                ext = ".jpg" if "jpeg" in mime else ".png"
                fname = f"char_{character_id[:8]}_{uuid.uuid4().hex[:8]}{ext}"
                asset = store_project_media(
                    user_id=project["user_id"],
                    project_id=project_id,
                    data=img_bytes,
                    original_filename=fname,
                    mime_type=mime,
                    asset_type="CHARACTER_REF",
                    job_id=job_id,
                    aspect_ratio="1:1",
                    metadata={
                        "character_id": character_id,
                        "character_name": char["character_name"],
                        "reference_type": "character_reference",
                        "visual_style": normalized_style,
                        "model": model_used,
                    },
                )
                updates["reference_asset_id"] = asset["asset_id"]
                updates["reference_image_url"] = asset.get("file_url")
                char = {**char, **updates}

            if target in {"sprite_sheet", "both"}:
                db_repo.update_job(
                    job_id,
                    job_status="PROCESSING",
                    started_at=utc_now(),
                    event_message=f"Generating 6-View Reference Sheet ({char['character_name']})",
                )
                sheet_asset, _view_assets, view_errors = await self._generate_character_views_and_sheet(
                    project=project,
                    character=char,
                    normalized_style=normalized_style,
                    job_id=job_id,
                    file_prefix=f"char_{character_id[:8]}",
                    character_id=character_id,
                    reuse_existing=(target == "sprite_sheet"),
                )
                if sheet_asset:
                    updates["sprite_sheet_asset_id"] = sheet_asset["asset_id"]
                    updates["sprite_sheet_image_url"] = sheet_asset.get("file_url")
                elif view_errors:
                    raise RuntimeError("; ".join(view_errors))

            updated = db_repo.update_character(character_id, story["story_id"], updates)
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={
                    "character_id": character_id,
                    "target": target,
                    "reference_image_url": updated.get("reference_image_url") if updated else None,
                    "sprite_sheet_image_url": updated.get("sprite_sheet_image_url") if updated else None,
                },
                event_message=f"Completed {target.replace('_', ' ')} for {char['character_name']}",
            )
        except Exception as exc:
            msg = str(exc) or "Character image regeneration failed."
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="CHARACTER_ASSET_ERROR",
                error_message=msg,
                event_message=f"Failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 3. SCRIPT GENERATION
    # ------------------------------------------------------------------
    def start_script_generation(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        active = self._get_active_job(project_id, "SCRIPT_GENERATION")
        if active:
            return active
        db_repo.update_project(project_id, None, {
            "project_status": "GENERATING_SCRIPT",
            "failed_stage": None,
            "error_message": None,
        })
        job = db_repo.create_job(
            project_id=project_id,
            job_type="SCRIPT_GENERATION",
            provider_name="gemini",
            retry_count=retry_count,
        )
        self._spawn(job["job_id"], self._run_script_job(job["job_id"], project_id))
        return job

    async def _run_script_job(self, job_id: str, project_id: str) -> None:
        try:
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                progress_percent=35,
                started_at=utc_now(),
                event_message="AI Scriptwriter drafting scenes, dialogues, camera cues, and runtime allocation",
            )
            project = db_repo.get_project_internal(project_id)
            story = db_repo.get_story_with_chapters(project_id)
            if not project or not story:
                raise RuntimeError("Story not found.")
            characters = db_repo.get_characters(story["story_id"])

            scenes_data = await AIScriptwriter.generate(project, story, characters)
            saved_scenes = db_repo.save_scenes_and_dialogues(project_id, scenes_data)

            db_repo.update_project(project_id, None, {
                "project_status": "SCRIPT_READY",
                "failed_stage": None,
                "error_message": None,
            })
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"scene_count": len(saved_scenes)},
                event_message=f"Generated {len(saved_scenes)} scenes within 115% runtime budget",
            )
        except Exception as exc:
            msg = str(exc) or "Script generation failed."
            db_repo.update_project(project_id, None, {
                "project_status": "FAILED",
                "failed_stage": "SCRIPT_GENERATION",
                "error_message": msg,
            })
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="SCRIPT_ERROR",
                error_message=msg,
                event_message=f"Script generation failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 4. SCENE PRODUCTION (ALL SCENES OR SINGLE SCENE REVISION)
    # ------------------------------------------------------------------
    def start_scene_production(
        self,
        project: Dict[str, Any],
        scene_id: Optional[str] = None,
        revision_note: str = "",
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        project_id = project["project_id"]
        db_repo.update_project(project_id, None, {
            "project_status": "GENERATING_SCENES",
            "failed_stage": None,
            "error_message": None,
        })
        job = db_repo.create_job(
            project_id=project_id,
            scene_id=scene_id,
            job_type="SCENE_PRODUCTION",
            provider_name="gemini",
            input_payload={"scene_id": scene_id, "revision_note": revision_note},
            retry_count=retry_count,
        )
        self._spawn(
            job["job_id"],
            self._run_scene_production_job(job["job_id"], project_id, scene_id, revision_note),
        )
        return job

    async def _run_scene_production_job(
        self,
        job_id: str,
        project_id: str,
        target_scene_id: Optional[str],
        revision_note: str,
    ) -> None:
        try:
            project = db_repo.get_project_internal(project_id)
            story = db_repo.get_story_with_chapters(project_id)
            characters = db_repo.get_characters(story["story_id"]) if story else []
            scenes = db_repo.get_scenes_with_dialogues(project_id)

            if target_scene_id:
                target_scenes = [s for s in scenes if s["scene_id"] == target_scene_id]
            else:
                target_scenes = scenes

            if not target_scenes:
                raise RuntimeError("No scenes available to produce.")

            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                progress_percent=15,
                started_at=utc_now(),
                event_message=f"Producing {len(target_scenes)} scene(s) with character continuity",
            )

            char_inputs = [
                {
                    "name": c["character_name"],
                    "role": c["role"],
                    "appearance": c.get("appearance", ""),
                    "costume": c.get("costume", ""),
                    "description": f"{c.get('appearance', '')}. {c.get('costume', '')}".strip(),
                    "reference_asset_id": c.get("reference_asset_id"),
                    "reference_image_url": c.get("reference_image_url"),
                    "sprite_sheet_asset_id": c.get("sprite_sheet_asset_id"),
                    "sprite_sheet_image_url": c.get("sprite_sheet_image_url"),
                }
                for c in characters
            ]

            char_refs = reference_media_service.get_character_references(
                project_id=project_id,
                user_id=project["user_id"],
                approved_only=True,
            )
            if not char_refs:
                char_refs = reference_media_service.get_character_references(
                    project_id=project_id,
                    user_id=project["user_id"],
                    approved_only=False,
                )
            if not char_refs and (
                project.get("character_references") or project.get("source_image_asset_id")
            ):
                char_refs = reference_media_service.get_project_character_references(
                    project_id=project_id,
                    user_id=project["user_id"],
                )
            gemini_adapter = get_provider_adapter("gemini")

            total = len(target_scenes)

            for idx, sc in enumerate(target_scenes):
                db_repo.update_scene(sc["scene_id"], project_id, {"generation_status": "PROCESSING"})
                pct = int(15 + ((idx) / max(total, 1)) * 80)
                db_repo.update_job(
                    job_id,
                    progress_percent=pct,
                    event_message=f"Generating scene {sc['scene_number']} of {len(scenes)}: {sc['title']}",
                )

                scene_refs = reference_media_service.get_scene_references(
                    project_id=project_id,
                    user_id=project["user_id"],
                    previous_scene_number=int(sc.get("scene_number") or 1),
                )
                adapter_payload = gemini_adapter.prepare_reference_payload(
                    char_refs + scene_refs,
                    include_labels=True,
                )
                if adapter_payload.get("warning"):
                    db_repo.update_job(
                        job_id,
                        event_message=f"Warning: {adapter_payload['warning']}",
                    )

                normalized_style = normalize_visual_style(project.get("visual_style"))
                camera_parts = [
                    p
                    for p in (
                        sc.get("camera_shot"),
                        sc.get("camera_angle"),
                        sc.get("camera_movement"),
                    )
                    if p
                ]
                camera_composition = (
                    f"Camera framing: {', '.join(camera_parts)}." if camera_parts else ""
                )
                atmosphere_parts = [
                    f"Emotion: {sc.get('emotion')}." if sc.get("emotion") else "",
                    f"Atmosphere/Tone: {sc.get('music_mood')}." if sc.get("music_mood") else "",
                ]
                lighting_atmosphere = " ".join(p for p in atmosphere_parts if p)
                character_action = " ".join(
                    p for p in ((sc.get("action_description") or "").strip(), (revision_note or "").strip()) if p
                )

                scene_req = {
                    "act_number": sc["scene_number"],
                    "act_title": sc["title"],
                    "story_title": project["project_name"],
                    "story_summary": (sc.get("scene_description") or "").strip(),
                    "character_action": character_action,
                    "camera_composition": camera_composition,
                    "lighting_atmosphere": lighting_atmosphere,
                    "location": (sc.get("location") or "").strip(),
                    "key_events": [p for p in (camera_composition, lighting_atmosphere) if p],
                    "mood": sc.get("emotion"),
                    "visual_style": normalized_style,
                    "negative_prompt": project.get("negative_prompt", ""),
                    "characters": char_inputs,
                }
                final_prompt, _mood, _comp = await asyncio.to_thread(
                    gemini_service.prepare_act_prompt,
                    scene_req,
                )
                img_bytes, mime, model_used = await gemini_service.generate_act_illustration(
                    {
                        "characters": char_inputs,
                        "reference_parts": adapter_payload["parts"],
                        "aspect_ratio": project.get("aspect_ratio", "16:9"),
                    },
                    final_prompt,
                )
                ext = ".jpg" if "jpeg" in mime else ".png"
                fname = f"scene_{sc['scene_number']}_{uuid.uuid4().hex[:8]}{ext}"

                asset_meta = {
                    "scene_id": sc["scene_id"],
                    "visual_style": normalized_style,
                    "model": model_used,
                    "prompt": final_prompt,
                }
                existing_asset_id = sc.get("image_asset_id")
                asset = None
                if existing_asset_id:
                    asset = replace_project_media(
                        asset_id=existing_asset_id,
                        user_id=project["user_id"],
                        data=img_bytes,
                        original_filename=fname,
                        mime_type=mime,
                        metadata=asset_meta,
                    )
                if not asset:
                    asset = store_project_media(
                        user_id=project["user_id"],
                        project_id=project_id,
                        data=img_bytes,
                        original_filename=fname,
                        mime_type=mime,
                        asset_type="SCENE_IMAGE",
                        job_id=job_id,
                        aspect_ratio=project.get("aspect_ratio", "16:9"),
                        metadata=asset_meta,
                    )

                file_url = asset.get("file_url")
                db_repo.update_scene(sc["scene_id"], project_id, {
                    "image_asset_id": asset["asset_id"],
                    "image_url": file_url,
                    "generation_status": "COMPLETED",
                })
                if idx == 0 and not project.get("thumbnail_url"):
                    db_repo.update_project(project_id, None, {"thumbnail_url": file_url})

            db_repo.update_project(project_id, None, {
                "project_status": "SCRIPT_READY",
                "failed_stage": None,
                "error_message": None,
            })
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"produced_scenes": total},
                event_message="All target scenes produced successfully",
            )
        except asyncio.CancelledError:
            db_repo.update_job(
                job_id,
                job_status="CANCELLED",
                error_code="CANCELLED",
                error_message="Scene production job was cancelled.",
                event_message="Scene production cancelled",
            )
            raise
        except Exception as exc:
            msg = str(exc) or "Scene production failed."
            if target_scene_id:
                db_repo.update_scene(target_scene_id, project_id, {"generation_status": "FAILED"})
            db_repo.update_project(project_id, None, {
                "project_status": "FAILED",
                "failed_stage": "SCENE_PRODUCTION",
                "error_message": msg,
            })
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="SCENE_PROD_ERROR",
                error_message=msg,
                event_message=f"Scene production failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 4b. SCENE VIDEO GENERATION (MINIMAX H3 MAX TURBO VIA FAL.AI)
    # ------------------------------------------------------------------
    def start_scene_video_generation(
        self,
        project: Dict[str, Any],
        scene_id: str,
        duration: int = 5,
        resolution: str = "768P",
        revision_note: str = "",
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        project_id = project["project_id"]
        ai_usage_tracker.check_daily_limit()
        job = db_repo.create_job(
            project_id=project_id,
            scene_id=scene_id,
            job_type="SCENE_VIDEO_GENERATION",
            provider_name="fal.ai",
            input_payload={
                "scene_id": scene_id,
                "duration": duration,
                "resolution": resolution,
                "revision_note": revision_note,
            },
            retry_count=retry_count,
        )
        self._spawn(
            job["job_id"],
            self._run_scene_video_job(
                job["job_id"], project_id, scene_id, duration, resolution, revision_note
            ),
        )
        return job

    async def _run_scene_video_job(
        self,
        job_id: str,
        project_id: str,
        scene_id: str,
        duration: int,
        resolution: str,
        revision_note: str,
    ) -> None:
        try:
            project = db_repo.get_project_internal(project_id)
            scenes = db_repo.get_scenes_with_dialogues(project_id)
            sc = next((s for s in scenes if s["scene_id"] == scene_id), None)
            if not project or not sc:
                raise RuntimeError("Project or scene not found.")

            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                started_at=utc_now(),
                event_message=f"Submitting scene {sc['scene_number']} video to MiniMax H3 Max Turbo (fal.ai)",
            )

            # Use scene image for Image-to-Video when available; otherwise fall back to Text-to-Video
            image_data_uri = None
            if sc.get("image_asset_id"):
                try:
                    ref_img = reference_media_service.get_reference_by_asset_id(
                        asset_id=sc["image_asset_id"],
                        user_id=project["user_id"],
                        project_id=project_id,
                        label=sc["title"],
                        role="scene",
                    )
                    image_data_uri = bytes_to_data_uri(ref_img.data, ref_img.mime_type)
                except Exception:
                    image_data_uri = None

            prompt = " ".join(
                p
                for p in (
                    sc.get("scene_description") or "",
                    sc.get("action_description") or "",
                    revision_note or "",
                    f"Camera: {sc.get('camera_shot', '')} {sc.get('camera_movement', '')}".strip(),
                    f"Style: {project.get('visual_style', '')}",
                )
                if p.strip()
            )
            vid_bytes, mime, model_used = await fal_service.generate_video(
                prompt=prompt,
                image_url=image_data_uri,
                aspect_ratio=project.get("aspect_ratio", "16:9"),
                duration=duration,
                resolution=resolution,
                user_id=project["user_id"],
                project_id=project_id,
                job_id=job_id,
            )

            fname = f"scene_{sc['scene_number']}_{uuid.uuid4().hex[:8]}.mp4"
            asset = store_project_media(
                user_id=project["user_id"],
                project_id=project_id,
                data=vid_bytes,
                original_filename=fname,
                mime_type=mime,
                asset_type="SCENE_VIDEO",
                job_id=job_id,
                duration_seconds=float(duration),
                aspect_ratio=project.get("aspect_ratio", "16:9"),
                metadata={"scene_id": scene_id, "provider": "fal.ai", "model": model_used, "prompt": prompt},
            )
            file_url = asset.get("file_url")
            db_repo.update_scene(
                scene_id,
                project_id,
                {
                    "video_asset_id": asset["asset_id"],
                    "video_url": file_url,
                    "generation_status": "COMPLETED",
                },
            )
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"asset_id": asset["asset_id"], "video_url": file_url, "model": model_used},
                event_message=f"Scene {sc['scene_number']} video completed via fal.ai",
            )
        except Exception as exc:
            msg = str(exc) or "Scene video generation failed."
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="SCENE_VIDEO_ERROR",
                error_message=msg,
                event_message=f"Scene video failed: {msg}",
            )

    # ------------------------------------------------------------------
    # 5. VIDEO ASSEMBLY
    # ------------------------------------------------------------------
    def start_video_assembly(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
        db_repo.update_project(project_id, None, {
            "project_status": "ASSEMBLING_VIDEO",
            "failed_stage": None,
            "error_message": None,
        })
        job = db_repo.create_job(
            project_id=project_id,
            job_type="VIDEO_ASSEMBLY",
            provider_name="aieditor",
            retry_count=retry_count,
        )
        self._spawn(job["job_id"], self._run_assembly_job(job["job_id"], project_id))
        return job

    async def _run_assembly_job(self, job_id: str, project_id: str) -> None:
        try:
            db_repo.update_job(
                job_id,
                job_status="PROCESSING",
                progress_percent=30,
                started_at=utc_now(),
                event_message="AI Editor ordering scenes, validating 115% runtime limit, and applying subtitles/music",
            )
            project = db_repo.get_project_internal(project_id)
            scenes = db_repo.get_scenes_with_dialogues(project_id)
            if not project:
                raise RuntimeError("Project not found.")

            result = await asyncio.to_thread(AIEditor.assemble, project, scenes)
            manifest = result["manifest"]

            if result["subtitle_asset"]:
                sub = result["subtitle_asset"]
                sub_record = store_project_media(
                    user_id=project["user_id"],
                    project_id=project_id,
                    data=sub["data"],
                    original_filename=sub["asset_name"],
                    mime_type=sub["mime_type"],
                    category=sub["category"],
                    asset_type=sub["asset_type"],
                    media_type=sub["media_type"],
                    job_id=job_id,
                )
                manifest["subtitle_url"] = sub_record.get("file_url")

            if result["audio_asset"]:
                aud = result["audio_asset"]
                aud_record = store_project_media(
                    user_id=project["user_id"],
                    project_id=project_id,
                    data=aud["data"],
                    original_filename=aud["asset_name"],
                    mime_type=aud["mime_type"],
                    category=aud["category"],
                    asset_type=aud["asset_type"],
                    media_type=aud["media_type"],
                    job_id=job_id,
                )
                manifest["audio_url"] = aud_record.get("file_url")

            mp4_record = None
            if result["mp4_asset"]:
                mp4 = result["mp4_asset"]
                mp4_record = store_project_media(
                    user_id=project["user_id"],
                    project_id=project_id,
                    data=mp4["data"],
                    original_filename=mp4["asset_name"],
                    mime_type=mp4["mime_type"],
                    category=mp4["category"],
                    asset_type=mp4["asset_type"],
                    media_type=mp4["media_type"],
                    job_id=job_id,
                    duration_seconds=result["total_duration_seconds"],
                    aspect_ratio=project.get("aspect_ratio", "16:9"),
                )
                manifest["video_url"] = mp4_record.get("file_url")

            man = result["manifest_asset"]
            import json as _json
            man_bytes = _json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
            man_record = store_project_media(
                user_id=project["user_id"],
                project_id=project_id,
                data=man_bytes,
                original_filename=man["asset_name"],
                mime_type=man["mime_type"],
                category=man["category"],
                asset_type=man["asset_type"],
                media_type=man["media_type"],
                job_id=job_id,
                duration_seconds=result["total_duration_seconds"],
                aspect_ratio=project.get("aspect_ratio", "16:9"),
                metadata=manifest,
            )

            # Set thumbnail from first scene or uploaded source if none set yet
            thumb = project.get("thumbnail_url")
            if not thumb:
                for sc in scenes:
                    if sc.get("image_url"):
                        thumb = sc["image_url"]
                        break

            final_asset = mp4_record or man_record
            db_repo.update_project(project_id, None, {
                "project_status": "COMPLETED",
                "thumbnail_url": thumb,
                "final_video_asset_id": final_asset["asset_id"],
                "final_video_url": final_asset.get("file_url"),
                "failed_stage": None,
                "error_message": None,
                "completed_at": utc_now(),
            })
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"asset_id": man_record["asset_id"], "total_duration_seconds": result["total_duration_seconds"]},
                event_message="Final video assembled and stored successfully",
            )
        except asyncio.CancelledError:
            db_repo.update_job(
                job_id,
                job_status="CANCELLED",
                error_code="CANCELLED",
                error_message="Video assembly job was cancelled.",
                event_message="Video assembly cancelled",
            )
            raise
        except Exception as exc:
            msg = str(exc) or "Video assembly failed."
            db_repo.update_project(project_id, None, {
                "project_status": "FAILED",
                "failed_stage": "VIDEO_ASSEMBLY",
                "error_message": msg,
            })
            db_repo.update_job(
                job_id,
                job_status="FAILED",
                progress_percent=0,
                error_code="ASSEMBLY_ERROR",
                error_message=msg,
                event_message=f"Video assembly failed: {msg}",
            )

    # ------------------------------------------------------------------
    # RETRY DISPATCHER
    # ------------------------------------------------------------------
    def retry_failed_job(self, job: Dict[str, Any], project: Dict[str, Any]) -> Dict[str, Any]:
        next_retry = int(job.get("retry_count") or 0) + 1
        ai_usage_tracker.check_retry_limit(next_retry)
        ai_usage_tracker.check_daily_limit()
        jtype = job["job_type"]
        if jtype == "STORY_GENERATION":
            return self.start_story_generation(project, retry_count=next_retry)
        if jtype == "CHARACTER_DESIGN":
            return self.start_character_generation(project, retry_count=next_retry)
        if jtype == "CHARACTER_VIEW_REGEN":
            inp = job.get("input_payload") or {}
            char_id = inp.get("character_id")
            vkey = inp.get("view_key")
            if not char_id or not vkey:
                raise ValueError("Missing character_id or view_key for reference view retry.")
            return self.start_single_character_view_regeneration(project, char_id, vkey, retry_count=next_retry)
        if jtype in {"CHARACTER_IMAGE_REGEN", "CHARACTER_SPRITE_REGEN", "CHARACTER_REGEN"}:
            inp = job.get("input_payload") or {}
            char_id = inp.get("character_id")
            target = inp.get("target") or ("sprite_sheet" if jtype == "CHARACTER_SPRITE_REGEN" else "both" if jtype == "CHARACTER_REGEN" else "reference")
            if not char_id:
                raise ValueError("Missing character_id for character asset retry.")
            return self.start_single_character_regeneration(project, char_id, target=target, retry_count=next_retry)
        if jtype == "SCRIPT_GENERATION":
            return self.start_script_generation(project, retry_count=next_retry)
        if jtype == "SCENE_PRODUCTION":
            inp = job.get("input_payload") or {}
            return self.start_scene_production(
                project,
                scene_id=inp.get("scene_id") or job.get("scene_id"),
                revision_note=inp.get("revision_note", ""),
                retry_count=next_retry,
            )
        if jtype == "VIDEO_ASSEMBLY":
            return self.start_video_assembly(project, retry_count=next_retry)
        raise ValueError(f"Unsupported retry job_type: {jtype}")


ai_orchestrator = AIOrchestrator()
