import asyncio
import uuid

import pytest

from catchi.adapters.notification_bus import (
    LifecycleNotification,
    RedisPubSubNotificationBus,
)


@pytest.fixture
def bus(redis):
    return RedisPubSubNotificationBus(redis)


_PID = uuid.uuid4()


async def _next(iterator, timeout: float = 1.0) -> LifecycleNotification:
    return await asyncio.wait_for(iterator.__anext__(), timeout=timeout)


async def _drain_one(bus: RedisPubSubNotificationBus, sender_coro):
    """Subscribe, then publish, then yield the first received notification."""
    iterator = bus.subscribe().__aiter__()

    # Give the subscriber a moment to register before publishing.
    async def _publish_after_subscribe():
        await asyncio.sleep(0.05)
        await sender_coro

    publish_task = asyncio.create_task(_publish_after_subscribe())
    try:
        return await _next(iterator)
    finally:
        publish_task.cancel()
        try:
            await publish_task
        except (asyncio.CancelledError, BaseException):
            pass


async def test_publish_and_receive_stage_advance(bus) -> None:
    notification = LifecycleNotification(
        kind="life_stage_advanced",
        profile_id=_PID,
        cat_name="Mochi",
        breed="Persian",
        previous_stage="kitten",
        new_stage="adolescent",
    )

    received = await _drain_one(bus, bus.publish(notification))

    assert received.kind == "life_stage_advanced"
    assert received.profile_id == _PID
    assert received.cat_name == "Mochi"
    assert received.new_stage == "adolescent"


async def test_publish_and_receive_death(bus) -> None:
    notification = LifecycleNotification(
        kind="cat_died",
        profile_id=uuid.uuid4(),
        cat_name="Mochi",
        breed="Lykoi",
        lifespan_seconds=3_888_000.0,
        cause="neglect",
    )

    received = await _drain_one(bus, bus.publish(notification))

    assert received.kind == "cat_died"
    assert received.cause == "neglect"
    assert received.lifespan_seconds == 3_888_000.0


async def test_publish_without_subscriber_does_not_block(bus) -> None:
    """Pubsub-style: publish to an empty channel must not block."""
    notification = LifecycleNotification(
        kind="cat_died",
        profile_id=uuid.uuid4(),
        cat_name="X",
        breed="Persian",
    )
    await asyncio.wait_for(bus.publish(notification), timeout=0.5)
