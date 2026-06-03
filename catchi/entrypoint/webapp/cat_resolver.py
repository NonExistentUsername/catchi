from __future__ import annotations

import uuid

from fastapi import HTTPException

from catchi.config import settings
from catchi.domain.cat import Cat
from catchi.domain.profile import Profile
from catchi.entrypoint.common.cat_resolver import resolve_cat as _resolve_cat
from catchi.entrypoint.common.house import read_user_house
from catchi.entrypoint.webapp.deps import (
    cat_read_adapter,
    cats_repository,
    event_log,
    hot_state_cache,
    house_hot_state_cache,
    houses_repository,
)


async def resolve_cat(cat_id: uuid.UUID) -> Cat | None:
    return await _resolve_cat(
        cat_id,
        cat_read_adapter=cat_read_adapter,
        cats_repository=cats_repository,
        hot_state_cache=hot_state_cache,
        event_log=event_log,
        num_shards=settings.engine_num_shards,
    )


async def resolve_cat_or_404(cat_id: uuid.UUID) -> Cat:
    """Resolve a cat or raise 404 `cat_missing`."""
    cat = await resolve_cat(cat_id)
    if cat is None:
        raise HTTPException(status_code=404, detail="cat_missing")
    return cat


async def load_user_cats(profile: Profile) -> tuple[list[Cat], int]:
    """Resolve every cat in the profile's house.

    Returns (cats, max_cat_capacity); ([], 1) when the user has no house yet.
    """
    house = await read_user_house(
        profile,
        house_hot_state=house_hot_state_cache,
        houses_repository=houses_repository,
    )
    if house is None:
        return [], 1
    cats = [c for cid in house.cats if (c := await resolve_cat(cid)) is not None]
    return cats, house.max_cat_capacity
