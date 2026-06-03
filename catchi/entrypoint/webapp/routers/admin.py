from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from catchi.config import settings
from catchi.domain.admin import AdminCatPatch
from catchi.domain.cat import Cat
from catchi.domain.profile import get_profile_for_telegram
from catchi.entrypoint.common.admin import (
    admin_kill_cat,
    admin_patch_cat,
    admin_silent_readopt,
)
from catchi.entrypoint.common.house import read_user_house
from catchi.entrypoint.webapp._engine_result import require_engine_result
from catchi.entrypoint.webapp.cat_resolver import resolve_cat_or_404
from catchi.entrypoint.webapp.deps import (
    event_log,
    get_current_admin_telegram_id,
    house_hot_state_cache,
    houses_repository,
    interaction_result_bus,
    profiles_repository,
)
from catchi.entrypoint.webapp.schemas import (
    AdminKillRequest,
    AdminProfileResponse,
    AdminReadoptRequest,
    CatResponse,
)
from catchi.entrypoint.webapp.serializers import cat_to_view

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/cat/{cat_id}", response_model=CatResponse)
async def inspect_cat(
    cat_id: uuid.UUID,
    _actor: int = Depends(get_current_admin_telegram_id),
) -> CatResponse:
    cat = await resolve_cat_or_404(cat_id)
    return CatResponse(cat=cat_to_view(cat))


@router.get("/profile/{target_telegram_id}", response_model=AdminProfileResponse)
async def inspect_profile(
    target_telegram_id: int,
    _actor: int = Depends(get_current_admin_telegram_id),
) -> AdminProfileResponse:
    profile = await get_profile_for_telegram(profiles_repository, target_telegram_id)
    house = await read_user_house(
        profile,
        house_hot_state=house_hot_state_cache,
        houses_repository=houses_repository,
    )
    cat_id = house.cats[0] if house is not None and house.cats else None
    return AdminProfileResponse(telegram_id=target_telegram_id, cat_id=cat_id)


@router.post("/cat/{cat_id}", response_model=CatResponse)
async def patch_cat(
    cat_id: uuid.UUID,
    payload: AdminCatPatch,
    actor: int = Depends(get_current_admin_telegram_id),
) -> CatResponse:
    await resolve_cat_or_404(cat_id)
    result = await admin_patch_cat(
        cat_id,
        payload,
        actor_telegram_id=actor,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    result = require_engine_result(result)
    cat = Cat(**result["cat"])
    return CatResponse(cat=cat_to_view(cat))


@router.post("/cat/{cat_id}/kill", response_model=CatResponse)
async def kill_cat(
    cat_id: uuid.UUID,
    payload: AdminKillRequest,
    actor: int = Depends(get_current_admin_telegram_id),
) -> CatResponse:
    await resolve_cat_or_404(cat_id)
    result = await admin_kill_cat(
        cat_id,
        silent=payload.silent,
        actor_telegram_id=actor,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    result = require_engine_result(result)
    cat = Cat(**result["cat"])
    return CatResponse(cat=cat_to_view(cat))


@router.post("/profile/{target_telegram_id}/readopt", response_model=CatResponse)
async def silent_readopt(
    target_telegram_id: int,
    payload: AdminReadoptRequest,
    actor: int = Depends(get_current_admin_telegram_id),
) -> CatResponse:
    result = await admin_silent_readopt(
        target_telegram_id,
        name=payload.name,
        purge_old=payload.purge_old,
        actor_telegram_id=actor,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    result = require_engine_result(result)
    cat = Cat(**result["cat"])
    return CatResponse(cat=cat_to_view(cat))
