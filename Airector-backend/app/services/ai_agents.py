import asyncio
import json
import math
import shutil
import struct
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from google.genai import types

from app.schemas.gemini_schemas import (
    build_gemini_response_schema,
    build_gemini_schema_dict,
    log_gemini_schema_error,
    log_gemini_schema_request,
)
from app.schemas.story_output import StoryOutput
from app.schemas.workflow import CharacterGenerationOutput, ScriptGenerationOutput
from app.services.ai_guard import ai_usage_tracker, estimate_text_cost_usd, is_dry_run
from app.services.config_builder import ConfigurationBuilder
from app.services.db_repository import STORAGE_DIR, db_repo
from app.services.gemini_service import gemini_service
from app.services.prompt_builder import DynamicPromptGenerator
from app.services.storage_service import storage_service


class AIStoryDirector:
    """Invokes Gemini LLM with DynamicPromptGenerator to produce structured plot & chapters."""

    @staticmethod
    def _generate_sync(
        project: Dict[str, Any],
        reference_parts: Optional[List[Any]] = None,
        character_ref_labels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        cfg = ConfigurationBuilder.build({
            "project_name": project["project_name"],
            "generation_mode": project["generation_mode"],
            "visual_style": project["visual_style"],
            "target_duration_minutes": project["target_duration_minutes"],
            "main_character": project.get("main_character_input", ""),
            "keywords": project.get("keywords", []),
            "user_prompt": project.get("user_prompt", ""),
            "negative_prompt": project.get("negative_prompt", ""),
            "subtitle_enabled": project.get("subtitle_enabled", True),
            "music_enabled": project.get("music_enabled", True),
            "plot_twist_enabled": project.get("plot_twist_enabled", False),
            "camera_motion": project.get("camera_motion", "Auto"),
            "motion_strength": project.get("motion_strength", "Balanced"),
            "flash_genre": project.get("flash_genre", ""),
            "aspect_ratio": project.get("aspect_ratio", "16:9"),
        })
        built = DynamicPromptGenerator.build_story_prompt(cfg)

        user_prompt = built["user_prompt"]
        if character_ref_labels:
            names_list = ", ".join(character_ref_labels)
            user_prompt += (
                f"\n\nATTACHED CHARACTER REFERENCE IMAGES ({len(character_ref_labels)}):\n"
                f"Include and feature ALL of these characters in the story, respecting their visual appearance, "
                f"facial features, hairstyle, clothing, and style from their attached reference images: {names_list}."
            )

        contents: Any = [*reference_parts, user_prompt] if reference_parts else user_prompt

        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="story_generation",
                model=gemini_service.model,
                estimated_cost_usd=0.0,
                user_id=project.get("user_id"),
                project_id=project.get("project_id"),
                status="dry_run",
                dry_run=True,
            )
            return {
                "story_title": f"[DRY RUN] {project.get('project_name') or 'Untitled'}",
                "tagline": "Dry-run mode active — no paid Gemini API call was made.",
                "synopsis": f"Dry-run synopsis for '{project.get('project_name')}' in {project.get('visual_style')} style.",
                "genre": ["Drama"],
                "main_theme": "Preview",
                "world_rules": ["AI_DRY_RUN=true"],
                "chapters": [
                    {
                        "chapter_number": n,
                        "title": f"Chapter {n} (Dry Run)",
                        "purpose": "Setup" if n == 1 else "Escalation" if n == 2 else "Resolution",
                        "summary": "Generated locally without external API charges.",
                        "key_events": ["No paid API call made"],
                        "character_development": "None",
                        "ending_hook": "Next",
                        "mood": "Mystery",
                    }
                    for n in (1, 2, 3)
                ],
                "plot_twist_chapter": None,
                "consistency_notes": ["AI_DRY_RUN=true"],
                "unresolved_questions": [],
            }

        ai_usage_tracker.check_daily_limit(estimate_text_cost_usd(gemini_service.model, len(user_prompt), 2000))

        schema_dict = build_gemini_schema_dict(StoryOutput)
        response_schema = build_gemini_response_schema(StoryOutput)
        log_gemini_schema_request(
            stage="story_generation",
            model=gemini_service.model,
            schema_name="StoryOutput",
            schema_dict=schema_dict,
        )
        try:
            response = gemini_service.client.models.generate_content(
                model=gemini_service.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=built["system_prompt"],
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.8,
                    max_output_tokens=12000,
                ),
            )
        except Exception as exc:
            log_gemini_schema_error(
                stage="story_generation",
                model=gemini_service.model,
                schema_name="StoryOutput",
                schema_dict=schema_dict,
                error=exc,
            )
            raise
        if not response.text:
            raise RuntimeError("AI Story Director returned an empty response.")

        ai_usage_tracker.log_call(
            operation="story_generation",
            model=gemini_service.model,
            estimated_cost_usd=estimate_text_cost_usd(gemini_service.model, len(user_prompt), len(response.text)),
            user_id=project.get("user_id"),
            project_id=project.get("project_id"),
        )

        story_obj = StoryOutput.model_validate_json(response.text)
        data = story_obj.model_dump()
        if not cfg["production_config"]["plot_twist_enabled"]:
            data["plot_twist_chapter"] = None
        return data

    @classmethod
    async def generate(
        cls,
        project: Dict[str, Any],
        reference_parts: Optional[List[Any]] = None,
        character_ref_labels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            cls._generate_sync,
            project,
            reference_parts,
            character_ref_labels,
        )


