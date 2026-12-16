import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.services.db_repository import (
    _json_load,
    _row_to_dict,
    _rows_to_dicts,
    db_repo,
    new_id,
    utc_now_dt,
)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except Exception:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _default_regen_config() -> Dict[str, Any]:
    return {
        "enabled": _env_bool("TOKEN_REGEN_ENABLED", True),
        "max_capacity": max(1, _env_int("TOKEN_REGEN_MAX_CAPACITY", 100)),
        "interval_seconds": max(10, _env_int("TOKEN_REGEN_INTERVAL_SECONDS", 3600)),
        "amount": max(1, _env_int("TOKEN_REGEN_AMOUNT", 5)),
    }


def _resolve_plan_and_regen(cur, user_id: str) -> tuple[str, Dict[str, Any], Dict[str, Any]]:
    """
    Resolve active membership plan (defaulting to 'Free') and its configurable token_regen rules.
    """
    cur.execute(
        """
        SELECT mp.plan_id, mp.plan_name, mp.monthly_token, mp.max_projects, mp.max_generation_duration, mp.features
        FROM public.user_memberships um
        JOIN public.membership_plans mp ON mp.plan_id = um.plan_id
        WHERE um.user_id = %s AND um.membership_status = 'active'
        ORDER BY um.created_at DESC
        LIMIT 1
        """,
        (user_id,),
    )
    row = _row_to_dict(cur)
    if not row:
        cur.execute(
            """
            SELECT plan_id, plan_name, monthly_token, max_projects, max_generation_duration, features
            FROM public.membership_plans
            WHERE LOWER(plan_name) = 'free' AND is_active = true
            LIMIT 1
            """
        )
        row = _row_to_dict(cur)

    defaults = _default_regen_config()
    if not row:
        return "Free", defaults, {"plan_name": "Free", "monthly_token": 0}

    features = _json_load(row.get("features"), {})
    if not isinstance(features, dict):
        features = {}
    plan_regen = features.get("token_regen") if isinstance(features.get("token_regen"), dict) else {}

    regen_cfg = {
        "enabled": bool(plan_regen.get("enabled", defaults["enabled"])),
        "max_capacity": max(1, int(plan_regen.get("max_capacity", defaults["max_capacity"]))),
        "interval_seconds": max(10, int(plan_regen.get("interval_seconds", defaults["interval_seconds"]))),
        "amount": max(1, int(plan_regen.get("amount", defaults["amount"]))),
    }
    return row.get("plan_name") or "Free", regen_cfg, row


