from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from catchi.adapters.event_log import IEventLog, compute_shard
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.adapters.interaction_bus import IInteractionResultBus
from catchi.adapters.repositories.houses import IHouseRepository
from catchi.domain.events import HouseCreationRequested
from catchi.domain.house import House

if TYPE_CHECKING:
    from catchi.adapters.repositories.profiles import IProfileRepository
    from catchi.domain.profile import Profile

logger = logging.getLogger(__name__)


async def request_house_creation(
    *,
    profile_id: uuid.UUID,
    initial_capacity: int = 1,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> House | None:
    """Ask the engine to create a new house for a profile.

    Returns the created House or None on timeout/error. The house_id is
    generated client-side and used as the shard-routing key, so the
    HouseCreationApplier in the corresponding shard worker handles the
    request.
    """
    house_id = uuid.uuid4()
    request_id = uuid.uuid4()
    shard = compute_shard(house_id, num_shards)
    await event_log.append(
        shard,
        HouseCreationRequested(
            house_id=house_id,
            at=datetime.now(tz=timezone.utc),
            request_id=request_id,
            profile_id=profile_id,
            initial_capacity=initial_capacity,
        ),
    )
    result = await result_bus.wait(request_id, timeout_seconds)
    if result is None or "house" not in result:
        return None
    return House(**result["house"])


async def read_user_house(
    profile: "Profile",
    *,
    house_hot_state: IHouseHotStateCache,
    houses_repository: IHouseRepository,
) -> House | None:
    """Resolve the user's house from existing state — does not create.

    Read order: hot state → cold storage. Returns None when the profile
    has no `house_id` or neither layer has a record. Use this from read
    endpoints (GET /api/cat, /me, etc.) where triggering a creation
    request is not appropriate. Cold-storage hits warm the cache so the
    next request reads from hot state.
    """
    if profile.house_id is None:
        return None
    cached = await house_hot_state.get(profile.house_id)
    if cached is not None:
        return cached
    try:
        cold = await houses_repository.get_by_id(profile.house_id)
    except ValueError:
        return None
    await house_hot_state.set(cold.house_id, cold)
    return cold


async def get_or_create_house(
    *,
    profile: "Profile",
    profiles_repository: "IProfileRepository",
    houses_repository: IHouseRepository,
    house_hot_state: IHouseHotStateCache,
    event_log: IEventLog,
    result_bus: IInteractionResultBus,
    num_shards: int,
    timeout_seconds: float,
) -> House | None:
    """Resolve the user's house, creating it lazily on first interaction.

    Read order: hot state → cold storage → emit HouseCreationRequested.
    On creation, profile.house_id is persisted so subsequent reads go
    straight through the cache.
    """
    if profile.house_id:
        cached = await house_hot_state.get(profile.house_id)
        if cached is not None:
            return cached
        try:
            cold = await houses_repository.get_by_id(profile.house_id)
        except ValueError:
            logger.error(
                "profile %s references house %s but it is missing from cache and cold storage",
                profile.profile_id,
                profile.house_id,
            )
            return None
        await house_hot_state.set(cold.house_id, cold)
        return cold

    house = await request_house_creation(
        profile_id=profile.profile_id,
        event_log=event_log,
        result_bus=result_bus,
        num_shards=num_shards,
        timeout_seconds=timeout_seconds,
    )
    if house is None:
        return None
    updated_profile = profile.model_copy(update={"house_id": house.house_id})
    await profiles_repository.save(updated_profile)
    return house
