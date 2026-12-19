import pytest

from app.prompts.act_illustration import build_act_storyboard_prompt
from app.prompts.visual_styles import (
    VISUAL_STYLE_REGISTRY,
    VisualStyleConfig,
    build_character_portrait_prompt,
    build_scene_image_prompt,
    get_visual_style_config,
    list_visual_styles,
    normalize_visual_style,
    register_visual_style,
)
from app.services.prompt_builder import STYLE_PROMPT_INSTRUCTIONS


def test_registry_contains_four_required_styles():
    keys = {s["key"] for s in list_visual_styles()}
    assert {"3D Cartoon", "Niji Style", "2D Cartoon", "Cinematic"}.issubset(keys)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("3D Cartoon", "3D Cartoon"),
        ("cartoon_3d", "3D Cartoon"),
        ("Niji Style", "Niji Style"),
        ("niji", "Niji Style"),
        ("2D Cartoon", "2D Cartoon"),
        ("cartoon_2d", "2D Cartoon"),
        ("Cinematic", "Cinematic"),
        ("Cinematic Style", "Cinematic"),
        ("cinematic_style", "Cinematic"),
    ],
)
def test_normalize_visual_style_aliases(raw, expected):
    assert normalize_visual_style(raw) == expected
    assert get_visual_style_config(raw).key == expected


def test_scene_prompt_has_all_7_required_sections_and_multi_char_lock():
    characters = [
        {
            "name": "Aria",
            "role": "LEAD",
            "appearance": "Short black bob, amber eyes",
            "costume": "Dark navy trench coat",
            "reference_image_url": "https://minio/aria-ref.png",
            "sprite_sheet_image_url": "https://minio/aria-sprite.png",
        },
        {
            "name": "Kai",
            "role": "ALLY",
            "appearance": "Tall, silver hair, round glasses",
            "costume": "Olive utility jacket",
            "reference_image_url": "https://minio/kai-ref.png",
        },
    ]

    prompt = build_scene_image_prompt(
        visual_style="Niji Style",
        scene_description="Rain-soaked neon overpass at midnight.",
        characters=characters,
        character_action="Aria hands Kai an encrypted drive while glancing behind her.",
        camera_composition="Medium wide tracking shot, slightly low angle.",
        lighting_atmosphere="Electric cyan reflections on wet asphalt, tense mystery mood.",
        location="District 9 Overpass",
        story_title="Neon Rain",
        scene_label="Scene 2",
        negative_prompt="motion blur",
    )

    assert "1. STYLE PROMPT (Niji Style):" in prompt
    assert "2. CHARACTER DESCRIPTION:" in prompt
    assert "3. SCENE DESCRIPTION:" in prompt
    assert "4. CHARACTER ACTION:" in prompt
    assert "5. CAMERA COMPOSITION:" in prompt
    assert "6. LIGHTING AND ATMOSPHERE:" in prompt
    assert "7. CHARACTER CONSISTENCY INSTRUCTIONS:" in prompt

    # Multi-character + ref & sprite sheet checks
    assert "Aria" in prompt and "Kai" in prompt
    assert "Character Reference Image AND multi-angle Sprite Sheet" in prompt
    assert "Multi-Character Separation" in prompt
    assert "Do NOT mix visual styles between scenes" in prompt
    assert "motion blur" in prompt


def test_character_portrait_prompt_injects_style_and_consistency():
    prompt = build_character_portrait_prompt(
        visual_style="3D Cartoon",
        character={
            "character_name": "Pip",
            "role": "LEAD",
            "appearance": "Small cheerful fox-like courier",
            "costume": "Leather satchel and brass goggles",
            "personality": "Curious and brave",
        },
    )
    assert "Stylized 3D animated character appearance" in prompt
    assert "Pip" in prompt
    assert "Leather satchel and brass goggles" in prompt
    assert "Plain solid light-gray background" in prompt
    assert "One character, one view, one image." in prompt
    for banned in ("film still", "anamorphic", "motion picture camera", "dramatic lighting", "action pose"):
        assert banned not in prompt.lower()


def test_act_storyboard_prompt_delegates_to_centralized_system():
    prompt, mood, comp = build_act_storyboard_prompt(
        {
            "visual_style": "2D Cartoon",
            "act_number": 1,
            "act_title": "Arrival",
            "story_title": "Lantern Bridge",
            "story_summary": "A courier crosses a glowing bridge at dusk.",
            "character_action": "Walking briskly with a glowing parcel.",
            "characters": [{"name": "Mina", "role": "LEAD", "description": "Red scarf"}],
        }
    )
    assert "1. STYLE PROMPT (2D Cartoon):" in prompt
    assert "Walking briskly with a glowing parcel." in prompt
    assert mood
    assert comp


def test_prompt_builder_uses_registry_instructions():
    assert STYLE_PROMPT_INSTRUCTIONS["3D Cartoon"] == VISUAL_STYLE_REGISTRY["3D Cartoon"].story_instruction
    assert STYLE_PROMPT_INSTRUCTIONS["Niji Style"] == VISUAL_STYLE_REGISTRY["Niji Style"].story_instruction
    assert STYLE_PROMPT_INSTRUCTIONS["2D Cartoon"] == VISUAL_STYLE_REGISTRY["2D Cartoon"].story_instruction
    assert STYLE_PROMPT_INSTRUCTIONS["Cinematic"] == VISUAL_STYLE_REGISTRY["Cinematic"].story_instruction


def test_new_style_can_be_registered_dynamically():
    custom = VisualStyleConfig(
        key="Watercolor Test",
        label="Watercolor Test",
        core_prompt="Soft hand-painted watercolor film still.",
        rendering_details="Translucent pigment washes on cold-press paper.",
        lighting_guidance="Gentle diffused daylight.",
        color_palette_guidance="Muted pastel tones.",
        negative_constraints="3D CGI, harsh digital lines",
        story_instruction="Generate watercolor storybook visuals.",
        character_portrait_suffix="Clean paper backdrop.",
        aliases=("watercolor",),
    )
    try:
        register_visual_style(custom)
        assert get_visual_style_config("watercolor").key == "Watercolor Test"
    finally:
        VISUAL_STYLE_REGISTRY.pop("Watercolor Test", None)
