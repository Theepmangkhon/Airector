import asyncio
import base64
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.prompts.act_illustration import build_act_storyboard_prompt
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

    # ------------------------------------------------------------------
    # 1. STORY GENERATION
    # ------------------------------------------------------------------
    def start_story_generation(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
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

            story_data = await AIStoryDirector.generate(project)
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

            chars = await AICharacterDesigner.generate(project, story)

            # Attempt optional reference portrait generation for each character via GeminiService
            # and persist to MinIO via MediaStorageManager.
            for idx, c in enumerate(chars):
                try:
                    portrait_prompt = (
                        f"Character reference sheet portrait in {project['visual_style']} style. "
                        f"Character: {c['character_name']} ({c['role']}). "
                        f"Appearance: {c['appearance']}. Costume: {c['costume']}. "
                        f"Clean studio neutral backdrop, clear face and full upper-body silhouette, no text."
                    )
                    img_bytes, mime, model_used = await gemini_service.generate_act_illustration(
                        {"characters": []},
                        portrait_prompt,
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
                        metadata={"character_name": c["character_name"], "model": model_used},
                    )
                    c["reference_asset_id"] = asset["asset_id"]
                    c["reference_image_url"] = asset.get("file_url")
                except Exception:
                    c["reference_asset_id"] = None
                    c["reference_image_url"] = None

            saved_chars = db_repo.save_characters(story["story_id"], chars)
            db_repo.update_project(project_id, None, {
                "project_status": "CHARACTER_REVIEW",
                "failed_stage": None,
                "error_message": None,
            })
            db_repo.update_job(
                job_id,
                job_status="COMPLETED",
                progress_percent=100,
                completed_at=utc_now(),
                output_payload={"character_count": len(saved_chars)},
                event_message=f"Designed {len(saved_chars)} characters for approval",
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
    # 3. SCRIPT GENERATION
    # ------------------------------------------------------------------
    def start_script_generation(self, project: Dict[str, Any], retry_count: int = 0) -> Dict[str, Any]:
        project_id = project["project_id"]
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
                    "description": f"{c.get('appearance', '')}. {c.get('costume', '')}".strip(),
                    "reference_image_url": c.get("reference_image_url"),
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
                adapter_payload = gemini_adapter.prepare_reference_payload(char_refs + scene_refs)

                scene_req = {
                    "act_number": sc["scene_number"],
                    "act_title": sc["title"],
                    "story_title": project["project_name"],
                    "story_summary": f"{sc['scene_description']} {sc.get('action_description', '')} {revision_note}".strip(),
                    "key_events": [f"Camera: {sc.get('camera_shot')} / {sc.get('camera_angle')}", f"Emotion: {sc.get('emotion')}"],
                    "mood": sc.get("emotion"),
                    "visual_style": project["visual_style"],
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
                    },
                    final_prompt,
                )
                ext = ".jpg" if "jpeg" in mime else ".png"
                fname = f"scene_{sc['scene_number']}_{uuid.uuid4().hex[:8]}{ext}"

                existing_asset_id = sc.get("image_asset_id")
                asset = None
                if existing_asset_id:
                    asset = replace_project_media(
                        asset_id=existing_asset_id,
                        user_id=project["user_id"],
                        data=img_bytes,
                        original_filename=fname,
                        mime_type=mime,
                        metadata={"scene_id": sc["scene_id"], "model": model_used, "prompt": final_prompt},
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
                        metadata={"scene_id": sc["scene_id"], "model": model_used, "prompt": final_prompt},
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
        jtype = job["job_type"]
        if jtype == "STORY_GENERATION":
            return self.start_story_generation(project, retry_count=next_retry)
        if jtype == "CHARACTER_DESIGN":
            return self.start_character_generation(project, retry_count=next_retry)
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
