from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class VisualStyleConfig:
    """
    Reusable, centralized configuration for a single Airector visual style.
    All prompt text MUST be in English for consistent AI image generation.
    """

    key: str
    label: str
    core_prompt: str
    rendering_details: str
    lighting_guidance: str
    color_palette_guidance: str
    negative_constraints: str
    story_instruction: str
    character_portrait_suffix: str
    character_style_prompt: str = ""
    aliases: Tuple[str, ...] = field(default_factory=tuple)

    def compose_style_block(self) -> str:
        """Full cinematic scene style block (used ONLY for scene/act generation)."""
        return (
            f"{self.core_prompt} "
            f"{self.rendering_details} "
            f"Color & lighting language: {self.color_palette_guidance} {self.lighting_guidance}"
        )

    def get_character_style_prompt(self) -> str:
        """Clean character-only style prompt with zero camera/film-set/scene terms."""
        return self.character_style_prompt or self.core_prompt


# ----------------------------------------------------------------------
# CENTRALIZED VISUAL STYLE REGISTRY
# Add new styles here (or via register_visual_style) without modifying
# downstream prompt builders or orchestrators.
# ----------------------------------------------------------------------
VISUAL_STYLE_REGISTRY: Dict[str, VisualStyleConfig] = {
    "3D Cartoon": VisualStyleConfig(
        key="3D Cartoon",
        label="3D Cartoon",
        aliases=("3d cartoon", "3d_cartoon", "cartoon_3d", "3d", "pixar"),
        core_prompt=(
            "Stylized 3D animated feature film frame inspired by high-budget theatrical 3D animation."
        ),
        rendering_details=(
            "Expressive stylized 3D character proportions, soft subsurface scattering on skin, "
            "tactile sculpted hair and fabric textures, crisp physically based materials, "
            "clean rounded silhouettes, and rich miniature-like depth of field."
        ),
        lighting_guidance=(
            "Volumetric cinematic three-point lighting with warm key light, gentle bounce fill, "
            "and soft rim highlights separating characters from the background."
        ),
        color_palette_guidance=(
            "Vibrant yet harmonious cinematic color grading tailored to the scene mood."
        ),
        negative_constraints=(
            "2D flat drawing, anime cel shading, live-action photo realism, gritty film grain, "
            "sketch lines, style drift, mixed media"
        ),
        story_instruction=(
            "Generate detailed 3D cartoon visuals with expressive characters, stylized proportions, "
            "soft volumetric shaders, and consistent 3D visual design."
        ),
        character_portrait_suffix=(
            "Plain solid light-gray background, soft even lighting, centered standing character, no text."
        ),
        character_style_prompt=(
            "Stylized 3D animated character appearance, clean rounded proportions, "
            "smooth skin and clothing shaders, crisp 3D materials."
        ),
    ),
    "Niji Style": VisualStyleConfig(
        key="Niji Style",
        label="Niji Style",
        aliases=("niji style", "niji_style", "niji", "anime"),
        core_prompt=(
            "High-craft theatrical anime feature film still in refined Niji illustration style."
        ),
        rendering_details=(
            "Expressive clean anime linework, crisp cel-shading blended with delicate painted gradients, "
            "detailed luminous eyes, stylized flowing hair strands, and richly painted background art."
        ),
        lighting_guidance=(
            "Luminous atmospheric sky gradients, crisp anime rim lighting, dramatic sunbeams or neon reflections, "
            "and balanced ambient shadow tones."
        ),
        color_palette_guidance=(
            "Rich anime color harmony with vivid accents and poetic atmospheric depth."
        ),
        negative_constraints=(
            "3D CGI render, photorealistic live-action photography, western comic ink halftone, "
            "plastic skin shaders, rough sketch artifacts, style drift, mixed media"
        ),
        story_instruction=(
            "Generate anime-inspired visuals with detailed character illustrations, luminous skies, "
            "clean linework, and expressive painted environments."
        ),
        character_portrait_suffix=(
            "Plain solid light-gray background, soft even lighting, centered standing character, no text."
        ),
        character_style_prompt=(
            "Refined anime Niji character illustration, clean linework, crisp cel-shading, "
            "expressive eyes and detailed hair strands."
        ),
    ),
    "2D Cartoon": VisualStyleConfig(
        key="2D Cartoon",
        label="2D Cartoon",
        aliases=("2d cartoon", "2d_cartoon", "cartoon_2d", "2d"),
        core_prompt=(
            "Hand-crafted 2D animated feature film keyframe illustration."
        ),
        rendering_details=(
            "Expressive clean ink-and-paint line art, bold readable character silhouettes, "
            "stylized flat-to-textured gouache painted environments, dynamic shape language, "
            "and theatrical hand-drawn charm."
        ),
        lighting_guidance=(
            "Warm theatrical stage lighting, bold graphic shadow shapes, and clear foreground-to-background separation."
        ),
        color_palette_guidance=(
            "Cohesive storybook gouache palette with intentional color contrast guiding the viewer's eye."
        ),
        negative_constraints=(
            "3D CGI render, photorealistic live-action photography, hyper-detailed anime airbrushing, "
            "plastic reflections, photographic lens grain, style drift, mixed media"
        ),
        story_instruction=(
            "Generate hand-crafted 2D animated visuals with bold silhouettes, expressive ink-and-paint linework, "
            "and painterly theatrical backgrounds."
        ),
        character_portrait_suffix=(
            "Plain solid light-gray background, soft even lighting, centered standing character, no text."
        ),
        character_style_prompt=(
            "Hand-crafted 2D animated character appearance, clean ink line art, "
            "bold readable silhouette, flat gouache color shapes."
        ),
    ),
    "Cinematic": VisualStyleConfig(
        key="Cinematic",
        label="Cinematic",
        aliases=("cinematic", "cinematic style", "cinematic_style", "live action", "film"),
        core_prompt=(
            "Live-action 35mm anamorphic cinema film still captured on high-end motion picture cameras."
        ),
        rendering_details=(
            "Photorealistic skin, hair, fabric, and environmental textures, natural subtle film grain, "
            "authentic optical lens depth of field, grounded real-world proportions, and high production value."
        ),
        lighting_guidance=(
            "Motivated naturalistic cinematic lighting with dramatic contrast, practical light sources, "
            "atmospheric haze, and refined directional key light."
        ),
        color_palette_guidance=(
            "Moody theatrical film color grading with balanced shadows, rich midtones, and natural highlights."
        ),
        negative_constraints=(
            "cartoon, anime, 3D animated CGI look, cel shading, flat 2D ink outlines, "
            "plastic mannequin skin, illustration, style drift, mixed media"
        ),
        story_instruction=(
            "Generate cinematic visuals with realistic lighting, dramatic camera composition, "
            "film-like color grading, and atmospheric depth."
        ),
        character_portrait_suffix=(
            "Plain solid light-gray background, soft even lighting, centered standing character, no text."
        ),
        character_style_prompt=(
            "Photorealistic character appearance, natural human proportions, "
            "realistic skin and clothing textures."
        ),
    ),
}

