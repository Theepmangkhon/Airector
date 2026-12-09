from typing import List


STYLE_DIRECTIVES = {
    "3D Cartoon": (
        "Stylized 3D animated feature film frame, Pixar and DreamWorks inspired rendering, "
        "expressive stylized 3D character proportions, soft subsurface scattering skin/surface shaders, "
        "volumetric cinematic lighting, detailed miniature-like depth, crisp 3D materials."
    ),
    "Niji Style": (
        "High-craft anime feature film still, Makoto Shinkai and Kyoto Animation inspired cel-shading, "
        "expressive clean anime linework, luminous atmospheric sky gradients, painterly background art, "
        "dramatic rim light and rich anime color harmony."
    ),
    "2D Cartoon": (
        "Hand-crafted 2D animated film storyboard keyframe, expressive clean ink-and-paint line art, "
        "stylized gouache painted environments, bold graphic silhouette readability, warm theatrical lighting."
    ),
    "Cinematic": (
        "Live-action 35mm anamorphic cinema film still, Hollywood concept art photography, "
        "natural film grain, shallow depth of field, moody atmospheric color grading, realistic textures and lighting."
    ),
}

ACT_COMPOSITION_GUIDES = {
    1: "Act 1 Establishing Composition: wide-to-medium cinematic framing introducing the world, atmosphere, and main character in their starting environment.",
    2: "Act 2 Rising Conflict Composition: dynamic angled tracking shot with heightened tension, movement, and environmental obstacles.",
    3: "Act 3 Escalation / Turning Point Composition: dramatic medium-close shot emphasizing emotional stakes, confrontation, or crucial discovery.",
    4: "Act 4 Plot Twist / Climax Resolution Composition: striking high-contrast revelatory framing with transformative lighting and dramatic visual payoff.",
}


def normalize_visual_style(style: str) -> str:
    s = (style or "").strip().lower()
    if "3d" in s:
        return "3D Cartoon"
    if "niji" in s:
        return "Niji Style"
    if "2d" in s:
        return "2D Cartoon"
    return "Cinematic"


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
    style_guide = STYLE_DIRECTIVES[style_key]

    act_number = int(req.get("act_number", 1))
    act_title = req.get("act_title", f"Act {act_number}")
    story_title = req.get("story_title", "")
    summary = req.get("story_summary", "").strip()
    key_events = [e.strip() for e in (req.get("key_events") or []) if isinstance(e, str) and e.strip()]
    negative_prompt = (req.get("negative_prompt") or "").strip()
    characters = req.get("characters") or []
    prev_context = req.get("previous_acts_context") or []

    mood = (req.get("mood") or "").strip() or infer_act_mood(summary, key_events, act_number)
    composition_guide = ACT_COMPOSITION_GUIDES.get(
        act_number,
        "Distinct cinematic storyboard framing with clear foreground subject and atmospheric depth.",
    )

    char_lines = []
    for c in characters:
        name = c.get("name", "Character")
        role = c.get("role", "LEAD")
        desc = c.get("description", "")
        char_lines.append(
            f"- {name} ({role}): {desc}. Strictly preserve facial features, hairstyle, clothing, body proportions, and overall character identity from the provided character reference image(s)."
        )

    events_block = "\n".join(f"- {ev}" for ev in key_events) if key_events else "- Focus on the primary narrative moment."
    chars_block = "\n".join(char_lines) if char_lines else "- Keep main character design consistent across all acts."
    prev_block = (
        "Previous Acts (ensure this Act has a visually distinct scene, camera angle, and lighting):\n"
        + "\n".join(f"- {p}" for p in prev_context)
        if prev_context
        else ""
    )

    prompt = f"""Create a single widescreen 16:9 movie storyboard concept-art illustration with NO text, NO speech bubbles, NO watermarks, and NO borders.

PROJECT: {story_title or 'AI Short Film'}
ACT: Act {act_number} — {act_title}
VISUAL STYLE ({style_key}): {style_guide}
MOOD & ATMOSPHERE: {mood}
COMPOSITION: {composition_guide}

NARRATIVE EVENTS TO DEPICT:
{summary}

KEY MOMENTS:
{events_block}

CHARACTER CONSISTENCY LOCK (match attached reference image(s)):
{chars_block}

{prev_block}

AVOID: {negative_prompt or 'blurry faces, distorted hands, extra limbs, text overlays, subtitles, split panels, collages'}
""".strip()

    return prompt, mood, composition_guide
