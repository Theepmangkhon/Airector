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
from app.schemas.story_output import StoryOutput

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
        )
        self.image_model = os.getenv(
            "GEMINI_IMAGE_MODEL",
            "gemini-3.1-flash-image",
        )

        self.client = genai.Client(
            api_key=api_key
        )

    def _generate_story_sync(self, story_input: dict):
        # Build Story Director Prompt
        user_prompt = build_story_director_prompt(
            story_input
        )

        # Send request to Gemini
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=STORY_DIRECTOR_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=StoryOutput,
                temperature=0.8,
                max_output_tokens=12000,
            ),
        )

        if not response.text:
            raise RuntimeError(
                "Gemini returned an empty response."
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

    def _load_reference_parts(self, characters: List[dict]) -> List[types.Part]:
        parts: List[types.Part] = []

        for char in characters or []:
            if char.get("reference_bytes"):
                parts.append(
                    types.Part.from_bytes(
                        data=char["reference_bytes"],
                        mime_type=char.get("reference_mime_type") or "image/png",
                    )
                )
                continue
            ref_url = (char.get("reference_image_url") or "").strip()
            if not ref_url:
                continue

            # Support data URI
            if ref_url.startswith("data:image/"):
                try:
                    header, b64_data = ref_url.split(",", 1)
                    mime = header.split(";")[0].replace("data:", "") or "image/png"
                    parts.append(
                        types.Part.from_bytes(
                            data=base64.b64decode(b64_data),
                            mime_type=mime,
                        )
                    )
                except Exception:
                    continue
                continue

            # Support local frontend public/images/* or backend storage/images/*
            rel = ref_url.lstrip("/")
            candidate_paths = [
                FRONTEND_PUBLIC_DIR / rel,
                BACKEND_ROOT / rel,
            ]
            for path in candidate_paths:
                if path.exists() and path.is_file():
                    mime, _ = mimetypes.guess_type(str(path))
                    parts.append(
                        types.Part.from_bytes(
                            data=path.read_bytes(),
                            mime_type=mime or "image/png",
                        )
                    )
                    break

        return parts

    def prepare_act_prompt(self, req_dict: dict) -> Tuple[str, str, str]:
        base_prompt, mood, composition_guide = build_act_storyboard_prompt(req_dict)

        try:
            refiner_prompt = (
                "You are a film storyboard art director. Rewrite the prompt below into one crisp, "
                "visually vivid 16:9 image-generation prompt (under 180 words) preserving the exact "
                "visual style, character physical appearance/clothing lock, mood, and distinct scene action. "
                "Return ONLY the prompt text with no markdown.\n\n"
                f"{base_prompt}"
            )
            resp = self.client.models.generate_content(
                model=self.model,
                contents=refiner_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.6,
                    max_output_tokens=400,
                ),
            )
            if resp.text and resp.text.strip():
                return resp.text.strip(), mood, composition_guide
        except Exception:
            # Fallback cleanly to deterministic storyboard prompt
            pass

        return base_prompt, mood, composition_guide

    def _generate_act_illustration_sync(
        self,
        req_dict: dict,
        final_prompt: str,
    ) -> Tuple[bytes, str, str]:
        ref_parts = req_dict.get("reference_parts")
        if ref_parts is None:
            ref_parts = self._load_reference_parts(req_dict.get("characters") or [])
        contents = [*ref_parts, final_prompt]

        candidate_models = []
        for m in [
            self.image_model,
            "gemini-3.1-flash-image",
            "gemini-2.5-flash-image",
            "gemini-3.1-flash-lite-image",
        ]:
            if m and m not in candidate_models:
                candidate_models.append(m)

        last_error = None
        for model_name in candidate_models:
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(
                            aspect_ratio="16:9",
                        ),
                    ),
                )

                for candidate in response.candidates or []:
                    if not candidate.content:
                        continue
                    for part in candidate.content.parts or []:
                        if part.inline_data and part.inline_data.data:
                            mime = part.inline_data.mime_type or "image/png"
                            return part.inline_data.data, mime, model_name

                last_error = RuntimeError(
                    f"Model {model_name} returned no image data."
                )
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                # Try next model on 404/429/unsupported
                if any(code in err_str for code in ("429", "404", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                    continue
                raise

        err_msg = str(last_error) if last_error else "Image generation failed."
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            raise RuntimeError(
                "Gemini Image API quota exceeded (429 RESOURCE_EXHAUSTED). Please check your Gemini API plan/billing or GEMINI_IMAGE_MODEL quota and click Retry."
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
