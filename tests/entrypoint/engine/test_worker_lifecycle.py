import uuid
from datetime import datetime, timedelta, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache, RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.repositories import (
    LocalFileHouseRepository,
    LocalFileMemorialRepository,
    LocalFileProfileRepository,
)
from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.engine import (
    CatAdoptionApplier,
    DeathSideEffects,
    DeathWatcher,
    LifeStageWatcher,
    MoodWatcher,
    SleepWatcher,
    TickProcessor,
)
from catchi.domain.events import (
    AdoptCatRequested,
    AdoptedCat,
    CatDied,
    LifeStageAdvanced,
)
from catchi.domain.house import House
from catchi.domain.lifecycle import LifecycleConfig
from catchi.domain.needs import PassiveNeedsUpdater
from catchi.domain.profile import Profile
from catchi.entrypoint.engine.worker import ShardWorker

_NUM_SHARDS = 1


@pytest.fixture
def lifecycle_worker_factory(redis, tmp_path):
    def _build(
        *, base_lifespan_days: float = 10.0, force_death: bool = False
    ) -> ShardWorker:
        config = LifecycleConfig(base_lifespan_days=base_lifespan_days)
        rng = (lambda: 0.0) if force_death else (lambda: 0.99)
        processor = TickProcessor(
            passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
            sleep_watcher=SleepWatcher(SleepStrategy()),
            mood_watcher=MoodWatcher(),
            life_stage_watcher=LifeStageWatcher(config),
            death_watcher=DeathWatcher(config, random_source=rng),
        )
        hot_state = RedisHotStateCache(redis)
        house_hot_state = RedisHouseHotStateCache(redis)
        event_log = RedisStreamEventLog(redis)
        result_bus = RedisInteractionResultBus(redis)

        adoption_applier = CatAdoptionApplier(
            num_shards=_NUM_SHARDS,
            hot_state=hot_state,
            event_log=event_log,
            result_bus=result_bus,
        )

        memorials_repo = LocalFileMemorialRepository(str(tmp_path / "memorials.json"))
        houses_repo = LocalFileHouseRepository(str(tmp_path / "houses.json"))
        death_side_effects = DeathSideEffects(
            memorial_repository=memorials_repo,
            notification_bus=None,
            house_hot_state=house_hot_state,
            houses_repository=houses_repo,
            event_log=event_log,
            num_shards=_NUM_SHARDS,
        )

        return ShardWorker(
            shard_index=0,
            num_shards=_NUM_SHARDS,
            tick_hz=20,
            snapshot_every_n_ticks=1,
            hot_state=hot_state,
            event_log=event_log,
            snapshot_store=LocalFileSnapshotStore(tmp_path),
            tick_processor=processor,
            adoption_applier=adoption_applier,
            death_side_effects=death_side_effects,
            house_hot_state=house_hot_state,
        )

    return _build


async def test_aged_cat_advances_life_stage_through_worker_tick(
    lifecycle_worker_factory, redis, tmp_path
) -> None:
    worker = lifecycle_worker_factory()
    # Born well into adolescent territory.
    born = datetime.now(tz=timezone.utc) - timedelta(days=2)
    cat = CatFactory().create_cat(name="Mochi", seed=1, born_at=born)

    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(shard, AdoptedCat(cat_id=cat.cat_id, at=born, cat=cat))

    await worker.run_once()

    facts = [e for _sid, e in await event_log.read_after(shard, "0", count=50)]
    advances = [e for e in facts if isinstance(e, LifeStageAdvanced)]
    assert advances, "expected at least one LifeStageAdvanced"


async def test_overdue_cat_dies_writes_memorial_and_frees_house(
    lifecycle_worker_factory, redis, tmp_path
) -> None:
    worker = lifecycle_worker_factory(force_death=True)

    born = datetime.now(tz=timezone.utc) - timedelta(
        days=20
    )  # 2× lifespan, past hard cap
    profile_id = uuid.uuid4()
    house = House(profile_id=profile_id, max_cat_capacity=1)
    cat = CatFactory().create_cat(
        name="Mochi", seed=1, born_at=born, house_id=house.house_id
    )
    house = house.add_cat(cat.cat_id)
    await RedisHouseHotStateCache(redis).set(house.house_id, house)

    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(shard, AdoptedCat(cat_id=cat.cat_id, at=born, cat=cat))

    await worker.run_once()

    # CatDied was emitted.
    facts = [e for _sid, e in await event_log.read_after(shard, "0", count=50)]
    assert any(isinstance(e, CatDied) for e in facts)

    # Memorial was persisted.
    memorials_repo = LocalFileMemorialRepository(str(tmp_path / "memorials.json"))
    memorials = await memorials_repo.list_for(profile_id)
    assert len(memorials) == 1
    assert memorials[0].name == "Mochi"
    assert memorials[0].cat_id == cat.cat_id

    # House slot freed so re-adoption is unlocked.
    after_house = await RedisHouseHotStateCache(redis).get(house.house_id)
    assert after_house is not None
    assert after_house.cats == []

    # Hot state still has the dead cat for the frontend death overlay.
    cache = RedisHotStateCache(redis)
    stored = await cache.get(cat.cat_id)
    assert stored is not None
    assert stored.is_dead is True