DEFAULT_VISUAL_STYLE = "Cinematic"


def register_visual_style(config: VisualStyleConfig) -> None:
    """Register a new visual style configuration dynamically."""
    VISUAL_STYLE_REGISTRY[config.key] = config


def normalize_visual_style(style: Optional[str]) -> str:
    """Normalize any user/database style string to a canonical registry key."""
    raw = (style or "").strip().lower()
    if not raw:
        return DEFAULT_VISUAL_STYLE

    for key, cfg in VISUAL_STYLE_REGISTRY.items():
        if raw == key.lower() or raw in cfg.aliases:
            return key

    # Substring fallback for legacy values (e.g., "3D Cartoon Style")
    if "3d" in raw:
        return "3D Cartoon"
    if "niji" in raw or "anime" in raw:
        return "Niji Style"
    if "2d" in raw:
        return "2D Cartoon"
    return DEFAULT_VISUAL_STYLE


def get_visual_style_config(style: Optional[str]) -> VisualStyleConfig:
    """Return the centralized VisualStyleConfig for the requested style."""
    return VISUAL_STYLE_REGISTRY[normalize_visual_style(style)]


def list_visual_styles() -> List[Dict[str, str]]:
    """Return public metadata for all registered visual styles."""
    return [
        {
            "key": cfg.key,
            "label": cfg.label,
            "core_prompt": cfg.core_prompt,
        }
        for cfg in VISUAL_STYLE_REGISTRY.values()
    ]


