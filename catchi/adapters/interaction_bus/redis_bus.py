from __future__ import annotations

import json
import math
import uuid
from typing import Any

from redis.asyncio import Redis

from catchi.adapters._redis_helpers import to_str
from catchi.adapters.interaction_bus.interface import IInteractionResultBus

_RESULT_TTL_SECONDS = 30


def _result_key(request_id: uuid.UUID) -> str:
    return f"interaction_result:{request_id}"


class RedisInteractionResultBus(IInteractionResultBus):
    def __init__(self, redis: Redis):
        self._redis = redis

    async def publish(self, request_id: uuid.UUID, payload: dict[str, Any]) -> None:
        key = _result_key(request_id)
        encoded = json.dumps(payload)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(key)
            pipe.rpush(key, encoded)
            pipe.expire(key, _RESULT_TTL_SECONDS)
            await pipe.execute()

    async def wait(
        self, request_id: uuid.UUID, timeout_seconds: float
    ) -> dict[str, Any] | None:
        timeout = max(1, math.ceil(timeout_seconds))
        result = await self._redis.blpop([_result_key(request_id)], timeout=timeout)
        if result is None:
            return None
        _, raw = result
        return json.loads(to_str(raw))
