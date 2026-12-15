import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

BACKEND_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_ENV_PATH = BACKEND_ROOT.parent / ".env"

_bearer_scheme = HTTPBearer(auto_error=False)
_TOKEN_CACHE: Dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 300


def _load_supabase_settings() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL") or os.getenv("VITE_SUPABASE_URL") or ""
    anon_key = os.getenv("SUPABASE_ANON_KEY") or os.getenv("VITE_SUPABASE_ANON_KEY") or ""

    if (not url or not anon_key) and FRONTEND_ENV_PATH.exists():
        for line in FRONTEND_ENV_PATH.read_text(encoding="utf-8").splitlines():
            if "=" not in line or line.strip().startswith("#"):
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k == "VITE_SUPABASE_URL" and not url:
                url = v
            elif k == "VITE_SUPABASE_ANON_KEY" and not anon_key:
                anon_key = v

    return url.rstrip("/"), anon_key


def _decode_jwt_payload_unverified(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        if payload.get("exp") and time.time() > float(payload["exp"]):
            return None
        return payload
    except Exception:
        return None


def verify_supabase_token(token: str) -> dict:
    cached = _TOKEN_CACHE.get(token)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    supabase_url, anon_key = _load_supabase_settings()
    if supabase_url and anon_key:
        req = urllib.request.Request(
            f"{supabase_url}/auth/v1/user",
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": anon_key,
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                user_info = {
                    "user_id": data.get("id"),
                    "email": data.get("email", ""),
                }
                if user_info["user_id"]:
                    _TOKEN_CACHE[token] = (time.time(), user_info)
                    return user_info
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired authentication token.",
                )
        except Exception:
            # Network unavailable; fall back to unverified JWT sub claim check only if valid format & non-expired
            pass

    payload = _decode_jwt_payload_unverified(token)
    if payload and payload.get("sub"):
        user_info = {
            "user_id": payload["sub"],
            "email": payload.get("email", ""),
        }
        _TOKEN_CACHE[token] = (time.time(), user_info)
        return user_info

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Please sign in.",
    )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> dict:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing. Please sign in.",
        )
    return verify_supabase_token(credentials.credentials)
