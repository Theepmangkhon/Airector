import base64
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import projects as projects_router
from app.services.auth import get_current_user
from app.services.provider_adapters import (
    GeminiReferenceAdapter,
    MiniMaxReferenceAdapter,
    ZImageReferenceAdapter,
)
from app.services.reference_media_service import ReferenceImage, ReferenceMediaService

# Minimal valid 1x1 PNG header + body
_VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
_VALID_PNG_DATA_URL = "data:image/png;base64," + base64.b64encode(_VALID_PNG_BYTES).decode("ascii")


def _make_ref(label: str, role: str = "character") -> ReferenceImage:
    return ReferenceImage(
        asset_id=f"asset-{label}",
        label=label,
        role=role,
        mime_type="image/png",
        data=_VALID_PNG_BYTES,
        storage_provider="minio",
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


# ----------------------------------------------------------------------
# 1. PROVIDER ADAPTER MULTI-IMAGE CAPABILITIES & WARNINGS
# ----------------------------------------------------------------------
def test_gemini_adapter_preserves_multiple_character_refs_and_labels():
    adapter = GeminiReferenceAdapter()
    refs = [_make_ref(f"Char {i}") for i in range(1, 6)]
    payload = adapter.prepare_reference_payload(refs, include_labels=True)

    assert payload["provider"] == "gemini"
    assert payload["count"] == 5
    assert payload["truncated_count"] == 0
    assert payload["warning"] is None
    assert payload["included_labels"] == [f"Char {i}" for i in range(1, 6)]
    # Each reference produces a label string + a Part object
    assert len(payload["parts"]) == 10
    assert "[Reference Image — Char 1 (Character)]" in payload["parts"]


def test_minimax_adapter_warns_and_raises_in_strict_mode_for_multi_images():
    adapter = MiniMaxReferenceAdapter()
    refs = [_make_ref("Aria"), _make_ref("Kai")]

    payload = adapter.prepare_reference_payload(refs)
    assert payload["count"] == 1
    assert payload["truncated_count"] == 1
    assert payload["dropped_labels"] == ["Kai"]
    assert payload["warning"] is not None
    assert "only 1 reference image" in payload["warning"]

    with pytest.raises(ValueError, match="only 1 reference image"):
        adapter.prepare_reference_payload(refs, strict=True)


def test_zimage_adapter_warns_when_exceeding_max_images():
    adapter = ZImageReferenceAdapter()
    refs = [_make_ref(f"Char {i}") for i in range(1, 6)]

    payload = adapter.prepare_reference_payload(refs)
    assert payload["count"] == 4
    assert payload["truncated_count"] == 1
    assert payload["dropped_labels"] == ["Char 5"]
    assert payload["warning"] is not None


# ----------------------------------------------------------------------
# 2. REFERENCE MEDIA SERVICE (CHARACTER REF + SPRITE SHEET + PROJECT REFS)
# ----------------------------------------------------------------------
def test_reference_media_service_loads_character_ref_and_sprite_sheet():
    fake_repo = MagicMock()
    fake_storage = MagicMock()

    fake_repo.get_project.return_value = {"project_id": "proj-1", "user_id": "user-1"}
    fake_repo.get_story_with_chapters.return_value = {"story_id": "story-1"}
    fake_repo.get_characters.return_value = [
        {
            "character_id": "char-1",
            "character_name": "Aria",
            "approval_status": "APPROVED",
            "reference_asset_id": "asset-ref-1",
            "sprite_sheet_asset_id": "asset-sprite-1",
        }
    ]
    fake_repo.get_media_asset.side_effect = lambda aid, uid, resolve_presigned=False: {
        "asset_id": aid,
        "project_id": "proj-1",
        "mime_type": "image/png",
        "object_key": f"users/user-1/projects/proj-1/references/characters/{aid}.png",
        "storage_provider": "minio",
    }
    fake_storage.download_bytes.return_value = _VALID_PNG_BYTES

    svc = ReferenceMediaService(repo=fake_repo, storage=fake_storage)
    refs = svc.get_character_references(project_id="proj-1", user_id="user-1", approved_only=True)

    assert len(refs) == 2
    assert refs[0].role == "character"
    assert refs[0].label == "Aria"
    assert refs[1].role == "character_sprite_sheet"
    assert "Aria - Sprite Sheet" in refs[1].label


def test_reference_media_service_loads_project_character_references():
    fake_repo = MagicMock()
    fake_storage = MagicMock()

    fake_repo.get_project.return_value = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "character_references": [
            {"id": "r1", "character_name": "Aria", "asset_id": "a1"},
            {"id": "r2", "character_name": "Kai", "asset_id": "a2"},
        ],
    }
    fake_repo.get_media_asset.side_effect = lambda aid, uid, resolve_presigned=False: {
        "asset_id": aid,
        "project_id": "proj-1",
        "mime_type": "image/png",
        "object_key": f"users/user-1/projects/proj-1/references/characters/{aid}.png",
        "storage_provider": "minio",
    }
    fake_storage.download_bytes.return_value = _VALID_PNG_BYTES

    svc = ReferenceMediaService(repo=fake_repo, storage=fake_storage)
    refs = svc.get_project_character_references(project_id="proj-1", user_id="user-1")

    assert [r.label for r in refs] == ["Aria", "Kai"]
    assert all(r.role == "character" for r in refs)


