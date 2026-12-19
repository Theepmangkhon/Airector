from unittest.mock import MagicMock

import pytest

from app.services.ai_guard import AIUsageTracker, DRY_RUN_PNG_BYTES
from app.services.fal_service import (
    DRY_RUN_MP4_BYTES,
    FalAIService,
    FalConfigurationError,
    FalQueueError,
    map_aspect_ratio_to_image_size,
)


def test_map_aspect_ratio_to_fal_image_size():
    assert map_aspect_ratio_to_image_size("16:9") == "landscape_16_9"
    assert map_aspect_ratio_to_image_size("9:16") == "portrait_16_9"
    assert map_aspect_ratio_to_image_size("1:1") == "square_hd"


def test_missing_fal_key_raises_configuration_error(monkeypatch):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.setenv("AI_DRY_RUN", "false")
    svc = FalAIService()
    with pytest.raises(FalConfigurationError, match="FAL_KEY is missing"):
        svc._generate_image_sync(prompt="A neon alley")


def test_fal_dry_run_skips_http_and_returns_valid_assets(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "true")
    tracker = AIUsageTracker(log_path=tmp_path / "fal_dry.jsonl")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", tracker)

    svc = FalAIService()
    svc._http_json = MagicMock(side_effect=AssertionError("HTTP must not be called in DRY_RUN!"))

    img_bytes, img_mime, img_model = svc._generate_image_sync(
        prompt="3D Cartoon fox courier",
        aspect_ratio="16:9",
        user_id="u1",
        project_id="p1",
        job_id="j1",
    )
    assert img_bytes == DRY_RUN_PNG_BYTES
    assert img_mime == "image/png"
    assert "dry-run" in img_model

    vid_bytes, vid_mime, vid_model = svc._generate_video_sync(
        prompt="Slow push in",
        image_url="data:image/png;base64,AAAA",
        duration=5,
        resolution="768P",
        user_id="u1",
        project_id="p1",
        job_id="j2",
    )
    assert vid_bytes == DRY_RUN_MP4_BYTES
    assert vid_mime == "video/mp4"
    assert "dry-run" in vid_model
    assert tracker.get_daily_spend_usd() == 0.0


