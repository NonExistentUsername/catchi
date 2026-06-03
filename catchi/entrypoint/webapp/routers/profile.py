from __future__ import annotations

from fastapi import APIRouter, Depends

from catchi.domain.profile import Profile
from catchi.entrypoint.webapp.cat_resolver import load_user_cats
from catchi.entrypoint.webapp.deps import (
    get_current_profile,
    get_current_telegram_id,
    load_wallet_and_inventory,
)
from catchi.entrypoint.webapp.schemas import MeResponse
from catchi.entrypoint.webapp.serializers import (
    cat_to_view,
    inventory_to_view,
    level_to_view,
    next_unlock_to_view,
    wallet_to_view,
)

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/me", response_model=MeResponse)
async def me(
    profile: Profile = Depends(get_current_profile),
    telegram_id: int = Depends(get_current_telegram_id),
) -> MeResponse:
    wallet, inventory = await load_wallet_and_inventory(profile)
    cats, max_cat_capacity = await load_user_cats(profile)

    return MeResponse(
        profile_id=profile.profile_id,
        telegram_id=telegram_id,
        cats=[cat_to_view(c) for c in cats],
        max_cat_capacity=max_cat_capacity,
        next_unlock=next_unlock_to_view(profile.level),
        wallet=wallet_to_view(wallet),
        inventory=inventory_to_view(inventory),
        level=level_to_view(profile.level),
    )
