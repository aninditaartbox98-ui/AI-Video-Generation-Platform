"""
User, Credit, and Admin API Routes
===================================
IMPORTANT: /users/me* routes MUST be declared before /users/{user_id}* routes.
FastAPI matches routes in registration order — if {user_id} comes first,
the literal string "me" gets matched as a user_id.

Endpoints:
  POST /users                           — create user + generate API key
  GET  /users/me                        — get current user profile (per-user key)
  GET  /users/me/usage                  — current user usage summary
  GET  /users/me/keys                   — current user API keys
  POST /users/me/keys                   — generate new key for current user
  DELETE /users/me/keys/{key_id}        — revoke key for current user
  GET  /users/{user_id}                 — get user profile by ID
  GET  /users/{user_id}/usage           — usage summary by user ID
  GET  /users/{user_id}/keys            — list API keys by user ID
  POST /users/{user_id}/keys            — generate new key by user ID
  DELETE /users/{user_id}/keys/{key_id} — revoke key by user ID
  POST /users/{user_id}/credits         — add credits (admin action)
  GET  /credits/estimate                — estimate cost for a job
  GET  /admin/stats                     — system-wide stats
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.core.config import settings
from app.middleware.auth import require_api_key, get_current_user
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


def _require_admin(request: Request) -> None:
    if get_current_user(request) is not None:
        raise HTTPException(status_code=403, detail="Admin access required.")


def _require_self_or_admin(request: Request, user_id: str) -> None:
    user = get_current_user(request)
    if user is not None and user.user_id != user_id:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")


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
async def create_user(request: UserCreateRequest, http_request: Request) -> ApiKeyResponse:
    _require_admin(http_request)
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
# /users/me* — current user endpoints (MUST come before /users/{user_id})
# ---------------------------------------------------------------------------

@router.get(
    "/users/me",
    response_model=UserResponse,
    summary="Get current user profile",
    description="Returns the authenticated user's profile when using a per-user API key.",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_current_user_profile(request: Request) -> UserResponse:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Per-user API key required for this endpoint.",
        )
    return UserResponse(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        credits=user.credits,
        created_at=user.created_at.isoformat(),
    )


@router.get(
    "/users/me/usage",
    response_model=UsageSummaryResponse,
    summary="Get usage summary for the current user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_current_user_usage(request: Request) -> UsageSummaryResponse:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Per-user API key required for this endpoint.",
        )
    summary = user_manager.get_usage(user.user_id)
    return UsageSummaryResponse(
        user_id=summary.user_id,
        credits_remaining=summary.credits_remaining,
        credits_used=summary.credits_used,
        jobs_count=summary.jobs_count,
        avg_duration_seconds=summary.avg_duration_seconds,
    )


@router.get(
    "/users/me/keys",
    response_model=list[ApiKeyMetadata],
    summary="List API keys for the current user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def list_current_user_api_keys(request: Request) -> list[ApiKeyMetadata]:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Per-user API key required for this endpoint.",
        )
    keys = user_manager.get_api_keys(user.user_id)
    return [
        ApiKeyMetadata(
            key_id=k["key_id"],
            key_prefix=k["key_prefix"],
            created_at=k["created_at"],
            last_used=k["last_used"],
        )
        for k in keys
    ]


@router.post(
    "/users/me/keys",
    response_model=ApiKeyResponse,
    status_code=201,
    summary="Generate a new API key for the current user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def generate_current_user_api_key(request: Request) -> ApiKeyResponse:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Per-user API key required for this endpoint.",
        )
    raw_key = user_manager.generate_api_key(user.user_id)
    return ApiKeyResponse(
        raw_key=raw_key,
        prefix=raw_key[:12],
        message="New API key generated. Store it securely — it will not be shown again.",
    )


@router.delete(
    "/users/me/keys/{key_id}",
    status_code=204,
    summary="Revoke an API key for the current user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def revoke_current_user_api_key(key_id: str, request: Request) -> None:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Per-user API key required for this endpoint.",
        )
    deleted = user_manager.revoke_api_key(key_id=key_id, user_id=user.user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="API key not found.")


# ---------------------------------------------------------------------------
# /users/{user_id}* — admin/explicit user ID endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Get user profile by ID",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_user(user_id: str, http_request: Request) -> UserResponse:
    _require_self_or_admin(http_request, user_id)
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


@router.get(
    "/users/{user_id}/usage",
    response_model=UsageSummaryResponse,
    summary="Get usage summary for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def get_usage(user_id: str, http_request: Request) -> UsageSummaryResponse:
    _require_self_or_admin(http_request, user_id)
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


@router.get(
    "/users/{user_id}/keys",
    response_model=list[ApiKeyMetadata],
    summary="List API keys for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def list_api_keys(user_id: str, http_request: Request) -> list[ApiKeyMetadata]:
    _require_self_or_admin(http_request, user_id)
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


@router.post(
    "/users/{user_id}/keys",
    response_model=ApiKeyResponse,
    status_code=201,
    summary="Generate a new API key for a user",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def generate_api_key(user_id: str, http_request: Request) -> ApiKeyResponse:
    _require_self_or_admin(http_request, user_id)
    if user_manager.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    raw_key = user_manager.generate_api_key(user_id)
    return ApiKeyResponse(
        raw_key=raw_key,
        prefix=raw_key[:12],
        message="New API key generated. Store it securely — it will not be shown again.",
    )


@router.delete(
    "/users/{user_id}/keys/{key_id}",
    status_code=204,
    summary="Revoke an API key",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def revoke_api_key(user_id: str, key_id: str, http_request: Request) -> None:
    _require_self_or_admin(http_request, user_id)
    deleted = user_manager.revoke_api_key(key_id=key_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="API key not found.")


@router.post(
    "/users/{user_id}/credits",
    summary="Add credits to a user account",
    tags=["Users"],
    dependencies=[Depends(require_api_key)],
)
async def add_credits(user_id: str, request: CreditAdjustRequest, http_request: Request) -> dict:
    _require_admin(http_request)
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
    dependencies=[Depends(require_api_key)],
)
async def estimate_credits(
    http_request: Request,
    scene_count: int = Query(default=3, ge=1, le=10),
    user_id: str | None = Query(default=None),
) -> CreditCostResponse:
    total_cost = scene_count * settings.CREDITS_PER_SCENE
    credits_remaining = None
    can_afford = None

    if user_id:
        _require_self_or_admin(http_request, user_id)
        u = user_manager.get_user(user_id)
        if u:
            credits_remaining = u.credits
            can_afford = u.credits >= total_cost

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
async def get_system_stats(http_request: Request) -> SystemStatsResponse:
    _require_admin(http_request)
    stats = user_manager.get_stats()
    return SystemStatsResponse(
        total_jobs=stats.total_jobs,
        active_jobs=stats.active_jobs,
        failed_jobs=stats.failed_jobs,
        done_jobs=stats.done_jobs,
        total_users=stats.total_users,
        failure_rate=stats.failure_rate,
    )
