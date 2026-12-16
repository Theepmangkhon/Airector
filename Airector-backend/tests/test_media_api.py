from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.auth import get_current_user
from app.services.storage_service import StorageConnectionError


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr("app.main.db_repo.recover_stale_jobs_on_startup", lambda: 0)
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _auth_as(user_id: str, email: str = "user@example.com"):
    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": user_id,
        "email": email,
    }


def test_storage_health_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        "app.routers.media.storage_service.health_check",
        lambda: {"status": "healthy", "provider": "minio", "bucket": "airector-media", "bucket_exists": True},
    )
    resp = client.get("/api/storage/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


def test_unauthenticated_access_rejected(client):
    resp = client.get("/api/projects/proj-1/media")
    assert resp.status_code == 401

    resp = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("test.png", b"pngdata", "image/png")},
    )
    assert resp.status_code == 401


_VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-bytes"


def test_authenticated_upload_and_ownership_validation(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_project",
        lambda pid, uid: {"project_id": pid, "user_id": uid} if uid == "user-a" and pid == "proj-1" else None,
    )
    monkeypatch.setattr(
        "app.routers.media.store_project_media",
        lambda **kwargs: {
            "asset_id": "asset-1",
            "project_id": kwargs["project_id"],
            "asset_name": kwargs["original_filename"],
            "mime_type": kwargs["mime_type"],
            "storage_provider": "minio",
            "file_size_bytes": len(kwargs["data"]),
            "file_url": "http://localhost:9000/airector-media/presigned",
        },
    )

    resp = client.post(
        "/api/projects/proj-1/media/upload",
        data={"category": "images", "aspect_ratio": "16:9"},
        files={"file": ("scene.png", _VALID_PNG, "image/png")},
    )
    assert resp.status_code == 201
    body = resp.json()["asset"]
    assert body["asset_id"] == "asset-1"
    assert body["storage_provider"] == "minio"

    # Cross-user project upload rejected with 404
    _auth_as("user-b")
    resp_forbidden = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("scene.png", _VALID_PNG, "image/png")},
    )
    assert resp_forbidden.status_code == 404


def test_invalid_file_rejection(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_project",
        lambda pid, uid: {"project_id": pid, "user_id": uid},
    )

    # Empty file
    r_empty = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert r_empty.status_code == 400

    # Unsupported MIME type
    r_mime = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("malware.exe", b"MZ", "application/x-msdownload")},
    )
    assert r_mime.status_code == 415

    # Mismatched extension
    r_ext = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("fake.exe", _VALID_PNG, "image/png")},
    )
    assert r_ext.status_code == 415

    # Spoofed/malformed PNG header
    r_spoof = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("spoof.png", b"<script>alert(1)</script>", "image/png")},
    )
    assert r_spoof.status_code == 415

    # Invalid category
    r_cat = client.post(
        "/api/projects/proj-1/media/upload",
        data={"category": "../secrets"},
        files={"file": ("ok.png", _VALID_PNG, "image/png")},
    )
    assert r_cat.status_code == 400


def test_media_listing_filtering_and_pagination(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_project",
        lambda pid, uid: {"project_id": pid, "user_id": uid},
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.list_project_assets",
        lambda **kwargs: [{"asset_id": "a1", "media_type": kwargs.get("media_type") or "image"}],
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.count_project_assets",
        lambda **kwargs: 7,
    )

    resp = client.get("/api/projects/proj-1/media?media_type=image&limit=10&offset=0")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 7
    assert data["limit"] == 10
    assert len(data["assets"]) == 1


def test_cross_user_asset_access_rejected(client, monkeypatch):
    _auth_as("user-b")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_media_asset",
        lambda asset_id, user_id, resolve_presigned=True: None,
    )

    assert client.get("/api/media/asset-a").status_code == 404
    assert client.get("/api/media/asset-a/download-url").status_code == 404


