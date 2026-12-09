import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.schemas.act_image import (
    ActImageJobResponse,
    ActPersistedState,
    ProjectActIllustrationsResponse,
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]
STORAGE_DIR = BACKEND_ROOT / "storage"
IMAGES_DIR = STORAGE_DIR / "images"
METADATA_FILE = STORAGE_DIR / "act_illustrations.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActImageStore:
    """
    Lightweight persistent store mirroring GENERATION_JOBS, MEDIA_ASSETS, and chapter/act
    illustration associations so Act illustrations survive page revisits and server restarts.
    """

    def __init__(self) -> None:
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._jobs: Dict[str, dict] = {}
        self._projects: Dict[str, Dict[str, dict]] = {}
        self._load_from_disk()

    def _load_from_disk(self) -> None:
        if not METADATA_FILE.exists():
            return
        try:
            data = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
            self._jobs = data.get("jobs", {})
            self._projects = data.get("projects", {})
        except Exception:
            self._jobs = {}
            self._projects = {}

    def _save_to_disk(self) -> None:
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "jobs": self._jobs,
            "projects": self._projects,
        }
        METADATA_FILE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    async def create_job(self, req_dict: dict, retry_count: int = 0) -> ActImageJobResponse:
        async with self._lock:
            now = _utc_now()
            job_id = f"job-{uuid.uuid4().hex[:12]}"
            project_id = req_dict["project_id"]
            act_index = int(req_dict["act_index"])
            act_key = str(act_index)

            existing = self._projects.get(project_id, {}).get(act_key)
            prev_image_url = existing.get("image_url") if existing else None
            prev_asset_id = existing.get("asset_id") if existing else None

            job_record = {
                "job_id": job_id,
                "project_id": project_id,
                "act_index": act_index,
                "act_number": int(req_dict["act_number"]),
                "act_title": req_dict["act_title"],
                "status": "queued",
                "progress_percent": 10,
                "ai_provider": "gemini",
                "model_name": os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image"),
                "image_url": prev_image_url,
                "asset_id": prev_asset_id,
                "prompt_used": None,
                "mood": req_dict.get("mood"),
                "visual_composition": None,
                "error_message": None,
                "retry_count": retry_count,
                "created_at": now,
                "updated_at": now,
            }
            self._jobs[job_id] = job_record

            self._projects.setdefault(project_id, {})[act_key] = {
                "act_index": act_index,
                "act_number": int(req_dict["act_number"]),
                "act_title": req_dict["act_title"],
                "status": "queued",
                "image_url": prev_image_url,
                "asset_id": prev_asset_id,
                "job_id": job_id,
                "prompt_used": None,
                "mood": req_dict.get("mood"),
                "visual_composition": None,
                "error_message": None,
                "updated_at": now,
            }
            self._save_to_disk()
            return ActImageJobResponse(**job_record)

    async def mark_processing(self, job_id: str, prompt_used: str, mood: str, visual_composition: str) -> None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            now = _utc_now()
            job.update(
                {
                    "status": "processing",
                    "progress_percent": 45,
                    "prompt_used": prompt_used,
                    "mood": mood,
                    "visual_composition": visual_composition,
                    "updated_at": now,
                }
            )
            act_entry = self._projects.get(job["project_id"], {}).get(str(job["act_index"]))
            if act_entry:
                act_entry.update(
                    {
                        "status": "processing",
                        "prompt_used": prompt_used,
                        "mood": mood,
                        "visual_composition": visual_composition,
                        "error_message": None,
                        "updated_at": now,
                    }
                )
            self._save_to_disk()

    async def mark_completed(
        self,
        job_id: str,
        image_bytes: bytes,
        mime_type: str,
        model_name: str,
        prompt_used: str,
        mood: str,
        visual_composition: str,
    ) -> None:
        ext = ".jpg" if "jpeg" in mime_type or "jpg" in mime_type else ".webp" if "webp" in mime_type else ".png"
        asset_id = f"asset-{uuid.uuid4().hex[:12]}"
        job = self._jobs.get(job_id)
        if not job:
            return

        safe_project = "".join(c if c.isalnum() or c in "-_" else "_" for c in job["project_id"])
        filename = f"{safe_project}_act{job['act_number']}_{asset_id}{ext}"
        file_path = IMAGES_DIR / filename
        file_path.write_bytes(image_bytes)
        image_url = f"/storage/images/{filename}"

        async with self._lock:
            now = _utc_now()
            job = self._jobs.get(job_id)
            if not job:
                return
            job.update(
                {
                    "status": "completed",
                    "progress_percent": 100,
                    "model_name": model_name,
                    "image_url": image_url,
                    "asset_id": asset_id,
                    "prompt_used": prompt_used,
                    "mood": mood,
                    "visual_composition": visual_composition,
                    "error_message": None,
                    "updated_at": now,
                }
            )
            self._projects.setdefault(job["project_id"], {})[str(job["act_index"])] = {
                "act_index": job["act_index"],
                "act_number": job["act_number"],
                "act_title": job["act_title"],
                "status": "completed",
                "image_url": image_url,
                "asset_id": asset_id,
                "job_id": job_id,
                "prompt_used": prompt_used,
                "mood": mood,
                "visual_composition": visual_composition,
                "error_message": None,
                "updated_at": now,
            }
            self._save_to_disk()

    async def mark_failed(self, job_id: str, error_message: str) -> None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            now = _utc_now()
            job.update(
                {
                    "status": "failed",
                    "progress_percent": 0,
                    "error_message": error_message,
                    "updated_at": now,
                }
            )
            act_entry = self._projects.get(job["project_id"], {}).get(str(job["act_index"]))
            if act_entry:
                act_entry.update(
                    {
                        "status": "failed",
                        "error_message": error_message,
                        "updated_at": now,
                    }
                )
            self._save_to_disk()

    def get_job(self, job_id: str) -> Optional[ActImageJobResponse]:
        job = self._jobs.get(job_id)
        return ActImageJobResponse(**job) if job else None

    def get_project_acts(self, project_id: str) -> ProjectActIllustrationsResponse:
        acts_map = self._projects.get(project_id, {})
        acts_list: List[ActPersistedState] = [
            ActPersistedState(**v)
            for _, v in sorted(acts_map.items(), key=lambda item: int(item[0]))
        ]
        return ProjectActIllustrationsResponse(project_id=project_id, acts=acts_list)

    def get_previous_retry_count(self, project_id: str, act_index: int) -> int:
        existing = self._projects.get(project_id, {}).get(str(act_index))
        if not existing:
            return 0
        prev_job = self._jobs.get(existing.get("job_id") or "")
        if prev_job and prev_job.get("status") == "failed":
            return int(prev_job.get("retry_count", 0)) + 1
        return 0


act_image_store = ActImageStore()
