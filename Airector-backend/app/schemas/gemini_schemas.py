"""Helpers to build lightweight, Gemini-safe structured output schemas.

Gemini's constrained-decoding compiler rejects JSON Schemas that combine nested
objects with serving-time bounds such as ``minItems``/``maxItems``, ``minLength``,
``maximum``, or rigid ``propertyOrdering`` constraints with:

    400 INVALID_ARGUMENT:
    "The specified schema produces a constraint that has too many states for serving."

This module strips serving-time constraint keywords from the schema sent to
Gemini while keeping the full Pydantic models intact for strict backend
validation after the response returns.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional, Set, Type

from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Keywords that inflate Gemini's finite-state decoding grammar without adding
# structural type information we cannot validate in Python afterwards.
STRIPPED_SCHEMA_KEYS: Set[str] = {
    "minItems",
    "maxItems",
    "min_items",
    "max_items",
    "minLength",
    "maxLength",
    "min_length",
    "max_length",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "pattern",
    "format",
    "title",
    "default",
    "propertyOrdering",
    "property_ordering",
    "additionalProperties",
}

_GEMINI_TYPE_MAP = {
    "object": types.Type.OBJECT,
    "array": types.Type.ARRAY,
    "string": types.Type.STRING,
    "integer": types.Type.INTEGER,
    "number": types.Type.NUMBER,
    "boolean": types.Type.BOOLEAN,
}


def _resolve_ref(ref: str, defs: Dict[str, Any]) -> Dict[str, Any]:
    prefix = "#/$defs/"
    if ref.startswith(prefix):
        name = ref[len(prefix) :]
        if name in defs:
            return dict(defs[name])
    return {}


def _sanitize_node(node: Any, defs: Dict[str, Any], _seen: Optional[Set[str]] = None) -> Dict[str, Any]:
    """Recursively flatten $ref, collapse nullable anyOf, and strip bounds."""
    if not isinstance(node, dict):
        return {}

    seen = set() if _seen is None else set(_seen)

    if "$ref" in node:
        ref_key = str(node["$ref"])
        if ref_key in seen:
            return {"type": "object"}
        seen.add(ref_key)
        resolved = _resolve_ref(ref_key, defs)
        merged = {**resolved, **{k: v for k, v in node.items() if k != "$ref"}}
        return _sanitize_node(merged, defs, seen)

    # Collapse Pydantic Optional[T] represented as anyOf: [T, {"type": "null"}]
    if "anyOf" in node and isinstance(node["anyOf"], list):
        non_null = [item for item in node["anyOf"] if not (isinstance(item, dict) and item.get("type") == "null")]
        has_null = len(non_null) < len(node["anyOf"])
        if len(non_null) == 1:
            sanitized = _sanitize_node(non_null[0], defs, seen)
            if has_null:
                sanitized["nullable"] = True
            return sanitized
        # Fallback for multi-branch unions: keep first branch to avoid state explosion
        if non_null:
            sanitized = _sanitize_node(non_null[0], defs, seen)
            if has_null:
                sanitized["nullable"] = True
            return sanitized

    cleaned: Dict[str, Any] = {}
    for key, value in node.items():
        if key in STRIPPED_SCHEMA_KEYS or key == "$defs":
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned["properties"] = {
                prop_name: _sanitize_node(prop_schema, defs, seen)
                for prop_name, prop_schema in value.items()
            }
        elif key == "items" and isinstance(value, dict):
            cleaned["items"] = _sanitize_node(value, defs, seen)
        elif key == "required" and isinstance(value, list):
            cleaned["required"] = list(value)
        elif key in ("type", "nullable", "description", "enum"):
            cleaned[key] = value
    return cleaned


def build_gemini_schema_dict(model_cls: Type[BaseModel]) -> Dict[str, Any]:
    """Return a clean, bounds-free JSON schema dict for a Pydantic model."""
    raw = model_cls.model_json_schema()
    defs = raw.get("$defs") or {}
    return _sanitize_node(raw, defs)


def _dict_to_genai_schema(node: Dict[str, Any]) -> types.Schema:
    raw_type = str(node.get("type") or "").lower()
    genai_type = _GEMINI_TYPE_MAP.get(raw_type)

    kwargs: Dict[str, Any] = {}
    if genai_type is not None:
        kwargs["type"] = genai_type
    if node.get("nullable") is True:
        kwargs["nullable"] = True
    if "description" in node and isinstance(node["description"], str):
        kwargs["description"] = node["description"]
    if "enum" in node and isinstance(node["enum"], list):
        kwargs["enum"] = [str(v) for v in node["enum"]]
    if "properties" in node and isinstance(node["properties"], dict):
        kwargs["properties"] = {
            k: _dict_to_genai_schema(v) for k, v in node["properties"].items()
        }
    if "required" in node and isinstance(node["required"], list):
        kwargs["required"] = list(node["required"])
    if "items" in node and isinstance(node["items"], dict):
        kwargs["items"] = _dict_to_genai_schema(node["items"])

    return types.Schema(**kwargs)


def build_gemini_response_schema(model_cls: Type[BaseModel]) -> types.Schema:
    """Build a Gemini ``types.Schema`` stripped of state-exploding constraints."""
    return _dict_to_genai_schema(build_gemini_schema_dict(model_cls))


def get_schema_size_bytes(schema_dict: Dict[str, Any]) -> int:
    return len(json.dumps(schema_dict, ensure_ascii=False).encode("utf-8"))


def log_gemini_schema_request(
    *,
    stage: str,
    model: str,
    schema_name: str,
    schema_dict: Dict[str, Any],
) -> None:
    """Safely log Gemini structured output metadata without exposing secrets."""
    logger.info(
        "Gemini structured request | stage=%s | model=%s | schema=%s | schema_bytes=%d",
        stage,
        model,
        schema_name,
        get_schema_size_bytes(schema_dict),
    )


def log_gemini_schema_error(
    *,
    stage: str,
    model: str,
    schema_name: str,
    schema_dict: Dict[str, Any],
    error: BaseException,
) -> None:
    """Safely log Gemini structured output errors without exposing secrets."""
    logger.error(
        "Gemini structured request failed | stage=%s | model=%s | schema=%s | schema_bytes=%d | error=%s",
        stage,
        model,
        schema_name,
        get_schema_size_bytes(schema_dict),
        str(error),
    )
