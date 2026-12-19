import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.services.ai_orchestrator import AIOrchestrator
from app.services.reference_media_service import ReferenceImage

_VALID_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_character_job_generates_master_portrait_only_no_auto_sprite_sheet(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "project_name": "Rainy City",
        "visual_style": "Cinematic",
        "character_references": [],
    }
    story = {"story_id": "story-1", "title": "Rainy City", "chapters": []}
    designed_chars = [
        {
            "character_name": "Plan",
            "role": "LEAD",
            "personality": "Quiet and sharp",
            "background_story": "Former detective",
            "appearance": "26-year-old Korean man, dark hair",
            "costume": "Charcoal-gray overcoat",
            "voice_profile": "Calm",
        },
        {
            "character_name": "Mind",
            "role": "ALLY",
            "personality": "Warm and alert",
            "background_story": "Journalist",
            "appearance": "25-year-old woman, shoulder-length black hair",
            "costume": "Beige trench coat",
            "voice_profile": "Clear",
        },
    ]

    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_story_with_chapters.return_value = story
    mock_repo.save_characters.side_effect = lambda sid, chars: chars

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_project_character_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.AICharacterDesigner.generate",
        AsyncMock(return_value=designed_chars),
    )
    fal_image_mock = AsyncMock(return_value=(_VALID_PNG, "image/png", "fal.ai:fal-ai/z-image/turbo"))
    kontext_mock = AsyncMock(side_effect=AssertionError("Must NOT auto-generate 6 reference views!"))
    monkeypatch.setattr("app.services.ai_orchestrator.fal_service.generate_image", fal_image_mock)
    monkeypatch.setattr("app.services.ai_orchestrator.fal_service.generate_reference_view", kontext_mock)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.store_project_media",
        lambda **kw: {"asset_id": f"asset-{kw['original_filename']}", "file_url": f"https://minio/{kw['original_filename']}"},
    )

    asyncio.run(orch._run_character_job("job-1", "proj-1"))

    # Exactly 1 master portrait per character (2 total), 0 reference view calls
    assert fal_image_mock.await_count == 2
    assert kontext_mock.await_count == 0
    saved_chars = mock_repo.save_characters.call_args.args[1]
    assert all(c["reference_asset_id"] is not None for c in saved_chars)
    assert all(c.get("sprite_sheet_asset_id") is None for c in saved_chars)
    final_job_kwargs = mock_repo.update_job.call_args_list[-1].kwargs
    assert final_job_kwargs["job_status"] == "COMPLETED"
    assert final_job_kwargs["output_payload"]["sprite_sheet_auto_generated"] is False


def test_scene_video_uses_generated_scene_image_not_sprite_sheet(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "visual_style": "Cinematic",
        "aspect_ratio": "16:9",
    }
    scenes = [
        {
            "scene_id": "sc-1",
            "scene_number": 1,
            "title": "Rainy Street",
            "scene_description": "Walking through a rainy city at night.",
            "action_description": "Glances nervously over his shoulder.",
            "camera_shot": "Medium shot",
            "camera_movement": "Side tracking",
            "image_asset_id": "scene-img-asset-1",
        }
    ]
    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_scenes_with_dialogues.return_value = scenes

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_reference_by_asset_id",
        lambda **kw: ReferenceImage(
            asset_id=kw["asset_id"],
            label="Rainy Street",
            role="scene",
            mime_type="image/png",
            data=_VALID_PNG,
        ),
    )
    video_mock = AsyncMock(return_value=(b"\x00\x00\x00\x18ftypmp42", "video/mp4", "fal.ai:minimax/h3-max-turbo/image-to-video"))
    monkeypatch.setattr("app.services.ai_orchestrator.fal_service.generate_video", video_mock)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.store_project_media",
        lambda **kw: {"asset_id": "vid-1", "file_url": "https://minio/scene1.mp4"},
    )

    asyncio.run(orch._run_scene_video_job("job-v1", "proj-1", "sc-1", 5, "768P", ""))

    assert video_mock.await_count == 1
    sent_img = video_mock.call_args.kwargs["image_url"]
    assert sent_img.startswith("data:image/png;base64,")
    assert mock_repo.update_job.call_args_list[-1].kwargs["job_status"] == "COMPLETED"
