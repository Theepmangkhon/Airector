import asyncio
import base64
import mimetypes
import os
from pathlib import Path
from typing import List, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.prompts.act_illustration import build_act_storyboard_prompt
from app.prompts.story_director import (
    STORY_DIRECTOR_SYSTEM_PROMPT,
    build_story_director_prompt,
)
from app.schemas.gemini_schemas import (
    build_gemini_response_schema,
    build_gemini_schema_dict,
    log_gemini_schema_error,
    log_gemini_schema_request,
)
from app.schemas.story_output import StoryOutput
from app.services.ai_guard import (
    DRY_RUN_PNG_BYTES,
    ai_usage_tracker,
    estimate_image_cost_usd,
    estimate_text_cost_usd,
    get_max_fallback_models,
    is_dry_run,
    is_prompt_refiner_enabled,
)

# Load environment variables
load_dotenv()

BACKEND_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_PUBLIC_DIR = BACKEND_ROOT.parent / "public"


class GeminiService:

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Check your .env file."
            )

        self.model = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.8-flash",
        ).strip()
        self.image_model = os.getenv(
            "GEMINI_IMAGE_MODEL",
            "gemini-2.5-flash-image",
        ).strip()

        for env_name, val in (
            ("GEMINI_MODEL", self.model),
            ("GEMINI_IMAGE_MODEL", self.image_model),
        ):
            if not val or "=" in val or " " in val:
                raise RuntimeError(
                    f"Invalid {env_name} configuration value '{val}'. Check Airector-backend/.env formatting."
                )

        self.client = genai.Client(
            api_key=api_key
        )

    def _generate_story_sync(self, story_input: dict):
        # Build Story Director Prompt
        user_prompt = build_story_director_prompt(
            story_input
        )

        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="legacy_story_generation",
                model=self.model,
                estimated_cost_usd=0.0,
                status="dry_run",
                dry_run=True,
            )
            return StoryOutput(
                story_title="[DRY RUN] Sample Story Blueprint",
                tagline="Dry-run preview without calling paid Gemini API.",
                synopsis="Generated locally in AI_DRY_RUN mode. Set AI_DRY_RUN=false to call Gemini.",
                genre=["Drama"],
                main_theme="Preview",
                world_rules=["Dry run active"],
                chapters=[
                    {
                        "chapter_number": n,
                        "title": f"Chapter {n} (Dry Run)",
                        "purpose": "Setup" if n == 1 else "Escalation" if n == 2 else "Resolution",
                        "summary": "Placeholder chapter generated locally in DRY_RUN mode.",
                        "key_events": ["No paid API call made"],
                        "character_development": "None",
                        "ending_hook": "Continue",
                        "mood": "Mystery",
                    }
                    for n in (1, 2, 3)
                ],
                plot_twist_chapter=None,
                consistency_notes=["DRY_RUN=true"],
                unresolved_questions=[],
            )

        ai_usage_tracker.check_daily_limit(estimate_text_cost_usd(self.model, len(user_prompt), 2000))

        # Send request to Gemini with simplified schema (strict validation runs below)
        schema_dict = build_gemini_schema_dict(StoryOutput)
        response_schema = build_gemini_response_schema(StoryOutput)
        log_gemini_schema_request(
            stage="legacy_story_generation",
            model=self.model,
            schema_name="StoryOutput",
            schema_dict=schema_dict,
        )
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=STORY_DIRECTOR_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.8,
                    max_output_tokens=12000,
                ),
            )
        except Exception as exc:
            log_gemini_schema_error(
                stage="legacy_story_generation",
                model=self.model,
                schema_name="StoryOutput",
                schema_dict=schema_dict,
                error=exc,
            )
            raise

        if not response.text:
            raise RuntimeError(
                "Gemini returned an empty response."
            )

        ai_usage_tracker.log_call(
            operation="legacy_story_generation",
            model=self.model,
            estimated_cost_usd=estimate_text_cost_usd(self.model, len(user_prompt), len(response.text)),
        )

        # Validate Gemini JSON response
        story = StoryOutput.model_validate_json(
            response.text
        )

        return story

    async def generate_story(self, story_input: dict):
        return await asyncio.to_thread(
            self._generate_story_sync,
            story_input,
        )

    def _append_ref_from_url_or_bytes(
        self,
        parts: List,
        label: str,
        raw_bytes: bytes = None,
        raw_mime: str = None,
        ref_url: str = "",
    ) -> None:
        if raw_bytes:
            parts.append(f"[Reference Image — {label}]")
            parts.append(
                types.Part.from_bytes(
                    data=raw_bytes,
                    mime_type=raw_mime or "image/png",
                )
            )
            return

        url = (ref_url or "").strip()
        if not url:
            return

        if url.startswith("data:image/"):
            try:
                header, b64_data = url.split(",", 1)
                mime = header.split(";")[0].replace("data:", "") or "image/png"
                parts.append(f"[Reference Image — {label}]")
                parts.append(
                    types.Part.from_bytes(
                        data=base64.b64decode(b64_data),
                        mime_type=mime,
                    )
                )
            except Exception:
                return
            return

        rel = url.lstrip("/")
        for path in (FRONTEND_PUBLIC_DIR / rel, BACKEND_ROOT / rel):
            if path.exists() and path.is_file():
                mime, _ = mimetypes.guess_type(str(path))
                parts.append(f"[Reference Image — {label}]")
                parts.append(
                    types.Part.from_bytes(
                        data=path.read_bytes(),
                        mime_type=mime or "image/png",
                    )
                )
                break

    def _load_reference_parts(self, characters: List[dict]) -> List:
        parts: List = []
        for char in characters or []:
            name = char.get("name") or char.get("character_name") or "Character"
            self._append_ref_from_url_or_bytes(
                parts,
                label=f"{name} (Character Reference)",
                raw_bytes=char.get("reference_bytes"),
                raw_mime=char.get("reference_mime_type"),
                ref_url=char.get("reference_image_url") or "",
            )
            self._append_ref_from_url_or_bytes(
                parts,
                label=f"{name} (Sprite Sheet)",
                raw_bytes=char.get("sprite_sheet_bytes"),
                raw_mime=char.get("sprite_sheet_mime_type"),
                ref_url=char.get("sprite_sheet_image_url") or "",
            )
        return parts

    def prepare_act_prompt(self, req_dict: dict) -> Tuple[str, str, str]:
        base_prompt, mood, composition_guide = build_act_storyboard_prompt(req_dict)

        # Skip optional paid LLM refiner in DRY_RUN or when explicitly disabled
        if is_dry_run() or not is_prompt_refiner_enabled():
            if is_dry_run():
                ai_usage_tracker.log_call(
                    operation="prompt_refiner",
                    model=self.model,
                    estimated_cost_usd=0.0,
                    project_id=req_dict.get("project_id"),
                    status="dry_run",
                    dry_run=True,
                )
            return base_prompt, mood, composition_guide

        try:
            ai_usage_tracker.check_daily_limit(estimate_text_cost_usd(self.model, len(base_prompt), 600))
            refiner_prompt = (
                "You are a film storyboard art director. Rewrite the English prompt below into one crisp, "
                "visually vivid image-generation prompt (under 220 words) that strictly preserves ALL 7 elements: "
                "(1) the EXACT visual style with zero style mixing, (2) character descriptions, (3) scene description, "
                "(4) character actions, (5) camera composition, (6) lighting and atmosphere, and "
                "(7) character consistency lock matching the approved reference images and sprite sheets. "
                "Return ONLY the English prompt text with no markdown.\n\n"
                f"{base_prompt}"
            )
            resp = self.client.models.generate_content(
                model=self.model,
                contents=refiner_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.6,
                    max_output_tokens=450,
                ),
            )
            if resp.text and resp.text.strip():
                ai_usage_tracker.log_call(
                    operation="prompt_refiner",
                    model=self.model,
                    estimated_cost_usd=estimate_text_cost_usd(self.model, len(refiner_prompt), len(resp.text)),
                    project_id=req_dict.get("project_id"),
                )
                return resp.text.strip(), mood, composition_guide
        except Exception:
            # Fallback cleanly to deterministic structured prompt
            pass

        return base_prompt, mood, composition_guide

    def _generate_act_illustration_sync(
        self,
        req_dict: dict,
        final_prompt: str,
    ) -> Tuple[bytes, str, str]:
        if is_dry_run():
            ai_usage_tracker.log_call(
                operation="image_generation",
                model=self.image_model,
                estimated_cost_usd=0.0,
                user_id=req_dict.get("user_id"),
                project_id=req_dict.get("project_id"),
                job_id=req_dict.get("job_id"),
                status="dry_run",
                dry_run=True,
            )
            return DRY_RUN_PNG_BYTES, "image/png", f"{self.image_model} (dry-run)"

        ai_usage_tracker.check_daily_limit(estimate_image_cost_usd(self.image_model, 1))

        ref_parts = req_dict.get("reference_parts")
        if ref_parts is None:
            ref_parts = self._load_reference_parts(req_dict.get("characters") or [])
        contents = [*ref_parts, final_prompt]

        candidate_models = []
        for m in [
            self.image_model,
            "gemini-2.5-flash-image",
        ]:
            if m and m not in candidate_models:
                candidate_models.append(m)
        candidate_models = candidate_models[: get_max_fallback_models()]

        raw_ratio = str(req_dict.get("aspect_ratio") or "16:9").strip()
        aspect_ratio = raw_ratio if raw_ratio in {"16:9", "9:16", "1:1"} else "16:9"

        last_error = None
        for model_name in candidate_models:
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(
                            aspect_ratio=aspect_ratio,
                        ),
                    ),
                )

                for candidate in response.candidates or []:
                    if not candidate.content:
                        continue
                    for part in candidate.content.parts or []:
                        if part.inline_data and part.inline_data.data:
                            mime = part.inline_data.mime_type or "image/png"
                            ai_usage_tracker.log_call(
                                operation="image_generation",
                                model=model_name,
                                estimated_cost_usd=estimate_image_cost_usd(model_name, 1),
                                user_id=req_dict.get("user_id"),
                                project_id=req_dict.get("project_id"),
                                job_id=req_dict.get("job_id"),
                            )
                            return part.inline_data.data, mime, model_name

                last_error = RuntimeError(
                    f"Model {model_name} returned no image data."
                )
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                ai_usage_tracker.log_call(
                    operation="image_generation",
                    model=model_name,
                    estimated_cost_usd=0.0,
                    user_id=req_dict.get("user_id"),
                    project_id=req_dict.get("project_id"),
                    job_id=req_dict.get("job_id"),
                    status="failed",
                    error_message=err_str[:240],
                )
                # Try next model on 404/429/unsupported
                if any(code in err_str for code in ("429", "404", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                    continue
                raise

        err_msg = str(last_error) if last_error else "Image generation failed."
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            raise RuntimeError(
                f"Gemini Image API quota exceeded (429 RESOURCE_EXHAUSTED) for model '{self.image_model}'. Please check your Gemini API plan/billing or GEMINI_IMAGE_MODEL quota and click Retry."
            )
        if "404" in err_msg or "NOT_FOUND" in err_msg:
            raise RuntimeError(
                f"Gemini Image model '{self.image_model}' not found (404 NOT_FOUND). Verify GEMINI_IMAGE_MODEL in Airector-backend/.env."
            )
        raise RuntimeError(err_msg)

    async def generate_act_illustration(
        self,
        req_dict: dict,
        final_prompt: str,
    ) -> Tuple[bytes, str, str]:
        return await asyncio.to_thread(
            self._generate_act_illustration_sync,
            req_dict,
            final_prompt,
        )


# Create shared Gemini Service instance
gemini_service = GeminiService()