# ----------------------------------------------------------------------
# 3. API VALIDATION: MAX 5 IMAGES, ADD, UPDATE, DELETE, STORY GATE
# ----------------------------------------------------------------------
def test_create_project_rejects_more_than_5_character_images(client):
    payload = {
        "project_name": "Too Many Chars",
        "generation_mode": "Image to Video",
        "visual_style": "Cinematic Style",
        "target_duration_minutes": 10,
        "character_images": [
            {"character_name": f"Char {i}", "image_data_url": _VALID_PNG_DATA_URL}
            for i in range(1, 7)
        ],
    }
    resp = client.post("/api/projects", json=payload)
    assert resp.status_code == 422
    assert "maximum of 5" in resp.json()["detail"].lower()


def test_add_character_reference_enforces_max_5(client):
    full_project = {
        "project_id": "proj-1",
        "user_id": "user-1",
        "character_references": [
            {"id": f"r{i}", "character_name": f"Char {i}", "asset_id": f"a{i}", "image_url": f"u{i}", "order": i}
            for i in range(5)
        ],
    }
    with patch.object(projects_router.db_repo, "get_project", return_value=full_project):
        resp = client.post(
            "/api/projects/proj-1/character-references",
            json={"character_name": "Char 6", "image_data_url": _VALID_PNG_DATA_URL},
        )
    assert resp.status_code == 422
    assert "maximum limit of 5" in resp.json()["detail"].lower()


def test_add_update_delete_project_character_reference(client):
    state = {
        "project": {
            "project_id": "proj-1",
            "user_id": "user-1",
            "character_references": [],
            "source_image_asset_id": None,
            "thumbnail_url": None,
        }
    }

    def fake_get_project(pid, uid):
        return state["project"] if pid == "proj-1" and uid == "user-1" else None

    def fake_update_project(pid, uid, updates):
        state["project"] = {**state["project"], **updates}
        return state["project"]

    def fake_store_media(**kwargs):
        return {
            "asset_id": "asset-new-1",
            "file_url": "https://minio.local/presigned/char1.png",
        }

    with (
        patch.object(projects_router.db_repo, "get_project", side_effect=fake_get_project),
        patch.object(projects_router.db_repo, "update_project", side_effect=fake_update_project),
        patch.object(projects_router, "store_project_media", side_effect=fake_store_media),
        patch.object(projects_router, "delete_project_media", return_value={"deleted": True}),
    ):
        # Add
        add_resp = client.post(
            "/api/projects/proj-1/character-references",
            json={"character_name": "Aria", "image_data_url": _VALID_PNG_DATA_URL},
        )
        assert add_resp.status_code == 201
        created = add_resp.json()["character_reference"]
        assert created["character_name"] == "Aria"
        assert add_resp.json()["count"] == 1

        # Rename
        upd_resp = client.put(
            f"/api/projects/proj-1/character-references/{created['id']}",
            json={"character_name": "Aria Vance"},
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json()["character_reference"]["character_name"] == "Aria Vance"

        # Delete
        del_resp = client.delete(f"/api/projects/proj-1/character-references/{created['id']}")
        assert del_resp.status_code == 200
        assert del_resp.json()["count"] == 0


def test_story_generation_requires_at_least_1_image_for_image_to_video(client):
    empty_i2v_project = {
        "project_id": "proj-i2v",
        "user_id": "user-1",
        "generation_mode": "Image to Video",
        "character_references": [],
        "source_image_asset_id": None,
        "thumbnail_url": None,
    }
    with patch.object(projects_router.db_repo, "get_project", return_value=empty_i2v_project):
        resp = client.post("/api/projects/proj-i2v/story/generate")
    assert resp.status_code == 422
    assert "at least 1 character reference image" in resp.json()["detail"].lower()


def test_invalid_mime_type_data_url_rejected(client):
    payload = {
        "project_name": "Bad Format",
        "generation_mode": "Image to Video",
        "visual_style": "Cinematic Style",
        "target_duration_minutes": 10,
        "character_images": [
            {"character_name": "Aria", "image_data_url": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="}
        ],
    }
    fake_proj = {"project_id": "proj-bad", "user_id": "user-1"}
    with patch.object(projects_router.db_repo, "create_project", return_value=fake_proj):
        resp = client.post("/api/projects", json=payload)
    assert resp.status_code == 415
    assert "unsupported image format" in resp.json()["detail"].lower()


def test_update_character_saves_sprite_sheet_separately(client):
    fake_proj = {"project_id": "proj-1", "user_id": "user-1"}
    fake_story = {"story_id": "story-1"}

    def fake_store_media(**kwargs):
        return {
            "asset_id": "sprite-asset-1",
            "file_url": "https://minio.local/presigned/sprite1.png",
        }

    captured = {}

    def fake_update_char(char_id, story_id, updates):
        captured["char_id"] = char_id
        captured["story_id"] = story_id
        captured["updates"] = updates
        return {"character_id": char_id, **updates}

    with (
        patch.object(projects_router.db_repo, "get_project", return_value=fake_proj),
        patch.object(projects_router.db_repo, "get_story_with_chapters", return_value=fake_story),
        patch.object(projects_router, "store_project_media", side_effect=fake_store_media),
        patch.object(projects_router.db_repo, "update_character", side_effect=fake_update_char),
    ):
        resp = client.put(
            "/api/projects/proj-1/characters/char-1",
            json={"sprite_sheet_image_data_url": _VALID_PNG_DATA_URL},
        )

    assert resp.status_code == 200
    assert captured["updates"]["sprite_sheet_asset_id"] == "sprite-asset-1"
    assert captured["updates"]["sprite_sheet_image_url"] == "https://minio.local/presigned/sprite1.png"
    assert "reference_asset_id" not in captured["updates"]
