import io
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.prompts.visual_styles import (
    REFERENCE_VIEW_PROMPTS,
    build_character_portrait_prompt,
    build_character_reference_view_prompt,
)
from app.routers import projects as projects_router
from app.services.auth import get_current_user
from app.services.reference_media_service import ReferenceMediaService
from app.services.reference_sheet_composer import (
    SHEET_VIEW_ORDER,
    VIEW_KEY_TO_ASSET_ROLE,
    compose_reference_sheet,
)


def _fake_user():
    return {"user_id": "user-1", "email": "director@example.com"}


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = _fake_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _make_solid_png(color, size=(120, 180)) -> bytes:
    from PIL import Image

    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_six_reference_views_order_and_roles():
    assert SHEET_VIEW_ORDER == (
        "front",
        "three_quarter",
        "side",
        "back",
        "three_quarter_back",
        "face",
    )
    assert VIEW_KEY_TO_ASSET_ROLE["front"] == "character_reference_front"
    assert VIEW_KEY_TO_ASSET_ROLE["three_quarter"] == "character_reference_three_quarter"
    assert VIEW_KEY_TO_ASSET_ROLE["side"] == "character_reference_side"
    assert VIEW_KEY_TO_ASSET_ROLE["back"] == "character_reference_back"
    assert VIEW_KEY_TO_ASSET_ROLE["three_quarter_back"] == "character_reference_three_quarter_back"
    assert VIEW_KEY_TO_ASSET_ROLE["face"] == "character_reference_face"


@pytest.mark.parametrize("style", ["Cinematic", "3D Cartoon", "Niji Style", "2D Cartoon"])
@pytest.mark.parametrize("view_key", list(REFERENCE_VIEW_PROMPTS.keys()))
def test_view_prompts_support_all_styles_and_avoid_posters(style, view_key):
    prompt = build_character_reference_view_prompt(
        visual_style=style,
        character={
            "character_name": "Aria",
            "appearance": "Short black bob, amber eyes",
            "costume": "Navy trench coat, black boots",
        },
        view_key=view_key,
        has_reference_image=True,
    )
    assert "Plain solid light-gray background, soft even lighting." in prompt
    assert "One character, one view, one image." in prompt
    for banned in (
        "film still",
        "anamorphic",
        "motion picture camera",
        "film set",
        "camera equipment",
        "dramatic lighting",
        "action pose",
        "cinematic poster",
    ):
        assert banned not in prompt.lower()


def test_portrait_prompt_is_neutral_studio_not_poster():
    prompt = build_character_portrait_prompt(
        visual_style="Cinematic",
        character={"character_name": "Kai", "role": "LEAD", "appearance": "Silver hair", "costume": "Olive jacket"},
    )
    assert "Photorealistic character appearance, natural human proportions, realistic skin and clothing textures." in prompt
    assert "One character, one view, one image." in prompt
    for banned in ("film still", "anamorphic", "motion picture camera", "dramatic lighting", "action pose"):
        assert banned not in prompt.lower()


def test_compose_reference_sheet_creates_3x2_grid_and_handles_missing_views():
    from PIL import Image

    views = {
        "front": _make_solid_png((255, 0, 0)),
        "three_quarter": _make_solid_png((0, 255, 0)),
        "side": _make_solid_png((0, 0, 255)),
        "back": _make_solid_png((255, 255, 0)),
        # Intentionally omit three_quarter_back to verify partial tolerance
        "face": _make_solid_png((255, 0, 255)),
    }
    sheet_bytes = compose_reference_sheet(
        views,
        cell_width=200,
        cell_height=300,
        padding=10,
        inner_margin=8,
    )
    with Image.open(io.BytesIO(sheet_bytes)) as out:
        assert out.format == "PNG"
        assert out.size == (3 * 200 + 4 * 10, 2 * 300 + 3 * 10)
        # Background corner pixel should match neutral light gray (232, 234, 237)
        assert out.getpixel((0, 0)) == (232, 234, 237)
        # Top-left cell center should contain red (front)
        assert out.getpixel((110, 200)) == (255, 0, 0)
        # Bottom-right cell center should contain magenta (face)
        assert out.getpixel((530, 470)) == (255, 0, 255)


def test_select_character_reference_view_picks_individual_view_not_sheet():
    fake_repo = MagicMock()
    fake_storage = MagicMock()
    fake_repo.get_media_asset.side_effect = lambda aid, uid, resolve_presigned=False: {
        "asset_id": aid,
        "project_id": "proj-1",
        "mime_type": "image/png",
        "object_key": f"users/u1/projects/proj-1/references/characters/{aid}.png",
        "storage_provider": "minio",
    }
    fake_storage.download_bytes.return_value = b"\x89PNG\r\n\x1a\n" + b"0" * 20

    char = {
        "character_name": "Aria",
        "reference_asset_id": "portrait-1",
        "sprite_sheet_asset_id": "sheet-never-use",
        "reference_views": {
            "front": {"asset_id": "view-front"},
            "face": {"asset_id": "view-face"},
            "back": {"asset_id": "view-back"},
            "side": {"asset_id": "view-side"},
        },
    }
    svc = ReferenceMediaService(repo=fake_repo, storage=fake_storage)

    closeup = svc.select_character_reference_view(
        project_id="proj-1", user_id="u1", character=char, camera_hint="Close-up emotional shot"
    )
    assert closeup.asset_id == "view-face"

    rear = svc.select_character_reference_view(
        project_id="proj-1", user_id="u1", character=char, camera_hint="Over-the-shoulder rear tracking"
    )
    assert rear.asset_id == "view-back"

    profile = svc.select_character_reference_view(
        project_id="proj-1", user_id="u1", character=char, camera_hint="Side profile shot"
    )
    assert profile.asset_id == "view-side"


