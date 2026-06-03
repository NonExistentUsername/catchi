import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.domain.engine import HouseCreationApplier
from catchi.domain.events import HouseCreated, HouseCreationRequested
from catchi.domain.house import House


_NUM_SHARDS = 1
_PROFILE_ID = uuid.uuid4()


@pytest.fixture
def applier(redis) -> HouseCreationApplier:
    return HouseCreationApplier(
        num_shards=_NUM_SHARDS,
        house_hot_state=RedisHouseHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
    )


def _cmd(*, profile_id=_PROFILE_ID, capacity: int = 1) -> HouseCreationRequested:
    return HouseCreationRequested(
        house_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        profile_id=profile_id,
        initial_capacity=capacity,
    )


async def test_handle_creates_house_in_hot_state(applier, redis) -> None:
    cmd = _cmd(capacity=1)

    await applier.handle(cmd)

    cache = RedisHouseHotStateCache(redis)
    stored = await cache.get(cmd.house_id)
    assert stored is not None
    assert stored.house_id == cmd.house_id
    assert stored.profile_id == _PROFILE_ID
    assert stored.cats == []
    assert stored.max_cat_capacity == 1


async def test_handle_appends_house_created_fact(applier, redis) -> None:
    cmd = _cmd(capacity=2)

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cmd.house_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, HouseCreated)]
    assert len(facts) == 1
    assert facts[0].house_id == cmd.house_id
    assert facts[0].profile_id == _PROFILE_ID
    assert facts[0].max_cat_capacity == 2


async def test_handle_publishes_result_to_bus(applier, redis) -> None:
    cmd = _cmd()

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(cmd.request_id, timeout_seconds=1)
    assert result is not None
    assert "house" in result
    restored = House(**result["house"])
    assert restored.house_id == cmd.house_id
    assert restored.profile_id == _PROFILE_ID


async def test_handle_is_idempotent(applier, redis) -> None:
    cmd = _cmd()

    await applier.handle(cmd)
    # Second application of the same request must not double-emit nor overwrite
    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cmd.house_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, HouseCreated)]
    assert len(facts) == 1, "duplicate HouseCreated emitted on idempotent retry"
