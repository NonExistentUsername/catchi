import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine import CatRenameApplier
from catchi.domain.events import CatRenamed, CatRenameRequested


_NUM_SHARDS = 1


@pytest.fixture
def applier(redis) -> CatRenameApplier:
    return CatRenameApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
    )


async def _seed_cat(redis) -> Cat:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    await RedisHotStateCache(redis).set(cat.cat_id, cat)
    return cat


async def test_handle_renames_cat_in_hot_state(applier, redis) -> None:
    cat = await _seed_cat(redis)
    cmd = CatRenameRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        new_name="Pepper",
    )

    await applier.handle(cmd)

    stored = await RedisHotStateCache(redis).get(cat.cat_id)
    assert stored is not None
    assert stored.name == "Pepper"
    # Other fields preserved.
    assert stored.cat_id == cat.cat_id
    assert stored.breed == cat.breed


async def test_handle_appends_cat_renamed_fact(applier, redis) -> None:
    cat = await _seed_cat(redis)
    cmd = CatRenameRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        new_name="Pepper",
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, CatRenamed)]
    assert len(facts) == 1
    assert facts[0].cat_id == cat.cat_id
    assert facts[0].new_name == "Pepper"


async def test_handle_publishes_result_to_bus(applier, redis) -> None:
    cat = await _seed_cat(redis)
    request_id = uuid.uuid4()
    cmd = CatRenameRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        new_name="Pepper",
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "cat" in result
    restored = Cat(**result["cat"])
    assert restored.cat_id == cat.cat_id
    assert restored.name == "Pepper"


async def test_handle_publishes_error_when_cat_missing(applier, redis) -> None:
    request_id = uuid.uuid4()
    cmd = CatRenameRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        new_name="Pepper",
    )

    result = await applier.handle(cmd)
    assert result is None

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload == {"error": "cat_missing"}
