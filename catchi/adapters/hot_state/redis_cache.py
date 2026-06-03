from __future__ import annotations

import logging
import uuid
from typing import AsyncIterator

from redis.asyncio import Redis

from catchi.adapters._redis_helpers import load_model, to_str
from catchi.adapters.hot_state.interface import IHotStateCache
from catchi.domain.cat import Cat

logger = logging.getLogger(__name__)


def _cat_key(cat_id: uuid.UUID) -> str:
    return f"cat:{cat_id}"


_KEY_PATTERN = "cat:*"
_KEY_PREFIX_LEN = len("cat:")


class RedisHotStateCache(IHotStateCache):
    def __init__(self, redis: Redis):
        self._redis = redis

    async def get(self, cat_id: uuid.UUID) -> Cat | None:
        raw = await self._redis.get(_cat_key(cat_id))
        return load_model(raw, Cat, logger=logger, key=cat_id)

    async def get_many(self, cat_ids: list[uuid.UUID]) -> dict[uuid.UUID, Cat]:
        if not cat_ids:
            return {}
        raws = await self._redis.mget([_cat_key(cid) for cid in cat_ids])
        out: dict[uuid.UUID, Cat] = {}
        for cid, raw in zip(cat_ids, raws):
            cat = load_model(raw, Cat, logger=logger, key=cid)
            if cat is not None:
                out[cid] = cat
        return out

    async def set(self, cat_id: uuid.UUID, cat: Cat) -> None:
        await self._redis.set(_cat_key(cat_id), cat.model_dump_json())

    async def delete(self, cat_id: uuid.UUID) -> None:
        await self._redis.delete(_cat_key(cat_id))

    async def iter_keys(self) -> AsyncIterator[uuid.UUID]:
        async for key in self._redis.scan_iter(match=_KEY_PATTERN):
            yield uuid.UUID(to_str(key)[_KEY_PREFIX_LEN:])
