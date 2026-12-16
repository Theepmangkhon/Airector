from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from app.services.storage_service import (
    MinIOConfig,
    StorageConnectionError,
    StorageObjectNotFoundError,
    StorageService,
)


def _make_config(**overrides) -> MinIOConfig:
    defaults = {
        "endpoint": "localhost:9000",
        "access_key": "airector-app",
        "secret_key": "airector-secret",
        "bucket_name": "airector-media",
        "secure": False,
        "presigned_url_expiry": 3600,
    }
    defaults.update(overrides)
    return MinIOConfig(**defaults)


def _make_client_error(code: str, status_code: int = 404) -> ClientError:
    return ClientError(
        error_response={
            "Error": {"Code": code, "Message": f"Mock ClientError: {code}"},
            "ResponseMetadata": {"HTTPStatusCode": status_code},
        },
        operation_name="MockOperation",
    )


def test_health_check_unconfigured_does_not_leak_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("MINIO_ACCESS_KEY", "")
    monkeypatch.setenv("MINIO_SECRET_KEY", "")
    monkeypatch.setattr("app.services.storage_service.ENV_PATH", tmp_path / "missing.env")

    svc = StorageService()
    health = svc.health_check()

    assert health["status"] == "unconfigured"
    assert health["bucket_exists"] is False
    assert "airector-secret" not in str(health)


def test_health_check_creates_missing_private_bucket():
    mock_client = MagicMock()
    mock_client.head_bucket.side_effect = _make_client_error("404", 404)
    svc = StorageService(config=_make_config(), client=mock_client)

    health = svc.health_check()

    assert health["status"] == "healthy"
    assert health["bucket_exists"] is True
    assert health["bucket"] == "airector-media"
    mock_client.head_bucket.assert_called_once_with(Bucket="airector-media")
    mock_client.create_bucket.assert_called_once_with(Bucket="airector-media")
    mock_client.put_bucket_policy.assert_not_called()


def test_health_check_handles_connection_failure():
    mock_client = MagicMock()
    mock_client.head_bucket.side_effect = ConnectionError("Connection refused")
    svc = StorageService(config=_make_config(), client=mock_client)

    health = svc.health_check()

    assert health["status"] == "unhealthy"
    assert health["bucket_exists"] is False
    assert "StorageConnectionError" in health["error"] or "Connection" in health["error"]


def test_upload_bytes_and_metadata():
    mock_client = MagicMock()
    mock_client.put_object.return_value = {"ETag": '"etag-123"'}
    svc = StorageService(config=_make_config(), client=mock_client)

    res = svc.upload_bytes(
        "users/u1/projects/p1/images/scene.png",
        b"png-binary-data",
        content_type="image/png",
        metadata={"original_filename": "scene.png"},
    )

    assert res["storage_provider"] == "minio"
    assert res["bucket_name"] == "airector-media"
    assert res["object_key"] == "users/u1/projects/p1/images/scene.png"
    assert res["size_bytes"] == len(b"png-binary-data")
    assert res["etag"] == "etag-123"
    assert len(res["checksum"]) == 64
    mock_client.put_object.assert_called_once_with(
        Bucket="airector-media",
        Key="users/u1/projects/p1/images/scene.png",
        Body=b"png-binary-data",
        ContentType="image/png",
        Metadata={"original_filename": "scene.png"},
    )


def test_upload_rejects_path_traversal():
    mock_client = MagicMock()
    svc = StorageService(config=_make_config(), client=mock_client)

    with pytest.raises(ValueError):
        svc.upload_bytes("users/../etc/passwd", b"bad")

    with pytest.raises(ValueError):
        svc.upload_bytes("users\\u1\\test.png", b"bad")


def test_download_bytes_reads_and_closes_stream():
    mock_body = MagicMock()
    mock_body.read.return_value = b"hello-minio"
    mock_client = MagicMock()
    mock_client.get_object.return_value = {"Body": mock_body}
    svc = StorageService(config=_make_config(), client=mock_client)

    data = svc.download_bytes("users/u1/projects/p1/images/test.png")

    assert data == b"hello-minio"
    mock_body.close.assert_called_once()


def test_download_bytes_not_found():
    mock_client = MagicMock()
    mock_client.get_object.side_effect = _make_client_error("NoSuchKey", 404)
    svc = StorageService(config=_make_config(), client=mock_client)

    with pytest.raises(StorageObjectNotFoundError):
        svc.download_bytes("users/u1/projects/p1/images/missing.png")


def test_delete_object_and_missing_object():
    mock_client = MagicMock()
    svc = StorageService(config=_make_config(), client=mock_client)

    assert svc.delete_object("users/u1/projects/p1/images/old.png") is True
    mock_client.delete_object.assert_called_once_with(
        Bucket="airector-media", Key="users/u1/projects/p1/images/old.png"
    )

    mock_client.delete_object.side_effect = _make_client_error("NoSuchKey", 404)
    assert svc.delete_object("users/u1/projects/p1/images/missing.png") is False


def test_generate_presigned_get_url():
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = (
        "http://localhost:9000/airector-media/users/u1/projects/p1/images/test.png?X-Amz-Signature=abc"
    )
    svc = StorageService(config=_make_config(), client=mock_client)

    url = svc.generate_presigned_get_url("users/u1/projects/p1/images/test.png", expires_seconds=900)

    assert "X-Amz-Signature=abc" in url
    mock_client.generate_presigned_url.assert_called_once_with(
        "get_object",
        Params={"Bucket": "airector-media", "Key": "users/u1/projects/p1/images/test.png"},
        ExpiresIn=900,
    )


def test_generate_presigned_url_rejects_invalid_expiry():
    mock_client = MagicMock()
    svc = StorageService(config=_make_config(), client=mock_client)

    with pytest.raises(ValueError):
        svc.generate_presigned_get_url("users/u1/test.png", expires_seconds=0)


def test_upload_connection_error_raises_storage_connection_error():
    mock_client = MagicMock()
    mock_client.put_object.side_effect = RuntimeError("Socket closed")
    svc = StorageService(config=_make_config(), client=mock_client)

    with pytest.raises(StorageConnectionError):
        svc.upload_bytes("users/u1/test.png", b"abc")