def test_presigned_url_and_legacy_local_storage_compatibility(client, monkeypatch):
    _auth_as("user-a")

    # MinIO asset
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_media_asset",
        lambda aid, uid, resolve_presigned=False: {
            "asset_id": aid,
            "asset_name": "hero.png",
            "storage_provider": "minio",
            "object_key": "users/user-a/projects/p1/images/v1_hero.png",
        },
    )
    monkeypatch.setattr(
        "app.routers.media.storage_service.generate_presigned_get_url",
        lambda key, expires_seconds=None, response_content_disposition=None: (
            f"http://localhost:9000/airector-media/{key}?X-Amz-Expires={expires_seconds or 3600}"
        ),
    )

    r_minio = client.get("/api/media/asset-minio/download-url?expires_in=600&download=true")
    assert r_minio.status_code == 200
    assert r_minio.json()["storage_provider"] == "minio"
    assert "X-Amz-Expires=600" in r_minio.json()["download_url"]

    # Legacy local_storage asset
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_media_asset",
        lambda aid, uid, resolve_presigned=False: {
            "asset_id": aid,
            "asset_name": "legacy.png",
            "storage_provider": "local_storage",
            "object_key": "media/p1/legacy.png",
            "public_url": "/storage/media/p1/legacy.png",
        },
    )
    r_local = client.get("/api/media/asset-local/download-url")
    assert r_local.status_code == 200
    assert r_local.json()["storage_provider"] == "local_storage"
    assert r_local.json()["download_url"] == "/storage/media/p1/legacy.png"


def test_replace_and_delete_media(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.replace_project_media",
        lambda **kwargs: {"asset_id": kwargs["asset_id"], "version": 2, "asset_name": kwargs["original_filename"]},
    )
    r_rep = client.put(
        "/api/media/asset-1/replace",
        files={"file": ("v2.png", _VALID_PNG, "image/png")},
    )
    assert r_rep.status_code == 200
    assert r_rep.json()["asset"]["version"] == 2

    monkeypatch.setattr(
        "app.routers.media.delete_project_media",
        lambda **kwargs: {"asset_id": kwargs["asset_id"]},
    )
    r_del = client.delete("/api/media/asset-1")
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True


def test_minio_connection_failure_returns_503(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_project",
        lambda pid, uid: {"project_id": pid, "user_id": uid},
    )

    def _boom(**kwargs):
        raise StorageConnectionError("Connection refused")

    monkeypatch.setattr("app.routers.media.store_project_media", _boom)

    resp = client.post(
        "/api/projects/proj-1/media/upload",
        files={"file": ("scene.png", _VALID_PNG, "image/png")},
    )
    assert resp.status_code == 503


def test_character_and_scene_reference_endpoints(client, monkeypatch):
    _auth_as("user-a")
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_project",
        lambda pid, uid: {"project_id": pid, "user_id": uid},
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_story_with_chapters",
        lambda pid: {"story_id": "story-1"},
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_characters",
        lambda sid: [
            {
                "character_id": "c1",
                "character_name": "Kai",
                "role": "LEAD",
                "approval_status": "APPROVED",
                "reference_asset_id": "a-char",
                "reference_image_url": None,
            }
        ],
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.list_project_assets",
        lambda **kwargs: (
            [{"asset_id": "a-char", "file_url": "http://localhost:9000/presigned-char"}]
            if kwargs.get("category") == "references/characters"
            else [{"asset_id": "a-scene", "file_url": "http://localhost:9000/presigned-scene"}]
        ),
    )
    monkeypatch.setattr(
        "app.routers.media.db_repo.get_scenes_with_dialogues",
        lambda pid: [{"scene_id": "s1", "scene_number": 1, "title": "Opening", "image_asset_id": "a-scene", "image_url": None, "generation_status": "COMPLETED"}],
    )

    r_chars = client.get("/api/projects/proj-1/references/characters")
    assert r_chars.status_code == 200
    assert r_chars.json()["characters"][0]["reference_image_url"] == "http://localhost:9000/presigned-char"

    r_scenes = client.get("/api/projects/proj-1/references/scenes")
    assert r_scenes.status_code == 200
    assert len(r_scenes.json()["assets"]) == 1
