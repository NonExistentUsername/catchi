from __future__ import annotations

import logging
from typing import AsyncIterator

from redis.asyncio import Redis

from catchi.adapters._redis_helpers import to_str
from catchi.adapters.notification_bus.interface import (
    INotificationBus,
    LifecycleNotification,
)

logger = logging.getLogger(__name__)

_CHANNEL = "catchi:notifications"


class RedisPubSubNotificationBus(INotificationBus):
    def __init__(self, redis: Redis, channel: str = _CHANNEL):
        self._redis = redis
        self._channel = channel

    async def publish(self, notification: LifecycleNotification) -> None:
        payload = notification.model_dump_json()
        await self._redis.publish(self._channel, payload)

    async def subscribe(self) -> AsyncIterator[LifecycleNotification]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(self._channel)
        try:
            async for message in pubsub.listen():
                if message is None:
                    continue
                if message.get("type") != "message":
                    continue
                raw = to_str(message.get("data"))
                if not raw:
                    continue
                try:
                    yield LifecycleNotification.model_validate_json(raw)
                except Exception:
                    logger.warning(
                        "dropping malformed notification payload", exc_info=True
                    )
                    continue
        finally:
            try:
                await pubsub.unsubscribe(self._channel)
            except Exception:  # noqa: BLE001
                pass
            try:
                await pubsub.aclose()
            except Exception:  # noqa: BLE001
                pass
