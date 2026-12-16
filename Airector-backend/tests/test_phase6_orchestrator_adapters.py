import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.ai_orchestrator import AIOrchestrator
from app.services.provider_adapters import (
    GeminiReferenceAdapter,
    MiniMaxReferenceAdapter,
    ZImageReferenceAdapter,
    get_provider_adapter,
)
from app.services.reference_media_service import (
    ReferenceAccessDeniedError,
    ReferenceImage,
    ReferenceMediaService,
    ReferenceValidationError,
)
from app.services.storage_service import StorageConnectionError


def test_retrieve_character_and_scene_references_from_minio():
    repo = MagicMock()
    storage = MagicMock()

    repo.get_project.return_value = {"project_id": "proj-1", "user_id": "user-a"}
    repo.get_story_with_chapters.return_value = {"story_id": "story-1"}
    repo.get_characters.return_value = [
        {
            "character_id": "char-1",
            "character_name": "Kai",
            "approval_status": "APPROVED",
            "reference_asset_id": "asset-char-1",
        },
        {
            "character_id": "char-2",
            "character_name": "DraftChar",
            "approval_status": "PENDING",
            "reference_asset_id": "asset-char-2",
        },
    ]
    repo.get_media_asset.side_effect = lambda aid, uid, resolve_presigned=False: (
        {
            "asset_id": aid,
            "project_id": "proj-1",
            "asset_name": "kai.png",
            "mime_type": "image/png",
            "storage_provider": "minio",
            "object_key": f"users/user-a/projects/proj-1/references/characters/{aid}.png",
        }
        if uid == "user-a"
        else None
    )
    storage.download_bytes.return_value = b"png-bytes"

    svc = ReferenceMediaService(repo=repo, storage=storage)
    char_refs = svc.get_character_references(project_id="proj-1", user_id="user-a", approved_only=True)
    assert len(char_refs) == 1
    assert char_refs[0].label == "Kai"
    assert char_refs[0].data == b"png-bytes"
    assert char_refs[0].storage_provider == "minio"

    # Scene references + previous scene continuity
    repo.list_project_assets.return_value = [
        {
            "asset_id": "asset-sc-ref",
            "project_id": "proj-1",
            "asset_name": "cyberpunk_alley.webp",
            "mime_type": "image/webp",
            "storage_provider": "minio",
            "object_key": "users/user-a/projects/proj-1/references/scenes/alley.webp",
        }
    ]
    repo.get_scenes_with_dialogues.return_value = [
        {"scene_id": "s1", "scene_number": 1, "image_asset_id": "asset-prev-1"},
    ]
    scene_refs = svc.get_scene_references(project_id="proj-1", user_id="user-a", previous_scene_number=2)
    assert len(scene_refs) == 2
    assert scene_refs[0].role == "scene"
    assert scene_refs[1].role == "previous_scene"


def test_cross_user_reference_access_rejected():
    repo = MagicMock()
    storage = MagicMock()
    repo.get_project.return_value = None
    repo.get_media_asset.return_value = None

    svc = ReferenceMediaService(repo=repo, storage=storage)

    with pytest.raises(ReferenceAccessDeniedError):
        svc.get_character_references(project_id="proj-a", user_id="user-b")

    with pytest.raises(ReferenceAccessDeniedError):
        svc.get_reference_by_asset_id(asset_id="asset-a", user_id="user-b", project_id="proj-a")
    storage.download_bytes.assert_not_called()


def test_invalid_reference_mime_rejected():
    repo = MagicMock()
    storage = MagicMock()
    repo.get_media_asset.return_value = {
        "asset_id": "asset-bad",
        "project_id": "proj-1",
        "asset_name": "script.txt",
        "mime_type": "text/plain",
        "storage_provider": "minio",
        "object_key": "users/u1/projects/proj-1/exports/script.txt",
    }
    storage.download_bytes.return_value = b"not an image"
    svc = ReferenceMediaService(repo=repo, storage=storage)

    with pytest.raises(ReferenceValidationError):
        svc.get_reference_by_asset_id(asset_id="asset-bad", user_id="u1", project_id="proj-1")