def _format_character_descriptions(characters: List[Dict[str, Any]]) -> Tuple[str, str]:
    """
    Build separate Character Description and Character Consistency Instructions blocks
    supporting multiple characters in the same scene, including reference images and sprite sheets.
    """
    if not characters:
        return (
            "No named character details provided; depict subjects consistently with the story context.",
            "Maintain consistent character design, facial features, hairstyle, clothing, proportions, "
            "and visual identity across every frame and scene.",
        )

    desc_lines: List[str] = []
    consistency_lines: List[str] = []

    for idx, c in enumerate(characters, start=1):
        name = (c.get("name") or c.get("character_name") or f"Character {idx}").strip()
        role = (c.get("role") or "LEAD").strip()
        appearance = (c.get("appearance") or "").strip()
        costume = (c.get("costume") or "").strip()
        description = (c.get("description") or "").strip()

        detail_parts = []
        if description:
            detail_parts.append(description.rstrip("."))
        else:
            if appearance:
                detail_parts.append(f"Appearance: {appearance.rstrip('.')}")
            if costume:
                detail_parts.append(f"Clothing: {costume.rstrip('.')}")
        detail_text = ". ".join(detail_parts) or "Match visual traits from the reference image"
        desc_lines.append(f"- {name} ({role}): {detail_text}.")

        has_ref = bool(c.get("reference_image_url") or c.get("reference_asset_id"))
        has_sprite = bool(c.get("sprite_sheet_image_url") or c.get("sprite_sheet_asset_id"))
        if has_ref and has_sprite:
            ref_source = "approved Character Reference Image AND multi-angle Sprite Sheet"
        elif has_sprite:
            ref_source = "approved multi-angle Sprite Sheet"
        elif has_ref:
            ref_source = "approved Character Reference Image"
        else:
            ref_source = "character description"

        consistency_lines.append(
            f"- {name}: Strictly preserve exact identity, facial features, hairstyle, hair color, "
            f"clothing, accessories, and body proportions matching the {ref_source}. "
            f"Do NOT swap outfits, faces, or traits with other characters in the scene."
        )

    if len(characters) > 1:
        consistency_lines.append(
            f"- Multi-Character Separation: Render all {len(characters)} characters distinctly with "
            "clear spatial separation, accurate relative heights, and unique facial/costume details."
        )

    return "\n".join(desc_lines), "\n".join(consistency_lines)


def build_character_portrait_prompt(
    *,
    visual_style: Optional[str],
    character: Dict[str, Any],
) -> str:
    """
    Build a clean character portrait prompt using ONLY character-safe style text.
    Never injects cinematic scene terms (film still, anamorphic, cameras, dramatic lighting).
    """
    cfg = get_visual_style_config(visual_style)
    name = (character.get("character_name") or character.get("name") or "Character").strip()
    appearance = (character.get("appearance") or "").strip()
    costume = (character.get("costume") or "").strip()

    details = " ".join(
        part
        for part in (
            f"Character: {name}." if name else "",
            f"Appearance: {appearance.rstrip('.')}." if appearance else "",
            f"Outfit and colors: {costume.rstrip('.')}." if costume else "",
        )
        if part
    )
    return (
        f"{cfg.get_character_style_prompt()} "
        f"A clean full-body character portrait. {details} "
        f"Standing upright in a neutral pose, facing directly forward, arms relaxed at the sides, hands empty. "
        f"Entire body visible from head to toe, centered in the frame. "
        f"Calm neutral facial expression. "
        f"Plain solid light-gray background, soft even lighting. "
        f"One character, one view, one image."
    ).strip()


CHARACTER_REFERENCE_BASE_PROMPT = (
    "A clean full-body character reference image of the same person shown in the reference portrait. "
    "Preserve the exact facial identity, hairstyle, outfit, colors and body proportions. "
    "Standing upright in a neutral pose, arms relaxed at the sides, hands empty. "
    "Entire body visible from head to toe, centered in the frame. "
    "Plain solid light-gray background, soft even lighting. "
    "One character, one view, one image."
)

