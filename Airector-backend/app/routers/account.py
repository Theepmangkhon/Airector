from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.services import account_wallet_service as aws
from app.services.auth import (
    delete_supabase_auth_user,
    get_current_user,
    invalidate_token_cache_for_user,
    verify_user_password,
)

router = APIRouter(prefix="/api", tags=["Account & Token Wallet"])


class SpendTokensRequest(BaseModel):
    amount: int = Field(..., gt=0)
    description: str = Field(default="Token Usage", min_length=1, max_length=250)
    reference_type: str = Field(default="usage")
    reference_id: Optional[str] = None


class TopUpTokensRequest(BaseModel):
    amount: int = Field(..., gt=0)
    description: str = Field(default="Token Package Top-Up", min_length=1, max_length=250)


class SwitchPlanRequest(BaseModel):
    plan_name: str = Field(..., min_length=1, max_length=50)


class OnboardingUpdateRequest(BaseModel):
    completed: bool = True


class DeleteAccountRequest(BaseModel):
    current_password: str = Field(..., min_length=1)


@router.get("/wallet")
async def get_wallet(current_user: dict = Depends(get_current_user)):
    return aws.sync_and_get_wallet(current_user["user_id"])


@router.post("/wallet/spend")
async def spend_wallet_tokens(payload: SpendTokensRequest, current_user: dict = Depends(get_current_user)):
    return aws.spend_tokens(
        user_id=current_user["user_id"],
        amount=payload.amount,
        description=payload.description,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
    )


@router.post("/wallet/topup")
async def topup_wallet_tokens(payload: TopUpTokensRequest, current_user: dict = Depends(get_current_user)):
    return aws.topup_tokens(
        user_id=current_user["user_id"],
        amount=payload.amount,
        description=payload.description,
    )


@router.post("/wallet/plan")
async def switch_plan(payload: SwitchPlanRequest, current_user: dict = Depends(get_current_user)):
    return aws.switch_membership_plan(current_user["user_id"], payload.plan_name)


@router.get("/account/onboarding")
async def get_onboarding(current_user: dict = Depends(get_current_user)):
    return aws.get_onboarding_status(current_user["user_id"])


@router.post("/account/onboarding")
async def update_onboarding(payload: OnboardingUpdateRequest, current_user: dict = Depends(get_current_user)):
    return aws.set_onboarding_status(current_user["user_id"], payload.completed)


@router.post("/account/delete")
async def delete_account(payload: DeleteAccountRequest, current_user: dict = Depends(get_current_user)):
    email = current_user.get("email") or ""
    user_id = current_user["user_id"]

    if not payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is required to delete your account.",
        )

    is_valid = verify_user_password(email, payload.current_password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Please check your current password and try again.",
        )

    deleted_projects = aws.delete_user_account_data(user_id)
    delete_supabase_auth_user(user_id)
    invalidate_token_cache_for_user(user_id)

    return {
        "status": "deleted",
        "deleted_projects": deleted_projects,
        "message": "Your account and all associated projects have been permanently deleted.",
    }
