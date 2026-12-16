from unittest.mock import MagicMock

import pytest

from app.services.db_repository import DatabaseRepository
from app.services.media_storage_manager import (
    MediaOwnershipError,
    delete_project_media,
    replace_project_media,
    store_project_media,
)
from app.services.storage_paths import (
    ALLOWED_CATEGORIES,
    build_object_key,
    resolve_category,
    sanitize_filename,
)


def test_build_object_key_all_categories():
    for cat in ALLOWED_CATEGORIES:
        key = build_object_key(
            user_id="user-123",
            project_id="proj-456",
            category=cat,
            original_filename="my scene!.png",
            version=2,
        )
        assert key.startswith(f"users/user-123/projects/proj-456/{cat}/v2_")
        assert key.endswith("_my_scene.png")


def test_build_object_key_unique_collisions_prevented():
    k1 = build_object_key("u1", "p1", category="images", original_filename="frame.png")
    k2 = build_object_key("u1", "p1", category="images", original_filename="frame.png")
    assert k1 != k2


def test_build_object_key_rejects_traversal_and_bad_ids():
    with pytest.raises(ValueError):
        build_object_key("../admin", "p1", category="images", original_filename="a.png")
    with pytest.raises(ValueError):
        build_object_key("u1", "p1/../../x", category="images", original_filename="a.png")

    stem, ext = sanitize_filename("../../secret/avatar.png")
    assert stem == "avatar"
    assert ext == ".png"


def test_resolve_category_mappings():
    assert resolve_category(asset_type="CHARACTER_REF") == "references/characters"
    assert resolve_category(asset_type="SCENE_REF") == "references/scenes"
    assert resolve_category(asset_type="SCENE_IMAGE") == "images"
    assert resolve_category(asset_type="FINAL_VIDEO") == "videos"
    assert resolve_category(asset_type="AUDIO") == "audio"
    assert resolve_category(asset_type="SUBTITLE") == "exports"


def test_hydrate_media_asset_preserves_local_storage_and_resolves_minio(monkeypatch):
    monkeypatch.setattr(
        "app.services.db_repository.storage_service.generate_presigned_get_url",
        lambda key: f"http://localhost:9000/airector-media/{key}?X-Amz-Signature=ok",
    )

    local_row = {
        "asset_id": "a1",
        "storage_provider": "local_storage",
        "object_key": "media/p1/old.png",
        "public_url": "/storage/media/p1/old.png",
        "metadata_json": {"aspect_ratio": "16:9"},
    }
    hydrated_local = DatabaseRepository._hydrate_media_asset(local_row)
    assert hydrated_local["storage_provider"] == "local_storage"
    assert hydrated_local["file_url"] == "/storage/media/p1/old.png"

    minio_row = {
        "asset_id": "a2",
        "storage_provider": "minio",
        "object_key": "users/u1/projects/p1/images/v1_abc_scene.png",
        "public_url": None,
        "metadata_json": {"original_filename": "scene.png"},
    }
    hydrated_minio = DatabaseRepository._hydrate_media_asset(minio_row)
    assert hydrated_minio["storage_provider"] == "minio"
    assert "X-Amz-Signature=ok" in hydrated_minio["file_url"]


def test_store_project_media_enforces_ownership_and_cleans_up_orphans():
    repo = MagicMock()
    storage = MagicMock()

    # Cross-user / non-owned project denied before touching MinIO
    repo.get_project.return_value = None
    with pytest.raises(MediaOwnershipError):
        store_project_media(
            user_id="user-b",
            project_id="proj-a",
            data=b"abc",
            original_filename="test.png",
            mime_type="image/png",
            repo=repo,
            storage=storage,
        )
    storage.upload_bytes.assert_not_called()

    # DB failure after MinIO upload triggers orphan cleanup
    repo.get_project.return_value = {"project_id": "proj-a", "user_id": "user-a"}
    storage.upload_bytes.return_value = {
        "bucket_name": "airector-media",
        "object_key": "users/user-a/projects/proj-a/images/v1_123_test.png",
        "size_bytes": 3,
        "checksum": "deadbeef",
        "etag": "etag1",
    }
    repo.create_media_asset.side_effect = RuntimeError("DB insert failed")

    with pytest.raises(RuntimeError):
        store_project_media(
            user_id="user-a",
            project_id="proj-a",
            data=b"abc",
            original_filename="test.png",
            mime_type="image/png",
            repo=repo,
            storage=storage,
        )
    storage.delete_object.assert_called_once_with(
        "users/user-a/projects/proj-a/images/v1_123_test.png"
    )


def test_delete_project_media_confirms_db_before_minio_delete():
    repo = MagicMock()
    storage = MagicMock()

    # User B cannot delete User A's asset
    repo.delete_media_asset.return_value = None
    res = delete_project_media(asset_id="asset-1", user_id="user-b", repo=repo, storage=storage)
    assert res is None
    storage.delete_object.assert_not_called()

    # User A deletes asset -> DB deleted first, then MinIO object deleted
    repo.delete_media_asset.return_value = {
        "asset_id": "asset-1",
        "storage_provider": "minio",
        "object_key": "users/user-a/projects/proj-a/images/v1_123_test.png",
    }
    res = delete_project_media(asset_id="asset-1", user_id="user-a", repo=repo, storage=storage)
    assert res["asset_id"] == "asset-1"
    storage.delete_object.assert_called_once_with(
        "users/user-a/projects/proj-a/images/v1_123_test.png"
    )


def test_replace_project_media_versions_and_deletes_old_object():
    repo = MagicMock()
    storage = MagicMock()

    repo.get_media_asset.return_value = {
        "asset_id": "asset-1",
        "project_id": "proj-1",
        "version": 1,
        "storage_provider": "minio",
        "object_key": "users/u1/projects/proj-1/images/v1_old.png",
        "metadata": {"category": "images"},
    }
    storage.upload_bytes.return_value = {
        "bucket_name": "airector-media",
        "object_key": "users/u1/projects/proj-1/images/v2_new.png",
        "size_bytes": 5,
        "checksum": "abc123",
        "etag": "etag2",
    }
    repo.update_media_asset.return_value = {
        "asset_id": "asset-1",
        "version": 2,
        "object_key": "users/u1/projects/proj-1/images/v2_new.png",
    }

    updated = replace_project_media(
        asset_id="asset-1",
        user_id="u1",
        data=b"12345",
        original_filename="updated.png",
        mime_type="image/png",
        repo=repo,
        storage=storage,
    )

    assert updated["version"] == 2
    storage.delete_object.assert_called_once_with("users/u1/projects/proj-1/images/v1_old.png")
