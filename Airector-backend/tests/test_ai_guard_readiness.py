import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.ai_guard import (
    AIUsageTracker,
    DailySpendingLimitExceededError,
    MaxRetriesExceededError,
    estimate_image_cost_usd,
    estimate_text_cost_usd,
    is_dry_run,
    is_prompt_refiner_enabled,
)
from app.services.auth import get_current_user
from app.services.gemini_service import gemini_service


def _fake_user():
    return {"user_id": "user-1", "email": "director@example.com"}


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = _fake_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_usage_tracker_logs_and_enforces_daily_limit(tmp_path, monkeypatch):
    log_file = tmp_path / "usage.jsonl"
    tracker = AIUsageTracker(log_path=log_file)
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("AI_DAILY_COST_LIMIT_USD", "0.10")

    tracker.log_call(
        operation="image_generation",
        model="gemini-3.1-flash-image",
        estimated_cost_usd=0.06,
        user_id="u1",
        project_id="p1",
        job_id="j1",
    )
    tracker.log_call(
        operation="image_generation",
        model="gemini-3.1-flash-image",
        estimated_cost_usd=0.04,
        user_id="u1",
        project_id="p2",
        job_id="j2",
    )
    # Dry-run entries must NOT count toward spend
    tracker.log_call(
        operation="image_generation",
        model="gemini-3.1-flash-image",
        estimated_cost_usd=9.99,
        user_id="u1",
        project_id="p3",
        dry_run=True,
    )

    assert tracker.get_daily_spend_usd() == pytest.approx(0.10, abs=1e-6)
    with pytest.raises(DailySpendingLimitExceededError):
        tracker.check_daily_limit()

    summary = tracker.get_summary(user_id="u1")
    assert summary["limit_reached"] is True
    assert summary["user_spend_usd"] == pytest.approx(0.10, abs=1e-6)
    assert summary["spend_by_project"]["p1"] == pytest.approx(0.06, abs=1e-6)
    assert summary["spend_by_project"]["p2"] == pytest.approx(0.04, abs=1e-6)


def test_retry_limit_blocks_excess_retries(tmp_path, monkeypatch):
    tracker = AIUsageTracker(log_path=tmp_path / "usage.jsonl")
    monkeypatch.setenv("AI_MAX_RETRIES", "2")

    tracker.check_retry_limit(1)
    tracker.check_retry_limit(2)
    with pytest.raises(MaxRetriesExceededError):
        tracker.check_retry_limit(3)


def test_dry_run_skips_external_gemini_calls(monkeypatch, tmp_path):
    monkeypatch.setenv("AI_DRY_RUN", "true")
    monkeypatch.setattr(
        "app.services.gemini_service.ai_usage_tracker",
        AIUsageTracker(log_path=tmp_path / "dry.jsonl"),
    )

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Paid Gemini API must NOT be called in DRY_RUN mode!")

    monkeypatch.setattr(gemini_service.client.models, "generate_content", fail_if_called)

    assert is_dry_run() is True
    story = gemini_service._generate_story_sync(
        {
            "keywords": ["mystery"],
            "main_character": {"name": "Aria", "role": "Detective"},
            "prompt": "A detective solves a neon mystery.",
            "negative_prompt": "",
        }
    )
    assert "[DRY RUN]" in story.story_title

    prompt, mood, _comp = gemini_service.prepare_act_prompt(
        {"project_id": "p1", "act_number": 1, "act_title": "Test", "story_summary": "Hello"}
    )
    assert "STYLE PROMPT" in prompt
    assert mood

    img_bytes, mime, model_used = gemini_service._generate_act_illustration_sync(
        {"project_id": "p1"}, prompt
    )
    assert img_bytes.startswith(b"\x89PNG")
    assert mime == "image/png"
    assert "dry-run" in model_used


def test_disable_prompt_refiner_skips_extra_text_call(monkeypatch):
    monkeypatch.setenv("AI_DRY_RUN", "false")
    monkeypatch.setenv("AI_ENABLE_PROMPT_REFINER", "false")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Prompt refiner LLM call must NOT run when disabled!")

    monkeypatch.setattr(gemini_service.client.models, "generate_content", fail_if_called)

    assert is_prompt_refiner_enabled() is False
    prompt, _mood, _comp = gemini_service.prepare_act_prompt(
        {"project_id": "p1", "act_number": 1, "act_title": "Scene 1", "story_summary": "Rain"}
    )
    assert "1. STYLE PROMPT" in prompt


def test_cost_estimators_return_positive_values():
    assert estimate_text_cost_usd("gemini-3.8-flash", 4000, 2000) > 0
    assert estimate_image_cost_usd("gemini-3.1-flash-image", 1) == pytest.approx(0.04, abs=1e-6)
    assert estimate_image_cost_usd("gemini-3.1-flash-lite-image", 2) == pytest.approx(0.04, abs=1e-6)


def test_ai_usage_endpoint_returns_summary(client, monkeypatch, tmp_path):
    tracker = AIUsageTracker(log_path=tmp_path / "api_usage.jsonl")
    monkeypatch.setattr("app.routers.projects.ai_usage_tracker", tracker)
    resp = client.get("/api/ai/usage")
    assert resp.status_code == 200
    body = resp.json()
    assert "daily_cost_limit_usd" in body
    assert "global_daily_spend_usd" in body
    assert "max_retries" in body
    assert "dry_run" in body
