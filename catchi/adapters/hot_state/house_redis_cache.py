from __future__ import annotations

import logging
import uuid

from redis.asyncio import Redis

from catchi.adapters._redis_helpers import load_model
from catchi.adapters.hot_state.house_interface import IHouseHotStateCache
from catchi.domain.house import House

logger = logging.getLogger(__name__)


def _house_key(house_id: uuid.UUID) -> str:
    return f"house:{house_id}"


class RedisHouseHotStateCache(IHouseHotStateCache):
    def __init__(self, redis: Redis):
        self._redis = redis

    async def get(self, house_id: uuid.UUID) -> House | None:
        # A cached entry the current schema can't parse is almost always a legacy
        # record (e.g. a pre-`profile_id` house left in Redis from an older build).
        # `load_model` treats it as a cache miss (logging a warning) so callers
        # fall back to (migrated) cold storage and re-warm the cache.
        raw = await self._redis.get(_house_key(house_id))
        return load_model(raw, House, logger=logger, key=house_id)

    async def set(self, house_id: uuid.UUID, house: House) -> None:
        await self._redis.set(_house_key(house_id), house.model_dump_json())

    async def delete(self, house_id: uuid.UUID) -> None:
        await self._redis.delete(_house_key(house_id))
