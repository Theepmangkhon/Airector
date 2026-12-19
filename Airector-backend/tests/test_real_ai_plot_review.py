from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.prompts.visual_styles import build_character_sprite_sheet_prompt
from app.routers import projects as projects_router
from app.services.auth import get_current_user


def _fake_user():
    return {"user_id": "user-1", "email": "director@example.com"}


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = _fake_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_sprite_sheet_prompt_includes_style_turnaround_and_ref_lock():
    prompt = build_character_sprite_sheet_prompt(
        visual_style="Niji Style",
        character={
            "character_name": "Aria",
            "role": "LEAD",
            "appearance": "Short black hair, amber eyes",
            "costume": "Navy trench coat",
            "personality": "Sharp and observant",
            "reference_asset_id": "asset-ref-1",
        },
    )
    assert "STYLE PROMPT (Niji Style):" in prompt
    assert "SPRITE SHEET LAYOUT:" in prompt
    assert "front view" in prompt.lower()
    assert "side profile" in prompt.lower()
    assert "back view" in prompt.lower()
    assert "Strictly match the attached Character Reference Image" in prompt
    assert "Do NOT mix visual styles" in prompt


def test_visual_styles_endpoint_lists_four_styles(client):
    resp = client.get("/api/visual-styles")
    assert resp.status_code == 200
    keys = {item["key"] for item in resp.json()["visual_styles"]}
    assert {"3D Cartoon", "Niji Style", "2D Cartoon", "Cinematic"}.issubset(keys)


def test_duplicate_story_generation_returns_409(client):
    active_project = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "generation_mode": "Text to Video",
        "project_status": "GENERATING_STORY",
    }
    with patch.object(projects_router.db_repo, "get_project", return_value=active_project):
        resp = client.post("/api/projects/proj-1/story/generate")
    assert resp.status_code == 409
    assert "already in progress" in resp.json()["detail"].lower()


def test_duplicate_character_generation_returns_409(client):
    active_project = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "project_status": "GENERATING_CHARACTERS",
    }
    approved_story = {"story_id": "story-1", "approval_status": "APPROVED"}
    with (
        patch.object(projects_router.db_repo, "get_project", return_value=active_project),
        patch.object(projects_router.db_repo, "get_story_with_chapters", return_value=approved_story),
    ):
        resp = client.post("/api/projects/proj-1/characters/generate")
    assert resp.status_code == 409
    assert "already in progress" in resp.json()["detail"].lower()


@pytest.mark.parametrize(
    "endpoint,expected_target",
    [
        ("regenerate", "both"),
        ("regenerate-image", "reference"),
        ("regenerate-sprite-sheet", "sprite_sheet"),
    ],
)
def test_single_character_regen_endpoints_target_only_one_character(client, endpoint, expected_target):
    fake_proj = {"project_id": "proj-1", "user_id": "user-1"}
    fake_story = {"story_id": "story-1"}
    fake_chars = [
        {"character_id": "char-1", "character_name": "Aria"},
        {"character_id": "char-2", "character_name": "Kai"},
    ]
    fake_job = {"job_id": "job-99", "job_status": "QUEUED"}

    with (
        patch.object(projects_router.db_repo, "get_project", return_value=fake_proj),
        patch.object(projects_router.db_repo, "get_story_with_chapters", return_value=fake_story),
        patch.object(projects_router.db_repo, "get_characters", return_value=fake_chars),
        patch.object(
            projects_router.ai_orchestrator,
            "start_single_character_regeneration",
            return_value=fake_job,
        ) as mock_start,
    ):
        resp = client.post(f"/api/projects/proj-1/characters/char-1/{endpoint}")

    assert resp.status_code == 202
    assert resp.json()["character_id"] == "char-1"
    assert resp.json()["target"] == expected_target
    mock_start.assert_called_once_with(fake_proj, "char-1", target=expected_target)