REFERENCE_VIEW_PROMPTS: Dict[str, Dict[str, Any]] = {
    "front": {
        "label": "Front Full-Body View",
        "asset_role": "character_reference_front",
        "view_instruction": (
            "FRONT VIEW: A strict 0-degree front view of the same character. "
            "The character stands upright facing directly forward, head and body aligned straight ahead, "
            "entire body visible from head to toe."
        ),
        "aspect_ratio": "3:4",
        "strength": 0.70,
    },
    "three_quarter": {
        "label": "Three-Quarter Front View",
        "asset_role": "character_reference_three_quarter",
        "view_instruction": (
            "THREE-QUARTER VIEW: The same character rotated 45 degrees to the left. "
            "The head and body must rotate together. Clearly visible three-quarter angle. "
            "Shoulders, torso, hips and feet angled 45 degrees to the left."
        ),
        "aspect_ratio": "3:4",
        "strength": 0.88,
    },
    "side": {
        "label": "Side Profile View",
        "asset_role": "character_reference_side",
        "view_instruction": (
            "SIDE VIEW: A strict 90-degree side profile of the same character. "
            "The character's entire body faces left. Only one side of the face is visible. "
            "The nose points toward the left edge of the image. "
            "The shoulders, torso, hips and feet face left. "
            "No frontal view. No eye contact with the viewer."
        ),
        "aspect_ratio": "3:4",
        "strength": 0.90,
    },
    "back": {
        "label": "Back Full-Body View",
        "asset_role": "character_reference_back",
        "view_instruction": (
            "BACK VIEW: A strict 180-degree rear view of the same character. "
            "The character is facing completely away from the viewer. "
            "Only the back of the head, coat and body are visible. "
            "The face must not be visible."
        ),
        "aspect_ratio": "3:4",
        "strength": 0.92,
    },
    "three_quarter_back": {
        "label": "Three-Quarter Back View",
        "asset_role": "character_reference_three_quarter_back",
        "view_instruction": (
            "THREE-QUARTER BACK VIEW: The same character rotated 135 degrees away from the viewer. "
            "Head, shoulders, torso, hips and feet turned together showing the back and one side profile of the head and outfit. "
            "No frontal view. No eye contact with the viewer."
        ),
        "aspect_ratio": "3:4",
        "strength": 0.90,
    },
    "face": {
        "label": "Front-Facing Facial Close-Up",
        "asset_role": "character_reference_face",
        "view_instruction": "Face close-up, front-facing head and shoulders.",
        "aspect_ratio": "3:4",
        "strength": 0.78,
    },
}


def build_character_reference_view_prompt(
    *,
    visual_style: Optional[str],
    character: Dict[str, Any],
    view_key: str,
    has_reference_image: bool = True,
) -> str:
    """
    Build a clean, concise reference-view prompt with ZERO cinematic/scene/camera leakage.
    Appends only the requested view angle and character-safe visual style.
    """
    spec = REFERENCE_VIEW_PROMPTS.get(view_key)
    if not spec:
        raise ValueError(
            f"Unsupported reference view '{view_key}'. Allowed: {', '.join(REFERENCE_VIEW_PROMPTS.keys())}."
        )

    cfg = get_visual_style_config(visual_style)
    appearance = (character.get("appearance") or "").strip()
    costume = (character.get("costume") or "").strip()

    detail_parts = []
    if appearance:
        detail_parts.append(f"Appearance: {appearance.rstrip('.')}.")
    if costume:
        detail_parts.append(f"Outfit: {costume.rstrip('.')}.")
    details_str = (" " + " ".join(detail_parts)) if detail_parts else ""

    if view_key == "face":
        base = (
            "A clean front-facing head-and-shoulders character reference portrait of the same person shown in the reference portrait. "
            "Preserve the exact facial identity, hairstyle, outfit neckline, colors and proportions. "
            "Centered in the frame with a calm neutral expression. "
            "Plain solid light-gray background, soft even lighting. "
            "One character, one view, one image."
        )
    else:
        base = CHARACTER_REFERENCE_BASE_PROMPT

    return (
        f"{cfg.get_character_style_prompt()} "
        f"{base} "
        f"{spec['view_instruction']}{details_str}"
    ).strip()


def build_character_sprite_sheet_prompt(
    *,
    visual_style: Optional[str],
    character: Dict[str, Any],
) -> str:
    """
    Build a consistent English character Sprite Sheet / turnaround reference prompt
    containing multiple angles, poses, and expressions matching the character reference.
    """
    cfg = get_visual_style_config(visual_style)
    name = (character.get("character_name") or character.get("name") or "Character").strip()
    role = (character.get("role") or "LEAD").strip()
    appearance = (character.get("appearance") or "").strip()
    costume = (character.get("costume") or "").strip()
    personality = (character.get("personality") or "").strip()

    has_ref = bool(character.get("reference_image_url") or character.get("reference_asset_id"))
    ref_lock = (
        "Strictly match the attached Character Reference Image for exact facial features, hairstyle, "
        "hair color, outfit details, colors, accessories, and proportions."
        if has_ref
        else "Maintain exact consistency across all panels for facial features, hairstyle, hair color, "
        "outfit details, colors, accessories, and proportions."
    )

    return "\n\n".join(
        [
            f"STYLE PROMPT ({cfg.label}):\n{cfg.compose_style_block()}",
            (
                f"CHARACTER DESCRIPTION:\n"
                f"Complete character reference sprite sheet / model sheet for {name} ({role}). "
                f"Appearance: {appearance or 'Distinctive memorable features'}. "
                f"Costume: {costume or 'Signature outfit consistent with the story'}. "
                f"Personality & expression tone: {personality or 'Expressive and believable'}."
            ),
            (
                "SPRITE SHEET LAYOUT:\n"
                "Organized horizontal turnaround and expression sheet on a clean uniform light-neutral studio background. "
                "Include: (1) full-body front view, (2) full-body three-quarter view, (3) full-body side profile, "
                "(4) full-body back view, and (5) 3–4 close-up headshots showing distinct facial expressions "
                "(neutral, smiling, determined, surprised/worried). Even spacing, clear silhouettes, no overlapping figures."
            ),
            (
                f"CHARACTER CONSISTENCY INSTRUCTIONS:\n"
                f"{ref_lock} "
                f"Project Style Lock: Render ALL panels strictly in {cfg.label} style ONLY. "
                f"Do NOT mix visual styles between panels. "
                f"Avoid: {cfg.negative_constraints}, inconsistent outfits, different faces between views, "
                f"cropped limbs, text labels, watermarks, messy backgrounds."
            ),
        ]
    )


