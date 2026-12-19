import base64
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from google.genai import types

from app.services.reference_media_service import ReferenceImage


class ProviderReferenceAdapter(ABC):
    """Base adapter converting backend-downloaded ReferenceImage bytes into provider-specific payloads."""

    provider_name: str = "base"
    supports_reference_images: bool = False
    max_reference_images: int = 0

    @abstractmethod
    def prepare_reference_payload(
        self,
        references: List[ReferenceImage],
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Convert ReferenceImage objects into the target AI provider's API format."""


class GeminiReferenceAdapter(ProviderReferenceAdapter):
    """Adapter for Google Gemini / Imagen (`google-genai` `types.Part.from_bytes`)."""

    provider_name = "gemini"
    supports_reference_images = True
    max_reference_images = 10

    def prepare_reference_payload(
        self,
        references: List[ReferenceImage],
        include_labels: bool = False,
        strict: bool = False,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        all_refs = list(references or [])
        selected = all_refs[: self.max_reference_images]
        dropped = all_refs[self.max_reference_images :]
        warning = None
        if dropped:
            dropped_names = ", ".join(r.label for r in dropped)
            warning = (
                f"Provider '{self.provider_name}' supports up to {self.max_reference_images} "
                f"reference images. {len(dropped)} image(s) exceeded limit: {dropped_names}."
            )
            if strict:
                raise ValueError(warning)

        parts: List[Any] = []
        for ref in selected:
            if include_labels and ref.label:
                role_label = ref.role.replace("_", " ").title()
                parts.append(f"[Reference Image — {ref.label} ({role_label})]")
            parts.append(types.Part.from_bytes(data=ref.data, mime_type=ref.mime_type))

        return {
            "provider": self.provider_name,
            "parts": parts,
            "count": len(selected),
            "truncated_count": len(dropped),
            "included_labels": [r.label for r in selected],
            "dropped_labels": [r.label for r in dropped],
            "warning": warning,
        }


class ZImageReferenceAdapter(ProviderReferenceAdapter):
    """
    Adapter for Z-Image generation API.
    Passes Base64 data URIs rather than localhost presigned URLs so cloud endpoints can read them.
    """

    provider_name = "z-image"
    supports_reference_images = True
    max_reference_images = 4

    def prepare_reference_payload(
        self,
        references: List[ReferenceImage],
        strict: bool = False,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        all_refs = list(references or [])
        selected = all_refs[: self.max_reference_images]
        dropped = all_refs[self.max_reference_images :]
        warning = None
        if dropped:
            dropped_names = ", ".join(r.label for r in dropped)
            warning = (
                f"Provider '{self.provider_name}' supports up to {self.max_reference_images} "
                f"reference images. {len(dropped)} image(s) exceeded limit: {dropped_names}."
            )
            if strict:
                raise ValueError(warning)

        encoded_refs = []
        for ref in selected:
            b64 = base64.b64encode(ref.data).decode("ascii")
            encoded_refs.append(
                {
                    "label": ref.label,
                    "role": ref.role,
                    "mime_type": ref.mime_type,
                    "image_base64": b64,
                    "data_uri": f"data:{ref.mime_type};base64,{b64}",
                }
            )
        return {
            "provider": self.provider_name,
            "reference_images": encoded_refs,
            "count": len(encoded_refs),
            "truncated_count": len(dropped),
            "included_labels": [r.label for r in selected],
            "dropped_labels": [r.label for r in dropped],
            "warning": warning,
        }


class MiniMaxReferenceAdapter(ProviderReferenceAdapter):
    """
    Adapter for MiniMax (Hailuo) image-to-video / subject-reference API.
    Accepts a single primary reference image as a Base64 data URI (`first_frame_image` / `subject_reference`).
    """

    provider_name = "minimax"
    supports_reference_images = True
    max_reference_images = 1

    def prepare_reference_payload(
        self,
        references: List[ReferenceImage],
        strict: bool = False,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        all_refs = list(references or [])
        if not all_refs:
            return {
                "provider": self.provider_name,
                "first_frame_image": None,
                "subject_reference": None,
                "count": 0,
                "truncated_count": 0,
                "included_labels": [],
                "dropped_labels": [],
                "warning": None,
            }

        primary = all_refs[0]
        dropped = all_refs[1:]
        warning = None
        if dropped:
            dropped_names = ", ".join(r.label for r in dropped)
            warning = (
                f"Provider '{self.provider_name}' supports only {self.max_reference_images} "
                f"reference image. {len(dropped)} additional image(s) cannot be sent: {dropped_names}."
            )
            if strict:
                raise ValueError(warning)

        b64 = base64.b64encode(primary.data).decode("ascii")
        data_uri = f"data:{primary.mime_type};base64,{b64}"
        return {
            "provider": self.provider_name,
            "first_frame_image": data_uri,
            "subject_reference": [
                {
                    "type": "character" if primary.role in ("character", "character_sprite_sheet") else "image",
                    "image": data_uri,
                }
            ],
            "count": 1,
            "truncated_count": len(dropped),
            "included_labels": [primary.label],
            "dropped_labels": [r.label for r in dropped],
            "warning": warning,
        }


_ADAPTERS: Dict[str, ProviderReferenceAdapter] = {
    "gemini": GeminiReferenceAdapter(),
    "z-image": ZImageReferenceAdapter(),
    "z_image": ZImageReferenceAdapter(),
    "minimax": MiniMaxReferenceAdapter(),
}


def get_provider_adapter(provider_name: str) -> ProviderReferenceAdapter:
    key = (provider_name or "gemini").strip().lower()
    adapter = _ADAPTERS.get(key)
    if not adapter:
        raise ValueError(f"Unsupported AI provider adapter: {provider_name}")
    return adapter