class AICharacterDesigner:
    """Designs detailed character profiles grounded in the approved story."""

    @staticmethod
    def _generate_sync(
        project: Dict[str, Any],
        story: Dict[str, Any],
        reference_parts: Optional[List[Any]] = None,
        character_ref_labels: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        count_hint = (
            f"Design all {len(character_ref_labels)} characters matching the attached reference images: "
            + ", ".join(character_ref_labels)
            + ". Preserve each character's exact name, facial features, hairstyle, clothing, and visual style from their image."
            if character_ref_labels
            else "Design 2 to 3 recurring main/supporting characters for this approved AI short film."
        )
        prompt = f"""{count_hint}
Strictly respect the user's Main Character description, Visual Style, and Story Synopsis.

PROJECT STYLE: {project['visual_style']}
MAIN CHARACTER INPUT: {project.get('main_character_input') or 'Use protagonist from story'}
STORY TITLE: {story.get('title')}
SYNOPSIS: {story.get('synopsis')}
CHAPTERS:
{chr(10).join(f"- Ch {c['chapter_number']} ({c['title']}): {c['summary']}" for c in story.get('chapters', []))}

Return JSON matching CharacterGenerationOutput with:
- character_name
- role (LEAD or ALLY or ANTAGONIST)
- personality
- background_story
- appearance (specific facial features, hair, age, build for visual consistency)
- costume (distinctive outfit details for visual continuity)
- voice_profile
"""
        contents: Any = [*reference_parts, prompt] if reference_parts else prompt
        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="character_design",
                model=gemini_service.model,
                estimated_cost_usd=0.0,
                user_id=project.get("user_id"),
                project_id=project.get("project_id"),
                status="dry_run",
                dry_run=True,
            )
            labels = character_ref_labels or ["Protagonist (Dry Run)"]
            return [
                {
                    "character_name": lbl,
                    "role": "LEAD" if idx == 0 else "ALLY",
                    "personality": "Dry-run placeholder profile.",
                    "background_story": "Generated locally in AI_DRY_RUN mode.",
                    "appearance": "Matches reference image in dry-run mode.",
                    "costume": "Signature outfit.",
                    "voice_profile": "Balanced",
                }
                for idx, lbl in enumerate(labels)
            ]

        ai_usage_tracker.check_daily_limit(estimate_text_cost_usd(gemini_service.model, len(prompt), 1200))
        schema_dict = build_gemini_schema_dict(CharacterGenerationOutput)
        response_schema = build_gemini_response_schema(CharacterGenerationOutput)
        log_gemini_schema_request(
            stage="character_design",
            model=gemini_service.model,
            schema_name="CharacterGenerationOutput",
            schema_dict=schema_dict,
        )
        try:
            response = gemini_service.client.models.generate_content(
                model=gemini_service.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.7,
                    max_output_tokens=4096,
                ),
            )
        except Exception as exc:
            log_gemini_schema_error(
                stage="character_design",
                model=gemini_service.model,
                schema_name="CharacterGenerationOutput",
                schema_dict=schema_dict,
                error=exc,
            )
            raise
        if not response.text:
            raise RuntimeError("AI Character Designer returned an empty response.")
        ai_usage_tracker.log_call(
            operation="character_design",
            model=gemini_service.model,
            estimated_cost_usd=estimate_text_cost_usd(gemini_service.model, len(prompt), len(response.text)),
            user_id=project.get("user_id"),
            project_id=project.get("project_id"),
        )
        parsed = CharacterGenerationOutput.model_validate_json(response.text)
        return [c.model_dump() for c in parsed.characters]

    @classmethod
    async def generate(
        cls,
        project: Dict[str, Any],
        story: Dict[str, Any],
        reference_parts: Optional[List[Any]] = None,
        character_ref_labels: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(
            cls._generate_sync,
            project,
            story,
            reference_parts,
            character_ref_labels,
        )


class AIScriptwriter:
    """Generates scene-by-scene scripts, dialogues, camera cues, and validates 115% duration limit."""

    @staticmethod
    def _generate_sync(
        project: Dict[str, Any],
        story: Dict[str, Any],
        characters: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        target_minutes = int(project.get("target_duration_minutes") or 10)
        target_seconds = target_minutes * 60
        max_seconds = int(target_seconds * 1.15)  # FR-14: 115% max limit
        scene_count_map = {10: 6, 30: 9, 60: 12}
        target_scenes = scene_count_map.get(target_minutes, 6)

        chars_text = "\n".join(
            f"- {c['character_name']} ({c['role']}): {c.get('personality', '')}; Appearance: {c.get('appearance', '')}; Costume: {c.get('costume', '')}"
            for c in characters
        )
        chapters_text = "\n".join(
            f"- Chapter {c['chapter_number']} ({c['title']}): {c.get('summary', '')}\n  Events: {', '.join(c.get('key_events', []))}"
            for c in story.get("chapters", [])
        )

        prompt = f"""You are the AI Scriptwriter for Airector.
Generate exactly {target_scenes} sequential film scenes based ONLY on the approved story and approved characters below.

VISUAL STYLE: {project['visual_style']}
TARGET RUNTIME: {target_minutes} minutes ({target_seconds} seconds), MAXIMUM ALLOWED: {max_seconds} seconds (115% limit).
Distribute `duration_seconds` across scenes so the total sum is close to {target_seconds}s and strictly <= {max_seconds}s.

APPROVED STORY:
Title: {story.get('title')}
Synopsis: {story.get('synopsis')}
Chapters:
{chapters_text}

APPROVED CHARACTERS:
{chars_text}

For each scene provide:
- scene_number (1..{target_scenes})
- chapter_number (matching chapter)
- title
- scene_description (visual environment & lighting consistent with {project['visual_style']})
- location
- duration_seconds
- script_content (concise formatted screenplay action + beats)
- emotion
- action_description
- camera_angle, camera_shot, camera_movement
- music_mood
- dialogues (list of character_name, dialogue_text, emotion, delivery_style)
"""
        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="script_generation",
                model=gemini_service.model,
                estimated_cost_usd=0.0,
                user_id=project.get("user_id"),
                project_id=project.get("project_id"),
                status="dry_run",
                dry_run=True,
            )
            return [
                {
                    "scene_number": i + 1,
                    "chapter_number": 1,
                    "title": f"Dry Run Scene {i + 1}",
                    "scene_description": "Generated locally in AI_DRY_RUN mode.",
                    "location": "Studio",
                    "duration_seconds": round(target_seconds / 3.0, 1),
                    "script_content": "Dry run scene beat.",
                    "emotion": "Neutral",
                    "action_description": "No paid API call made.",
                    "camera_angle": "Eye-level",
                    "camera_shot": "Medium Shot",
                    "camera_movement": "Static",
                    "music_mood": "Atmospheric",
                    "dialogues": [],
                }
                for i in range(3)
            ]

        ai_usage_tracker.check_daily_limit(estimate_text_cost_usd(gemini_service.model, len(prompt), 2500))
        schema_dict = build_gemini_schema_dict(ScriptGenerationOutput)
        response_schema = build_gemini_response_schema(ScriptGenerationOutput)
        log_gemini_schema_request(
            stage="script_generation",
            model=gemini_service.model,
            schema_name="ScriptGenerationOutput",
            schema_dict=schema_dict,
        )
        try:
            response = gemini_service.client.models.generate_content(
                model=gemini_service.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.7,
                    max_output_tokens=12000,
                ),
            )
        except Exception as exc:
            log_gemini_schema_error(
                stage="script_generation",
                model=gemini_service.model,
                schema_name="ScriptGenerationOutput",
                schema_dict=schema_dict,
                error=exc,
            )
            raise
        if not response.text:
            raise RuntimeError("AI Scriptwriter returned an empty response.")
        ai_usage_tracker.log_call(
            operation="script_generation",
            model=gemini_service.model,
            estimated_cost_usd=estimate_text_cost_usd(gemini_service.model, len(prompt), len(response.text)),
            user_id=project.get("user_id"),
            project_id=project.get("project_id"),
        )

        parsed = ScriptGenerationOutput.model_validate_json(response.text)
        scenes = [s.model_dump() for s in parsed.scenes]

        # Enforce FR-14 115% max duration limit strictly
        total_sec = sum(max(10.0, float(s.get("duration_seconds") or 60.0)) for s in scenes)
        if total_sec > max_seconds and total_sec > 0:
            scale = target_seconds / total_sec
            for s in scenes:
                s["duration_seconds"] = round(max(10.0, float(s["duration_seconds"]) * scale), 1)
        return scenes

    @classmethod
    async def generate(
        cls,
        project: Dict[str, Any],
        story: Dict[str, Any],
        characters: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(cls._generate_sync, project, story, characters)


class AIEditor:
    """
    VideoAssembler / AIEditor (Phase 3 Step 7):
    - Orders scenes sequentially (FR-32)
    - Validates final duration <= 115% limit (FR-14)
    - Generates WebVTT subtitles ONLY when subtitle_enabled=True (FR-34)
    - Generates ambient WAV soundtrack ONLY when music_enabled=True (FR-34)
    - Invokes ffmpeg to merge MP4 if ffmpeg is installed, otherwise creates a valid
      assembled media manifest & tracks so VideoPlayerPage plays back seamlessly.
    """

    @staticmethod
    def _format_vtt_time(seconds: float) -> str:
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        ms = int(round((seconds - int(seconds)) * 1000))
        return f"{hrs:02d}:{mins:02d}:{secs:02d}.{ms:03d}"

    @classmethod
    def _build_vtt(cls, scenes: List[Dict[str, Any]]) -> str:
        lines = ["WEBVTT", ""]
        cursor = 0.0
        for sc in scenes:
            dur = float(sc.get("duration_seconds") or 60.0)
            dialogues = sc.get("dialogues") or []
            if dialogues:
                step = dur / len(dialogues)
                for idx, dlg in enumerate(dialogues):
                    st = cursor + idx * step
                    en = cursor + (idx + 1) * step - 0.1
                    lines.append(f"{cls._format_vtt_time(st)} --> {cls._format_vtt_time(max(st + 0.5, en))}")
                    lines.append(f"{dlg.get('character_name', 'Narrator')}: {dlg.get('dialogue_text', '')}")
                    lines.append("")
            else:
                lines.append(f"{cls._format_vtt_time(cursor)} --> {cls._format_vtt_time(cursor + max(1.0, dur - 0.2))}")
                lines.append(f"[{sc.get('title', 'Scene')}] {sc.get('scene_description', '')[:120]}")
                lines.append("")
            cursor += dur
        return "\n".join(lines)

    @staticmethod
    def _generate_ambient_wav(output_path: Path, duration_seconds: float = 12.0) -> int:
        sample_rate = 16000
        total_frames = int(sample_rate * min(duration_seconds, 20.0))
        with wave.open(str(output_path), "w") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = bytearray()
            for i in range(total_frames):
                t = i / sample_rate
                # Gentle warm ambient chord (A2 + E3 + C#4) soft pad
                val = (
                    0.35 * math.sin(2 * math.pi * 110.0 * t)
                    + 0.25 * math.sin(2 * math.pi * 164.81 * t)
                    + 0.20 * math.sin(2 * math.pi * 220.0 * t)
                )
                envelope = min(1.0, t / 1.5) * min(1.0, (total_frames / sample_rate - t) / 1.5)
                sample = int(max(-32767, min(32767, val * envelope * 4200)))
                frames.extend(struct.pack("<h", sample))
            wf.writeframes(bytes(frames))
        return output_path.stat().st_size

    @classmethod
    def assemble(
        cls,
        project: Dict[str, Any],
        scenes: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        ordered_scenes = sorted(scenes, key=lambda s: int(s.get("scene_number") or 0))
        if not ordered_scenes:
            raise ValueError("Cannot assemble video without generated scenes.")

        target_minutes = int(project.get("target_duration_minutes") or 10)
        max_seconds = float(project.get("max_duration_minutes") or (target_minutes * 1.15)) * 60.0
        total_duration = sum(float(s.get("duration_seconds") or 60.0) for s in ordered_scenes)

        if total_duration > max_seconds:
            raise ValueError(
                f"Assembled duration ({total_duration:.1f}s) exceeds 115% limit ({max_seconds:.1f}s)."
            )

        with tempfile.TemporaryDirectory(prefix="airector_assembly_") as tmp_str:
            tmp_dir = Path(tmp_str)

            subtitle_asset = None
            if project.get("subtitle_enabled", True):
                vtt_content = cls._build_vtt(ordered_scenes)
                vtt_bytes = vtt_content.encode("utf-8")
                vtt_name = f"subtitles_{uuid.uuid4().hex[:8]}.vtt"
                subtitle_asset = {
                    "media_type": "subtitle",
                    "asset_type": "SUBTITLE",
                    "category": "exports",
                    "asset_name": vtt_name,
                    "mime_type": "text/vtt",
                    "data": vtt_bytes,
                    "file_size_bytes": len(vtt_bytes),
                }

            audio_asset = None
            if project.get("music_enabled", True):
                wav_name = f"soundtrack_{uuid.uuid4().hex[:8]}.wav"
                wav_path = tmp_dir / wav_name
                cls._generate_ambient_wav(wav_path, duration_seconds=16.0)
                wav_bytes = wav_path.read_bytes()
                audio_asset = {
                    "media_type": "audio",
                    "asset_type": "AUDIO",
                    "category": "audio",
                    "asset_name": wav_name,
                    "mime_type": "audio/wav",
                    "data": wav_bytes,
                    "file_size_bytes": len(wav_bytes),
                }

            # Optional ffmpeg MP4 render if ffmpeg & scene images exist (supports MinIO & legacy local_storage)
            mp4_asset = None
            ffmpeg_bin = shutil.which("ffmpeg")
            scene_image_files = []
            if ffmpeg_bin:
                for idx, sc in enumerate(ordered_scenes):
                    dur = min(float(sc.get("duration_seconds") or 4.0), 6.0)
                    img_asset_id = sc.get("image_asset_id")
                    local_img: Optional[Path] = None

                    if img_asset_id:
                        try:
                            asset = db_repo.get_media_asset(
                                img_asset_id,
                                project["user_id"],
                                resolve_presigned=False,
                            )
                            if asset and asset.get("storage_provider") == "minio" and asset.get("object_key"):
                                img_bytes = storage_service.download_bytes(asset["object_key"])
                                ext = Path(asset.get("asset_name") or ".png").suffix or ".png"
                                local_img = tmp_dir / f"scene_{idx}{ext}"
                                local_img.write_bytes(img_bytes)
                            elif asset and asset.get("object_key"):
                                cand = STORAGE_DIR / asset["object_key"]
                                if cand.exists():
                                    local_img = cand
                        except Exception:
                            local_img = None

                    if local_img is None:
                        img_url = sc.get("image_url") or ""
                        if img_url.startswith("/storage/"):
                            cand = STORAGE_DIR / img_url.replace("/storage/", "", 1)
                            if cand.exists():
                                local_img = cand

                    if local_img is not None:
                        scene_image_files.append((local_img, dur))

            if ffmpeg_bin and scene_image_files:
                concat_txt = tmp_dir / "concat.txt"
                lines = []
                for img_path, dur in scene_image_files:
                    lines.append(f"file '{img_path.as_posix()}'")
                    lines.append(f"duration {dur:.2f}")
                lines.append(f"file '{scene_image_files[-1][0].as_posix()}'")
                concat_txt.write_text("\n".join(lines), encoding="utf-8")

                mp4_name = f"final_{uuid.uuid4().hex[:8]}.mp4"
                mp4_path = tmp_dir / mp4_name
                cmd = [
                    ffmpeg_bin, "-y", "-f", "concat", "-safe", "0",
                    "-i", str(concat_txt), "-pix_fmt", "yuv420p", str(mp4_path),
                ]
                try:
                    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                    if mp4_path.exists():
                        mp4_bytes = mp4_path.read_bytes()
                        mp4_asset = {
                            "media_type": "video",
                            "asset_type": "FINAL_VIDEO",
                            "category": "videos",
                            "asset_name": mp4_name,
                            "mime_type": "video/mp4",
                            "data": mp4_bytes,
                            "file_size_bytes": len(mp4_bytes),
                        }
                except Exception:
                    pass

            manifest = {
                "project_id": project["project_id"],
                "project_name": project["project_name"],
                "aspect_ratio": project.get("aspect_ratio", "16:9"),
                "visual_style": project.get("visual_style"),
                "target_duration_minutes": target_minutes,
                "total_duration_seconds": round(total_duration, 1),
                "max_duration_seconds": round(max_seconds, 1),
                "subtitle_enabled": bool(project.get("subtitle_enabled", True)),
                "music_enabled": bool(project.get("music_enabled", True)),
                "subtitle_url": None,
                "audio_url": None,
                "video_url": None,
                "scenes": [
                    {
                        "scene_id": s["scene_id"],
                        "scene_number": s["scene_number"],
                        "title": s["title"],
                        "duration_seconds": s["duration_seconds"],
                        "start_time_seconds": s.get("start_time_seconds", 0),
                        "image_asset_id": s.get("image_asset_id"),
                        "image_url": s.get("image_url"),
                        "emotion": s.get("emotion"),
                        "scene_description": s.get("scene_description"),
                        "dialogues": s.get("dialogues", []),
                    }
                    for s in ordered_scenes
                ],
            }
            manifest_name = f"assembly_{uuid.uuid4().hex[:8]}.json"
            manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")

            manifest_asset = {
                "media_type": "json",
                "asset_type": "ASSEMBLY_MANIFEST" if mp4_asset else "FINAL_VIDEO",
                "category": "exports",
                "asset_name": manifest_name,
                "mime_type": "application/json",
                "data": manifest_bytes,
                "file_size_bytes": len(manifest_bytes),
            }

            return {
                "total_duration_seconds": round(total_duration, 1),
                "max_duration_seconds": round(max_seconds, 1),
                "subtitle_asset": subtitle_asset,
                "audio_asset": audio_asset,
                "mp4_asset": mp4_asset,
                "manifest_asset": manifest_asset,
                "manifest": manifest,
            }
