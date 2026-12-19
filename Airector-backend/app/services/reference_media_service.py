import base64
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.db_repository import BACKEND_ROOT, STORAGE_DIR, db_repo
from app.services.storage_service import StorageServiceError, storage_service

FRONTEND_PUBLIC_DIR = BACKEND_ROOT.parent / "public"

_ALLOWED_REF_MIMES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
_MAX_REF_BYTES = 25 * 1024 * 1024


class ReferenceMediaError(Exception):
    """Base error for reference media retrieval."""


class ReferenceAccessDeniedError(ReferenceMediaError, PermissionError):
    """Raised when a user attempts to access another user's or project's reference."""


class ReferenceValidationError(ReferenceMediaError, ValueError):
    """Raised when a reference asset has an invalid MIME type, size, or missing content."""


@dataclass
class ReferenceImage:
    asset_id: Optional[str]
    label: str
    role: str
    mime_type: str
    data: bytes
    storage_provider: str = "minio"


class ReferenceMediaService:
    """
    Retrieves and validates project reference media from MinIO (or legacy local_storage)
    using database MediaAsset records and strict project ownership verification.
    """

    def __init__(self, repo: Any = None, storage: Any = None) -> None:
        self._repo = repo
        self._storage = storage

    @property
    def repo(self) -> Any:
        return self._repo or db_repo

    @property
    def storage(self) -> Any:
        return self._storage or storage_service

    def _validate_image_bytes(self, data: bytes, mime_type: str, label: str) -> str:
        norm_mime = (mime_type or "").split(";")[0].strip().lower()
        if norm_mime not in _ALLOWED_REF_MIMES:
            raise ReferenceValidationError(
                f"Unsupported reference MIME type '{norm_mime or 'unknown'}' for {label}."
            )
        if not data:
            raise ReferenceValidationError(f"Reference image '{label}' is empty.")
        if len(data) > _MAX_REF_BYTES:
            raise ReferenceValidationError(
                f"Reference image '{label}' exceeds 25 MB limit."
            )
        return norm_mime

    def _load_asset_bytes(self, asset: Dict[str, Any]) -> bytes:
        provider = asset.get("storage_provider") or "local_storage"
        object_key = asset.get("object_key") or ""
        if not object_key:
            raise ReferenceValidationError("Asset is missing an object_key.")

        if provider == "minio":
            try:
                return self.storage.download_bytes(object_key)
            except StorageServiceError as exc:
                raise ReferenceMediaError(f"Failed to download reference from MinIO: {exc}") from exc

        # Legacy local_storage compatibility
        fpath = STORAGE_DIR / object_key
        if not fpath.exists() or not fpath.is_file():
            raise ReferenceValidationError(f"Legacy local asset file missing: {object_key}")
        return fpath.read_bytes()

    def _load_legacy_url_bytes(self, ref_url: str, label: str) -> Optional[tuple[bytes, str]]:
        url = (ref_url or "").strip()
        if not url:
            return None
        if url.startswith("data:image/"):
            header, b64_data = url.split(",", 1)
            mime = header.split(";")[0].replace("data:", "") or "image/png"
            return base64.b64decode(b64_data), mime

        rel = url.lstrip("/")
        for candidate in (FRONTEND_PUBLIC_DIR / rel, BACKEND_ROOT / rel):
            if candidate.exists() and candidate.is_file():
                mime, _ = mimetypes.guess_type(str(candidate))
                return candidate.read_bytes(), mime or "image/png"
        return None

    def get_reference_by_asset_id(
        self,
        *,
        asset_id: str,
        user_id: str,
        project_id: str,
        label: str = "reference",
        role: str = "reference",
    ) -> ReferenceImage:
        asset = self.repo.get_media_asset(asset_id, user_id, resolve_presigned=False)
        if not asset or asset.get("project_id") != project_id:
            raise ReferenceAccessDeniedError("Reference asset not found or access denied.")

        data = self._load_asset_bytes(asset)
        mime = self._validate_image_bytes(
            data,
            asset.get("mime_type") or "image/png",
            label or asset.get("asset_name") or asset_id,
        )
        return ReferenceImage(
            asset_id=asset["asset_id"],
            label=label or asset.get("asset_name") or asset_id,
            role=role,
            mime_type=mime,
            data=data,
            storage_provider=asset.get("storage_provider") or "local_storage",
        )

    def get_character_references(
        self,
        *,
        project_id: str,
        user_id: str,
        approved_only: bool = True,
    ) -> List[ReferenceImage]:
        project = self.repo.get_project(project_id, user_id)
        if not project:
            raise ReferenceAccessDeniedError("Project not found or access denied.")

        story = self.repo.get_story_with_chapters(project_id)
        if not story:
            return []

        characters = self.repo.get_characters(story["story_id"])
        refs: List[ReferenceImage] = []
        for ch in characters:
            status = str(ch.get("approval_status") or "").upper()
            if approved_only and status != "APPROVED":
                continue

            name = ch.get("character_name") or "Character"

            # 1. Character Reference Image (primary appearance)
            ref_asset_id = ch.get("reference_asset_id")
            loaded_primary = False
            if ref_asset_id:
                try:
                    refs.append(
                        self.get_reference_by_asset_id(
                            asset_id=ref_asset_id,
                            user_id=user_id,
                            project_id=project_id,
                            label=name,
                            role="character",
                        )
                    )
                    loaded_primary = True
                except ReferenceMediaError:
                    pass

            if not loaded_primary:
                legacy = self._load_legacy_url_bytes(ch.get("reference_image_url") or "", name)
                if legacy:
                    raw, mime = legacy
                    norm_mime = self._validate_image_bytes(raw, mime, name)
                    refs.append(
                        ReferenceImage(
                            asset_id=ref_asset_id,
                            label=name,
                            role="character",
                            mime_type=norm_mime,
                            data=raw,
                            storage_provider="local_storage",
                        )
                    )

            # 2. Sprite Sheet (multi-angle, poses & expressions)
            sprite_asset_id = ch.get("sprite_sheet_asset_id")
            loaded_sprite = False
            if sprite_asset_id:
                try:
                    refs.append(
                        self.get_reference_by_asset_id(
                            asset_id=sprite_asset_id,
                            user_id=user_id,
                            project_id=project_id,
                            label=f"{name} - Sprite Sheet",
                            role="character_sprite_sheet",
                        )
                    )
                    loaded_sprite = True
                except ReferenceMediaError:
                    pass

            if not loaded_sprite:
                legacy_sprite = self._load_legacy_url_bytes(ch.get("sprite_sheet_image_url") or "", f"{name} Sprite Sheet")
                if legacy_sprite:
                    raw, mime = legacy_sprite
                    norm_mime = self._validate_image_bytes(raw, mime, f"{name} Sprite Sheet")
                    refs.append(
                        ReferenceImage(
                            asset_id=sprite_asset_id,
                            label=f"{name} - Sprite Sheet",
                            role="character_sprite_sheet",
                            mime_type=norm_mime,
                            data=raw,
                            storage_provider="local_storage",
                        )
                    )
        return refs

    def get_project_character_references(
        self,
        *,
        project_id: str,
        user_id: str,
    ) -> List[ReferenceImage]:
        """Load project-level Image-to-Video character reference images (1-5) with assigned names."""
        project = self.repo.get_project(project_id, user_id)
        if not project:
            raise ReferenceAccessDeniedError("Project not found or access denied.")

        refs: List[ReferenceImage] = []
        raw_items = project.get("character_references") or []
        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                continue
            name = (item.get("character_name") or "").strip() or f"Character {idx + 1}"
            asset_id = item.get("asset_id")
            loaded = False
            if asset_id:
                try:
                    refs.append(
                        self.get_reference_by_asset_id(
                            asset_id=asset_id,
                            user_id=user_id,
                            project_id=project_id,
                            label=name,
                            role="character",
                        )
                    )
                    loaded = True
                except ReferenceMediaError:
                    pass

            if not loaded and item.get("image_url"):
                legacy = self._load_legacy_url_bytes(item["image_url"], name)
                if legacy:
                    raw, mime = legacy
                    norm_mime = self._validate_image_bytes(raw, mime, name)
                    refs.append(
                        ReferenceImage(
                            asset_id=asset_id,
                            label=name,
                            role="character",
                            mime_type=norm_mime,
                            data=raw,
                            storage_provider="local_storage",
                        )
                    )

        # Backwards compatibility for legacy single-image projects
        if not refs and project.get("source_image_asset_id"):
            try:
                refs.append(
                    self.get_reference_by_asset_id(
                        asset_id=project["source_image_asset_id"],
                        user_id=user_id,
                        project_id=project_id,
                        label=project.get("main_character_input") or "Character 1",
                        role="character",
                    )
                )
            except ReferenceMediaError:
                pass
        return refs

    def get_scene_references(
        self,
        *,
        project_id: str,
        user_id: str,
        previous_scene_number: Optional[int] = None,
    ) -> List[ReferenceImage]:
        project = self.repo.get_project(project_id, user_id)
        if not project:
            raise ReferenceAccessDeniedError("Project not found or access denied.")

        refs: List[ReferenceImage] = []
        scene_ref_assets = self.repo.list_project_assets(
            project_id=project_id,
            media_type="image",
            category="references/scenes",
            resolve_presigned=False,
        )
        for asset in scene_ref_assets:
            try:
                data = self._load_asset_bytes(asset)
                mime = self._validate_image_bytes(
                    data,
                    asset.get("mime_type") or "image/png",
                    asset.get("asset_name") or "scene_ref",
                )
                refs.append(
                    ReferenceImage(
                        asset_id=asset["asset_id"],
                        label=asset.get("asset_name") or "Scene Reference",
                        role="scene",
                        mime_type=mime,
                        data=data,
                        storage_provider=asset.get("storage_provider") or "local_storage",
                    )
                )
            except ReferenceMediaError:
                continue

        if previous_scene_number is not None and previous_scene_number > 1:
            scenes = self.repo.get_scenes_with_dialogues(project_id)
            prev_scenes = [
                s for s in scenes
                if int(s.get("scene_number") or 0) < previous_scene_number and s.get("image_asset_id")
            ]
            if prev_scenes:
                prev = sorted(prev_scenes, key=lambda s: int(s.get("scene_number") or 0))[-1]
                try:
                    refs.append(
                        self.get_reference_by_asset_id(
                            asset_id=prev["image_asset_id"],
                            user_id=user_id,
                            project_id=project_id,
                            label=f"Previous Scene {prev['scene_number']}",
                            role="previous_scene",
                        )
                    )
                except ReferenceMediaError:
                    pass

        return refs

    def get_selected_references(
        self,
        *,
        project_id: str,
        user_id: str,
        asset_ids: List[str],
    ) -> List[ReferenceImage]:
        project = self.repo.get_project(project_id, user_id)
        if not project:
            raise ReferenceAccessDeniedError("Project not found or access denied.")

        refs: List[ReferenceImage] = []
        for aid in asset_ids or []:
            refs.append(
                self.get_reference_by_asset_id(
                    asset_id=aid,
                    user_id=user_id,
                    project_id=project_id,
                    label=aid,
                    role="selected",
                )
            )
        return refs

    def select_character_reference_view(
        self,
        *,
        project_id: str,
        user_id: str,
        character: Dict[str, Any],
        camera_hint: str = "",
    ) -> Optional[ReferenceImage]:
        """
        Choose the single most appropriate individual reference view for MiniMax I2V
        based on scene camera/shot hints instead of sending the full 3x2 reference sheet.
        """
        hint = (camera_hint or "").lower()
        if any(w in hint for w in ("close-up", "closeup", "close up", "portrait", "face", "emotion")):
            preferred = ("face", "front", "three_quarter")
        elif any(w in hint for w in ("rear", "from behind", "over-the-shoulder", "back view")):
            preferred = ("back", "three_quarter_back", "side")
        elif any(w in hint for w in ("profile", "side shot", "side view", "tracking")):
            preferred = ("side", "three_quarter", "front")
        elif any(w in hint for w in ("three-quarter", "3/4", "angled")):
            preferred = ("three_quarter", "front", "side")
        else:
            preferred = ("front", "three_quarter", "face", "side")

        views = character.get("reference_views") or {}
        name = character.get("character_name") or "Character"
        for vkey in preferred:
            entry = views.get(vkey) if isinstance(views, dict) else None
            aid = entry.get("asset_id") if isinstance(entry, dict) else None
            if aid:
                try:
                    return self.get_reference_by_asset_id(
                        asset_id=aid,
                        user_id=user_id,
                        project_id=project_id,
                        label=f"{name} ({vkey})",
                        role="character",
                    )
                except ReferenceMediaError:
                    continue

        # Fall back to the canonical portrait (never the composed 3x2 sheet)
        ref_aid = character.get("reference_asset_id")
        if ref_aid:
            try:
                return self.get_reference_by_asset_id(
                    asset_id=ref_aid,
                    user_id=user_id,
                    project_id=project_id,
                    label=f"{name} (portrait)",
                    role="character",
                )
            except ReferenceMediaError:
                pass
        return None


reference_media_service = ReferenceMediaService()
