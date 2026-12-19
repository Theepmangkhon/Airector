import asyncio
import base64
import json
import os
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

try:
    import certifi
except ImportError:  # pragma: no cover - optional fallback
    certifi = None

from app.services.ai_guard import (
    DRY_RUN_PNG_BYTES,
    ai_usage_tracker,
    is_dry_run,
)

# Minimal valid empty MP4 header placeholder used ONLY in AI_DRY_RUN=true mode
DRY_RUN_MP4_BYTES = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"

DEFAULT_Z_IMAGE_URL = "https://queue.fal.run/fal-ai/z-image/turbo"
DEFAULT_Z_IMAGE_LORA_URL = "https://queue.fal.run/fal-ai/z-image/turbo/lora"
DEFAULT_I2I_URL = "https://queue.fal.run/fal-ai/z-image/turbo/image-to-image/lora"
DEFAULT_VIDEO_I2V_URL = "https://queue.fal.run/minimax/h3-max-turbo/image-to-video"
DEFAULT_VIDEO_T2V_URL = "https://queue.fal.run/minimax/h3-max-turbo/text-to-video"
DEFAULT_REF_VIEW_EDIT_URL = "https://queue.fal.run/fal-ai/flux-pro/kontext"

# Conservative per-request USD estimates for budgeting & logging
EST_FAL_IMAGE_COST_USD = 0.01
EST_FAL_I2I_COST_USD = 0.015
EST_FAL_KONTEXT_COST_USD = 0.04
EST_FAL_VIDEO_COST_USD = 0.15

_ASPECT_TO_FAL_IMAGE_SIZE = {
    "16:9": "landscape_16_9",
    "9:16": "portrait_16_9",
    "1:1": "square_hd",
    "4:3": "landscape_4_3",
    "3:4": "portrait_4_3",
}


class FalConfigurationError(RuntimeError):
    """Raised when FAL_KEY or endpoint URLs are missing or malformed."""


class FalQueueError(RuntimeError):
    """Raised when a fal.ai queue submission, polling, or result fetch fails."""


class FalTimeoutError(FalQueueError):
    """Raised when a fal.ai queue job does not complete before timeout."""


def bytes_to_data_uri(data: bytes, mime_type: str = "image/png") -> str:
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime_type or 'image/png'};base64,{b64}"


def map_aspect_ratio_to_image_size(aspect_ratio: Optional[str]) -> str:
    return _ASPECT_TO_FAL_IMAGE_SIZE.get((aspect_ratio or "16:9").strip(), "landscape_16_9")