async def test_rejected_adoption_does_not_poison_owned_map(redis, tmp_path) -> None:
    """A rejected adoption (full house) must not store None in _owned, which
    would crash subsequent ticks calling cat.is_dead on None.
    """
    hot_state = RedisHotStateCache(redis)
    house_hot_state = RedisHouseHotStateCache(redis)
    event_log = RedisStreamEventLog(redis)
    result_bus = RedisInteractionResultBus(redis)

    adoption_applier = CatAdoptionApplier(
        num_shards=_NUM_SHARDS,
        hot_state=hot_state,
        event_log=event_log,
        result_bus=result_bus,
        house_hot_state=house_hot_state,
    )

    config = LifecycleConfig()
    processor = TickProcessor(
        passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
        sleep_watcher=SleepWatcher(SleepStrategy()),
        mood_watcher=MoodWatcher(),
        life_stage_watcher=LifeStageWatcher(config),
        death_watcher=DeathWatcher(config, random_source=lambda: 0.99),
    )
    death_side_effects = DeathSideEffects(
        memorial_repository=LocalFileMemorialRepository(
            str(tmp_path / "memorials.json")
        ),
        notification_bus=None,
        house_hot_state=house_hot_state,
        houses_repository=LocalFileHouseRepository(str(tmp_path / "houses.json")),
        event_log=event_log,
        num_shards=_NUM_SHARDS,
    )
    worker = ShardWorker(
        shard_index=0,
        num_shards=_NUM_SHARDS,
        tick_hz=20,
        snapshot_every_n_ticks=1,
        hot_state=hot_state,
        event_log=event_log,
        snapshot_store=LocalFileSnapshotStore(tmp_path),
        tick_processor=processor,
        adoption_applier=adoption_applier,
        death_side_effects=death_side_effects,
        house_hot_state=house_hot_state,
    )

    # Pre-fill a house at capacity.
    existing_cat_id = uuid.uuid4()
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=1, cats=[existing_cat_id])
    await house_hot_state.set(house.house_id, house)

    # Append an AdoptCatRequested for a SECOND cat into the same house.
    new_cat_id = uuid.uuid4()
    shard = compute_shard(house.house_id, _NUM_SHARDS)
    await event_log.append(
        shard,
        AdoptCatRequested(
            house_id=house.house_id,
            cat_id=new_cat_id,
            at=datetime.now(tz=timezone.utc),
            request_id=uuid.uuid4(),
            name="Reject",
        ),
    )

    # Tick consumes the rejection — must not raise, must not stash None in _owned.
    await worker.run_once()
    assert await hot_state.get(new_cat_id) is None
    assert new_cat_id not in worker._owned

    # A second tick would crash with AttributeError on None.is_dead before the fix.
    await worker.run_once()


async def test_dead_cat_stops_emitting_events_on_subsequent_ticks(
    lifecycle_worker_factory, redis, tmp_path
) -> None:
    worker = lifecycle_worker_factory(force_death=True)

    born = datetime.now(tz=timezone.utc) - timedelta(days=20)
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=1)
    cat = CatFactory().create_cat(
        name="Mochi", seed=1, born_at=born, house_id=house.house_id
    )
    house = house.add_cat(cat.cat_id)
    await RedisHouseHotStateCache(redis).set(house.house_id, house)

    event_log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    await event_log.append(shard, AdoptedCat(cat_id=cat.cat_id, at=born, cat=cat))

    await worker.run_once()  # death happens here
    facts_before = await event_log.read_after(shard, "0", count=100)
    death_count_before = sum(1 for _sid, e in facts_before if isinstance(e, CatDied))

    await worker.run_once()
    facts_after = await event_log.read_after(shard, "0", count=100)
    death_count_after = sum(1 for _sid, e in facts_after if isinstance(e, CatDied))

    assert death_count_before == 1
    assert death_count_after == 1
