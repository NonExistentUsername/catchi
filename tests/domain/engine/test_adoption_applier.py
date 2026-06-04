import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache, RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.domain.cat import Cat
from catchi.domain.engine import CatAdoptionApplier
from catchi.domain.events import (
    AdoptCatRequested,
    AdoptedCat,
    CatAddedToHouse,
)
from catchi.domain.house import House

_NUM_SHARDS = 1


@pytest.fixture
def applier(redis) -> CatAdoptionApplier:
    return CatAdoptionApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
    )


@pytest.fixture
def house_aware_applier(redis) -> CatAdoptionApplier:
    return CatAdoptionApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
        house_hot_state=RedisHouseHotStateCache(redis),
    )


async def test_handle_creates_cat_in_hot_state(applier, redis) -> None:
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    await applier.handle(cmd)

    cache = RedisHotStateCache(redis)
    stored = await cache.get(cat_id)
    assert stored is not None
    assert stored.cat_id == cat_id
    assert stored.name == "Mochi"


async def test_handle_appends_adopted_cat_fact(applier, redis) -> None:
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, AdoptedCat)]
    assert len(facts) == 1
    assert facts[0].cat.cat_id == cat_id
    assert facts[0].cat.name == "Mochi"


async def test_handle_publishes_result_to_bus(applier, redis) -> None:
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "cat" in result
    restored = Cat(**result["cat"])
    assert restored.cat_id == cat_id
    assert restored.name == "Mochi"


# House-aware path tests


async def _seed_house(
    redis, *, capacity: int = 1, cats: list[uuid.UUID] | None = None
) -> House:
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=capacity)
    for cat_id in cats or []:
        house = house.add_cat(cat_id)
    cache = RedisHouseHotStateCache(redis)
    await cache.set(house.house_id, house)
    return house


async def test_house_aware_handle_creates_cat_and_updates_house(
    house_aware_applier, redis
) -> None:
    house = await _seed_house(redis, capacity=1)
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        house_id=house.house_id,
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    cat = await house_aware_applier.handle(cmd)

    assert cat is not None
    assert cat.cat_id == cat_id

    house_cache = RedisHouseHotStateCache(redis)
    updated = await house_cache.get(house.house_id)
    assert updated is not None
    assert updated.cats == [cat_id]


async def test_house_aware_handle_emits_added_to_house_fact(
    house_aware_applier, redis
) -> None:
    house = await _seed_house(redis, capacity=1)
    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        house_id=house.house_id,
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    await house_aware_applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(house.house_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    types = [type(e).__name__ for _sid, e in events]
    assert "AdoptedCat" in types
    assert "CatAddedToHouse" in types

    added = next(e for _sid, e in events if isinstance(e, CatAddedToHouse))
    assert added.house_id == house.house_id
    assert added.cat_id == cat_id
    assert added.source == "adoption"


async def test_house_aware_handle_rejects_full_house(
    house_aware_applier, redis
) -> None:
    existing_cat_id = uuid.uuid4()
    house = await _seed_house(redis, capacity=1, cats=[existing_cat_id])

    cat_id = uuid.uuid4()
    request_id = uuid.uuid4()
    cmd = AdoptCatRequested(
        house_id=house.house_id,
        cat_id=cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        name="Mochi",
    )

    cat = await house_aware_applier.handle(cmd)

    assert cat is None  # adoption rejected
    house_cache = RedisHouseHotStateCache(redis)
    after = await house_cache.get(house.house_id)
    assert after is not None
    assert after.cats == [existing_cat_id]  # unchanged

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert result["error"]["code"] == "house_full"
    assert result["error"]["capacity"] == 1


async def test_house_aware_handle_rejects_when_house_missing(
    house_aware_applier, redis
) -> None:
    cmd = AdoptCatRequested(
        house_id=uuid.uuid4(),  # never seeded
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        name="Mochi",
    )

    cat = await house_aware_applier.handle(cmd)

    assert cat is None
    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(cmd.request_id, timeout_seconds=1)
    assert result["error"]["code"] == "house_missing"
