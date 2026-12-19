import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import types
from pydantic import ValidationError

from app.schemas.gemini_schemas import (
    STRIPPED_SCHEMA_KEYS,
    build_gemini_response_schema,
    build_gemini_schema_dict,
    get_schema_size_bytes,
    log_gemini_schema_error,
    log_gemini_schema_request,
)
from app.schemas.story_output import StoryOutput
from app.schemas.workflow import CharacterGenerationOutput, ScriptGenerationOutput
from app.services.ai_agents import AICharacterDesigner, AIScriptwriter, AIStoryDirector


def _collect_schema_keywords(obj):
    keys = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            if k == "properties" and isinstance(v, dict):
                # Recurse into each property schema value, skipping field names
                for prop_schema in v.values():
                    keys.update(_collect_schema_keywords(prop_schema))
            else:
                keys.update(_collect_schema_keywords(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_schema_keywords(item))
    return keys


def _assert_no_bounds_in_genai_schema(schema: types.Schema):
    dumped = schema.model_dump(exclude_none=True)
    found = _collect_schema_keywords(dumped)
    forbidden = {"min_items", "max_items", "min_length", "max_length", "minimum", "maximum", "property_ordering", "pattern"}
    assert not (found & forbidden), f"Unexpected serving constraints found: {found & forbidden}"


@pytest.mark.parametrize(
    "model_cls,expected_top_key",
    [
        (StoryOutput, "chapters"),
        (CharacterGenerationOutput, "characters"),
        (ScriptGenerationOutput, "scenes"),
    ],
)
def test_gemini_schema_dict_strips_state_exploding_constraints(model_cls, expected_top_key):
    cleaned = build_gemini_schema_dict(model_cls)
    keys = _collect_schema_keywords(cleaned)

    assert expected_top_key in cleaned["properties"]
    assert "$defs" not in keys
    assert "$ref" not in keys
    assert "anyOf" not in keys
    assert not (keys & STRIPPED_SCHEMA_KEYS), f"Forbidden keys remained: {keys & STRIPPED_SCHEMA_KEYS}"

    genai_schema = build_gemini_response_schema(model_cls)
    assert isinstance(genai_schema, types.Schema)
    _assert_no_bounds_in_genai_schema(genai_schema)


def test_story_output_preserves_all_fields_and_nullable_twist():
    cleaned = build_gemini_schema_dict(StoryOutput)
    props = cleaned["properties"]

    for field in (
        "story_title",
        "tagline",
        "synopsis",
        "genre",
        "main_theme",
        "world_rules",
        "chapters",
        "plot_twist_chapter",
        "consistency_notes",
        "unresolved_questions",
    ):
        assert field in props

    assert props["plot_twist_chapter"].get("nullable") is True
    assert "revelation" in props["plot_twist_chapter"]["properties"]

    # Sanitized schema should be strictly smaller than raw Pydantic JSON schema
    raw_size = len(json.dumps(StoryOutput.model_json_schema()).encode("utf-8"))
    assert get_schema_size_bytes(cleaned) < raw_size


def test_strict_pydantic_validation_remains_enforced():
    with pytest.raises(ValidationError):
        StoryOutput.model_validate(
            {
                "story_title": "T",
                "tagline": "Tag",
                "synopsis": "Syn",
                "genre": ["Drama"],
                "main_theme": "Theme",
                "chapters": [
                    {
                        "chapter_number": 1,
                        "title": "Only One",
                        "purpose": "Setup",
                        "summary": "Summary",
                        "key_events": ["Event"],
                        "character_development": "Dev",
                        "ending_hook": "Hook",
                    }
                ],
            }
        )

    with pytest.raises(ValidationError):
        CharacterGenerationOutput.model_validate(
            {
                "characters": [
                    {
                        "character_name": f"C{i}",
                        "role": "ALLY",
                        "personality": "P",
                        "background_story": "B",
                        "appearance": "A",
                        "costume": "O",
                        "voice_profile": "V",
                    }
                    for i in range(6)
                ]
            }
        )

    with pytest.raises(ValidationError):
        ScriptGenerationOutput.model_validate({"scenes": []})


def test_safe_logging_omits_secrets_and_records_metadata(caplog):
    schema_dict = build_gemini_schema_dict(ScriptGenerationOutput)
    with caplog.at_level(logging.INFO):
        log_gemini_schema_request(
            stage="script_generation",
            model="gemini-3.8-flash",
            schema_name="ScriptGenerationOutput",
            schema_dict=schema_dict,
        )
        log_gemini_schema_error(
            stage="script_generation",
            model="gemini-3.8-flash",
            schema_name="ScriptGenerationOutput",
            schema_dict=schema_dict,
            error=RuntimeError("400 INVALID_ARGUMENT"),
        )

    text = caplog.text
    assert "script_generation" in text
    assert "gemini-3.8-flash" in text
    assert "ScriptGenerationOutput" in text
    assert "schema_bytes=" in text
    assert "400 INVALID_ARGUMENT" in text
    assert "GEMINI_API_KEY" not in text


def test_ai_agents_send_sanitized_schema_to_gemini(monkeypatch):
    captured = {}

    def fake_generate_content(*, model, contents, config):
        captured["model"] = model
        captured["schema"] = config.response_schema
        schema_props = config.response_schema.properties
        if "chapters" in schema_props:
            payload = {
                "story_title": "Test",
                "tagline": "Tag",
                "synopsis": "Syn",
                "genre": ["Sci-Fi"],
                "main_theme": "Trust",
                "world_rules": [],
                "chapters": [
                    {
                        "chapter_number": n,
                        "title": f"Ch {n}",
                        "purpose": "Beat",
                        "summary": "Sum",
                        "key_events": ["E"],
                        "character_development": "D",
                        "ending_hook": "H",
                        "mood": "Tense",
                    }
                    for n in (1, 2, 3)
                ],
                "plot_twist_chapter": None,
                "consistency_notes": [],
                "unresolved_questions": [],
            }
        elif "characters" in schema_props:
            payload = {
                "characters": [
                    {
                        "character_name": "Plan",
                        "role": "LEAD",
                        "personality": "Calm",
                        "background_story": "Detective",
                        "appearance": "Short dark hair",
                        "costume": "Charcoal overcoat",
                        "voice_profile": "Warm baritone",
                    }
                ]
            }
        else:
            payload = {
                "scenes": [
                    {
                        "scene_number": n,
                        "chapter_number": 1,
                        "title": f"Scene {n}",
                        "scene_description": "Rainy street",
                        "location": "City",
                        "duration_seconds": 60.0,
                        "script_content": "Action",
                        "emotion": "Tense",
                        "action_description": "Walks",
                        "camera_angle": "Eye-level",
                        "camera_shot": "Medium Shot",
                        "camera_movement": "Tracking",
                        "music_mood": "Moody",
                        "dialogues": [],
                    }
                    for n in (1, 2, 3)
                ]
            }
        return SimpleNamespace(text=json.dumps(payload))

    monkeypatch.setenv("AI_DRY_RUN", "false")
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = fake_generate_content
    monkeypatch.setattr("app.services.ai_agents.gemini_service.client", mock_client)
    monkeypatch.setattr("app.services.ai_agents.ai_usage_tracker.check_daily_limit", lambda *a, **kw: None)
    monkeypatch.setattr("app.services.ai_agents.ai_usage_tracker.log_call", lambda *a, **kw: None)

    project = {
        "user_id": "u1",
        "project_id": "p1",
        "project_name": "Rainy Night",
        "generation_mode": "Text to Video",
        "visual_style": "Cinematic",
        "target_duration_minutes": 10,
    }
    story = AIStoryDirector._generate_sync(project)
    assert isinstance(captured["schema"], types.Schema)
    _assert_no_bounds_in_genai_schema(captured["schema"])
    assert len(story["chapters"]) == 3

    chars = AICharacterDesigner._generate_sync(project, story)
    assert isinstance(captured["schema"], types.Schema)
    _assert_no_bounds_in_genai_schema(captured["schema"])
    assert len(chars) == 1

    scenes = AIScriptwriter._generate_sync(project, story, chars)
    assert isinstance(captured["schema"], types.Schema)
    _assert_no_bounds_in_genai_schema(captured["schema"])
    assert len(scenes) == 3