def build_scene_image_prompt(
    *,
    visual_style: Optional[str],
    scene_description: str,
    characters: Optional[List[Dict[str, Any]]] = None,
    character_action: str = "",
    camera_composition: str = "",
    lighting_atmosphere: str = "",
    location: str = "",
    story_title: str = "",
    scene_label: str = "",
    key_events: Optional[List[str]] = None,
    negative_prompt: str = "",
    previous_context: Optional[List[str]] = None,
) -> str:
    """
    Build the standardized 7-part English AI image generation prompt:
      1. Style Prompt
      2. Character Description
      3. Scene Description
      4. Character Action
      5. Camera Composition
      6. Lighting and Atmosphere
      7. Character Consistency Instructions
    """
    cfg = get_visual_style_config(visual_style)
    char_desc_block, char_consistency_block = _format_character_descriptions(characters or [])

    scene_parts: List[str] = []
    if story_title:
        scene_parts.append(f"Project: {story_title}.")
    if scene_label:
        scene_parts.append(f"Segment: {scene_label}.")
    if location:
        scene_parts.append(f"Location: {location}.")
    if scene_description.strip():
        scene_parts.append(scene_description.strip())
    events = [e.strip() for e in (key_events or []) if isinstance(e, str) and e.strip()]
    if events:
        scene_parts.append("Key visual beats: " + "; ".join(events) + ".")
    scene_block = " ".join(scene_parts) or "Establish a cohesive narrative environment matching the story."

    action_block = (
        character_action.strip()
        or "Characters interact naturally within the scene with expressive body language and emotion matching the story beat."
    )
    camera_block = (
        camera_composition.strip()
        or "Balanced cinematic framing with clear foreground subject placement and environmental depth."
    )
    lighting_block = (
        f"{lighting_atmosphere.strip()} " if lighting_atmosphere.strip() else ""
    ) + f"{cfg.color_palette_guidance} {cfg.lighting_guidance}"

    prev_note = ""
    if previous_context:
        prev_note = (
            "\n\nCONTINUITY CONTEXT (keep the exact same visual style and character designs, "
            "while framing a distinct scene moment):\n"
            + "\n".join(f"- {p}" for p in previous_context)
        )

    base_avoid = (
        "blurry faces, distorted hands, extra limbs, text overlays, speech bubbles, subtitles, "
        "watermarks, split panels, collages, borders"
    )
    avoid_parts = [cfg.negative_constraints, base_avoid]
    if (negative_prompt or "").strip():
        avoid_parts.insert(0, negative_prompt.strip())
    avoid_block = ", ".join(part for part in avoid_parts if part)

    prompt = (
        f"Create a single seamless film frame in STRICT {cfg.label} visual style with NO text, NO watermarks, and NO borders.\n\n"
        f"1. STYLE PROMPT ({cfg.label}):\n{cfg.compose_style_block()}\n\n"
        f"2. CHARACTER DESCRIPTION:\n{char_desc_block}\n\n"
        f"3. SCENE DESCRIPTION:\n{scene_block}\n\n"
        f"4. CHARACTER ACTION:\n{action_block}\n\n"
        f"5. CAMERA COMPOSITION:\n{camera_block}\n\n"
        f"6. LIGHTING AND ATMOSPHERE:\n{lighting_block}\n\n"
        f"7. CHARACTER CONSISTENCY INSTRUCTIONS:\n{char_consistency_block}\n"
        f"- Project Style Lock: Render strictly in {cfg.label} style ONLY. Do NOT mix visual styles between scenes."
        f"{prev_note}\n\n"
        f"AVOID: {avoid_block}"
    )
    return prompt.strip()
