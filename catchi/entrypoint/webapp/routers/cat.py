from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException

from catchi.config import settings
from catchi.domain.cat import Cat
from catchi.domain.house import House, HouseFullError
from catchi.domain.interactions import Feed
from catchi.domain.inventory import Inventory
from catchi.domain.leveling import ProfileLevel
from catchi.domain.profile import Profile
from catchi.domain.wallet import Wallet
from catchi.entrypoint.common.adoption import register_cat
from catchi.entrypoint.common.house import get_or_create_house, read_user_house
from catchi.entrypoint.common.interactions import (
    INTERACTION_DEFAULTS,
    send_interaction,
)
from catchi.entrypoint.common.rename import rename_cat
from catchi.entrypoint.webapp._engine_result import require_engine_result
from catchi.entrypoint.webapp.cat_resolver import resolve_cat_or_404
from catchi.entrypoint.webapp.deps import (
    event_log,
    get_current_profile,
    house_hot_state_cache,
    houses_repository,
    interaction_result_bus,
    load_wallet_and_inventory,
    profiles_repository,
)
from catchi.entrypoint.webapp.schemas import (
    CatResponse,
    InteractRequest,
    InteractResponse,
    RenameRequest,
)
from catchi.entrypoint.webapp.serializers import (
    cat_to_view,
    inventory_to_view,
    level_to_view,
    wallet_to_view,
)

router = APIRouter(prefix="/api/cat", tags=["cat"])


async def _read_house(profile: Profile) -> House | None:
    return await read_user_house(
        profile,
        house_hot_state=house_hot_state_cache,
        houses_repository=houses_repository,
    )


async def _require_owned_cat(profile: Profile, cat_id: uuid.UUID) -> Cat:
    """Validate the cat belongs to the caller's house and exists in the engine."""
    house = await _read_house(profile)
    if house is None or cat_id not in house.cats:
        raise HTTPException(status_code=404, detail="cat_not_in_house")
    return await resolve_cat_or_404(cat_id)


@router.get("/{cat_id}", response_model=CatResponse)
async def get_cat(
    cat_id: uuid.UUID, profile: Profile = Depends(get_current_profile)
) -> CatResponse:
    cat = await _require_owned_cat(profile, cat_id)
    return CatResponse(cat=cat_to_view(cat))


@router.post("/adopt", response_model=CatResponse)
async def adopt_cat(
    profile: Profile = Depends(get_current_profile),
) -> CatResponse:
    house = await get_or_create_house(
        profile=profile,
        profiles_repository=profiles_repository,
        houses_repository=houses_repository,
        house_hot_state=house_hot_state_cache,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    if house is None:
        raise HTTPException(status_code=503, detail="engine_busy")

    # Capacity is enforced atomically by the engine; it raises HouseFullError
    # (→ 409) if every slot is taken. Dead cats are removed from the house by
    # DeathSideEffects, so they free their slot automatically.
    try:
        new_cat = await register_cat(
            "Whiskers",
            event_log=event_log,
            result_bus=interaction_result_bus,
            num_shards=settings.engine_num_shards,
            timeout_seconds=settings.interaction_result_timeout_seconds,
            house=house,
        )
    except HouseFullError as e:
        raise HTTPException(
            status_code=409,
            detail={"code": "house_full", "capacity": e.capacity},
        )
    if new_cat is None:
        raise HTTPException(status_code=503, detail="engine_busy")

    return CatResponse(cat=cat_to_view(new_cat))


@router.post("/interact", response_model=InteractResponse)
async def interact(
    payload: InteractRequest,
    profile: Profile = Depends(get_current_profile),
) -> InteractResponse:
    await _require_owned_cat(profile, payload.cat_id)

    # Wallet/inventory must exist so the engine can load them by id.
    wallet, inventory = await load_wallet_and_inventory(profile)

    if payload.kind == "feed":
        if payload.food_id is None:
            raise HTTPException(status_code=400, detail="food_id_required")
        interaction = Feed(food_id=payload.food_id)
    else:
        factory = INTERACTION_DEFAULTS.get(payload.kind)
        if factory is None:
            raise HTTPException(status_code=400, detail="unknown_kind")
        interaction = factory()

    result = await send_interaction(
        payload.cat_id,
        interaction,
        wallet_id=wallet.wallet_id,
        inventory_id=inventory.inventory_id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
        profile_id=profile.profile_id,
    )
    result = require_engine_result(result)

    cat = Cat(**result["cat"])
    new_wallet = Wallet(**result["wallet"])
    new_inventory = Inventory(**result["inventory"])

    level_view = None
    if result.get("total_xp") is not None:
        level_view = level_to_view(ProfileLevel(total_xp=result["total_xp"]))

    return InteractResponse(
        cat=cat_to_view(cat),
        wallet=wallet_to_view(new_wallet),
        inventory=inventory_to_view(new_inventory),
        reaction=result["reaction"],
        mood=result["mood"],
        level=level_view,
        leveled_up=bool(result.get("leveled_up", False)),
    )


@router.post("/rename", response_model=CatResponse)
async def rename(
    payload: RenameRequest,
    profile: Profile = Depends(get_current_profile),
) -> CatResponse:
    await _require_owned_cat(profile, payload.cat_id)

    result = await rename_cat(
        payload.cat_id,
        payload.name,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    result = require_engine_result(result)

    cat = Cat(**result["cat"])
    return CatResponse(cat=cat_to_view(cat))
