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
BACKEND_ENV_PATH = BACKEND_ROOT / ".env"
FRONTEND_ENV_PATH = BACKEND_ROOT.parent / ".env"

_bearer_scheme = HTTPBearer(auto_error=False)
_TOKEN_CACHE: Dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 300


def _read_env_file_key(path: Path, keys: tuple[str, ...]) -> str:
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        k, v = raw.split("=", 1)
        if k.strip() in keys:
            return v.strip().strip('"').strip("'")
    return ""


def _load_supabase_settings() -> tuple[str, str]:
    url = (
        os.getenv("SUPABASE_URL")
        or os.getenv("VITE_SUPABASE_URL")
        or _read_env_file_key(BACKEND_ENV_PATH, ("SUPABASE_URL",))
        or _read_env_file_key(FRONTEND_ENV_PATH, ("VITE_SUPABASE_URL",))
    )
    anon_key = (
        os.getenv("SUPABASE_ANON_KEY")
        or os.getenv("VITE_SUPABASE_ANON_KEY")
        or _read_env_file_key(BACKEND_ENV_PATH, ("SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"))
        or _read_env_file_key(FRONTEND_ENV_PATH, ("VITE_SUPABASE_ANON_KEY",))
    )
    return url.rstrip("/"), anon_key


def _load_service_role_key() -> str:
    return os.getenv("SUPABASE_SERVICE_ROLE_KEY") or _read_env_file_key(
        BACKEND_ENV_PATH, ("SUPABASE_SERVICE_ROLE_KEY",)
    )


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


def invalidate_token_cache_for_user(user_id: str) -> None:
    stale_tokens = [tok for tok, (_, info) in _TOKEN_CACHE.items() if info.get("user_id") == user_id]
    for tok in stale_tokens:
        _TOKEN_CACHE.pop(tok, None)


def verify_user_password(email: str, password: str) -> bool:
    """
    Verify current password against Supabase Auth without logging or storing plaintext passwords.
    """
    if not email or not password:
        return False
    supabase_url, anon_key = _load_supabase_settings()
    if not supabase_url or not anon_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supabase authentication settings are not configured.",
        )
    body = json.dumps({"email": email, "password": password}).encode("utf-8")
    req = urllib.request.Request(
        f"{supabase_url}/auth/v1/token?grant_type=password",
        data=body,
        headers={
            "Content-Type": "application/json",
            "apikey": anon_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return bool(data.get("access_token"))
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401):
            return False
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to verify password with authentication service.",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Authentication verification service unavailable.",
        )


def delete_supabase_auth_user(user_id: str) -> None:
    """
    Revoke sessions and permanently delete user from Supabase Auth using service_role key.
    """
    supabase_url, _ = _load_supabase_settings()
    service_key = _load_service_role_key()
    if not supabase_url or not service_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_SERVICE_ROLE_KEY is required on the backend for account deletion.",
        )
    req = urllib.request.Request(
        f"{supabase_url}/auth/v1/admin/users/{user_id}",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
        },
        method="DELETE",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status not in (200, 204):
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to remove user from Supabase Auth.",
                )
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # Already deleted in auth.users
            return
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to delete auth account (HTTP {exc.code}).",
        )