class FalAIService:
    """
    Asynchronous queue client for fal.ai Z-Image and MiniMax H3 Max Turbo APIs.
    - Uses only Python stdlib urllib so no extra dependencies are required.
    - Enforces AI_DRY_RUN and AI_DAILY_COST_LIMIT_USD via ai_usage_tracker.
    - Logs provider, endpoint, request_id, user_id, project_id, job_id, and estimated cost.
    - Never exposes FAL_KEY in logs or error messages.
    """

    def __init__(self) -> None:
        self.api_key = (os.getenv("FAL_KEY") or "").strip()
        self.z_image_url = (os.getenv("Z_IMAGE_API_URL") or DEFAULT_Z_IMAGE_URL).strip()
        self.z_image_lora_url = (os.getenv("Z_IMAGE_LORA_API_URL") or DEFAULT_Z_IMAGE_LORA_URL).strip()
        self.i2i_url = (os.getenv("IMAGE_TO_IMAGE_API_URL") or DEFAULT_I2I_URL).strip()
        self.video_i2v_url = (os.getenv("VIDEO_I2V_API_URL") or DEFAULT_VIDEO_I2V_URL).strip()
        self.video_t2v_url = (os.getenv("VIDEO_T2V_API_URL") or DEFAULT_VIDEO_T2V_URL).strip()
        self.ref_view_edit_url = (os.getenv("REF_VIEW_EDIT_API_URL") or DEFAULT_REF_VIEW_EDIT_URL).strip()
        self.poll_interval_seconds = float(os.getenv("FAL_POLL_INTERVAL_SECONDS", "2.0"))
        self.timeout_seconds = float(os.getenv("FAL_TIMEOUT_SECONDS", "180.0"))
        cafile = (os.getenv("SSL_CERT_FILE") or "").strip() or (
            certifi.where() if certifi is not None else None
        )
        self._ssl_context = (
            ssl.create_default_context(cafile=cafile)
            if cafile
            else ssl.create_default_context()
        )

    def reload_config(self) -> None:
        self.api_key = (os.getenv("FAL_KEY") or "").strip()
        self.z_image_url = (os.getenv("Z_IMAGE_API_URL") or DEFAULT_Z_IMAGE_URL).strip()
        self.z_image_lora_url = (os.getenv("Z_IMAGE_LORA_API_URL") or DEFAULT_Z_IMAGE_LORA_URL).strip()
        self.i2i_url = (os.getenv("IMAGE_TO_IMAGE_API_URL") or DEFAULT_I2I_URL).strip()
        self.video_i2v_url = (os.getenv("VIDEO_I2V_API_URL") or DEFAULT_VIDEO_I2V_URL).strip()
        self.video_t2v_url = (os.getenv("VIDEO_T2V_API_URL") or DEFAULT_VIDEO_T2V_URL).strip()
        self.ref_view_edit_url = (os.getenv("REF_VIEW_EDIT_API_URL") or DEFAULT_REF_VIEW_EDIT_URL).strip()

    def is_configured(self) -> bool:
        return bool((os.getenv("FAL_KEY") or self.api_key).strip())

    def _require_key(self) -> str:
        key = (os.getenv("FAL_KEY") or self.api_key).strip()
        if not key:
            raise FalConfigurationError(
                "FAL_KEY is missing. Configure FAL_KEY in Airector-backend/.env to use fal.ai image/video generation."
            )
        return key

    def _http_json(
        self,
        url: str,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        key = self._require_key()
        headers = {
            "Authorization": f"Key {key}",
            "Accept": "application/json",
        }
        data_bytes = None
        if payload is not None:
            data_bytes = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=self._ssl_context) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:
                pass
            raise FalQueueError(f"fal.ai HTTP {exc.code} at {url}: {body or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise FalQueueError(f"fal.ai network error at {url}: {exc.reason}") from exc

    def _download_bytes(self, url: str, timeout: float = 60.0) -> Tuple[bytes, str]:
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=self._ssl_context) as resp:
                content_type = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
                return resp.read(), content_type
        except urllib.error.HTTPError as exc:
            raise FalQueueError(f"Failed to download fal.ai output (HTTP {exc.code}): {exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise FalQueueError(f"Failed to download fal.ai output: {exc.reason}") from exc

    def _submit_and_wait_sync(
        self,
        *,
        endpoint_url: str,
        payload: Dict[str, Any],
        operation: str,
        estimated_cost_usd: float,
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], str]:
        ai_usage_tracker.check_daily_limit(estimated_cost_usd)

        submit_res = self._http_json(endpoint_url, method="POST", payload=payload, timeout=30.0)
        request_id = submit_res.get("request_id") or ""
        status_url = submit_res.get("status_url") or (f"{endpoint_url}/requests/{request_id}/status" if request_id else "")
        response_url = submit_res.get("response_url") or (f"{endpoint_url}/requests/{request_id}" if request_id else "")

        if not request_id or not status_url or not response_url:
            raise FalQueueError(f"fal.ai queue response missing request_id/URLs from {endpoint_url}.")

        log_meta: Dict[str, Any] = {
            "provider": "fal.ai",
            "endpoint": endpoint_url,
            "request_id": request_id,
            **(extra_metadata or {}),
        }

        deadline = time.monotonic() + self.timeout_seconds
        while True:
            status_res = self._http_json(status_url, method="GET", timeout=30.0)
            state = str(status_res.get("status") or "").upper()
            if state == "COMPLETED":
                break
            if state in {"FAILED", "CANCELLED", "ERROR"}:
                err_detail = status_res.get("error") or status_res.get("detail") or f"Queue job {state}"
                ai_usage_tracker.log_call(
                    operation=operation,
                    model=endpoint_url,
                    estimated_cost_usd=0.0,
                    user_id=user_id,
                    project_id=project_id,
                    job_id=job_id,
                    status="failed",
                    error_message=str(err_detail)[:240],
                    metadata=log_meta,
                )
                raise FalQueueError(f"fal.ai job {request_id} failed: {err_detail}")
            if time.monotonic() >= deadline:
                raise FalTimeoutError(
                    f"fal.ai job {request_id} timed out after {self.timeout_seconds:.0f}s."
                )
            time.sleep(self.poll_interval_seconds)

        result = self._http_json(response_url, method="GET", timeout=30.0)
        ai_usage_tracker.log_call(
            operation=operation,
            model=endpoint_url,
            estimated_cost_usd=estimated_cost_usd,
            user_id=user_id,
            project_id=project_id,
            job_id=job_id,
            metadata=log_meta,
        )
        return result, request_id

    # ------------------------------------------------------------------
    # IMAGE GENERATION (Z-IMAGE TURBO / LORA / IMAGE-TO-IMAGE)
    # ------------------------------------------------------------------
    def _generate_image_sync(
        self,
        *,
        prompt: str,
        aspect_ratio: str = "16:9",
        reference_image_url: Optional[str] = None,
        loras: Optional[List[Dict[str, Any]]] = None,
        strength: float = 0.6,
        num_inference_steps: int = 8,
        seed: Optional[int] = None,
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        if reference_image_url:
            endpoint_url = self.i2i_url
            est_cost = EST_FAL_I2I_COST_USD
            payload: Dict[str, Any] = {
                "prompt": prompt,
                "image_url": reference_image_url,
                "strength": strength,
                "image_size": "auto",
            }
            if loras:
                payload["loras"] = loras[:3]
        elif loras:
            endpoint_url = self.z_image_lora_url
            est_cost = EST_FAL_IMAGE_COST_USD
            payload = {
                "prompt": prompt,
                "image_size": map_aspect_ratio_to_image_size(aspect_ratio),
                "num_inference_steps": num_inference_steps,
                "loras": loras[:3],
                "enable_safety_checker": True,
            }
        else:
            endpoint_url = self.z_image_url
            est_cost = EST_FAL_IMAGE_COST_USD
            payload = {
                "prompt": prompt,
                "image_size": map_aspect_ratio_to_image_size(aspect_ratio),
                "num_inference_steps": num_inference_steps,
                "enable_safety_checker": True,
            }

        if seed is not None:
            payload["seed"] = int(seed)

        if is_dry_run():
            print(
                f"[fal.ai DRY_RUN] endpoint={endpoint_url} "
                f"image_size={payload.get('image_size')} strength={payload.get('strength')} "
                f"seed={payload.get('seed')} has_ref_image={bool(reference_image_url)} prompt={prompt}"
            )
            ai_usage_tracker.log_call(
                operation="fal_image_generation",
                model=endpoint_url,
                estimated_cost_usd=0.0,
                user_id=user_id,
                project_id=project_id,
                job_id=job_id,
                status="dry_run",
                dry_run=True,
                metadata={
                    "provider": "fal.ai",
                    "endpoint": endpoint_url,
                    "image_size": payload.get("image_size"),
                    "strength": payload.get("strength"),
                    "seed": payload.get("seed"),
                    "prompt": prompt,
                },
            )
            return DRY_RUN_PNG_BYTES, "image/png", f"fal:{endpoint_url.rsplit('/', 1)[-1]} (dry-run)"

        print(
            f"[fal.ai] endpoint={endpoint_url} "
            f"image_size={payload.get('image_size')} strength={payload.get('strength')} "
            f"seed={payload.get('seed')} has_ref_image={bool(reference_image_url)} prompt={prompt}"
        )
        result, request_id = self._submit_and_wait_sync(
            endpoint_url=endpoint_url,
            payload=payload,
            operation="fal_image_generation",
            estimated_cost_usd=est_cost,
            user_id=user_id,
            project_id=project_id,
            job_id=job_id,
            extra_metadata={
                "image_size": payload.get("image_size"),
                "strength": payload.get("strength"),
                "seed": payload.get("seed"),
                "has_ref_image": bool(reference_image_url),
                "prompt": prompt,
            },
        )
        images = result.get("images") or []
        if not images or not images[0].get("url"):
            raise FalQueueError(f"fal.ai job {request_id} returned no image URL.")

        img_meta = images[0]
        img_bytes, downloaded_mime = self._download_bytes(img_meta["url"])
        mime = img_meta.get("content_type") or downloaded_mime or "image/png"
        model_label = f"fal.ai:{endpoint_url.replace('https://queue.fal.run/', '')}"
        return img_bytes, mime, model_label

    async def generate_image(self, **kwargs: Any) -> Tuple[bytes, str, str]:
        return await asyncio.to_thread(self._generate_image_sync, **kwargs)

    # ------------------------------------------------------------------
    # REFERENCE VIEW EDITING (FLUX.1 KONTEXT [PRO] — $0.04 / image)
    # ------------------------------------------------------------------
    def _generate_reference_view_sync(
        self,
        *,
        prompt: str,
        image_url: str,
        guidance_scale: Optional[float] = None,
        seed: Optional[int] = None,
        view_key: Optional[str] = None,
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        endpoint_url = (os.getenv("REF_VIEW_EDIT_API_URL") or self.ref_view_edit_url).strip()
        payload: Dict[str, Any] = {
            "prompt": prompt,
            "image_url": image_url,
        }
        if guidance_scale is not None:
            payload["guidance_scale"] = float(guidance_scale)
        if seed is not None:
            payload["seed"] = int(seed)

        safe_meta = {
            "view_key": view_key,
            "guidance_scale": payload.get("guidance_scale"),
            "seed": payload.get("seed"),
            "has_ref_image": bool(image_url),
            "prompt": prompt,
        }

        if is_dry_run():
            print(
                f"[fal.ai DRY_RUN][kontext] endpoint={endpoint_url} "
                f"view={view_key} guidance_scale={payload.get('guidance_scale')} "
                f"seed={payload.get('seed')} prompt={prompt}"
            )
            ai_usage_tracker.log_call(
                operation="fal_reference_view_edit",
                model=endpoint_url,
                estimated_cost_usd=0.0,
                user_id=user_id,
                project_id=project_id,
                job_id=job_id,
                status="dry_run",
                dry_run=True,
                metadata={"provider": "fal.ai", "endpoint": endpoint_url, **safe_meta},
            )
            return DRY_RUN_PNG_BYTES, "image/png", "fal.ai:fal-ai/flux-pro/kontext (dry-run)"

        print(
            f"[fal.ai][kontext] endpoint={endpoint_url} "
            f"view={view_key} guidance_scale={payload.get('guidance_scale')} "
            f"seed={payload.get('seed')} prompt={prompt}"
        )
        result, request_id = self._submit_and_wait_sync(
            endpoint_url=endpoint_url,
            payload=payload,
            operation="fal_reference_view_edit",
            estimated_cost_usd=EST_FAL_KONTEXT_COST_USD,
            user_id=user_id,
            project_id=project_id,
            job_id=job_id,
            extra_metadata=safe_meta,
        )
        images = result.get("images") or []
        if not images or not images[0].get("url"):
            raise FalQueueError(f"fal.ai Kontext job {request_id} returned no image URL.")

        img_meta = images[0]
        img_bytes, downloaded_mime = self._download_bytes(img_meta["url"])
        mime = img_meta.get("content_type") or downloaded_mime or "image/png"
        model_label = f"fal.ai:{endpoint_url.replace('https://queue.fal.run/', '')}"
        return img_bytes, mime, model_label

    async def generate_reference_view(self, **kwargs: Any) -> Tuple[bytes, str, str]:
        return await asyncio.to_thread(self._generate_reference_view_sync, **kwargs)

    # ------------------------------------------------------------------
    # VIDEO GENERATION (MINIMAX H3 MAX TURBO I2V / T2V)
    # ------------------------------------------------------------------
    def _generate_video_sync(
        self,
        *,
        prompt: str,
        image_url: Optional[str] = None,
        end_image_url: Optional[str] = None,
        aspect_ratio: str = "16:9",
        duration: int = 5,
        resolution: str = "768P",
        prompt_expansion_mode: str = "balanced",
        user_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        if image_url:
            endpoint_url = self.video_i2v_url
            payload: Dict[str, Any] = {
                "prompt": prompt,
                "image_url": image_url,
                "duration": int(duration),
                "resolution": resolution,
                "prompt_expansion_mode": prompt_expansion_mode,
            }
            if end_image_url:
                payload["end_image_url"] = end_image_url
        else:
            endpoint_url = self.video_t2v_url
            payload = {
                "prompt": prompt,
                "aspect_ratio": aspect_ratio or "16:9",
                "duration": int(duration),
                "resolution": resolution,
                "prompt_expansion_mode": prompt_expansion_mode,
            }

        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="fal_video_generation",
                model=endpoint_url,
                estimated_cost_usd=0.0,
                user_id=user_id,
                project_id=project_id,
                job_id=job_id,
                status="dry_run",
                dry_run=True,
                metadata={"provider": "fal.ai", "endpoint": endpoint_url},
            )
            return DRY_RUN_MP4_BYTES, "video/mp4", f"fal:{endpoint_url.rsplit('/', 1)[-1]} (dry-run)"

        result, request_id = self._submit_and_wait_sync(
            endpoint_url=endpoint_url,
            payload=payload,
            operation="fal_video_generation",
            estimated_cost_usd=EST_FAL_VIDEO_COST_USD,
            user_id=user_id,
            project_id=project_id,
            job_id=job_id,
        )
        video = result.get("video") or {}
        if not video.get("url"):
            raise FalQueueError(f"fal.ai video job {request_id} returned no video URL.")

        vid_bytes, downloaded_mime = self._download_bytes(video["url"])
        mime = video.get("content_type") or downloaded_mime or "video/mp4"
        model_label = f"fal.ai:{endpoint_url.replace('https://queue.fal.run/', '')}"
        return vid_bytes, mime, model_label

    async def generate_video(self, **kwargs: Any) -> Tuple[bytes, str, str]:
        return await asyncio.to_thread(self._generate_video_sync, **kwargs)


fal_service = FalAIService()
