import asyncio
import uuid

import pytest

from catchi.adapters.interaction_bus import RedisInteractionResultBus


@pytest.fixture
def bus(redis) -> RedisInteractionResultBus:
    return RedisInteractionResultBus(redis)


async def test_publish_then_wait_returns_payload(bus) -> None:
    rid = uuid.uuid4()
    await bus.publish(rid, {"reaction": "Petted", "mood": "content"})

    result = await bus.wait(rid, timeout_seconds=1)

    assert result == {"reaction": "Petted", "mood": "content"}


async def test_wait_times_out(bus) -> None:
    result = await bus.wait(uuid.uuid4(), timeout_seconds=1)
    assert result is None


async def test_wait_unblocks_when_result_arrives(bus) -> None:
    rid = uuid.uuid4()

    async def delayed_publish() -> None:
        await asyncio.sleep(0.05)
        await bus.publish(rid, {"ok": True})

    waiter = asyncio.create_task(bus.wait(rid, timeout_seconds=2))
    publisher = asyncio.create_task(delayed_publish())

    result, _ = await asyncio.gather(waiter, publisher)

    assert result == {"ok": True}


async def test_publish_overwrites_prior_result(bus) -> None:
    rid = uuid.uuid4()
    await bus.publish(rid, {"v": 1})
    await bus.publish(rid, {"v": 2})

    result = await bus.wait(rid, timeout_seconds=1)
    assert result == {"v": 2}
