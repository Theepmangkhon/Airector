import json
import os
import ssl
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse

import pg8000.dbapi

from app.services.storage_service import StorageServiceError, storage_service

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = BACKEND_ROOT / ".env"
STORAGE_DIR = BACKEND_ROOT / "storage"
MEDIA_DIR = STORAGE_DIR / "media"

# Enum normalization maps matching live Supabase PostgreSQL enums
_WORKFLOW_TO_PROJECT_STATUS = {
    "DRAFT": "draft",
    "GENERATING_STORY": "generating",
    "STORY_REVIEW": "awaiting_approval",
    "GENERATING_CHARACTERS": "generating",
    "CHARACTER_REVIEW": "awaiting_approval",
    "GENERATING_SCRIPT": "generating",
    "SCRIPT_READY": "awaiting_approval",
    "GENERATING_SCENES": "generating",
    "ASSEMBLING_VIDEO": "assembling",
    "COMPLETED": "completed",
    "FAILED": "failed",
    "ARCHIVED": "archived",
}

_MODE_MAP = {
    "text_to_video": "text_to_video",
    "text to video": "text_to_video",
    "image_to_video": "image_to_video",
    "image to video": "image_to_video",
    "flash_generation": "flash_generation",
    "flash generation": "flash_generation",
}

_STYLE_MAP = {
    "3d_cartoon": "cartoon_3d",
    "3d cartoon": "cartoon_3d",
    "cartoon_3d": "cartoon_3d",
    "niji": "niji",
    "niji_style": "niji",
    "niji style": "niji",
    "2d_cartoon": "cartoon_2d",
    "2d cartoon": "cartoon_2d",
    "cartoon_2d": "cartoon_2d",
    "cinematic": "cinematic",
    "cinematic_style": "cinematic",
    "cinematic style": "cinematic",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_now_dt() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_id(prefix: str = "") -> str:
    """Return a valid UUIDv4 string for PostgreSQL uuid columns."""
    return str(uuid.uuid4())


def _load_database_url() -> str:
    url = os.getenv("DATABASE_URL") or ""
    if not url and ENV_PATH.exists():
        for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "DATABASE_URL":
                url = v.strip().strip('"').strip("'")
                break
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured in Airector-backend/.env"
        )
    return url


def _serialize_val(val: Any) -> Any:
    if isinstance(val, uuid.UUID):
        return str(val)
    if isinstance(val, datetime):
        return val.replace(tzinfo=timezone.utc).isoformat() if val.tzinfo is None else val.isoformat()
    if isinstance(val, Decimal):
        return float(val)
    return val


def _rows_to_dicts(cursor) -> List[Dict[str, Any]]:
    cols = [d[0] for d in (cursor.description or [])]
    return [
        {col: _serialize_val(val) for col, val in zip(cols, row)}
        for row in cursor.fetchall()
    ]


def _row_to_dict(cursor) -> Optional[Dict[str, Any]]:
    cols = [d[0] for d in (cursor.description or [])]
    row = cursor.fetchone()
    if row is None:
        return None
    return {col: _serialize_val(val) for col, val in zip(cols, row)}


def _json_load(val: Any, default: Any) -> Any:
    if val is None:
        return default
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except Exception:
            return default
    return default


def _normalize_mode(val: Optional[str]) -> str:
    key = (val or "text_to_video").strip().lower()
    return _MODE_MAP.get(key, "text_to_video")


def _normalize_style(val: Optional[str]) -> str:
    key = (val or "cinematic").strip().lower()
    return _STYLE_MAP.get(key, "cinematic")


def _normalize_approval(val: Optional[str]) -> str:
    key = (val or "pending").strip().lower()
    if key in {"pending", "approved", "rejected"}:
        return key
    return "pending"


def _normalize_job_status(val: Optional[str]) -> str:
    key = (val or "queued").strip().lower()
    if key in {"queued", "processing", "completed", "failed", "cancelled"}:
        return key
    return "queued"


def _normalize_media_type(val: Optional[str]) -> str:
    key = (val or "image").strip().lower()
    if key in {"image", "video", "audio", "script", "json", "subtitle"}:
        return key
    return "image"


