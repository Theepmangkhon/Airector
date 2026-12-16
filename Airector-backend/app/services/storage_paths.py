import re
import uuid
from pathlib import Path
from typing import Dict, Optional

ALLOWED_CATEGORIES = (
    "references/characters",
    "references/scenes",
    "images",
    "videos",
    "audio",
    "exports",
    "temp",
)

_ASSET_TYPE_TO_CATEGORY: Dict[str, str] = {
    "CHARACTER_REF": "references/characters",
    "CHARACTER_REFERENCE": "references/characters",
    "SCENE_REF": "references/scenes",
    "SCENE_REFERENCE": "references/scenes",
    "IMAGE": "images",
    "SCENE_IMAGE": "images",
    "SOURCE_IMAGE": "images",
    "ACT_ILLUSTRATION": "images",
    "VIDEO": "videos",
    "FINAL_VIDEO": "videos",
    "SCENE_VIDEO": "videos",
    "AUDIO": "audio",
    "SOUNDTRACK": "audio",
    "SUBTITLE": "exports",
    "ASSEMBLY_MANIFEST": "exports",
    "EXPORT": "exports",
    "SCRIPT": "exports",
    "JSON": "exports",
    "TEMP": "temp",
}

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")
_SAFE_EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,10}$")


def validate_storage_identifier(value: str, label: str = "identifier") -> str:
    """Validate user_id or project_id as a safe single-segment identifier."""
    cleaned = (value or "").strip()
    if not cleaned or not _SAFE_ID_RE.match(cleaned):
        raise ValueError(f"Invalid {label} for storage path.")
    return cleaned


def resolve_category(category: Optional[str] = None, asset_type: Optional[str] = None) -> str:
    """Resolve and validate a canonical storage category."""
    if category:
        norm = category.strip().strip("/").lower()
        if norm in ALLOWED_CATEGORIES:
            return norm
        raise ValueError(f"Unsupported storage category: {category}")
    if asset_type:
        mapped = _ASSET_TYPE_TO_CATEGORY.get(asset_type.strip().upper())
        if mapped:
            return mapped
    return "images"


def sanitize_filename(original_filename: Optional[str], fallback_ext: str = "") -> tuple[str, str]:
    """
    Extract a safe base stem and extension from an original filename,
    stripping any directory components to prevent path traversal.
    """
    raw_name = Path((original_filename or "asset").replace("\\", "/")).name
    stem = Path(raw_name).stem or "asset"
    ext = Path(raw_name).suffix.lower()

    safe_stem = _SAFE_STEM_RE.sub("_", stem).strip("_")[:48] or "asset"
    if not _SAFE_EXT_RE.match(ext):
        ext = fallback_ext if _SAFE_EXT_RE.match(fallback_ext or "") else ""
    return safe_stem, ext


def build_object_key(
    user_id: str,
    project_id: str,
    category: Optional[str] = None,
    asset_type: Optional[str] = None,
    original_filename: Optional[str] = None,
    fallback_ext: str = "",
    version: int = 1,
) -> str:
    """
    Build a strictly isolated, collision-free MinIO object key:
    users/{user_id}/projects/{project_id}/{category}/v{version}_{uuid}_{stem}{ext}
    """
    safe_user = validate_storage_identifier(user_id, "user_id")
    safe_project = validate_storage_identifier(project_id, "project_id")
    resolved_cat = resolve_category(category=category, asset_type=asset_type)
    safe_stem, ext = sanitize_filename(original_filename, fallback_ext=fallback_ext)
    ver = max(1, int(version or 1))
    unique_id = uuid.uuid4().hex[:16]
    return f"users/{safe_user}/projects/{safe_project}/{resolved_cat}/v{ver}_{unique_id}_{safe_stem}{ext}"
