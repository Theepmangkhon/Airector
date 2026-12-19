import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_USAGE_LOG_PATH = BACKEND_ROOT / "storage" / "ai_usage_log.jsonl"

# Minimal valid 1x1 PNG used ONLY when AI_DRY_RUN=true
DRY_RUN_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)

# Conservative per-request / per-1M-token USD estimates for budgeting & logging.
# Override via AI_MODEL_COST_OVERRIDES_JSON if provider pricing changes.
_DEFAULT_TEXT_COST_PER_1M_INPUT_USD = 0.30
_DEFAULT_TEXT_COST_PER_1M_OUTPUT_USD = 1.20
_DEFAULT_IMAGE_COST_USD = {
    "gemini-3.1-flash-image": 0.04,
    "gemini-2.5-flash-image": 0.04,
    "gemini-3.1-flash-lite-image": 0.02,
}


class DailySpendingLimitExceededError(RuntimeError):
    """Raised when the configured daily AI spending limit has been reached."""


class MaxRetriesExceededError(RuntimeError):
    """Raised when a job has exceeded AI_MAX_RETRIES."""


class PaidTestConfirmationRequiredError(RuntimeError):
    """Raised when a paid generation call is attempted without explicit confirmation."""


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def is_dry_run() -> bool:
    return _env_bool("AI_DRY_RUN", default=False)


def is_prompt_refiner_enabled() -> bool:
    return _env_bool("AI_ENABLE_PROMPT_REFINER", default=True)


def get_max_retries() -> int:
    raw = os.getenv("AI_MAX_RETRIES", "2")
    try:
        return max(0, int(raw))
    except ValueError:
        return 2


def get_max_fallback_models() -> int:
    raw = os.getenv("AI_MAX_FALLBACK_MODELS", "2")
    try:
        return max(1, int(raw))
    except ValueError:
        return 2


def get_daily_cost_limit_usd() -> float:
    raw = os.getenv("AI_DAILY_COST_LIMIT_USD", "5.00")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 5.00


def is_paid_test_confirmed() -> bool:
    return _env_bool("AI_CONFIRM_PAID_TESTS", default=False)


def estimate_text_cost_usd(
    model: str,
    input_chars: int = 0,
    output_chars: int = 0,
) -> float:
    # Rough ~4 chars/token heuristic when exact token usage metadata is absent
    in_tokens = max(0, input_chars) / 4.0
    out_tokens = max(0, output_chars) / 4.0
    cost = (
        (in_tokens / 1_000_000.0) * _DEFAULT_TEXT_COST_PER_1M_INPUT_USD
        + (out_tokens / 1_000_000.0) * _DEFAULT_TEXT_COST_PER_1M_OUTPUT_USD
    )
    return round(cost, 6)


def estimate_image_cost_usd(model: str, image_count: int = 1) -> float:
    unit = _DEFAULT_IMAGE_COST_USD.get((model or "").strip().lower(), 0.04)
    return round(unit * max(0, int(image_count)), 6)


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class AIUsageTracker:
    """
    Thread-safe JSONL usage & cost logger tracking AI requests per:
    user_id, project_id, job_id, model, operation, status, dry_run, and estimated_cost_usd.
    """

    def __init__(self, log_path: Optional[Path] = None) -> None:
        self._lock = threading.RLock()
        self._log_path = log_path or DEFAULT_USAGE_LOG_PATH

    def _ensure_dir(self) -> None:
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    def log_call(
        self,
        *,
        operation: str,
        model: str,
        estimated_cost_usd: float,
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
        status: str = "completed",
        dry_run: bool = False,
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "date": _today_utc(),
            "user_id": user_id or "system",
            "project_id": project_id or "unknown",
            "job_id": job_id,
            "operation": operation,
            "model": model,
            "estimated_cost_usd": 0.0 if dry_run else round(float(estimated_cost_usd), 6),
            "status": status,
            "dry_run": bool(dry_run),
            "error_message": error_message,
            "metadata": metadata or {},
        }
        with self._lock:
            self._ensure_dir()
            with self._log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def _read_entries(self, date_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            if not self._log_path.exists():
                return []
            entries: List[Dict[str, Any]] = []
            for raw in self._log_path.read_text(encoding="utf-8").splitlines():
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw)
                except Exception:
                    continue
                if date_filter and rec.get("date") != date_filter:
                    continue
                entries.append(rec)
            return entries

    def get_daily_spend_usd(self, date_utc: Optional[str] = None) -> float:
        target = date_utc or _today_utc()
        entries = self._read_entries(date_filter=target)
        total = sum(
            float(e.get("estimated_cost_usd") or 0.0)
            for e in entries
            if not e.get("dry_run")
        )
        return round(total, 6)

    def check_daily_limit(self, projected_cost_usd: float = 0.0) -> None:
        if is_dry_run():
            return
        limit = get_daily_cost_limit_usd()
        spent = self.get_daily_spend_usd()
        if spent + max(0.0, projected_cost_usd) > limit or spent >= limit:
            raise DailySpendingLimitExceededError(
                f"Daily AI spending limit reached (${spent:.4f} / ${limit:.2f}). "
                "New generation jobs are paused until the next UTC day or until AI_DAILY_COST_LIMIT_USD is raised."
            )

    def check_retry_limit(self, next_retry_count: int) -> None:
        max_retries = get_max_retries()
        if next_retry_count > max_retries:
            raise MaxRetriesExceededError(
                f"Maximum retry limit reached ({max_retries}). Adjust AI_MAX_RETRIES to allow more retries."
            )

    def get_summary(self, user_id: Optional[str] = None, date_utc: Optional[str] = None) -> Dict[str, Any]:
        target = date_utc or _today_utc()
        all_today = self._read_entries(date_filter=target)
        scoped = [e for e in all_today if (not user_id or e.get("user_id") == user_id)]

        by_model: Dict[str, float] = {}
        by_project: Dict[str, float] = {}
        for e in scoped:
            if e.get("dry_run"):
                continue
            cost = float(e.get("estimated_cost_usd") or 0.0)
            m = e.get("model") or "unknown"
            p = e.get("project_id") or "unknown"
            by_model[m] = round(by_model.get(m, 0.0) + cost, 6)
            by_project[p] = round(by_project.get(p, 0.0) + cost, 6)

        global_spend = round(
            sum(float(e.get("estimated_cost_usd") or 0.0) for e in all_today if not e.get("dry_run")),
            6,
        )
        limit = get_daily_cost_limit_usd()
        return {
            "date_utc": target,
            "dry_run": is_dry_run(),
            "prompt_refiner_enabled": is_prompt_refiner_enabled(),
            "max_retries": get_max_retries(),
            "max_fallback_models": get_max_fallback_models(),
            "daily_cost_limit_usd": limit,
            "global_daily_spend_usd": global_spend,
            "limit_reached": global_spend >= limit,
            "user_request_count": len(scoped),
            "user_spend_usd": round(
                sum(float(e.get("estimated_cost_usd") or 0.0) for e in scoped if not e.get("dry_run")),
                6,
            ),
            "spend_by_model": by_model,
            "spend_by_project": by_project,
            "recent_calls": scoped[-20:],
        }


ai_usage_tracker = AIUsageTracker()