class DatabaseRepository:
    """
    PostgreSQL repository backed by the user's Supabase database.
    Preserves all existing tables, enums, foreign keys, and user ownership checks.
    """

    def __init__(self) -> None:
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._has_sprite_cols: Optional[bool] = None
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE

    def _connect(self):
        db_url = _load_database_url()
        parsed = urlparse(db_url)
        conn = pg8000.dbapi.connect(
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            host=parsed.hostname or "",
            port=parsed.port or 5432,
            database=(parsed.path or "/postgres").lstrip("/") or "postgres",
            ssl_context=self._ssl_ctx,
            timeout=20,
        )
        return conn

    def ping(self) -> bool:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            return cur.fetchone()[0] == 1
        finally:
            conn.close()

    @staticmethod
    def _row_to_project(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        cfg = _json_load(d.pop("config_json", None), {})
        if not isinstance(cfg, dict):
            cfg = {}

        workflow_stage = d.get("workflow_stage") or "DRAFT"
        d["db_project_status"] = d.get("project_status")
        d["project_status"] = workflow_stage

        # Unpack config_json fields expected by frontend & services
        d["keywords"] = cfg.get("keywords", [])
        d["max_duration_minutes"] = cfg.get("max_duration_minutes", max(1, int(round((d.get("target_duration_minutes") or 10) * 1.15))))
        d["negative_prompt"] = cfg.get("negative_prompt", "")
        d["main_character_input"] = cfg.get("main_character_input", "")
        d["subtitle_enabled"] = bool(cfg.get("subtitle_enabled", True))
        d["music_enabled"] = bool(cfg.get("music_enabled", True))
        d["plot_twist_enabled"] = bool(cfg.get("plot_twist_enabled", False))
        d["camera_motion"] = cfg.get("camera_motion", "Dynamic")
        d["motion_strength"] = cfg.get("motion_strength", 5)
        d["flash_genre"] = cfg.get("flash_genre", d.get("genre") or "")
        d["aspect_ratio"] = cfg.get("aspect_ratio", "16:9")
        d["thumbnail_url"] = cfg.get("thumbnail_url")
        d["failed_stage"] = cfg.get("failed_stage")
        raw_refs = cfg.get("character_references")
        d["character_references"] = raw_refs if isinstance(raw_refs, list) else []
        if cfg.get("visual_style"):
            d["visual_style"] = cfg["visual_style"]
        if cfg.get("generation_mode"):
            d["generation_mode"] = cfg["generation_mode"]
        return d

    # ------------------------------------------------------------------
    # PROJECTS
    # ------------------------------------------------------------------
    def create_project(self, user_id: str, cfg: Dict[str, Any], source_image_url: Optional[str] = None) -> Dict[str, Any]:
        now = utc_now_dt()
        project_id = new_id()
        prod = cfg["production_config"]
        config_json = {
            "keywords": cfg.get("keywords", []),
            "max_duration_minutes": cfg.get("max_duration_minutes"),
            "negative_prompt": cfg.get("negative_prompt", ""),
            "main_character_input": cfg.get("main_character", ""),
            "subtitle_enabled": bool(prod.get("subtitle_enabled", True)),
            "music_enabled": bool(prod.get("music_enabled", True)),
            "plot_twist_enabled": bool(prod.get("plot_twist_enabled", False)),
            "camera_motion": prod.get("camera_motion", "Dynamic"),
            "motion_strength": prod.get("motion_strength", 5),
            "flash_genre": cfg.get("flash_genre", ""),
            "aspect_ratio": prod.get("aspect_ratio", "16:9"),
            "thumbnail_url": source_image_url,
            "failed_stage": None,
            "generation_mode": cfg.get("generation_mode", "text_to_video"),
            "visual_style": cfg.get("visual_style", "cinematic"),
        }
        db_mode = _normalize_mode(cfg.get("generation_mode"))
        db_style = _normalize_style(cfg.get("visual_style"))
        genre_val = cfg.get("flash_genre") or (", ".join(cfg.get("keywords", [])[:2]) if cfg.get("keywords") else "")

        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO public.projects (
                    project_id, user_id, project_name, description, project_status,
                    workflow_stage, generation_mode, visual_style, target_duration_minutes,
                    genre, mood, user_prompt, config_json, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, 'draft'::public.project_status,
                    'DRAFT', %s::public.generation_mode, %s::public.visual_style, %s,
                    %s, %s, %s, %s::jsonb, %s, %s
                )
                """,
                (
                    project_id,
                    user_id,
                    cfg["project_name"],
                    (cfg.get("user_prompt") or "")[:240],
                    db_mode,
                    db_style,
                    int(cfg["target_duration_minutes"]),
                    genre_val,
                    "",
                    cfg.get("user_prompt") or "",
                    json.dumps(config_json, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_project(project_id, user_id)

    def list_projects(self, user_id: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM public.projects WHERE user_id = %s ORDER BY COALESCE(updated_at, created_at) DESC",
                (user_id,),
            )
            rows = _rows_to_dicts(cur)
            projects = [self._row_to_project(r) for r in rows]
            for p in projects:
                cur.execute(
                    "SELECT * FROM public.generation_jobs WHERE project_id = %s ORDER BY created_at DESC LIMIT 1",
                    (p["project_id"],),
                )
                job_row = _row_to_dict(cur)
                p["latest_job"] = self._row_to_job(job_row) if job_row else None
            return projects
        finally:
            conn.close()

    def get_project(self, project_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM public.projects WHERE project_id = %s AND user_id = %s",
                (project_id, user_id),
            )
            row = _row_to_dict(cur)
            return self._row_to_project(row) if row else None
        finally:
            conn.close()

    def get_project_internal(self, project_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM public.projects WHERE project_id = %s",
                (project_id,),
            )
            row = _row_to_dict(cur)
            return self._row_to_project(row) if row else None
        finally:
            conn.close()

    def update_project(self, project_id: str, user_id: Optional[str], updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        config_keys = {
            "keywords", "max_duration_minutes", "negative_prompt", "main_character_input",
            "subtitle_enabled", "music_enabled", "plot_twist_enabled", "camera_motion",
            "motion_strength", "flash_genre", "aspect_ratio", "thumbnail_url", "failed_stage",
            "character_references",
        }
        direct_keys = {
            "project_name", "description", "target_duration_minutes", "genre", "mood",
            "user_prompt", "source_image_asset_id", "final_video_asset_id",
            "final_video_url", "error_message", "completed_at",
        }

        conn = self._connect()
        try:
            cur = conn.cursor()
            if user_id:
                cur.execute("SELECT config_json FROM public.projects WHERE project_id = %s AND user_id = %s", (project_id, user_id))
            else:
                cur.execute("SELECT config_json FROM public.projects WHERE project_id = %s", (project_id,))
            existing = cur.fetchone()
            if not existing:
                return None
            cfg = _json_load(existing[0], {})
            if not isinstance(cfg, dict):
                cfg = {}

            fields: List[str] = []
            values: List[Any] = []
            cfg_changed = False

            for k, v in updates.items():
                if k in config_keys:
                    cfg[k] = v
                    cfg_changed = True
                elif k == "project_status":
                    stage = str(v).upper()
                    db_status = _WORKFLOW_TO_PROJECT_STATUS.get(stage, "draft")
                    fields.append("workflow_stage = %s")
                    values.append(stage)
                    fields.append("project_status = %s::public.project_status")
                    values.append(db_status)
                elif k == "generation_mode":
                    cfg["generation_mode"] = v
                    cfg_changed = True
                    fields.append("generation_mode = %s::public.generation_mode")
                    values.append(_normalize_mode(v))
                elif k == "visual_style":
                    cfg["visual_style"] = v
                    cfg_changed = True
                    fields.append("visual_style = %s::public.visual_style")
                    values.append(_normalize_style(v))
                elif k in direct_keys:
                    if k == "completed_at" and isinstance(v, str):
                        try:
                            v = datetime.fromisoformat(v.replace("Z", "+00:00")).replace(tzinfo=None)
                        except Exception:
                            v = utc_now_dt()
                    fields.append(f"{k} = %s")
                    values.append(v)

            if cfg_changed:
                fields.append("config_json = %s::jsonb")
                values.append(json.dumps(cfg, ensure_ascii=False))

            if not fields:
                return self.get_project(project_id, user_id) if user_id else self.get_project_internal(project_id)

            fields.append("updated_at = %s")
            values.append(utc_now_dt())

            if user_id:
                where_clause = "project_id = %s AND user_id = %s"
                values.extend([project_id, user_id])
            else:
                where_clause = "project_id = %s"
                values.append(project_id)

            cur.execute(f"UPDATE public.projects SET {', '.join(fields)} WHERE {where_clause}", values)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_project(project_id, user_id) if user_id else self.get_project_internal(project_id)

    def delete_project(self, project_id: str, user_id: str) -> bool:
        """
        Safely delete a project owned by user_id in reverse FK order
        (live Supabase FKs have ON DELETE NO ACTION).
        """
        conn = self._connect()
        assets: List[Dict[str, Any]] = []
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT project_id FROM public.projects WHERE project_id = %s AND user_id = %s",
                (project_id, user_id),
            )
            if not cur.fetchone():
                return False

            cur.execute(
                "SELECT object_key, storage_provider FROM public.media_assets WHERE project_id = %s",
                (project_id,),
            )
            assets = _rows_to_dicts(cur)

            # 1. Clear circular asset FK pointers on project/story/scene entities
            cur.execute(
                "UPDATE public.projects SET source_image_asset_id = NULL, final_video_asset_id = NULL WHERE project_id = %s",
                (project_id,),
            )
            cur.execute(
                """
                UPDATE public.chapters SET illustration_asset_id = NULL
                WHERE story_id IN (SELECT story_id FROM public.stories WHERE project_id = %s)
                """,
                (project_id,),
            )
            cur.execute(
                """
                UPDATE public.characters SET reference_asset_id = NULL
                WHERE story_id IN (SELECT story_id FROM public.stories WHERE project_id = %s)
                """,
                (project_id,),
            )
            cur.execute(
                """
                UPDATE public.scenes SET image_asset_id = NULL, video_asset_id = NULL, previous_scene_id = NULL
                WHERE chapter_id IN (
                    SELECT ch.chapter_id FROM public.chapters ch
                    JOIN public.stories st ON st.story_id = ch.story_id
                    WHERE st.project_id = %s
                )
                """,
                (project_id,),
            )
            cur.execute(
                """
                UPDATE public.scene_music SET music_asset_id = NULL
                WHERE scene_id IN (
                    SELECT sc.scene_id FROM public.scenes sc
                    JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
                    JOIN public.stories st ON st.story_id = ch.story_id
                    WHERE st.project_id = %s
                )
                """,
                (project_id,),
            )

            # 2. Delete job_events, video_unlocks, media_assets, generation_jobs
            cur.execute(
                "DELETE FROM public.job_events WHERE job_id IN (SELECT job_id FROM public.generation_jobs WHERE project_id = %s)",
                (project_id,),
            )
            cur.execute(
                "DELETE FROM public.video_unlocks WHERE asset_id IN (SELECT asset_id FROM public.media_assets WHERE project_id = %s)",
                (project_id,),
            )
            cur.execute("DELETE FROM public.media_assets WHERE project_id = %s", (project_id,))
            cur.execute("DELETE FROM public.generation_jobs WHERE project_id = %s", (project_id,))

            # 3. Delete scene-level child tables
            scene_sub = """
                SELECT sc.scene_id FROM public.scenes sc
                JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
                JOIN public.stories st ON st.story_id = ch.story_id
                WHERE st.project_id = %s
            """
            for tbl in ("camera_states", "scene_character_positions", "scene_music", "dialogues"):
                cur.execute(f"DELETE FROM public.{tbl} WHERE scene_id IN ({scene_sub})", (project_id,))

            # 4. Delete character/story child tables
            story_sub = "SELECT story_id FROM public.stories WHERE project_id = %s"
            cur.execute(
                f"DELETE FROM public.character_states WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id IN ({story_sub}))",
                (project_id,),
            )
            cur.execute(
                f"DELETE FROM public.character_voice_profiles WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id IN ({story_sub}))",
                (project_id,),
            )
            cur.execute(f"DELETE FROM public.story_facts WHERE story_id IN ({story_sub})", (project_id,))
            cur.execute(f"DELETE FROM public.story_versions WHERE story_id IN ({story_sub})", (project_id,))

            # 5. Delete scenes -> chapters -> characters -> stories -> project
            cur.execute(f"DELETE FROM public.scenes WHERE scene_id IN ({scene_sub})", (project_id,))
            cur.execute(f"DELETE FROM public.chapters WHERE story_id IN ({story_sub})", (project_id,))
            cur.execute(f"DELETE FROM public.characters WHERE story_id IN ({story_sub})", (project_id,))
            cur.execute("DELETE FROM public.stories WHERE project_id = %s", (project_id,))
            cur.execute("DELETE FROM public.projects WHERE project_id = %s AND user_id = %s", (project_id, user_id))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        for row in assets:
            key = row.get("object_key")
            provider = row.get("storage_provider") or "local_storage"
            if not key:
                continue
            if provider == "minio":
                try:
                    storage_service.delete_object(key)
                except Exception:
                    pass
            else:
                fpath = STORAGE_DIR / key
                if fpath.exists() and fpath.is_file():
                    try:
                        fpath.unlink()
                    except Exception:
                        pass
        return True

    # ------------------------------------------------------------------
    # STORIES & CHAPTERS
    # ------------------------------------------------------------------
    def _delete_story_tree(self, cur, story_id: str) -> None:
        scene_sub = """
            SELECT sc.scene_id FROM public.scenes sc
            JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
            WHERE ch.story_id = %s
        """
        cur.execute(
            f"UPDATE public.scenes SET previous_scene_id = NULL WHERE scene_id IN ({scene_sub})",
            (story_id,),
        )
        cur.execute(
            f"UPDATE public.generation_jobs SET scene_id = NULL WHERE scene_id IN ({scene_sub})",
            (story_id,),
        )
        for tbl in ("camera_states", "scene_character_positions", "scene_music", "dialogues"):
            cur.execute(f"DELETE FROM public.{tbl} WHERE scene_id IN ({scene_sub})", (story_id,))
        cur.execute(
            "DELETE FROM public.character_states WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id = %s)",
            (story_id,),
        )
        cur.execute(
            "DELETE FROM public.character_voice_profiles WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id = %s)",
            (story_id,),
        )
        cur.execute("DELETE FROM public.story_facts WHERE story_id = %s", (story_id,))
        cur.execute("DELETE FROM public.story_versions WHERE story_id = %s", (story_id,))
        cur.execute(f"DELETE FROM public.scenes WHERE scene_id IN ({scene_sub})", (story_id,))
        cur.execute("DELETE FROM public.chapters WHERE story_id = %s", (story_id,))
        cur.execute("DELETE FROM public.characters WHERE story_id = %s", (story_id,))
        cur.execute("DELETE FROM public.stories WHERE story_id = %s", (story_id,))

    def save_generated_story(self, project_id: str, story_data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT story_id, version FROM public.stories WHERE project_id = %s", (project_id,))
            existing = cur.fetchone()
            version = (existing[1] + 1) if existing else 1
            if existing:
                self._delete_story_tree(cur, str(existing[0]))

            story_id = new_id()
            story_scope = {
                "tagline": story_data.get("tagline", ""),
                "genre": story_data.get("genre", []),
            }
            cur.execute(
                """
                INSERT INTO public.stories (
                    story_id, project_id, title, synopsis, theme,
                    world_rules, story_scope, plot_content, raw_payload,
                    core_conflict, climax, ending,
                    version, approval_status, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s::jsonb, %s::jsonb, %s, %s::jsonb,
                    %s, %s, %s,
                    %s, 'pending'::public.approval_status, %s, %s
                )
                """,
                (
                    story_id,
                    project_id,
                    story_data.get("story_title", "Untitled Story"),
                    story_data.get("synopsis", ""),
                    story_data.get("main_theme", ""),
                    json.dumps(story_data.get("world_rules", []), ensure_ascii=False),
                    json.dumps(story_scope, ensure_ascii=False),
                    json.dumps(story_data, ensure_ascii=False),
                    json.dumps(story_data, ensure_ascii=False),
                    story_data.get("core_conflict", ""),
                    story_data.get("climax", ""),
                    story_data.get("ending", ""),
                    version,
                    now,
                    now,
                ),
            )

            chapters = list(story_data.get("chapters") or [])
            twist = story_data.get("plot_twist_chapter")
            for ch in chapters:
                ch_id = new_id()
                summary = ch.get("summary", "")
                key_events = ch.get("key_events", [])
                content = "\n".join([summary, *[f"• {ev}" for ev in key_events]]).strip()
                cur.execute(
                    """
                    INSERT INTO public.chapters (
                        chapter_id, story_id, chapter_number, title,
                        summary, content, mood, key_events, visual_cues,
                        version, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                    """,
                    (
                        ch_id,
                        story_id,
                        int(ch.get("chapter_number", 1)),
                        ch.get("title", "Chapter"),
                        summary,
                        content,
                        ch.get("mood", "Mystery"),
                        json.dumps(key_events, ensure_ascii=False),
                        json.dumps(
                            {
                                "purpose": ch.get("purpose", ""),
                                "character_development": ch.get("character_development", ""),
                                "ending_hook": ch.get("ending_hook", ""),
                            },
                            ensure_ascii=False,
                        ),
                        version,
                        now,
                        now,
                    ),
                )

            if twist:
                ch_id = new_id()
                key_events = [k for k in [twist.get("setup", ""), twist.get("revelation", ""), twist.get("impact", "")] if k]
                content = "\n\n".join(
                    [
                        f"Setup: {twist.get('setup', '')}",
                        f"Revelation: {twist.get('revelation', '')}",
                        f"Impact: {twist.get('impact', '')}",
                        f"Ending: {twist.get('ending', '')}",
                    ]
                ).strip()
                cur.execute(
                    """
                    INSERT INTO public.chapters (
                        chapter_id, story_id, chapter_number, title,
                        summary, content, mood, key_events, visual_cues,
                        version, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                    """,
                    (
                        ch_id,
                        story_id,
                        int(twist.get("chapter_number", len(chapters) + 1)),
                        twist.get("title", "Plot Twist"),
                        twist.get("revelation", ""),
                        content,
                        "Dark",
                        json.dumps(key_events, ensure_ascii=False),
                        json.dumps(
                            {
                                "purpose": twist.get("twist_type", "Plot Twist"),
                                "character_development": twist.get("impact", ""),
                                "ending_hook": twist.get("ending", ""),
                            },
                            ensure_ascii=False,
                        ),
                        version,
                        now,
                        now,
                    ),
                )

            cur.execute(
                """
                UPDATE public.projects
                SET project_name = CASE WHEN project_name = 'Untitled Short Film' THEN %s ELSE project_name END,
                    genre = %s,
                    updated_at = %s
                WHERE project_id = %s
                """,
                (
                    story_data.get("story_title", "Untitled Short Film"),
                    ", ".join(story_data.get("genre", [])),
                    now,
                    project_id,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_story_with_chapters(project_id)

    def get_story_with_chapters(self, project_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM public.stories WHERE project_id = %s", (project_id,))
            story = _row_to_dict(cur)
            if not story:
                return None

            scope = _json_load(story.get("story_scope"), {})
            if not isinstance(scope, dict):
                scope = {}
            story["tagline"] = scope.get("tagline", "")
            story["genre"] = scope.get("genre", [])
            story["world_rules"] = _json_load(story.get("world_rules"), [])
            raw_plot = story.get("raw_payload") if story.get("raw_payload") is not None else story.get("plot_content")
            story["plot_content"] = _json_load(raw_plot, {})
            story["approval_status"] = str(story.get("approval_status") or "pending").upper()

            cur.execute(
                "SELECT * FROM public.chapters WHERE story_id = %s ORDER BY chapter_number ASC",
                (story["story_id"],),
            )
            chapters = []
            for ch in _rows_to_dicts(cur):
                ch["key_events"] = _json_load(ch.get("key_events"), [])
                cues = _json_load(ch.get("visual_cues"), {})
                if isinstance(cues, dict):
                    ch["purpose"] = cues.get("purpose", "")
                    ch["character_development"] = cues.get("character_development", "")
                    ch["ending_hook"] = cues.get("ending_hook", "")
                    ch["visual_composition"] = cues.get("visual_composition", "")
                else:
                    ch["purpose"] = ""
                    ch["character_development"] = ""
                    ch["ending_hook"] = ""
                    ch["visual_composition"] = ch.get("visual_cues") or ""
                ch["image_asset_id"] = ch.get("illustration_asset_id")
                ch["image_url"] = ch.get("illustration_url")
                ch["prompt_used"] = ch.get("illustration_prompt")
                chapters.append(ch)
            story["chapters"] = chapters
            return story
        finally:
            conn.close()

    def update_story_and_chapters(self, project_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT story_id, story_scope FROM public.stories WHERE project_id = %s", (project_id,))
            s_row = cur.fetchone()
            if not s_row:
                return None
            story_id = str(s_row[0])
            scope = _json_load(s_row[1], {})
            if not isinstance(scope, dict):
                scope = {}

            if any(k in updates for k in ("title", "tagline", "synopsis", "theme")):
                if updates.get("tagline") is not None:
                    scope["tagline"] = updates["tagline"]
                cur.execute(
                    """
                    UPDATE public.stories SET
                        title = COALESCE(%s, title),
                        synopsis = COALESCE(%s, synopsis),
                        theme = COALESCE(%s, theme),
                        story_scope = %s::jsonb,
                        updated_at = %s
                    WHERE story_id = %s
                    """,
                    (
                        updates.get("title"),
                        updates.get("synopsis"),
                        updates.get("theme"),
                        json.dumps(scope, ensure_ascii=False),
                        now,
                        story_id,
                    ),
                )

            for ch_upd in updates.get("chapters") or []:
                ch_id = ch_upd.get("chapter_id")
                if not ch_id:
                    continue
                cur.execute(
                    """
                    UPDATE public.chapters SET
                        title = COALESCE(%s, title),
                        summary = COALESCE(%s, summary),
                        content = COALESCE(%s, content),
                        mood = COALESCE(%s, mood),
                        key_events = COALESCE(%s::jsonb, key_events),
                        updated_at = %s
                    WHERE chapter_id = %s AND story_id = %s
                    """,
                    (
                        ch_upd.get("title"),
                        ch_upd.get("summary"),
                        ch_upd.get("content"),
                        ch_upd.get("mood"),
                        json.dumps(ch_upd["key_events"], ensure_ascii=False)
                        if ch_upd.get("key_events") is not None
                        else None,
                        now,
                        ch_id,
                        story_id,
                    ),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_story_with_chapters(project_id)

    def update_chapter_illustration(
        self,
        chapter_id: str,
        image_asset_id: Optional[str],
        image_url: Optional[str],
        mood: Optional[str],
        visual_composition: Optional[str],
        prompt_used: Optional[str],
    ) -> None:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT visual_cues FROM public.chapters WHERE chapter_id = %s", (chapter_id,))
            row = cur.fetchone()
            cues = _json_load(row[0], {}) if row else {}
            if not isinstance(cues, dict):
                cues = {}
            if visual_composition:
                cues["visual_composition"] = visual_composition
            cur.execute(
                """
                UPDATE public.chapters SET
                    illustration_asset_id = COALESCE(%s, illustration_asset_id),
                    illustration_url = COALESCE(%s, illustration_url),
                    mood = COALESCE(%s, mood),
                    visual_cues = %s,
                    illustration_prompt = COALESCE(%s, illustration_prompt),
                    illustration_status = 'completed',
                    illustration_error = NULL,
                    updated_at = %s
                WHERE chapter_id = %s
                """,
                (
                    image_asset_id,
                    image_url,
                    mood,
                    json.dumps(cues, ensure_ascii=False),
                    prompt_used,
                    now,
                    chapter_id,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def approve_story(self, project_id: str) -> Optional[Dict[str, Any]]:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "UPDATE public.stories SET approval_status = 'approved'::public.approval_status, approved_at = %s, updated_at = %s WHERE project_id = %s",
                (now, now, project_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_story_with_chapters(project_id)

    # ------------------------------------------------------------------
    # CHARACTERS
    # ------------------------------------------------------------------
    def _characters_has_sprite_columns(self, conn=None) -> bool:
        if self._has_sprite_cols is not None:
            return self._has_sprite_cols
        own_conn = conn is None
        if own_conn:
            conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'characters'
                  AND column_name IN ('sprite_sheet_asset_id', 'sprite_sheet_image_url')
                """
            )
            count = int(cur.fetchone()[0] or 0)
            self._has_sprite_cols = count == 2
            return self._has_sprite_cols
        except Exception:
            return False
        finally:
            if own_conn and conn is not None:
                conn.close()

    def save_characters(self, story_id: str, characters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            has_sprite = self._characters_has_sprite_columns(conn)
            cur.execute(
                """
                DELETE FROM public.dialogues
                WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id = %s)
                """,
                (story_id,),
            )
            cur.execute(
                "DELETE FROM public.character_states WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id = %s)",
                (story_id,),
            )
            cur.execute(
                "DELETE FROM public.character_voice_profiles WHERE character_id IN (SELECT character_id FROM public.characters WHERE story_id = %s)",
                (story_id,),
            )
            cur.execute("DELETE FROM public.characters WHERE story_id = %s", (story_id,))
            for ch in characters:
                char_id = new_id()
                if has_sprite:
                    cur.execute(
                        """
                        INSERT INTO public.characters (
                            character_id, story_id, character_name, role,
                            personality, background_story, appearance, costume,
                            visual_features, reference_asset_id, reference_image_url,
                            sprite_sheet_asset_id, sprite_sheet_image_url,
                            approval_status, current_version, created_at, updated_at
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s,
                            'pending'::public.approval_status, 1, %s, %s
                        )
                        """,
                        (
                            char_id,
                            story_id,
                            ch.get("character_name") or ch.get("name") or "Character",
                            ch.get("role", "LEAD"),
                            ch.get("personality", ""),
                            ch.get("background_story", ""),
                            ch.get("appearance", ""),
                            ch.get("costume", ""),
                            ch.get("voice_profile", ""),
                            ch.get("reference_asset_id"),
                            ch.get("reference_image_url"),
                            ch.get("sprite_sheet_asset_id"),
                            ch.get("sprite_sheet_image_url"),
                            now,
                            now,
                        ),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO public.characters (
                            character_id, story_id, character_name, role,
                            personality, background_story, appearance, costume,
                            visual_features, reference_asset_id, reference_image_url,
                            approval_status, current_version, created_at, updated_at
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            'pending'::public.approval_status, 1, %s, %s
                        )
                        """,
                        (
                            char_id,
                            story_id,
                            ch.get("character_name") or ch.get("name") or "Character",
                            ch.get("role", "LEAD"),
                            ch.get("personality", ""),
                            ch.get("background_story", ""),
                            ch.get("appearance", ""),
                            ch.get("costume", ""),
                            ch.get("voice_profile", ""),
                            ch.get("reference_asset_id"),
                            ch.get("reference_image_url"),
                            now,
                            now,
                        ),
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_characters(story_id)

    def get_characters(self, story_id: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM public.characters WHERE story_id = %s ORDER BY created_at ASC",
                (story_id,),
            )
            rows = _rows_to_dicts(cur)
            for r in rows:
                r["approval_status"] = str(r.get("approval_status") or "pending").upper()
                r["voice_profile"] = r.get("visual_features") or ""
                r.setdefault("sprite_sheet_asset_id", None)
                r.setdefault("sprite_sheet_image_url", None)
            return rows
        finally:
            conn.close()

    def update_character(self, character_id: str, story_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "character_name", "role", "personality", "background_story",
            "appearance", "costume", "reference_asset_id", "reference_image_url",
        }
        sprite_allowed = {"sprite_sheet_asset_id", "sprite_sheet_image_url"}
        conn = self._connect()
        try:
            has_sprite = self._characters_has_sprite_columns(conn)
            if has_sprite:
                allowed = allowed | sprite_allowed

            fields: List[str] = []
            values: List[Any] = []
            for k, v in updates.items():
                if k == "voice_profile":
                    fields.append("visual_features = %s")
                    values.append(v)
                elif k == "approval_status":
                    fields.append("approval_status = %s::public.approval_status")
                    values.append(_normalize_approval(v))
                elif k in allowed:
                    fields.append(f"{k} = %s")
                    values.append(v)
            if not fields:
                if any(k in sprite_allowed for k in updates) and not has_sprite:
                    raise RuntimeError(
                        "Database migration 005_character_sprite_sheet_and_project_refs.sql has not been applied yet."
                    )
                return None

            fields.append("updated_at = %s")
            values.extend([utc_now_dt(), character_id, story_id])

            cur = conn.cursor()
            cur.execute(
                f"UPDATE public.characters SET {', '.join(fields)} WHERE character_id = %s AND story_id = %s",
                values,
            )
            conn.commit()
            cur.execute(
                "SELECT * FROM public.characters WHERE character_id = %s AND story_id = %s",
                (character_id, story_id),
            )
            row = _row_to_dict(cur)
            if row:
                row["approval_status"] = str(row.get("approval_status") or "pending").upper()
                row["voice_profile"] = row.get("visual_features") or ""
                row.setdefault("sprite_sheet_asset_id", None)
                row.setdefault("sprite_sheet_image_url", None)
            return row
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def approve_characters(self, story_id: str) -> List[Dict[str, Any]]:
        now = utc_now_dt()
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "UPDATE public.characters SET approval_status = 'approved'::public.approval_status, updated_at = %s WHERE story_id = %s",
                (now, story_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_characters(story_id)

    # ------------------------------------------------------------------
    # SCENES & DIALOGUES
    # ------------------------------------------------------------------
    def save_scenes_and_dialogues(self, project_id: str, scenes_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        now = utc_now_dt()
        story = self.get_story_with_chapters(project_id)
        if not story:
            raise ValueError(f"Story not found for project {project_id}")

        chapters_by_num = {c["chapter_number"]: c["chapter_id"] for c in story.get("chapters", [])}
        if not chapters_by_num:
            raise ValueError(f"No chapters found for project {project_id}")

        chars = self.get_characters(story["story_id"])
        conn = self._connect()
        try:
            cur = conn.cursor()
            # Ensure at least one fallback character exists for dialogues.character_id NOT NULL FK
            if not chars:
                fallback_id = new_id()
                cur.execute(
                    """
                    INSERT INTO public.characters (
                        character_id, story_id, character_name, role, approval_status, current_version, created_at, updated_at
                    ) VALUES (%s, %s, 'Narrator', 'NARRATOR', 'approved'::public.approval_status, 1, %s, %s)
                    """,
                    (fallback_id, story["story_id"], now, now),
                )
                chars = [{"character_id": fallback_id, "character_name": "Narrator"}]

            char_by_name = {c["character_name"].lower(): c["character_id"] for c in chars}
            fallback_char_id = chars[0]["character_id"]

            # Delete existing scenes for this project's story
            scene_sub = """
                SELECT sc.scene_id FROM public.scenes sc
                JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
                WHERE ch.story_id = %s
            """
            cur.execute(f"UPDATE public.scenes SET previous_scene_id = NULL WHERE scene_id IN ({scene_sub})", (story["story_id"],))
            cur.execute(f"UPDATE public.generation_jobs SET scene_id = NULL WHERE scene_id IN ({scene_sub})", (story["story_id"],))
            for tbl in ("camera_states", "scene_character_positions", "scene_music", "dialogues"):
                cur.execute(f"DELETE FROM public.{tbl} WHERE scene_id IN ({scene_sub})", (story["story_id"],))
            cur.execute(f"DELETE FROM public.scenes WHERE scene_id IN ({scene_sub})", (story["story_id"],))

            prev_scene_id = None
            running_start = 0.0
            # Track per-chapter scene_number to satisfy UNIQUE(chapter_id, scene_number)
            chapter_scene_counters: Dict[str, int] = {}
            for idx, sc in enumerate(scenes_data):
                scene_id = new_id()
                ch_num = int(sc.get("chapter_number") or 1)
                chapter_id = chapters_by_num.get(ch_num) or next(iter(chapters_by_num.values()))
                chapter_scene_counters[chapter_id] = chapter_scene_counters.get(chapter_id, 0) + 1
                scene_num = int(sc.get("scene_number") or (idx + 1))
                duration = float(sc.get("duration_seconds") or 60.0)

                cur.execute(
                    """
                    INSERT INTO public.scenes (
                        scene_id, chapter_id, scene_number, title,
                        scene_description, location, start_time_seconds, duration_seconds,
                        script_content, emotion, action_description,
                        previous_scene_id, production_status, created_at, updated_at
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, 'pending', %s, %s
                    )
                    """,
                    (
                        scene_id,
                        chapter_id,
                        scene_num,
                        sc.get("title", f"Scene {scene_num}"),
                        sc.get("scene_description", ""),
                        sc.get("location", ""),
                        running_start,
                        duration,
                        sc.get("script_content", ""),
                        sc.get("emotion", "Neutral"),
                        sc.get("action_description", ""),
                        prev_scene_id,
                        now,
                        now,
                    ),
                )

                # Store camera metadata in existing camera_states table
                cur.execute(
                    """
                    INSERT INTO public.camera_states (
                        camera_state_id, scene_id, camera_angle, shot_type, lens_settings, created_at
                    ) VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                    """,
                    (
                        new_id(),
                        scene_id,
                        sc.get("camera_angle", "Eye-level"),
                        sc.get("camera_shot", "Medium Shot"),
                        json.dumps(
                            {
                                "camera_movement": sc.get("camera_movement", "Static"),
                                "music_mood": sc.get("music_mood", "Atmospheric"),
                            },
                            ensure_ascii=False,
                        ),
                        now,
                    ),
                )

                running_start += duration
                prev_scene_id = scene_id

                for d_idx, dlg in enumerate(sc.get("dialogues") or []):
                    c_name = dlg.get("character_name") or "Narrator"
                    resolved_char_id = char_by_name.get(c_name.lower()) or fallback_char_id
                    cur.execute(
                        """
                        INSERT INTO public.dialogues (
                            dialogue_id, scene_id, character_id, speaker_name,
                            dialogue_text, emotion, delivery_settings, sequence_number, created_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                        """,
                        (
                            new_id(),
                            scene_id,
                            resolved_char_id,
                            c_name,
                            dlg.get("dialogue_text", ""),
                            dlg.get("emotion", "Neutral"),
                            json.dumps({"delivery_style": dlg.get("delivery_style", "Natural")}, ensure_ascii=False),
                            d_idx + 1,
                            now,
                        ),
                    )

            conn.commit()
        except Exception as exc:
            conn.rollback()
            err_text = str(exc)
            if "22001" in err_text or "value too long" in err_text:
                import logging

                logger = logging.getLogger(__name__)
                lengths = {
                    "scene_count": len(scenes_data or []),
                    "max_title_len": max((len(str(s.get("title") or "")) for s in (scenes_data or [])), default=0),
                    "max_location_len": max((len(str(s.get("location") or "")) for s in (scenes_data or [])), default=0),
                    "max_emotion_len": max((len(str(s.get("emotion") or "")) for s in (scenes_data or [])), default=0),
                    "max_camera_angle_len": max((len(str(s.get("camera_angle") or "")) for s in (scenes_data or [])), default=0),
                    "max_camera_shot_len": max((len(str(s.get("camera_shot") or "")) for s in (scenes_data or [])), default=0),
                }
                logger.error("save_scenes_and_dialogues string-length error | project_id=%s | lengths=%s | error=%s", project_id, lengths, err_text)
            raise
        finally:
            conn.close()
        return self.get_scenes_with_dialogues(project_id)

    def _hydrate_scene(self, cur, sc: Dict[str, Any], project_id: str) -> Dict[str, Any]:
        sc["project_id"] = project_id
        sc["generation_status"] = str(sc.get("production_status") or "pending").upper()
        sc["approval_status"] = "APPROVED"

        cur.execute(
            "SELECT camera_angle, shot_type, lens_settings FROM public.camera_states WHERE scene_id = %s LIMIT 1",
            (sc["scene_id"],),
        )
        cam = _row_to_dict(cur)
        lens = _json_load(cam.get("lens_settings"), {}) if cam else {}
        sc["camera_angle"] = cam.get("camera_angle", "Eye-level") if cam else "Eye-level"
        sc["camera_shot"] = cam.get("shot_type", "Medium Shot") if cam else "Medium Shot"
        sc["camera_movement"] = lens.get("camera_movement", "Static") if isinstance(lens, dict) else "Static"
        sc["music_mood"] = lens.get("music_mood", "Atmospheric") if isinstance(lens, dict) else "Atmospheric"

        cur.execute(
            "SELECT * FROM public.dialogues WHERE scene_id = %s ORDER BY sequence_number ASC",
            (sc["scene_id"],),
        )
        dlgs = []
        for dr in _rows_to_dicts(cur):
            ds = _json_load(dr.get("delivery_settings"), {})
            dr["character_name"] = dr.get("speaker_name") or "Narrator"
            dr["delivery_style"] = ds.get("delivery_style", "Natural") if isinstance(ds, dict) else "Natural"
            dlgs.append(dr)
        sc["dialogues"] = dlgs
        return sc

    def get_scenes_with_dialogues(self, project_id: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT sc.*, ch.chapter_number
                FROM public.scenes sc
                JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
                JOIN public.stories st ON st.story_id = ch.story_id
                WHERE st.project_id = %s
                ORDER BY ch.chapter_number ASC, sc.scene_number ASC
                """,
                (project_id,),
            )
            rows = _rows_to_dicts(cur)
            return [self._hydrate_scene(cur, r, project_id) for r in rows]
        finally:
            conn.close()

    def update_scene(self, scene_id: str, project_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "title", "scene_description", "location", "duration_seconds",
            "script_content", "emotion", "action_description",
            "image_prompt", "video_prompt", "image_asset_id", "image_url",
            "video_asset_id", "video_url",
        }
        fields: List[str] = []
        values: List[Any] = []
        for k, v in updates.items():
            if k == "generation_status":
                fields.append("production_status = %s")
                values.append(str(v).lower())
            elif k in allowed:
                fields.append(f"{k} = %s")
                values.append(v)
        if not fields:
            return None
        fields.append("updated_at = %s")
        values.append(utc_now_dt())
        values.extend([scene_id, project_id])

        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                UPDATE public.scenes sc SET {', '.join(fields)}
                FROM public.chapters ch
                JOIN public.stories st ON st.story_id = ch.story_id
                WHERE sc.chapter_id = ch.chapter_id
                  AND sc.scene_id = %s
                  AND st.project_id = %s
                """,
                values,
            )
            conn.commit()
            cur.execute(
                """
                SELECT sc.*, ch.chapter_number
                FROM public.scenes sc
                JOIN public.chapters ch ON ch.chapter_id = sc.chapter_id
                JOIN public.stories st ON st.story_id = ch.story_id
                WHERE sc.scene_id = %s AND st.project_id = %s
                """,
                (scene_id, project_id),
            )
            row = _row_to_dict(cur)
            if not row:
                return None
            return self._hydrate_scene(cur, row, project_id)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # GENERATION JOBS, EVENTS, MEDIA ASSETS
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_job(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["input_payload"] = _json_load(d.get("input_payload"), {})
        d["output_payload"] = _json_load(d.pop("result_payload", None), {})
        d["job_status"] = str(d.get("job_status") or "queued").upper()
        return d

    def create_job(
        self,
        project_id: str,
        job_type: str,
        provider_name: str = "gemini",
        scene_id: Optional[str] = None,
        chapter_id: Optional[str] = None,
        character_id: Optional[str] = None,
        input_payload: Optional[Dict[str, Any]] = None,
        retry_count: int = 0,
    ) -> Dict[str, Any]:
        now = utc_now_dt()
        job_id = new_id()
        enriched_input = dict(input_payload or {})
        if chapter_id:
            enriched_input.setdefault("chapter_id", chapter_id)
        if character_id:
            enriched_input.setdefault("character_id", character_id)

        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO public.generation_jobs (
                    job_id, project_id, scene_id, job_type, provider_name,
                    job_status, progress_percent, retry_count, max_retries,
                    input_payload, result_payload, stage, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    'queued'::public.job_status, 5, %s, 3,
                    %s::jsonb, '{}'::jsonb, %s, %s, %s
                )
                """,
                (
                    job_id,
                    project_id,
                    scene_id,
                    job_type,
                    provider_name,
                    retry_count,
                    json.dumps(enriched_input, ensure_ascii=False),
                    job_type,
                    now,
                    now,
                ),
            )
            cur.execute(
                """
                INSERT INTO public.job_events (event_id, job_id, event_type, event_message, event_data, created_at)
                VALUES (%s, %s, 'JOB_CREATED', %s, '{}'::jsonb, %s)
                """,
                (new_id(), job_id, f"Queued {job_type}", now),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_job(job_id)

    def update_job(
        self,
        job_id: str,
        job_status: Optional[str] = None,
        progress_percent: Optional[int] = None,
        output_payload: Optional[Dict[str, Any]] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        started_at: Optional[str] = None,
        completed_at: Optional[str] = None,
        event_message: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        now = utc_now_dt()
        fields = ["updated_at = %s"]
        values: List[Any] = [now]

        if job_status is not None:
            fields.append("job_status = %s::public.job_status")
            values.append(_normalize_job_status(job_status))
        if progress_percent is not None:
            fields.append("progress_percent = %s")
            values.append(int(progress_percent))
        if output_payload is not None:
            fields.append("result_payload = %s::jsonb")
            values.append(json.dumps(output_payload, ensure_ascii=False))
        if error_code is not None:
            fields.append("error_code = %s")
            values.append(error_code)
        if error_message is not None:
            fields.append("error_message = %s")
            values.append(error_message)
        if started_at is not None:
            if isinstance(started_at, str):
                try:
                    started_at = datetime.fromisoformat(started_at.replace("Z", "+00:00")).replace(tzinfo=None)
                except Exception:
                    started_at = now
            fields.append("started_at = %s")
            values.append(started_at)
        if completed_at is not None:
            if isinstance(completed_at, str):
                try:
                    completed_at = datetime.fromisoformat(completed_at.replace("Z", "+00:00")).replace(tzinfo=None)
                except Exception:
                    completed_at = now
            fields.append("completed_at = %s")
            values.append(completed_at)

        values.append(job_id)
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(f"UPDATE public.generation_jobs SET {', '.join(fields)} WHERE job_id = %s", values)
            if event_message:
                cur.execute(
                    """
                    INSERT INTO public.job_events (event_id, job_id, event_type, event_message, event_data, created_at)
                    VALUES (%s, %s, %s, %s, '{}'::jsonb, %s)
                    """,
                    (new_id(), job_id, (job_status or "JOB_UPDATE").upper(), event_message, now),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM public.generation_jobs WHERE job_id = %s", (job_id,))
            row = _row_to_dict(cur)
            if not row:
                return None
            job = self._row_to_job(row)
            cur.execute(
                "SELECT * FROM public.job_events WHERE job_id = %s ORDER BY created_at ASC",
                (job_id,),
            )
            job["events"] = _rows_to_dicts(cur)
            return job
        finally:
            conn.close()

    def list_project_jobs(self, project_id: str) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM public.generation_jobs WHERE project_id = %s ORDER BY created_at DESC",
                (project_id,),
            )
            return [self._row_to_job(r) for r in _rows_to_dicts(cur)]
        finally:
            conn.close()

    def recover_stale_jobs_on_startup(self) -> int:
        """
        NFR-10: Recover incomplete queued/processing jobs after unexpected backend restart
        so projects never stay stuck spinning forever.
        """
        now = utc_now_dt()
        recovered = 0
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT job_id, project_id, job_type FROM public.generation_jobs WHERE job_status IN ('queued'::public.job_status, 'processing'::public.job_status)"
            )
            stale = cur.fetchall()
            for job_id, project_id, job_type in stale:
                recovered += 1
                cur.execute(
                    """
                    UPDATE public.generation_jobs SET
                        job_status = 'failed'::public.job_status,
                        error_code = 'SERVER_RESTART',
                        error_message = 'Generation interrupted by server restart. Click Retry to resume.',
                        updated_at = %s
                    WHERE job_id = %s
                    """,
                    (now, job_id),
                )
                cur.execute(
                    """
                    INSERT INTO public.job_events (event_id, job_id, event_type, event_message, event_data, created_at)
                    VALUES (%s, %s, 'RECOVERY', 'Marked interrupted job for retry after restart', '{}'::jsonb, %s)
                    """,
                    (new_id(), job_id, now),
                )
                cur.execute("SELECT config_json FROM public.projects WHERE project_id = %s", (project_id,))
                proj_row = cur.fetchone()
                cfg = _json_load(proj_row[0], {}) if proj_row else {}
                if not isinstance(cfg, dict):
                    cfg = {}
                if not cfg.get("failed_stage"):
                    cfg["failed_stage"] = job_type
                cur.execute(
                    """
                    UPDATE public.projects SET
                        project_status = CASE
                            WHEN workflow_stage IN ('GENERATING_STORY','GENERATING_CHARACTERS','GENERATING_SCRIPT','GENERATING_SCENES','ASSEMBLING_VIDEO')
                            THEN 'failed'::public.project_status
                            ELSE project_status
                        END,
                        workflow_stage = CASE
                            WHEN workflow_stage IN ('GENERATING_STORY','GENERATING_CHARACTERS','GENERATING_SCRIPT','GENERATING_SCENES','ASSEMBLING_VIDEO')
                            THEN 'FAILED'
                            ELSE workflow_stage
                        END,
                        config_json = %s::jsonb,
                        error_message = 'Generation interrupted by server restart. Click Retry to resume.',
                        updated_at = %s
                    WHERE project_id = %s
                    """,
                    (json.dumps(cfg, ensure_ascii=False), now, project_id),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return recovered

    @staticmethod
    def _hydrate_media_asset(row: Dict[str, Any], resolve_presigned: bool = True) -> Dict[str, Any]:
        d = dict(row)
        meta = _json_load(d.pop("metadata_json", None), {})
        if not isinstance(meta, dict):
            meta = {}
        provider = d.get("storage_provider") or meta.get("storage_provider") or "local_storage"
        d["storage_provider"] = provider
        d["metadata"] = meta
        if provider == "minio" and d.get("object_key"):
            if resolve_presigned:
                try:
                    d["file_url"] = storage_service.generate_presigned_get_url(d["object_key"])
                except StorageServiceError:
                    d["file_url"] = None
            else:
                d["file_url"] = None
        else:
            d["file_url"] = d.get("public_url")
        return d

    def create_media_asset(
        self,
        project_id: str,
        media_type: str,
        asset_name: str,
        mime_type: str,
        object_key: str,
        file_url: Optional[str],
        file_size_bytes: int,
        job_id: Optional[str] = None,
        duration_seconds: Optional[float] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        aspect_ratio: str = "16:9",
        metadata: Optional[Dict[str, Any]] = None,
        storage_provider: str = "local_storage",
        bucket_name: Optional[str] = None,
        checksum: Optional[str] = None,
        asset_status: str = "READY",
        version: int = 1,
    ) -> Dict[str, Any]:
        now = utc_now_dt()
        asset_id = new_id()
        meta = dict(metadata or {})
        meta.setdefault("aspect_ratio", aspect_ratio)
        meta["storage_provider"] = storage_provider
        resolved_bucket = bucket_name or (
            storage_service.config.bucket_name if storage_provider == "minio" else "airector-media"
        )
        # Never store permanent public URLs for private MinIO objects
        db_public_url = None if storage_provider == "minio" else file_url

        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO public.media_assets (
                    asset_id, project_id, job_id, media_type, asset_name,
                    mime_type, bucket_name, object_key, public_url,
                    file_size_bytes, checksum, duration_seconds, width, height,
                    metadata_json, visibility, storage_provider, asset_status,
                    version, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s::public.media_type, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s::jsonb, 'private'::public.asset_visibility, %s, %s,
                    %s, %s, %s
                )
                """,
                (
                    asset_id,
                    project_id,
                    job_id,
                    _normalize_media_type(media_type),
                    asset_name,
                    mime_type,
                    resolved_bucket,
                    object_key,
                    db_public_url,
                    int(file_size_bytes),
                    checksum,
                    duration_seconds,
                    width,
                    height,
                    json.dumps(meta, ensure_ascii=False),
                    storage_provider,
                    asset_status,
                    int(version or 1),
                    now,
                    now,
                ),
            )
            conn.commit()
            cur.execute("SELECT * FROM public.media_assets WHERE asset_id = %s", (asset_id,))
            return self._hydrate_media_asset(_row_to_dict(cur), resolve_presigned=True)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_media_asset(
        self,
        asset_id: str,
        user_id: str,
        resolve_presigned: bool = True,
    ) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT ma.*
                FROM public.media_assets ma
                JOIN public.projects p ON p.project_id = ma.project_id
                WHERE ma.asset_id = %s AND p.user_id = %s
                """,
                (asset_id, user_id),
            )
            row = _row_to_dict(cur)
            if not row:
                return None
            return self._hydrate_media_asset(row, resolve_presigned=resolve_presigned)
        finally:
            conn.close()

    def update_media_asset(
        self,
        asset_id: str,
        user_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        allowed = {
            "asset_name",
            "mime_type",
            "bucket_name",
            "object_key",
            "public_url",
            "file_size_bytes",
            "checksum",
            "storage_provider",
            "asset_status",
            "version",
            "metadata_json",
        }
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return self.get_media_asset(asset_id, user_id)

        fields["updated_at"] = utc_now_dt()
        set_clauses = []
        params: List[Any] = []
        for col, val in fields.items():
            if col == "metadata_json":
                set_clauses.append("metadata_json = %s::jsonb")
                params.append(json.dumps(val, ensure_ascii=False) if isinstance(val, dict) else val)
            else:
                set_clauses.append(f"{col} = %s")
                params.append(val)

        params.extend([asset_id, user_id])
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                UPDATE public.media_assets ma
                SET {', '.join(set_clauses)}
                FROM public.projects p
                WHERE ma.project_id = p.project_id
                  AND ma.asset_id = %s
                  AND p.user_id = %s
                RETURNING ma.*
                """,
                tuple(params),
            )
            row = _row_to_dict(cur)
            if not row:
                conn.rollback()
                return None
            conn.commit()
            return self._hydrate_media_asset(row, resolve_presigned=True)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def delete_media_asset(self, asset_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Verify project ownership, clear FK references, delete media_assets row,
        and return the deleted asset record so storage cleanup happens only after DB confirmation.
        """
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT ma.*
                FROM public.media_assets ma
                JOIN public.projects p ON p.project_id = ma.project_id
                WHERE ma.asset_id = %s AND p.user_id = %s
                """,
                (asset_id, user_id),
            )
            row = _row_to_dict(cur)
            if not row:
                return None

            cur.execute(
                "UPDATE public.projects SET source_image_asset_id = NULL WHERE source_image_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.projects SET final_video_asset_id = NULL WHERE final_video_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.chapters SET illustration_asset_id = NULL WHERE illustration_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.characters SET reference_asset_id = NULL, reference_image_url = NULL WHERE reference_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.scenes SET image_asset_id = NULL, image_url = NULL WHERE image_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.scenes SET video_asset_id = NULL, video_url = NULL WHERE video_asset_id = %s",
                (asset_id,),
            )
            cur.execute(
                "UPDATE public.scene_music SET music_asset_id = NULL WHERE music_asset_id = %s",
                (asset_id,),
            )
            cur.execute("DELETE FROM public.video_unlocks WHERE asset_id = %s", (asset_id,))
            cur.execute("DELETE FROM public.media_assets WHERE asset_id = %s", (asset_id,))
            conn.commit()
            return self._hydrate_media_asset(row, resolve_presigned=False)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def count_project_assets(
        self,
        project_id: str,
        media_type: Optional[str] = None,
        category: Optional[str] = None,
    ) -> int:
        conn = self._connect()
        try:
            cur = conn.cursor()
            sql = "SELECT COUNT(*) FROM public.media_assets WHERE project_id = %s"
            params: List[Any] = [project_id]
            if media_type:
                sql += " AND media_type = %s::public.media_type"
                params.append(_normalize_media_type(media_type))
            if category:
                sql += " AND metadata_json->>'category' = %s"
                params.append(category)
            cur.execute(sql, tuple(params))
            row = cur.fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def list_project_assets(
        self,
        project_id: str,
        media_type: Optional[str] = None,
        category: Optional[str] = None,
        resolve_presigned: bool = True,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            sql = "SELECT * FROM public.media_assets WHERE project_id = %s"
            params: List[Any] = [project_id]
            if media_type:
                sql += " AND media_type = %s::public.media_type"
                params.append(_normalize_media_type(media_type))
            if category:
                sql += " AND metadata_json->>'category' = %s"
                params.append(category)
            sql += " ORDER BY created_at DESC"
            if limit is not None:
                sql += " LIMIT %s OFFSET %s"
                params.extend([int(limit), max(0, int(offset))])
            cur.execute(sql, tuple(params))
            return [
                self._hydrate_media_asset(d, resolve_presigned=resolve_presigned)
                for d in _rows_to_dicts(cur)
            ]
        finally:
            conn.close()

    def get_full_project_bundle(self, project_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        project = self.get_project(project_id, user_id)
        if not project:
            return None
        story = self.get_story_with_chapters(project_id)
        characters = self.get_characters(story["story_id"]) if story else []
        scenes = self.get_scenes_with_dialogues(project_id)
        jobs = self.list_project_jobs(project_id)
        assets = self.list_project_assets(project_id)

        asset_url_map = {
            a["asset_id"]: a.get("file_url")
            for a in assets
            if a.get("asset_id") and a.get("file_url")
        }
        for ch in characters:
            ref_id = ch.get("reference_asset_id")
            if ref_id and ref_id in asset_url_map:
                ch["reference_image_url"] = asset_url_map[ref_id]
            sprite_id = ch.get("sprite_sheet_asset_id")
            if sprite_id and sprite_id in asset_url_map:
                ch["sprite_sheet_image_url"] = asset_url_map[sprite_id]

            # Hydrate individual 6-view turnaround assets from media_assets metadata
            # Never count the original portrait as a completed reference view.
            cid = ch.get("character_id")
            cname = str(ch.get("character_name") or "").strip().lower()
            views_map: Dict[str, Dict[str, Any]] = {}
            for a in assets:
                if ref_id and a.get("asset_id") == ref_id:
                    continue
                meta = a.get("metadata") or {}
                if not isinstance(meta, dict):
                    continue
                if meta.get("reference_type") in {"character_portrait", "character_reference", "character_reference_sheet"}:
                    continue
                vkey = meta.get("view_key")
                if not vkey:
                    continue
                meta_cid = meta.get("character_id")
                meta_cname = str(meta.get("character_name") or "").strip().lower()
                if (meta_cid and meta_cid == cid) or (not meta_cid and cname and meta_cname == cname):
                    prev = views_map.get(vkey)
                    if not prev or str(a.get("created_at") or "") >= str(prev.get("created_at") or ""):
                        views_map[vkey] = {
                            "view_key": vkey,
                            "asset_id": a["asset_id"],
                            "image_url": a.get("file_url"),
                            "reference_type": meta.get("reference_type") or f"character_reference_{vkey}",
                            "status": "completed",
                            "created_at": a.get("created_at"),
                        }
            ch["reference_views"] = views_map
        for sc in scenes:
            img_id = sc.get("image_asset_id")
            if img_id and img_id in asset_url_map:
                sc["image_url"] = asset_url_map[img_id]
            vid_id = sc.get("video_asset_id")
            if vid_id and vid_id in asset_url_map:
                sc["video_url"] = asset_url_map[vid_id]
        if project.get("source_image_asset_id") in asset_url_map:
            project["thumbnail_url"] = asset_url_map[project["source_image_asset_id"]]
        if project.get("final_video_asset_id") in asset_url_map:
            project["final_video_url"] = asset_url_map[project["final_video_asset_id"]]
        resolved_refs = []
        for item in project.get("character_references") or []:
            if not isinstance(item, dict):
                continue
            entry = dict(item)
            aid = entry.get("asset_id")
            if aid and aid in asset_url_map:
                entry["image_url"] = asset_url_map[aid]
            resolved_refs.append(entry)
        project["character_references"] = resolved_refs

        return {
            "project": project,
            "story": story,
            "characters": characters,
            "scenes": scenes,
            "jobs": jobs,
            "media_assets": assets,
        }


db_repo = DatabaseRepository()