def test_legacy_local_storage_reference_compatibility(tmp_path, monkeypatch):
    local_dir = tmp_path / "media" / "proj-1"
    local_dir.mkdir(parents=True)
    img_file = local_dir / "legacy_char.png"
    img_file.write_bytes(b"legacy-png-bytes")

    monkeypatch.setattr("app.services.reference_media_service.STORAGE_DIR", tmp_path)
    repo = MagicMock()
    storage = MagicMock()
    repo.get_media_asset.return_value = {
        "asset_id": "asset-legacy",
        "project_id": "proj-1",
        "asset_name": "legacy_char.png",
        "mime_type": "image/png",
        "storage_provider": "local_storage",
        "object_key": "media/proj-1/legacy_char.png",
    }

    svc = ReferenceMediaService(repo=repo, storage=storage)
    ref = svc.get_reference_by_asset_id(asset_id="asset-legacy", user_id="u1", project_id="proj-1")
    assert ref.data == b"legacy-png-bytes"
    assert ref.storage_provider == "local_storage"
    storage.download_bytes.assert_not_called()


def test_provider_adapters_convert_bytes_never_localhost_urls():
    refs = [
        ReferenceImage(asset_id="a1", label="Kai", role="character", mime_type="image/png", data=b"img1"),
        ReferenceImage(asset_id="a2", label="City", role="scene", mime_type="image/jpeg", data=b"img2"),
    ]

    gemini_payload = GeminiReferenceAdapter().prepare_reference_payload(refs)
    assert gemini_payload["count"] == 2
    assert len(gemini_payload["parts"]) == 2

    zimage_payload = ZImageReferenceAdapter().prepare_reference_payload(refs)
    assert zimage_payload["count"] == 2
    assert zimage_payload["reference_images"][0]["data_uri"].startswith("data:image/png;base64,")
    assert "localhost" not in str(zimage_payload)

    minimax_payload = MiniMaxReferenceAdapter().prepare_reference_payload(refs)
    assert minimax_payload["count"] == 1
    assert minimax_payload["first_frame_image"].startswith("data:image/png;base64,")
    assert minimax_payload["subject_reference"][0]["type"] == "character"
    assert "localhost" not in str(minimax_payload)

    assert isinstance(get_provider_adapter("z-image"), ZImageReferenceAdapter)
    assert isinstance(get_provider_adapter("minimax"), MiniMaxReferenceAdapter)


def test_scene_production_uploads_to_minio_and_persists_metadata(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-a",
        "project_name": "Neon Rain",
        "visual_style": "Cinematic Style",
        "negative_prompt": "",
        "aspect_ratio": "16:9",
        "thumbnail_url": None,
    }
    scenes = [
        {
            "scene_id": "sc-1",
            "scene_number": 1,
            "title": "Rooftop",
            "scene_description": "Rainy neon rooftop",
            "action_description": "Kai looks over city",
            "camera_shot": "Wide",
            "camera_angle": "High",
            "emotion": "Mystery",
            "image_asset_id": None,
        }
    ]

    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_story_with_chapters.return_value = {"story_id": "st-1"}
    mock_repo.get_characters.return_value = []
    mock_repo.get_scenes_with_dialogues.return_value = scenes

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_character_references",
        lambda **kw: [ReferenceImage("a1", "Kai", "character", "image/png", b"ref")],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_scene_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.prepare_act_prompt",
        lambda req: ("final prompt", "Mystery", "Wide"),
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.generate_act_illustration",
        AsyncMock(return_value=(b"generated-scene-png", "image/png", "gemini-3.1-flash-image")),
    )
    mock_store = MagicMock(return_value={
        "asset_id": "asset-scene-1",
        "file_url": "http://localhost:9000/airector-media/presigned",
    })
    monkeypatch.setattr("app.services.ai_orchestrator.store_project_media", mock_store)

    asyncio.run(orch._run_scene_production_job("job-1", "proj-1", None, ""))

    mock_store.assert_called_once()
    assert mock_store.call_args.kwargs["asset_type"] == "SCENE_IMAGE"
    mock_repo.update_scene.assert_any_call(
        "sc-1",
        "proj-1",
        {
            "image_asset_id": "asset-scene-1",
            "image_url": "http://localhost:9000/airector-media/presigned",
            "generation_status": "COMPLETED",
        },
    )
    assert mock_repo.update_job.call_args_list[-1].kwargs["job_status"] == "COMPLETED"


