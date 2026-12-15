import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parents[2]
STORAGE_DIR = BACKEND_ROOT / "storage"
MEDIA_DIR = STORAGE_DIR / "media"
DB_PATH = STORAGE_DIR / "airector.db"
MIGRATION_PATH = BACKEND_ROOT / "migrations" / "001_airector_schema.sql"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class DatabaseRepository:
    """
    Relational SQLite repository implementing the PostgreSQL / Supabase schema
    from Database_design_revised.pdf with strict foreign keys and ownership checks.
    """

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        schema_sql = MIGRATION_PATH.read_text(encoding="utf-8")
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(schema_sql)
                conn.commit()
            finally:
                conn.close()

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["keywords"] = json.loads(d.pop("keywords_json", "[]") or "[]")
        d["subtitle_enabled"] = bool(d.get("subtitle_enabled", 1))
        d["music_enabled"] = bool(d.get("music_enabled", 1))
        d["plot_twist_enabled"] = bool(d.get("plot_twist_enabled", 0))
        return d

    # ------------------------------------------------------------------
    # PROJECTS
    # ------------------------------------------------------------------
    def create_project(self, user_id: str, cfg: Dict[str, Any], source_image_url: Optional[str] = None) -> Dict[str, Any]:
        now = utc_now()
        project_id = new_id("proj")
        prod = cfg["production_config"]
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO projects (
                        project_id, user_id, project_name, description, project_status,
                        generation_mode, visual_style, target_duration_minutes, max_duration_minutes,
                        genre, mood, user_prompt, negative_prompt, keywords_json,
                        main_character_input, subtitle_enabled, music_enabled, plot_twist_enabled,
                        camera_motion, motion_strength, flash_genre, aspect_ratio,
                        thumbnail_url, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'DRAFT', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        user_id,
                        cfg["project_name"],
                        cfg["user_prompt"][:240],
                        cfg["generation_mode"],
                        cfg["visual_style"],
                        cfg["target_duration_minutes"],
                        cfg["max_duration_minutes"],
                        cfg.get("flash_genre") or (", ".join(cfg["keywords"][:2]) if cfg["keywords"] else ""),
                        "",
                        cfg["user_prompt"],
                        cfg["negative_prompt"],
                        json.dumps(cfg["keywords"], ensure_ascii=False),
                        cfg["main_character"],
                        1 if prod["subtitle_enabled"] else 0,
                        1 if prod["music_enabled"] else 0,
                        1 if prod["plot_twist_enabled"] else 0,
                        prod["camera_motion"],
                        prod["motion_strength"],
                        cfg.get("flash_genre", ""),
                        prod["aspect_ratio"],
                        source_image_url,
                        now,
                        now,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_project(project_id, user_id)

    def list_projects(self, user_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
                projects = [self._row_to_project(r) for r in rows]
                for p in projects:
                    job_row = conn.execute(
                        "SELECT * FROM generation_jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
                        (p["project_id"],),
                    ).fetchone()
                    p["latest_job"] = self._row_to_job(job_row) if job_row else None
                return projects
            finally:
                conn.close()

    def get_project(self, project_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM projects WHERE project_id = ? AND user_id = ?",
                    (project_id, user_id),
                ).fetchone()
                return self._row_to_project(row) if row else None
            finally:
                conn.close()

    def get_project_internal(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM projects WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
                return self._row_to_project(row) if row else None
            finally:
                conn.close()

    def update_project(self, project_id: str, user_id: Optional[str], updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "project_name", "description", "project_status", "generation_mode", "visual_style",
            "target_duration_minutes", "max_duration_minutes", "genre", "mood", "user_prompt",
            "negative_prompt", "main_character_input", "subtitle_enabled", "music_enabled",
            "plot_twist_enabled", "camera_motion", "motion_strength", "flash_genre",
            "aspect_ratio", "source_image_asset_id", "thumbnail_url", "failed_stage",
            "error_message", "completed_at",
        }
        fields = []
        values = []
        for k, v in updates.items():
            if k == "keywords":
                fields.append("keywords_json = ?")
                values.append(json.dumps(v, ensure_ascii=False))
            elif k in allowed:
                fields.append(f"{k} = ?")
                if k in {"subtitle_enabled", "music_enabled", "plot_twist_enabled"}:
                    values.append(1 if v else 0)
                else:
                    values.append(v)
        if not fields:
            return self.get_project(project_id, user_id) if user_id else self.get_project_internal(project_id)

        fields.append("updated_at = ?")
        values.append(utc_now())

        where_clause = "project_id = ? AND user_id = ?" if user_id else "project_id = ?"
        values.extend([project_id, user_id] if user_id else [project_id])

        with self._lock:
            conn = self._connect()
            try:
                conn.execute(f"UPDATE projects SET {', '.join(fields)} WHERE {where_clause}", values)
                conn.commit()
            finally:
                conn.close()
        return self.get_project(project_id, user_id) if user_id else self.get_project_internal(project_id)

    def delete_project(self, project_id: str, user_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                proj = conn.execute(
                    "SELECT project_id FROM projects WHERE project_id = ? AND user_id = ?",
                    (project_id, user_id),
                ).fetchone()
                if not proj:
                    return False

                assets = conn.execute(
                    "SELECT object_key FROM media_assets WHERE project_id = ?",
                    (project_id,),
                ).fetchall()
                conn.execute("DELETE FROM projects WHERE project_id = ? AND user_id = ?", (project_id, user_id))
                conn.commit()
            finally:
                conn.close()

        for row in assets:
            key = row["object_key"]
            if key:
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
    def save_generated_story(self, project_id: str, story_data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT story_id, version FROM stories WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
                version = (existing["version"] + 1) if existing else 1
                if existing:
                    conn.execute("DELETE FROM stories WHERE project_id = ?", (project_id,))

                story_id = new_id("story")
                conn.execute(
                    """
                    INSERT INTO stories (
                        story_id, project_id, title, tagline, synopsis, theme,
                        genre_json, world_rules_json, plot_content_json,
                        version, approval_status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
                    """,
                    (
                        story_id,
                        project_id,
                        story_data.get("story_title", "Untitled Story"),
                        story_data.get("tagline", ""),
                        story_data.get("synopsis", ""),
                        story_data.get("main_theme", ""),
                        json.dumps(story_data.get("genre", []), ensure_ascii=False),
                        json.dumps(story_data.get("world_rules", []), ensure_ascii=False),
                        json.dumps(story_data, ensure_ascii=False),
                        version,
                        now,
                        now,
                    ),
                )

                chapters = list(story_data.get("chapters") or [])
                twist = story_data.get("plot_twist_chapter")
                for ch in chapters:
                    ch_id = new_id("chap")
                    summary = ch.get("summary", "")
                    key_events = ch.get("key_events", [])
                    content = "\n".join([summary, *[f"• {ev}" for ev in key_events]]).strip()
                    conn.execute(
                        """
                        INSERT INTO chapters (
                            chapter_id, story_id, chapter_number, title, purpose,
                            summary, key_events_json, character_development, ending_hook,
                            mood, content, version, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ch_id,
                            story_id,
                            int(ch.get("chapter_number", 1)),
                            ch.get("title", "Chapter"),
                            ch.get("purpose", ""),
                            summary,
                            json.dumps(key_events, ensure_ascii=False),
                            ch.get("character_development", ""),
                            ch.get("ending_hook", ""),
                            ch.get("mood", "Mystery"),
                            content,
                            version,
                            now,
                            now,
                        ),
                    )

                if twist:
                    ch_id = new_id("chap")
                    key_events = [twist.get("setup", ""), twist.get("revelation", ""), twist.get("impact", "")]
                    key_events = [k for k in key_events if k]
                    content = "\n\n".join(
                        [
                            f"Setup: {twist.get('setup', '')}",
                            f"Revelation: {twist.get('revelation', '')}",
                            f"Impact: {twist.get('impact', '')}",
                            f"Ending: {twist.get('ending', '')}",
                        ]
                    ).strip()
                    conn.execute(
                        """
                        INSERT INTO chapters (
                            chapter_id, story_id, chapter_number, title, purpose,
                            summary, key_events_json, character_development, ending_hook,
                            mood, content, version, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ch_id,
                            story_id,
                            int(twist.get("chapter_number", len(chapters) + 1)),
                            twist.get("title", "Plot Twist"),
                            twist.get("twist_type", "Plot Twist"),
                            twist.get("revelation", ""),
                            json.dumps(key_events, ensure_ascii=False),
                            twist.get("impact", ""),
                            twist.get("ending", ""),
                            "Dark",
                            content,
                            version,
                            now,
                            now,
                        ),
                    )

                # Keep project title synced if it was default
                conn.execute(
                    "UPDATE projects SET project_name = CASE WHEN project_name = 'Untitled Short Film' THEN ? ELSE project_name END, genre = ?, updated_at = ? WHERE project_id = ?",
                    (
                        story_data.get("story_title", "Untitled Short Film"),
                        ", ".join(story_data.get("genre", [])),
                        now,
                        project_id,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_story_with_chapters(project_id)

    def get_story_with_chapters(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                s_row = conn.execute(
                    "SELECT * FROM stories WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
                if not s_row:
                    return None
                story = dict(s_row)
                story["genre"] = json.loads(story.pop("genre_json", "[]") or "[]")
                story["world_rules"] = json.loads(story.pop("world_rules_json", "[]") or "[]")
                story["plot_content"] = json.loads(story.pop("plot_content_json", "{}") or "{}")

                c_rows = conn.execute(
                    "SELECT * FROM chapters WHERE story_id = ? ORDER BY chapter_number ASC",
                    (story["story_id"],),
                ).fetchall()
                chapters = []
                for cr in c_rows:
                    ch = dict(cr)
                    ch["key_events"] = json.loads(ch.pop("key_events_json", "[]") or "[]")
                    chapters.append(ch)
                story["chapters"] = chapters
                return story
            finally:
                conn.close()

    def update_story_and_chapters(self, project_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                s_row = conn.execute("SELECT story_id FROM stories WHERE project_id = ?", (project_id,)).fetchone()
                if not s_row:
                    return None
                story_id = s_row["story_id"]

                if any(k in updates for k in ("title", "tagline", "synopsis", "theme")):
                    conn.execute(
                        """
                        UPDATE stories SET
                            title = COALESCE(?, title),
                            tagline = COALESCE(?, tagline),
                            synopsis = COALESCE(?, synopsis),
                            theme = COALESCE(?, theme),
                            updated_at = ?
                        WHERE story_id = ?
                        """,
                        (
                            updates.get("title"),
                            updates.get("tagline"),
                            updates.get("synopsis"),
                            updates.get("theme"),
                            now,
                            story_id,
                        ),
                    )

                for ch_upd in updates.get("chapters") or []:
                    ch_id = ch_upd.get("chapter_id")
                    if not ch_id:
                        continue
                    conn.execute(
                        """
                        UPDATE chapters SET
                            title = COALESCE(?, title),
                            summary = COALESCE(?, summary),
                            content = COALESCE(?, content),
                            mood = COALESCE(?, mood),
                            key_events_json = COALESCE(?, key_events_json),
                            updated_at = ?
                        WHERE chapter_id = ? AND story_id = ?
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
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    UPDATE chapters SET
                        image_asset_id = COALESCE(?, image_asset_id),
                        image_url = COALESCE(?, image_url),
                        mood = COALESCE(?, mood),
                        visual_composition = COALESCE(?, visual_composition),
                        prompt_used = COALESCE(?, prompt_used),
                        updated_at = ?
                    WHERE chapter_id = ?
                    """,
                    (image_asset_id, image_url, mood, visual_composition, prompt_used, now, chapter_id),
                )
                conn.commit()
            finally:
                conn.close()

    def approve_story(self, project_id: str) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE stories SET approval_status = 'APPROVED', approved_at = ?, updated_at = ? WHERE project_id = ?",
                    (now, now, project_id),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_story_with_chapters(project_id)

    # ------------------------------------------------------------------
    # CHARACTERS
    # ------------------------------------------------------------------
    def save_characters(self, story_id: str, characters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM characters WHERE story_id = ?", (story_id,))
                for ch in characters:
                    char_id = new_id("char")
                    conn.execute(
                        """
                        INSERT INTO characters (
                            character_id, story_id, character_name, role,
                            personality, background_story, appearance, costume,
                            voice_profile, reference_asset_id, reference_image_url,
                            approval_status, current_version, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 1, ?, ?)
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
            finally:
                conn.close()
        return self.get_characters(story_id)

    def get_characters(self, story_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM characters WHERE story_id = ? ORDER BY created_at ASC",
                    (story_id,),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def update_character(self, character_id: str, story_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "character_name", "role", "personality", "background_story",
            "appearance", "costume", "voice_profile", "reference_asset_id",
            "reference_image_url", "approval_status",
        }
        fields = [f"{k} = ?" for k in updates if k in allowed]
        if not fields:
            return None
        values = [updates[k] for k in updates if k in allowed]
        fields.append("updated_at = ?")
        values.extend([utc_now(), character_id, story_id])

        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    f"UPDATE characters SET {', '.join(fields)} WHERE character_id = ? AND story_id = ?",
                    values,
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM characters WHERE character_id = ? AND story_id = ?",
                    (character_id, story_id),
                ).fetchone()
                return dict(row) if row else None
            finally:
                conn.close()

    def approve_characters(self, story_id: str) -> List[Dict[str, Any]]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE characters SET approval_status = 'APPROVED', updated_at = ? WHERE story_id = ?",
                    (now, story_id),
                )
                conn.commit()
            finally:
                conn.close()
        return self.get_characters(story_id)

    # ------------------------------------------------------------------
    # SCENES & DIALOGUES
    # ------------------------------------------------------------------
    def save_scenes_and_dialogues(self, project_id: str, scenes_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        now = utc_now()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("DELETE FROM scenes WHERE project_id = ?", (project_id,))
                story = self.get_story_with_chapters(project_id)
                chapters_by_num = {c["chapter_number"]: c["chapter_id"] for c in (story or {}).get("chapters", [])}
                chars = self.get_characters(story["story_id"]) if story else []
                char_by_name = {c["character_name"].lower(): c["character_id"] for c in chars}

                prev_scene_id = None
                running_start = 0.0
                for idx, sc in enumerate(scenes_data):
                    scene_id = new_id("scene")
                    scene_num = int(sc.get("scene_number") or (idx + 1))
                    ch_num = int(sc.get("chapter_number") or 1)
                    chapter_id = chapters_by_num.get(ch_num) or (next(iter(chapters_by_num.values()), None))
                    duration = float(sc.get("duration_seconds") or 60.0)

                    conn.execute(
                        """
                        INSERT INTO scenes (
                            scene_id, chapter_id, project_id, scene_number, title,
                            scene_description, location, start_time_seconds, duration_seconds,
                            script_content, emotion, action_description,
                            camera_angle, camera_shot, camera_movement, music_mood,
                            previous_scene_id, generation_status, approval_status,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 'APPROVED', ?, ?)
                        """,
                        (
                            scene_id,
                            chapter_id,
                            project_id,
                            scene_num,
                            sc.get("title", f"Scene {scene_num}"),
                            sc.get("scene_description", ""),
                            sc.get("location", ""),
                            running_start,
                            duration,
                            sc.get("script_content", ""),
                            sc.get("emotion", "Neutral"),
                            sc.get("action_description", ""),
                            sc.get("camera_angle", "Eye-level"),
                            sc.get("camera_shot", "Medium Shot"),
                            sc.get("camera_movement", "Static"),
                            sc.get("music_mood", "Atmospheric"),
                            prev_scene_id,
                            now,
                            now,
                        ),
                    )
                    running_start += duration
                    prev_scene_id = scene_id

                    for d_idx, dlg in enumerate(sc.get("dialogues") or []):
                        c_name = dlg.get("character_name") or "Narrator"
                        conn.execute(
                            """
                            INSERT INTO dialogues (
                                dialogue_id, scene_id, character_id, character_name,
                                dialogue_text, emotion, delivery_style, sequence_number, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                new_id("dlg"),
                                scene_id,
                                char_by_name.get(c_name.lower()),
                                c_name,
                                dlg.get("dialogue_text", ""),
                                dlg.get("emotion", "Neutral"),
                                dlg.get("delivery_style", "Natural"),
                                d_idx + 1,
                                now,
                            ),
                        )

                conn.commit()
            finally:
                conn.close()
        return self.get_scenes_with_dialogues(project_id)

    def get_scenes_with_dialogues(self, project_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_number ASC",
                    (project_id,),
                ).fetchall()
                scenes = []
                for r in rows:
                    sc = dict(r)
                    d_rows = conn.execute(
                        "SELECT * FROM dialogues WHERE scene_id = ? ORDER BY sequence_number ASC",
                        (sc["scene_id"],),
                    ).fetchall()
                    sc["dialogues"] = [dict(dr) for dr in d_rows]
                    scenes.append(sc)
                return scenes
            finally:
                conn.close()

    def update_scene(self, scene_id: str, project_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "title", "scene_description", "location", "duration_seconds",
            "script_content", "emotion", "action_description",
            "camera_angle", "camera_shot", "camera_movement", "music_mood",
            "image_asset_id", "image_url", "video_asset_id", "video_url",
            "generation_status", "approval_status",
        }
        fields = [f"{k} = ?" for k in updates if k in allowed]
        if not fields:
            return None
        values = [updates[k] for k in updates if k in allowed]
        fields.append("updated_at = ?")
        values.extend([utc_now(), scene_id, project_id])

        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    f"UPDATE scenes SET {', '.join(fields)} WHERE scene_id = ? AND project_id = ?",
                    values,
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM scenes WHERE scene_id = ? AND project_id = ?",
                    (scene_id, project_id),
                ).fetchone()
                if not row:
                    return None
                sc = dict(row)
                d_rows = conn.execute(
                    "SELECT * FROM dialogues WHERE scene_id = ? ORDER BY sequence_number ASC",
                    (scene_id,),
                ).fetchall()
                sc["dialogues"] = [dict(dr) for dr in d_rows]
                return sc
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # GENERATION JOBS, EVENTS, MEDIA ASSETS
    # ------------------------------------------------------------------
    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["input_payload"] = json.loads(d.pop("input_payload_json", "{}") or "{}")
        d["output_payload"] = json.loads(d.pop("output_payload_json", "{}") or "{}")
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
        now = utc_now()
        job_id = new_id("job")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO generation_jobs (
                        job_id, project_id, scene_id, chapter_id, character_id,
                        job_type, provider_name, job_status, progress_percent,
                        retry_count, max_retries, input_payload_json, output_payload_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'QUEUED', 5, ?, 3, ?, '{}', ?, ?)
                    """,
                    (
                        job_id,
                        project_id,
                        scene_id,
                        chapter_id,
                        character_id,
                        job_type,
                        provider_name,
                        retry_count,
                        json.dumps(input_payload or {}, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO job_events (event_id, job_id, event_type, event_message, event_data_json, created_at)
                    VALUES (?, ?, 'JOB_CREATED', ?, '{}', ?)
                    """,
                    (new_id("evt"), job_id, f"Queued {job_type}", now),
                )
                conn.commit()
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
        now = utc_now()
        fields = ["updated_at = ?"]
        values: List[Any] = [now]

        if job_status is not None:
            fields.append("job_status = ?")
            values.append(job_status)
        if progress_percent is not None:
            fields.append("progress_percent = ?")
            values.append(int(progress_percent))
        if output_payload is not None:
            fields.append("output_payload_json = ?")
            values.append(json.dumps(output_payload, ensure_ascii=False))
        if error_code is not None:
            fields.append("error_code = ?")
            values.append(error_code)
        if error_message is not None:
            fields.append("error_message = ?")
            values.append(error_message)
        if started_at is not None:
            fields.append("started_at = ?")
            values.append(started_at)
        if completed_at is not None:
            fields.append("completed_at = ?")
            values.append(completed_at)

        values.append(job_id)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(f"UPDATE generation_jobs SET {', '.join(fields)} WHERE job_id = ?", values)
                if event_message:
                    conn.execute(
                        """
                        INSERT INTO job_events (event_id, job_id, event_type, event_message, event_data_json, created_at)
                        VALUES (?, ?, ?, ?, '{}', ?)
                        """,
                        (new_id("evt"), job_id, job_status or "JOB_UPDATE", event_message, now),
                    )
                conn.commit()
            finally:
                conn.close()
        return self.get_job(job_id)

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM generation_jobs WHERE job_id = ?",
                    (job_id,),
                ).fetchone()
                if not row:
                    return None
                job = self._row_to_job(row)
                ev_rows = conn.execute(
                    "SELECT * FROM job_events WHERE job_id = ? ORDER BY created_at ASC",
                    (job_id,),
                ).fetchall()
                job["events"] = [dict(e) for e in ev_rows]
                return job
            finally:
                conn.close()

    def list_project_jobs(self, project_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM generation_jobs WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
                return [self._row_to_job(r) for r in rows]
            finally:
                conn.close()

    def recover_stale_jobs_on_startup(self) -> int:
        """
        NFR-10: Recover incomplete QUEUED/PROCESSING jobs after unexpected backend restart
        so projects never stay stuck spinning forever.
        """
        now = utc_now()
        recovered = 0
        with self._lock:
            conn = self._connect()
            try:
                stale = conn.execute(
                    "SELECT job_id, project_id, job_type FROM generation_jobs WHERE job_status IN ('QUEUED', 'PROCESSING')"
                ).fetchall()
                for row in stale:
                    recovered += 1
                    conn.execute(
                        """
                        UPDATE generation_jobs SET
                            job_status = 'FAILED',
                            error_code = 'SERVER_RESTART',
                            error_message = 'Generation interrupted by server restart. Click Retry to resume.',
                            updated_at = ?
                        WHERE job_id = ?
                        """,
                        (now, row["job_id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO job_events (event_id, job_id, event_type, event_message, event_data_json, created_at)
                        VALUES (?, ?, 'RECOVERY', 'Marked interrupted job for retry after restart', '{}', ?)
                        """,
                        (new_id("evt"), row["job_id"], now),
                    )
                    conn.execute(
                        """
                        UPDATE projects SET
                            project_status = CASE
                                WHEN project_status IN ('GENERATING_STORY','GENERATING_CHARACTERS','GENERATING_SCRIPT','GENERATING_SCENES','ASSEMBLING_VIDEO')
                                THEN 'FAILED'
                                ELSE project_status
                            END,
                            failed_stage = CASE
                                WHEN failed_stage IS NULL THEN ?
                                ELSE failed_stage
                            END,
                            error_message = 'Generation interrupted by server restart. Click Retry to resume.',
                            updated_at = ?
                        WHERE project_id = ?
                        """,
                        (row["job_type"], now, row["project_id"]),
                    )
                conn.commit()
            finally:
                conn.close()
        return recovered

    def create_media_asset(
        self,
        project_id: str,
        media_type: str,
        asset_name: str,
        mime_type: str,
        object_key: str,
        file_url: str,
        file_size_bytes: int,
        job_id: Optional[str] = None,
        duration_seconds: Optional[float] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        aspect_ratio: str = "16:9",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = utc_now()
        asset_id = new_id("asset")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO media_assets (
                        asset_id, project_id, job_id, media_type, asset_name,
                        mime_type, storage_provider, bucket_name, object_key,
                        file_url, file_size_bytes, duration_seconds, width, height,
                        aspect_ratio, metadata_json, visibility, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'local_storage', 'airector-media', ?, ?, ?, ?, ?, ?, ?, ?, 'PRIVATE', ?)
                    """,
                    (
                        asset_id,
                        project_id,
                        job_id,
                        media_type,
                        asset_name,
                        mime_type,
                        object_key,
                        file_url,
                        file_size_bytes,
                        duration_seconds,
                        width,
                        height,
                        aspect_ratio,
                        json.dumps(metadata or {}, ensure_ascii=False),
                        now,
                    ),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM media_assets WHERE asset_id = ?", (asset_id,)).fetchone()
                d = dict(row)
                d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
                return d
            finally:
                conn.close()

    def list_project_assets(self, project_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM media_assets WHERE project_id = ? ORDER BY created_at DESC",
                    (project_id,),
                ).fetchall()
                res = []
                for r in rows:
                    d = dict(r)
                    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
                    res.append(d)
                return res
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
        return {
            "project": project,
            "story": story,
            "characters": characters,
            "scenes": scenes,
            "jobs": jobs,
            "media_assets": assets,
        }


db_repo = DatabaseRepository()