def test_fal_image_queue_lifecycle_and_payload_schema(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("FAL_KEY", "test-fal-key-offline")
    tracker = AIUsageTracker(log_path=tmp_path / "fal_live_mock.jsonl")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", tracker)

    svc = FalAIService()
    svc.poll_interval_seconds = 0.0
    calls = []

    def fake_http(url, method="GET", payload=None, timeout=30.0):
        calls.append((method, url, payload))
        if method == "POST":
            return {
                "request_id": "req-123",
                "status_url": "https://queue.fal.run/fal-ai/z-image/turbo/requests/req-123/status",
                "response_url": "https://queue.fal.run/fal-ai/z-image/turbo/requests/req-123",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {
            "images": [
                {
                    "url": "https://fal.media/out/test.png",
                    "content_type": "image/png",
                    "width": 1280,
                    "height": 720,
                }
            ]
        }

    svc._http_json = fake_http
    svc._download_bytes = MagicMock(return_value=(DRY_RUN_PNG_BYTES, "image/png"))

    data, mime, model_label = svc._generate_image_sync(
        prompt="Niji style detective in rain",
        aspect_ratio="16:9",
        user_id="u1",
        project_id="p1",
        job_id="j1",
    )
    assert data == DRY_RUN_PNG_BYTES
    assert mime == "image/png"
    assert "z-image/turbo" in model_label
    assert calls[0][0] == "POST"
    assert calls[0][2]["image_size"] == "landscape_16_9"
    assert calls[0][2]["num_inference_steps"] == 8

    summary = tracker.get_summary(user_id="u1")
    assert summary["user_request_count"] == 1
    assert summary["recent_calls"][0]["metadata"]["provider"] == "fal.ai"
    assert summary["recent_calls"][0]["metadata"]["request_id"] == "req-123"


def test_fal_i2i_uses_image_url_and_loras_when_provided(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("FAL_KEY", "test-fal-key-offline")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", AIUsageTracker(log_path=tmp_path / "i2i.jsonl"))

    svc = FalAIService()
    svc.poll_interval_seconds = 0.0
    submitted = {}

    def fake_http(url, method="GET", payload=None, timeout=30.0):
        if method == "POST":
            submitted["url"] = url
            submitted["payload"] = payload
            return {
                "request_id": "req-i2i",
                "status_url": f"{url}/requests/req-i2i/status",
                "response_url": f"{url}/requests/req-i2i",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"images": [{"url": "https://fal.media/out/i2i.png", "content_type": "image/png"}]}

    svc._http_json = fake_http
    svc._download_bytes = MagicMock(return_value=(DRY_RUN_PNG_BYTES, "image/png"))

    svc._generate_image_sync(
        prompt="Character sprite sheet",
        reference_image_url="data:image/png;base64,AAAA",
        loras=[{"path": "https://example.com/style.safetensors", "scale": 0.8}],
        strength=0.55,
    )
    assert "image-to-image/lora" in submitted["url"]
    assert submitted["payload"]["image_url"] == "data:image/png;base64,AAAA"
    assert submitted["payload"]["strength"] == 0.55
    assert len(submitted["payload"]["loras"]) == 1


def test_fal_video_routes_i2v_and_t2v(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("FAL_KEY", "test-fal-key-offline")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", AIUsageTracker(log_path=tmp_path / "vid.jsonl"))

    svc = FalAIService()
    svc.poll_interval_seconds = 0.0
    submitted = []

    def fake_http(url, method="GET", payload=None, timeout=30.0):
        if method == "POST":
            submitted.append((url, payload))
            return {
                "request_id": "req-v",
                "status_url": f"{url}/requests/req-v/status",
                "response_url": f"{url}/requests/req-v",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"video": {"url": "https://fal.media/out/clip.mp4", "content_type": "video/mp4"}}

    svc._http_json = fake_http
    svc._download_bytes = MagicMock(return_value=(DRY_RUN_MP4_BYTES, "video/mp4"))

    # I2V
    svc._generate_video_sync(prompt="Zoom in", image_url="data:image/png;base64,AAAA", duration=5, resolution="768P")
    # T2V
    svc._generate_video_sync(prompt="Wide aerial city", aspect_ratio="16:9", duration=5, resolution="768P")

    assert "image-to-video" in submitted[0][0]
    assert submitted[0][1]["image_url"] == "data:image/png;base64,AAAA"
    assert "text-to-video" in submitted[1][0]
    assert submitted[1][1]["aspect_ratio"] == "16:9"


def test_fal_queue_failure_raises_fal_queue_error(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("FAL_KEY", "test-fal-key-offline")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", AIUsageTracker(log_path=tmp_path / "err.jsonl"))

    svc = FalAIService()
    svc.poll_interval_seconds = 0.0

    def fake_http(url, method="GET", payload=None, timeout=30.0):
        if method == "POST":
            return {
                "request_id": "req-bad",
                "status_url": f"{url}/requests/req-bad/status",
                "response_url": f"{url}/requests/req-bad",
            }
        return {"status": "FAILED", "error": "Out of memory"}

    svc._http_json = fake_http
    with pytest.raises(FalQueueError, match="Out of memory"):
        svc._generate_image_sync(prompt="Test fail")


def test_fal_kontext_reference_view_schema_and_live_metadata_logging(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("FAL_KEY", "test-fal-key-offline")
    tracker = AIUsageTracker(log_path=tmp_path / "kontext.jsonl")
    monkeypatch.setattr("app.services.fal_service.ai_usage_tracker", tracker)

    svc = FalAIService()
    svc.poll_interval_seconds = 0.0
    submitted = {}

    def fake_http(url, method="GET", payload=None, timeout=30.0):
        if method == "POST":
            submitted["url"] = url
            submitted["payload"] = payload
            return {
                "request_id": "req-ctx-1",
                "status_url": f"{url}/requests/req-ctx-1/status",
                "response_url": f"{url}/requests/req-ctx-1",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"images": [{"url": "https://fal.media/out/side.png", "content_type": "image/png"}]}

    svc._http_json = fake_http
    svc._download_bytes = MagicMock(return_value=(DRY_RUN_PNG_BYTES, "image/png"))

    data, mime, model_label = svc._generate_reference_view_sync(
        prompt="SIDE VIEW: strict 90-degree profile facing left",
        image_url="data:image/png;base64,AAAA",
        view_key="side",
        user_id="u1",
        project_id="p1",
        job_id="j1",
    )
    assert data == DRY_RUN_PNG_BYTES
    assert mime == "image/png"
    assert submitted["url"] == "https://queue.fal.run/fal-ai/flux-pro/kontext"
    assert set(submitted["payload"].keys()) == {"prompt", "image_url"}
    assert "strength" not in submitted["payload"]
    assert "flux-pro/kontext" in model_label

    summary = tracker.get_summary(user_id="u1")
    meta = summary["recent_calls"][0]["metadata"]
    assert meta["request_id"] == "req-ctx-1"
    assert meta["view_key"] == "side"
    assert "strict 90-degree profile" in meta["prompt"]
    assert summary["user_spend_usd"] == pytest.approx(0.04, abs=1e-6)
