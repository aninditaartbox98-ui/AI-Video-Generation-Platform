"""
User, Credit, and Admin API Routes
===================================
Endpoints:
  POST /users                        — create user + generate API key
  GET  /users/{user_id}              — get user profile
  GET  /users/{user_id}/usage        — usage summary (credits, jobs, avg time)
  GET  /users/{user_id}/keys         — list API key metadata
  POST /users/{user_id}/keys         — generate new API key
  DELETE /users/{user_id}/keys/{key_id} — revoke API key
  POST /users/{user_id}/credits      — add credits (admin action)
  GET  /credits/estimate             — estimate cost for a job
  GET  /admin/stats                  — system-wide stats
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import settings
from app.middleware.auth import require_api_key
from app.models.schemas import (
    ApiKeyMetadata,
    ApiKeyResponse,
    CreditAdjustRequest,
    CreditCostResponse,
    SystemStatsResponse,
    UsageSummaryResponse,
    UserCreateRequest,
    UserResponse,
)
from app.services.user.user_manager import user_manager

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# POST /users — create user
# ---------------------------------------------------------------------------

@router.post(
    "/users",
    response_model=ApiKeyResponse,
    status_code=201,
    summary="Create a new user",
    description=(
        "Creates a user account and returns their first API key. "
        "The raw key is shown **once** — store it securely."
    ),
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def create_user(request: UserCreateRequest) -> ApiKeyResponse:
    try:
        user, raw_key = user_manager.create_user(
            name=request.name,
            email=request.email,
            initial_credits=request.initial_credits,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return ApiKeyResponse(
        raw_key=raw_key,
        prefix=raw_key[:12],
        message=(
            f"User '{user.name}' created with {user.credits} credits. "
            "Store this API key — it will not be shown again."
        ),
    )


# ---------------------------------------------------------------------------
# GET /users/{user_id}
# ---------------------------------------------------------------------------

@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Get user profile",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_user(user_id: str) -> UserResponse:
    user = user_manager.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    return UserResponse(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        credits=user.credits,
        created_at=user.created_at.isoformat(),
    )


# ---------------------------------------------------------------------------
# GET /users/{user_id}/usage
# ---------------------------------------------------------------------------

@router.get(
    "/users/{user_id}/usage",
    response_model=UsageSummaryResponse,
    summary="Get usage summary for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_usage(user_id: str) -> UsageSummaryResponse:
    if user_manager.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    summary = user_manager.get_usage(user_id)
    return UsageSummaryResponse(
        user_id=summary.user_id,
        credits_remaining=summary.credits_remaining,
        credits_used=summary.credits_used,
        jobs_count=summary.jobs_count,
        avg_duration_seconds=summary.avg_duration_seconds,
    )


# ---------------------------------------------------------------------------
# GET /users/{user_id}/keys
# ---------------------------------------------------------------------------

@router.get(
    "/users/{user_id}/keys",
    response_model=list[ApiKeyMetadata],
    summary="List API keys for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def list_api_keys(user_id: str) -> list[ApiKeyMetadata]:
    if user_manager.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    keys = user_manager.get_api_keys(user_id)
    return [
        ApiKeyMetadata(
            key_id=k["key_id"],
            key_prefix=k["key_prefix"],
            created_at=k["created_at"],
            last_used=k["last_used"],
        )
        for k in keys
    ]


# ---------------------------------------------------------------------------
# POST /users/{user_id}/keys — generate new key
# ---------------------------------------------------------------------------

@router.post(
    "/users/{user_id}/keys",
    response_model=ApiKeyResponse,
    status_code=201,
    summary="Generate a new API key for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def generate_api_key(user_id: str) -> ApiKeyResponse:
    if user_manager.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    raw_key = user_manager.generate_api_key(user_id)
    return ApiKeyResponse(
        raw_key=raw_key,
        prefix=raw_key[:12],
        message="New API key generated. Store it securely — it will not be shown again.",
    )


# ---------------------------------------------------------------------------
# DELETE /users/{user_id}/keys/{key_id}
# ---------------------------------------------------------------------------

@router.delete(
    "/users/{user_id}/keys/{key_id}",
    status_code=204,
    summary="Revoke an API key",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def revoke_api_key(user_id: str, key_id: str) -> None:
    deleted = user_manager.revoke_api_key(key_id=key_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="API key not found.")


# ---------------------------------------------------------------------------
# POST /users/{user_id}/credits — add credits
# ---------------------------------------------------------------------------

@router.post(
    "/users/{user_id}/credits",
    summary="Add credits to a user account",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def add_credits(user_id: str, request: CreditAdjustRequest) -> dict:
    if user_manager.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    new_balance = user_manager.add_credits(user_id=user_id, amount=request.amount)
    return {"user_id": user_id, "credits_added": request.amount, "new_balance": new_balance}


# ---------------------------------------------------------------------------
# GET /credits/estimate
# ---------------------------------------------------------------------------

@router.get(
    "/credits/estimate",
    response_model=CreditCostResponse,
    summary="Estimate credit cost for a video job",
    description="Returns the credit cost for a given scene count and whether the user can afford it.",
    tags=["Credits"],
)
async def estimate_credits(
    scene_count: int = Query(default=3, ge=1, le=10),
    user_id: str | None = Query(default=None),
) -> CreditCostResponse:
    total_cost = scene_count * settings.CREDITS_PER_SCENE
    credits_remaining = None
    can_afford = None

    if user_id:
        user = user_manager.get_user(user_id)
        if user:
            credits_remaining = user.credits
            can_afford = user.credits >= total_cost

    return CreditCostResponse(
        scene_count=scene_count,
        credits_per_scene=settings.CREDITS_PER_SCENE,
        total_cost=total_cost,
        credits_remaining=credits_remaining,
        can_afford=can_afford,
    )


# ---------------------------------------------------------------------------
# GET /admin/stats
# ---------------------------------------------------------------------------

@router.get(
    "/admin/stats",
    response_model=SystemStatsResponse,
    summary="System-wide statistics (admin)",
    tags=["Admin"],
    dependencies=[Depends(require_api_key)],
)
async def get_system_stats() -> SystemStatsResponse:
    stats = user_manager.get_stats()
    return SystemStatsResponse(
        total_jobs=stats.total_jobs,
        active_jobs=stats.active_jobs,
        failed_jobs=stats.failed_jobs,
        done_jobs=stats.done_jobs,
        total_users=stats.total_users,
        failure_rate=stats.failure_rate,
    )
