from typing import List

from app.prompts.visual_styles import (
    VISUAL_STYLE_REGISTRY,
    build_scene_image_prompt,
    normalize_visual_style,
)

# Backwards-compatible map sourced from the centralized Visual Style Registry
STYLE_DIRECTIVES = {
    key: cfg.compose_style_block()
    for key, cfg in VISUAL_STYLE_REGISTRY.items()
}

ACT_COMPOSITION_GUIDES = {
    1: "Act 1 Establishing Composition: wide-to-medium cinematic framing introducing the world, atmosphere, and main character in their starting environment.",
    2: "Act 2 Rising Conflict Composition: dynamic angled tracking shot with heightened tension, movement, and environmental obstacles.",
    3: "Act 3 Escalation / Turning Point Composition: dramatic medium-close shot emphasizing emotional stakes, confrontation, or crucial discovery.",
    4: "Act 4 Plot Twist / Climax Resolution Composition: striking high-contrast revelatory framing with transformative lighting and dramatic visual payoff.",
}


def infer_act_mood(summary: str, key_events: List[str], act_number: int) -> str:
    combined = f"{summary} {' '.join(key_events)}".lower()
    if any(w in combined for w in ["love", "kiss", "sakura", "warm", "heart", "tender", "romance"]):
        return "Romantic"
    if any(w in combined for w in ["chase", "ambush", "fight", "battle", "escape", "drone", "race", "evad"]):
        return "Action"
    if any(w in combined for w in ["secret", "encrypt", "mystery", "clue", "shadow", "twist", "reveal", "erased"]):
        return "Mystery"
    if any(w in combined for w in ["loss", "tears", "alone", "vanished", "memory", "hope", "dawn", "clear"]):
        return "Emotional"
    if any(w in combined for w in ["rain", "neon", "night", "dark", "monolith", "abyss", "obsidian"]):
        return "Dark"
    return ["Mystery", "Action", "Dark", "Emotional"][min(max(act_number - 1, 0), 3)]


def build_act_storyboard_prompt(req: dict) -> tuple[str, str, str]:
    style_key = normalize_visual_style(req.get("visual_style", "Cinematic"))

    act_number = int(req.get("act_number", 1))
    act_title = req.get("act_title", f"Act {act_number}")
    story_title = req.get("story_title", "")
    summary = (req.get("story_summary") or "").strip()
    key_events = [e.strip() for e in (req.get("key_events") or []) if isinstance(e, str) and e.strip()]
    negative_prompt = (req.get("negative_prompt") or "").strip()
    characters = req.get("characters") or []
    prev_context = req.get("previous_acts_context") or []

    mood = (req.get("mood") or "").strip() or infer_act_mood(summary, key_events, act_number)
    composition_guide = (req.get("camera_composition") or "").strip() or ACT_COMPOSITION_GUIDES.get(
        act_number,
        "Distinct cinematic storyboard framing with clear foreground subject and atmospheric depth.",
    )
    character_action = (req.get("character_action") or "").strip()
    location = (req.get("location") or "").strip()
    lighting_atmosphere = (req.get("lighting_atmosphere") or "").strip() or f"Mood and atmosphere: {mood}."

    prompt = build_scene_image_prompt(
        visual_style=style_key,
        scene_description=summary,
        characters=characters,
        character_action=character_action,
        camera_composition=composition_guide,
        lighting_atmosphere=lighting_atmosphere,
        location=location,
        story_title=story_title or "AI Short Film",
        scene_label=f"Act {act_number} — {act_title}",
        key_events=key_events,
        negative_prompt=negative_prompt,
        previous_context=prev_context,
    )
    return prompt, mood, composition_guide