def test_scene_production_minio_failure_marks_job_failed(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-a",
        "project_name": "Neon Rain",
        "visual_style": "Cinematic Style",
        "aspect_ratio": "16:9",
    }
    scenes = [{"scene_id": "sc-1", "scene_number": 1, "title": "Rooftop", "scene_description": "Rain"}]

    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_story_with_chapters.return_value = None
    mock_repo.get_scenes_with_dialogues.return_value = scenes

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_character_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_scene_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.prepare_act_prompt",
        lambda req: ("final prompt", "Mystery", "Wide"),
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.generate_act_illustration",
        AsyncMock(return_value=(b"generated-scene-png", "image/png", "gemini-3.1-flash-image")),
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.store_project_media",
        MagicMock(side_effect=StorageConnectionError("MinIO down")),
    )

    asyncio.run(orch._run_scene_production_job("job-1", "proj-1", "sc-1", ""))

    assert mock_repo.update_job.call_args_list[-1].kwargs["job_status"] == "FAILED"
    assert "MinIO down" in mock_repo.update_job.call_args_list[-1].kwargs["error_message"]


def test_scene_production_provider_failure_marks_job_failed(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-a",
        "project_name": "Neon Rain",
        "visual_style": "Cinematic Style",
    }
    scenes = [{"scene_id": "sc-1", "scene_number": 1, "title": "Rooftop", "scene_description": "Rain"}]

    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_story_with_chapters.return_value = None
    mock_repo.get_scenes_with_dialogues.return_value = scenes

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_character_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.reference_media_service.get_scene_references",
        lambda **kw: [],
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.prepare_act_prompt",
        lambda req: ("final prompt", "Mystery", "Wide"),
    )
    monkeypatch.setattr(
        "app.services.ai_orchestrator.gemini_service.generate_act_illustration",
        AsyncMock(side_effect=RuntimeError("Provider 429 quota exceeded")),
    )

    asyncio.run(orch._run_scene_production_job("job-1", "proj-1", "sc-1", ""))

    assert mock_repo.update_job.call_args_list[-1].kwargs["job_status"] == "FAILED"
    assert "429" in mock_repo.update_job.call_args_list[-1].kwargs["error_message"]


def test_video_assembly_uploads_video_audio_subtitle_and_manifest_to_minio(monkeypatch):
    orch = AIOrchestrator()
    project = {
        "project_id": "proj-1",
        "user_id": "user-a",
        "project_name": "Neon Rain",
        "aspect_ratio": "16:9",
        "thumbnail_url": None,
    }
    mock_repo = MagicMock()
    mock_repo.get_project_internal.return_value = project
    mock_repo.get_scenes_with_dialogues.return_value = [{"scene_id": "s1", "image_url": None}]

    monkeypatch.setattr("app.services.ai_orchestrator.db_repo", mock_repo)
    monkeypatch.setattr(
        "app.services.ai_orchestrator.AIEditor.assemble",
        lambda p, s: {
            "total_duration_seconds": 12.0,
            "max_duration_seconds": 69.0,
            "subtitle_asset": {
                "media_type": "subtitle", "asset_name": "sub.vtt", "mime_type": "text/vtt",
                "category": "exports", "asset_type": "SUBTITLE", "data": b"WEBVTT",
            },
            "audio_asset": {
                "media_type": "audio", "asset_name": "aud.wav", "mime_type": "audio/wav",
                "category": "audio", "asset_type": "AUDIO", "data": b"RIFF",
            },
            "mp4_asset": {
                "media_type": "video", "asset_name": "final.mp4", "mime_type": "video/mp4",
                "category": "videos", "asset_type": "FINAL_VIDEO", "data": b"MP4DATA",
            },
            "manifest_asset": {
                "media_type": "json", "asset_name": "assembly.json", "mime_type": "application/json",
                "category": "exports", "asset_type": "ASSEMBLY_MANIFEST", "data": b"{}",
            },
            "manifest": {"project_id": "proj-1"},
        },
    )
    uploaded = []

    def _fake_store(**kwargs):
        uploaded.append(kwargs["asset_type"])
        return {"asset_id": f"id-{kwargs['asset_type']}", "file_url": f"http://presigned/{kwargs['asset_type']}"}

    monkeypatch.setattr("app.services.ai_orchestrator.store_project_media", _fake_store)

    asyncio.run(orch._run_assembly_job("job-asm", "proj-1"))

    assert uploaded == ["SUBTITLE", "AUDIO", "FINAL_VIDEO", "ASSEMBLY_MANIFEST"]
    assert mock_repo.update_job.call_args_list[-1].kwargs["job_status"] == "COMPLETED"