def test_single_view_regenerate_endpoint_accepts_valid_view_and_rejects_invalid(client):
    fake_proj = {"project_id": "proj-1", "user_id": "user-1"}
    fake_story = {"story_id": "story-1"}
    fake_chars = [{"character_id": "char-1", "character_name": "Aria"}]
    fake_job = {"job_id": "job-v1", "job_status": "QUEUED"}

    with (
        patch.object(projects_router.db_repo, "get_project", return_value=fake_proj),
        patch.object(projects_router.db_repo, "get_story_with_chapters", return_value=fake_story),
        patch.object(projects_router.db_repo, "get_characters", return_value=fake_chars),
        patch.object(
            projects_router.ai_orchestrator,
            "start_single_character_view_regeneration",
            return_value=fake_job,
        ) as mock_start,
    ):
        resp = client.post("/api/projects/proj-1/characters/char-1/views/side/regenerate")
        assert resp.status_code == 202
        assert resp.json()["view_key"] == "side"
        mock_start.assert_called_once_with(fake_proj, "char-1", "side")

    with (
        patch.object(projects_router.db_repo, "get_project", return_value=fake_proj),
        patch.object(projects_router.db_repo, "get_story_with_chapters", return_value=fake_story),
        patch.object(projects_router.db_repo, "get_characters", return_value=fake_chars),
    ):
        bad = client.post("/api/projects/proj-1/characters/char-1/views/upside_down/regenerate")
        assert bad.status_code == 422


def test_per_view_strengths_allow_angle_rotation():
    assert REFERENCE_VIEW_PROMPTS["front"]["strength"] < REFERENCE_VIEW_PROMPTS["side"]["strength"]
    assert REFERENCE_VIEW_PROMPTS["back"]["strength"] >= 0.90
    assert REFERENCE_VIEW_PROMPTS["three_quarter"]["strength"] >= 0.85
    assert REFERENCE_VIEW_PROMPTS["three_quarter_back"]["strength"] >= 0.85


def test_duplicate_portrait_output_rejected_as_failed_view(monkeypatch):
    import asyncio
    from app.services.ai_orchestrator import AIOrchestrator
    from app.services.reference_media_service import ReferenceImage

    identical_png = _make_solid_png((100, 100, 100))
    orch = AIOrchestrator()
    project = {"project_id": "p1", "user_id": "u1", "visual_style": "Cinematic"}
    char = {"character_id": "c1", "character_name": "Aria", "reference_asset_id": "portrait-1"}

    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_reference_by_asset_id",
        lambda **kw: ReferenceImage(
            asset_id="portrait-1", label="Aria", role="character", mime_type="image/png", data=identical_png
        ),
    )

    async def fake_fal_same(**kw):
        return identical_png, "image/png", "fal.ai:test"

    monkeypatch.setattr("app.services.ai_orchestrator.fal_service.generate_reference_view", fake_fal_same)
    monkeypatch.setattr("app.services.ai_orchestrator.db_repo.update_job", lambda *a, **kw: None)
    monkeypatch.setattr("app.services.ai_orchestrator.db_repo.list_project_assets", lambda **kw: [])
    store_mock = MagicMock()
    monkeypatch.setattr("app.services.ai_orchestrator.store_project_media", store_mock)

    sheet_asset, view_assets, view_errors = asyncio.run(
        orch._generate_character_views_and_sheet(
            project=project,
            character=char,
            normalized_style="Cinematic",
            job_id="job-dup",
            file_prefix="char_1",
            character_id="c1",
            only_view="side",
            reuse_existing=False,
        )
    )
    assert sheet_asset is None
    assert "side" not in view_assets
    assert len(view_errors) == 1
    assert "identical to the original character portrait" in view_errors[0]
    store_mock.assert_not_called()


def test_duplicate_view_regen_request_reuses_active_job(monkeypatch):
    from app.services.ai_orchestrator import AIOrchestrator

    orch = AIOrchestrator()
    existing_job = {
        "job_id": "job-active",
        "job_type": "CHARACTER_VIEW_REGEN",
        "job_status": "PROCESSING",
        "input_payload": {"character_id": "c1", "view_key": "side"},
    }
    monkeypatch.setattr("app.services.ai_orchestrator.ai_usage_tracker.check_daily_limit", lambda *a, **kw: None)
    monkeypatch.setattr("app.services.ai_orchestrator.db_repo.list_project_jobs", lambda pid: [existing_job])
    create_mock = MagicMock()
    monkeypatch.setattr("app.services.ai_orchestrator.db_repo.create_job", create_mock)

    job = orch.start_single_character_view_regeneration(
        {"project_id": "p1", "user_id": "u1"},
        "c1",
        "side",
    )
    assert job["job_id"] == "job-active"
    create_mock.assert_not_called()


def test_side_back_three_quarter_prompts_are_explicit_and_distinct():
    char = {"character_name": "Aria", "appearance": "Short black bob", "costume": "Navy trench coat"}
    side = build_character_reference_view_prompt(visual_style="Cinematic", character=char, view_key="side")
    back = build_character_reference_view_prompt(visual_style="Cinematic", character=char, view_key="back")
    tq = build_character_reference_view_prompt(visual_style="Cinematic", character=char, view_key="three_quarter")

    assert "strict 90-degree side profile" in side.lower()
    assert "entire body faces left" in side.lower()
    assert "nose points toward the left edge" in side.lower()
    assert "strict 180-degree rear view" in back.lower()
    assert "face must not be visible" in back.lower()
    assert "rotated 45 degrees to the left" in tq.lower()
    assert len({side, back, tq}) == 3
