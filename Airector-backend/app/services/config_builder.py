from typing import Any, Dict, List

SUPPORTED_MODES = {
    "Text to Video",
    "Image to Video",
    "Flash Generate",
}

SUPPORTED_STYLES = {
    "3D Cartoon",
    "Niji Style",
    "2D Cartoon",
    "Cinematic Style",
    "Cinematic",
    "Other",
}

ALLOWED_DURATIONS = {10, 30, 60}


def normalize_duration_minutes(value: Any) -> int:
    if isinstance(value, int) and value in ALLOWED_DURATIONS:
        return value
    s = str(value or "10")
    for d in (60, 30, 10):
        if str(d) in s:
            return d
    raise ValueError("target_duration_minutes must be 10, 30, or 60 minutes (SRS FR-14).")


def normalize_keywords(raw_keywords: Any) -> List[str]:
    if isinstance(raw_keywords, list):
        return [str(k).strip() for k in raw_keywords if str(k).strip()]
    if isinstance(raw_keywords, str):
        return [k.strip() for k in raw_keywords.split(",") if k.strip()]
    return []


class ConfigurationBuilder:
    """
    Validates and builds structured generation and downstream production configurations
    from user-selected Video Settings controls.
    """

    @staticmethod
    def build(raw: Dict[str, Any]) -> Dict[str, Any]:
        mode = str(raw.get("generation_mode") or raw.get("mode") or "Text to Video").strip()
        if mode == "Flash Generation":
            mode = "Flash Generate"
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"Unsupported generation mode: {mode}")

        style = str(raw.get("visual_style") or raw.get("style") or "Cinematic Style").strip()
        if style == "Cinematic":
            style = "Cinematic Style"
        if style not in SUPPORTED_STYLES:
            raise ValueError(f"Unsupported visual style: {style}")

        target_minutes = normalize_duration_minutes(
            raw.get("target_duration_minutes") or raw.get("length") or 10
        )
        max_minutes = round(target_minutes * 1.15, 2)  # SRS FR-14: 115% limit
        max_seconds = int(target_minutes * 60 * 1.15)
        target_seconds = target_minutes * 60

        scene_count_map = {10: 6, 30: 9, 60: 12}
        recommended_scenes = scene_count_map[target_minutes]

        keywords = normalize_keywords(raw.get("keywords"))
        main_character = str(raw.get("main_character") or "").strip()
        user_prompt = str(raw.get("user_prompt") or raw.get("prompt") or "").strip()
        negative_prompt = str(raw.get("negative_prompt") or "").strip()

        subtitle_enabled = bool(raw.get("subtitle_enabled", True))
        music_enabled = bool(raw.get("music_enabled", True))
        plot_twist_enabled = bool(raw.get("plot_twist_enabled", False))

        aspect_ratio = str(raw.get("aspect_ratio") or "16:9").strip()
        if aspect_ratio not in {"16:9", "9:16", "1:1", "Auto"}:
            aspect_ratio = "16:9"

        return {
            "project_name": str(raw.get("project_name") or "").strip() or "Untitled Short Film",
            "generation_mode": mode,
            "visual_style": style,
            "target_duration_minutes": target_minutes,
            "max_duration_minutes": max_minutes,
            "target_duration_seconds": target_seconds,
            "max_duration_seconds": max_seconds,
            "recommended_scenes": recommended_scenes,
            "main_character": main_character,
            "keywords": keywords,
            "user_prompt": user_prompt,
            "negative_prompt": negative_prompt,
            "camera_motion": str(raw.get("camera_motion") or "Auto").strip(),
            "motion_strength": str(raw.get("motion_strength") or "Balanced").strip(),
            "flash_genre": str(raw.get("flash_genre") or "").strip(),
            "aspect_ratio": aspect_ratio,
            # Separate downstream production configuration (Phase 2 requirement)
            "production_config": {
                "subtitle_enabled": subtitle_enabled,
                "music_enabled": music_enabled,
                "plot_twist_enabled": plot_twist_enabled,
                "visual_style": style,
                "target_duration_minutes": target_minutes,
                "max_duration_seconds": max_seconds,
                "aspect_ratio": aspect_ratio,
                "camera_motion": str(raw.get("camera_motion") or "Auto").strip(),
                "motion_strength": str(raw.get("motion_strength") or "Balanced").strip(),
            },
        }