def _ensure_wallet_locked(cur, user_id: str, regen_cfg: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    cur.execute(
        """
        INSERT INTO public.token_wallets (
            wallet_id, user_id, balance, max_capacity, last_regenerated_at,
            regen_interval_seconds, regen_amount, regen_enabled, updated_at
        ) VALUES (%s, %s, 0, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (user_id) DO NOTHING
        """,
        (
            new_id(),
            user_id,
            regen_cfg["max_capacity"],
            now,
            regen_cfg["interval_seconds"],
            regen_cfg["amount"],
            regen_cfg["enabled"],
            now,
        ),
    )
    cur.execute(
        "SELECT * FROM public.token_wallets WHERE user_id = %s FOR UPDATE",
        (user_id,),
    )
    wallet = _row_to_dict(cur)
    if not wallet:
        raise HTTPException(status_code=500, detail="Unable to initialize token wallet.")
    return wallet


def _apply_regeneration_locked(cur, wallet: Dict[str, Any], regen_cfg: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    wallet_id = wallet["wallet_id"]
    balance = int(wallet.get("balance") or 0)
    max_cap = int(regen_cfg["max_capacity"])
    interval = int(regen_cfg["interval_seconds"])
    amount = int(regen_cfg["amount"])
    enabled = bool(regen_cfg["enabled"])

    last_regen_raw = wallet.get("last_regenerated_at")
    last_regen: Optional[datetime] = None
    if isinstance(last_regen_raw, str):
        try:
            last_regen = datetime.fromisoformat(last_regen_raw.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            last_regen = None

    tokens_added = 0
    if not enabled:
        next_regen_in = 0
        progress_pct = 0
        new_last_regen = last_regen
    elif balance >= max_cap:
        # Stop regeneration cleanly once at/above max capacity
        next_regen_in = 0
        progress_pct = 100
        new_last_regen = None
    else:
        if last_regen is None:
            last_regen = now
        elapsed = max(0.0, (now - last_regen).total_seconds())
        cycles = int(elapsed // interval)
        if cycles > 0:
            raw_gain = cycles * amount
            actual_gain = min(raw_gain, max_cap - balance)
            if actual_gain > 0:
                balance += actual_gain
                tokens_added = actual_gain
                advanced_dt = last_regen + timedelta(seconds=cycles * interval)
                cycle_epoch = int(advanced_dt.replace(tzinfo=timezone.utc).timestamp())
                idem_key = f"regen:{wallet_id}:{cycle_epoch}"
                cur.execute(
                    """
                    INSERT INTO public.token_transactions (
                        transaction_id, wallet_id, transaction_type, amount, balance_after,
                        reference_type, idempotency_key, description, created_at
                    ) VALUES (
                        %s, %s, 'adjustment'::public.token_transaction_type, %s, %s,
                        'token_regeneration', %s, %s, %s
                    )
                    ON CONFLICT (idempotency_key) DO NOTHING
                    """,
                    (
                        new_id(),
                        wallet_id,
                        actual_gain,
                        balance,
                        idem_key,
                        f"Automatic token regeneration (+{actual_gain} tokens)",
                        now,
                    ),
                )
            if balance >= max_cap:
                new_last_regen = None
                next_regen_in = 0
                progress_pct = 100
            else:
                new_last_regen = last_regen + timedelta(seconds=cycles * interval)
                rem = max(0.0, interval - (now - new_last_regen).total_seconds())
                next_regen_in = max(1, int(round(rem)))
                progress_pct = min(99, max(0, int(((interval - rem) / interval) * 100)))
        else:
            new_last_regen = last_regen
            rem = max(0.0, interval - elapsed)
            next_regen_in = max(1, int(round(rem)))
            progress_pct = min(99, max(0, int((elapsed / interval) * 100)))

    cur.execute(
        """
        UPDATE public.token_wallets
        SET balance = %s,
            max_capacity = %s,
            last_regenerated_at = %s,
            regen_interval_seconds = %s,
            regen_amount = %s,
            regen_enabled = %s,
            updated_at = %s
        WHERE wallet_id = %s
        """,
        (balance, max_cap, new_last_regen, interval, amount, enabled, now, wallet_id),
    )

    is_full = balance >= max_cap
    if is_full or not enabled:
        seconds_until_full = 0
    else:
        missing = max_cap - balance
        remaining_cycles_after_next = max(0, ((missing - 1) // amount))
        seconds_until_full = next_regen_in + remaining_cycles_after_next * interval

    return {
        "wallet_id": wallet_id,
        "balance": balance,
        "max_capacity": max_cap,
        "regen_enabled": enabled,
        "regen_amount": amount,
        "regen_interval_seconds": interval,
        "is_full": is_full,
        "next_regen_in_seconds": next_regen_in,
        "seconds_until_full": seconds_until_full,
        "progress_percent": progress_pct,
        "tokens_regenerated_now": tokens_added,
        "server_time": now.replace(tzinfo=timezone.utc).isoformat(),
    }


def sync_and_get_wallet(user_id: str) -> Dict[str, Any]:
    now = utc_now_dt()
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        plan_name, regen_cfg, plan_row = _resolve_plan_and_regen(cur, user_id)
        wallet = _ensure_wallet_locked(cur, user_id, regen_cfg, now)
        state = _apply_regeneration_locked(cur, wallet, regen_cfg, now)

        cur.execute(
            """
            SELECT transaction_id, transaction_type, amount, balance_after, reference_type, description, created_at
            FROM public.token_transactions
            WHERE wallet_id = %s
            ORDER BY created_at DESC
            LIMIT 15
            """,
            (state["wallet_id"],),
        )
        txns = _rows_to_dicts(cur)
        conn.commit()

        state["plan"] = plan_name
        state["plan_details"] = {
            "plan_name": plan_name,
            "monthly_token": int(plan_row.get("monthly_token") or 0),
            "max_projects": plan_row.get("max_projects"),
            "max_generation_duration": plan_row.get("max_generation_duration"),
        }
        state["recent_transactions"] = txns
        return state
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def spend_tokens(
    user_id: str,
    amount: int,
    description: str,
    reference_type: str = "usage",
    reference_id: Optional[str] = None,
) -> Dict[str, Any]:
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Token spend amount must be positive.")

    now = utc_now_dt()
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        plan_name, regen_cfg, _ = _resolve_plan_and_regen(cur, user_id)
        wallet = _ensure_wallet_locked(cur, user_id, regen_cfg, now)
        state = _apply_regeneration_locked(cur, wallet, regen_cfg, now)

        prev_balance = state["balance"]
        max_cap = state["max_capacity"]
        if prev_balance < amount:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Insufficient tokens. Required {amount}, available {prev_balance}.",
            )

        new_balance = prev_balance - amount
        # Resume cooldown immediately if balance dropped below max capacity
        cur.execute("SELECT last_regenerated_at FROM public.token_wallets WHERE wallet_id = %s", (state["wallet_id"],))
        lr = cur.fetchone()[0]
        if prev_balance >= max_cap and new_balance < max_cap:
            lr = now
        elif new_balance < max_cap and lr is None:
            lr = now

        cur.execute(
            """
            UPDATE public.token_wallets
            SET balance = %s, last_regenerated_at = %s, updated_at = %s
            WHERE wallet_id = %s
            """,
            (new_balance, lr, now, state["wallet_id"]),
        )

        txn_type = "unlock" if reference_type == "video_unlock" else "adjustment"
        cur.execute(
            """
            INSERT INTO public.token_transactions (
                transaction_id, wallet_id, transaction_type, amount, balance_after,
                reference_type, description, created_at
            ) VALUES (
                %s, %s, %s::public.token_transaction_type, %s, %s,
                %s, %s, %s
            )
            """,
            (
                new_id(),
                state["wallet_id"],
                txn_type,
                -amount,
                new_balance,
                reference_type,
                description,
                now,
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return sync_and_get_wallet(user_id)


def topup_tokens(user_id: str, amount: int, description: str, txn_type: str = "purchase") -> Dict[str, Any]:
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Top-up amount must be positive.")

    now = utc_now_dt()
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        _, regen_cfg, _ = _resolve_plan_and_regen(cur, user_id)
        wallet = _ensure_wallet_locked(cur, user_id, regen_cfg, now)
        state = _apply_regeneration_locked(cur, wallet, regen_cfg, now)

        new_balance = state["balance"] + amount
        cur.execute("SELECT last_regenerated_at FROM public.token_wallets WHERE wallet_id = %s", (state["wallet_id"],))
        lr = cur.fetchone()[0]
        if new_balance >= state["max_capacity"]:
            lr = None

        cur.execute(
            """
            UPDATE public.token_wallets
            SET balance = %s, last_regenerated_at = %s, updated_at = %s
            WHERE wallet_id = %s
            """,
            (new_balance, lr, now, state["wallet_id"]),
        )
        cur.execute(
            """
            INSERT INTO public.token_transactions (
                transaction_id, wallet_id, transaction_type, amount, balance_after,
                reference_type, description, created_at
            ) VALUES (
                %s, %s, %s::public.token_transaction_type, %s, %s,
                'topup', %s, %s
            )
            """,
            (new_id(), state["wallet_id"], txn_type, amount, new_balance, description, now),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return sync_and_get_wallet(user_id)


def switch_membership_plan(user_id: str, plan_name: str) -> Dict[str, Any]:
    now = utc_now_dt()
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT plan_id, plan_name, monthly_token FROM public.membership_plans WHERE LOWER(plan_name) = LOWER(%s) AND is_active = true LIMIT 1",
            (plan_name.strip(),),
        )
        plan_row = cur.fetchone()
        if not plan_row:
            raise HTTPException(status_code=404, detail=f"Membership plan '{plan_name}' not found.")

        plan_id, canonical_name, monthly_token = plan_row

        # Deactivate previous active memberships for user
        cur.execute(
            "UPDATE public.user_memberships SET membership_status = 'cancelled' WHERE user_id = %s AND membership_status = 'active'",
            (user_id,),
        )
        cur.execute(
            """
            INSERT INTO public.user_memberships (
                membership_id, user_id, plan_id, start_at, membership_status, auto_renew, created_at
            ) VALUES (%s, %s, %s, %s, 'active', false, %s)
            """,
            (new_id(), user_id, plan_id, now, now),
        )

        # Grant monthly allocation only if upgrading to a paid plan with monthly_token > 0
        if int(monthly_token or 0) > 0:
            _, regen_cfg, _ = _resolve_plan_and_regen(cur, user_id)
            wallet = _ensure_wallet_locked(cur, user_id, regen_cfg, now)
            state = _apply_regeneration_locked(cur, wallet, regen_cfg, now)
            new_balance = state["balance"] + int(monthly_token)
            lr = None if new_balance >= state["max_capacity"] else now
            cur.execute(
                "UPDATE public.token_wallets SET balance = %s, last_regenerated_at = %s, updated_at = %s WHERE wallet_id = %s",
                (new_balance, lr, now, state["wallet_id"]),
            )
            cur.execute(
                """
                INSERT INTO public.token_transactions (
                    transaction_id, wallet_id, transaction_type, amount, balance_after,
                    reference_type, description, created_at
                ) VALUES (
                    %s, %s, 'monthly_grant'::public.token_transaction_type, %s, %s,
                    'membership_upgrade', %s, %s
                )
                """,
                (new_id(), state["wallet_id"], int(monthly_token), new_balance, f"{canonical_name} Plan Monthly Token Grant", now),
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return sync_and_get_wallet(user_id)


def get_onboarding_status(user_id: str) -> Dict[str, Any]:
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT onboarding_completed, onboarding_completed_at FROM public.users WHERE user_id = %s",
            (user_id,),
        )
        row = _row_to_dict(cur)
        if not row:
            return {"onboarding_completed": False, "onboarding_completed_at": None}
        return row
    finally:
        conn.close()


def set_onboarding_status(user_id: str, completed: bool) -> Dict[str, Any]:
    now = utc_now_dt() if completed else None
    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE public.users
            SET onboarding_completed = %s,
                onboarding_completed_at = %s,
                updated_at = %s
            WHERE user_id = %s
            """,
            (bool(completed), now, utc_now_dt(), user_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return get_onboarding_status(user_id)


def delete_user_account_data(user_id: str) -> int:
    """
    Remove all user-owned projects, wallet/transaction/membership/payment records,
    and the public.users row cleanly inside transactions respecting ON DELETE NO ACTION FKs.
    Returns number of projects deleted.
    """
    conn = db_repo._connect()
    project_ids: List[str] = []
    try:
        cur = conn.cursor()
        cur.execute("SELECT project_id FROM public.projects WHERE user_id = %s", (user_id,))
        project_ids = [str(r[0]) for r in cur.fetchall()]
    finally:
        conn.close()

    for pid in project_ids:
        db_repo.delete_project(pid, user_id)

    conn = db_repo._connect()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE public.story_versions SET created_by = NULL WHERE created_by = %s", (user_id,))
        cur.execute("DELETE FROM public.video_unlocks WHERE user_id = %s", (user_id,))
        cur.execute(
            "DELETE FROM public.token_transactions WHERE wallet_id IN (SELECT wallet_id FROM public.token_wallets WHERE user_id = %s)",
            (user_id,),
        )
        cur.execute("DELETE FROM public.token_wallets WHERE user_id = %s", (user_id,))
        cur.execute("DELETE FROM public.payments WHERE user_id = %s", (user_id,))
        cur.execute("DELETE FROM public.user_memberships WHERE user_id = %s", (user_id,))
        cur.execute("DELETE FROM public.audit_logs WHERE user_id = %s", (user_id,))
        cur.execute("DELETE FROM public.users WHERE user_id = %s", (user_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return len(project_ids)
