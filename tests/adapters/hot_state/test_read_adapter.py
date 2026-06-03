import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import (
    CatReadAdapter,
    RedisHotStateCache,
)
from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.events import (
    HouseCreated,
    HouseCreationRequested,
    InteractionOccurred,
    WentToSleep,
)
from catchi.domain.interactions import Pet
from catchi.domain.needs import PassiveNeedsUpdater
from catchi.domain.reactions import Petted


_NUM_SHARDS = 4


@pytest.fixture
def adapter(redis, tmp_path) -> CatReadAdapter:
    cache = RedisHotStateCache(redis)
    snapshots = LocalFileSnapshotStore(tmp_path)
    event_log = RedisStreamEventLog(redis)
    passive = PassiveCatUpdater(PassiveNeedsUpdater())
    return CatReadAdapter(cache, snapshots, event_log, passive, _NUM_SHARDS)


async def test_get_returns_cache_hit_without_recovery(adapter, redis) -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    cache = RedisHotStateCache(redis)
    await cache.set(cat.cat_id, cat)

    result = await adapter.get(cat.cat_id)

    assert result is not None
    assert result.cat_id == cat.cat_id


async def test_get_returns_none_when_no_snapshot_and_cache_miss(adapter) -> None:
    assert await adapter.get(uuid.uuid4()) is None


async def test_get_recovers_from_snapshot_and_replays_events(
    adapter, redis, tmp_path
) -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    snapshots = LocalFileSnapshotStore(tmp_path)
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)

    await snapshots.save(cat, last_stream_id="0")
    await event_log.append(
        shard,
        InteractionOccurred(
            cat_id=cat.cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=uuid.uuid4(),
            interaction=Pet(duration_seconds=5.0),
            reaction=Petted(happiness_increase=0.1),
        ),
    )
    await event_log.append(
        shard, WentToSleep(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc))
    )

    result = await adapter.get(cat.cat_id)

    assert result is not None
    assert result.is_asleep is True
    assert len(result.interaction_history) == len(cat.interaction_history) + 1


async def test_get_populates_cache_on_recovery(adapter, redis, tmp_path) -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    snapshots = LocalFileSnapshotStore(tmp_path)
    await snapshots.save(cat, last_stream_id="0")

    await adapter.get(cat.cat_id)

    cache = RedisHotStateCache(redis)
    assert await cache.get(cat.cat_id) is not None


async def test_recovery_skips_house_events_in_same_shard(
    adapter, redis, tmp_path
) -> None:
    """House-scoped events have no cat_id; the recovery loop must skip them
    rather than crashing with AttributeError."""
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    snapshots = LocalFileSnapshotStore(tmp_path)
    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)

    await snapshots.save(cat, last_stream_id="0")
    # Pollute the same shard with house events that have no cat_id.
    await event_log.append(
        shard,
        HouseCreationRequested(
            house_id=uuid.uuid4(),
            at=datetime.now(tz=timezone.utc),
            request_id=uuid.uuid4(),
            profile_id=uuid.uuid4(),
        ),
    )
    await event_log.append(
        shard,
        HouseCreated(
            house_id=uuid.uuid4(),
            at=datetime.now(tz=timezone.utc),
            request_id=uuid.uuid4(),
            profile_id=uuid.uuid4(),
            max_cat_capacity=1,
        ),
    )
    # And a real cat event so we can confirm replay still applied.
    await event_log.append(
        shard, WentToSleep(cat_id=cat.cat_id, at=datetime.now(tz=timezone.utc))
    )

    result = await adapter.get(cat.cat_id)

    assert result is not None
    assert result.is_asleep is True
