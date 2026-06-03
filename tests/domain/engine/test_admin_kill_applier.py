import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache, RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.notification_bus import LifecycleNotification
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine import AdminKillCatApplier, DeathSideEffects
from catchi.domain.events import AdminKillCatRequested, CatDied, CatRemovedFromHouse
from catchi.domain.house import House
from catchi.domain.memorial import CatMemorial


_NUM_SHARDS = 1
_ACTOR = 7777
_OWNER = uuid.uuid4()


class _FakeMemorialRepo:
    def __init__(self) -> None:
        self.added: list[CatMemorial] = []

    async def add(self, memorial: CatMemorial) -> None:
        self.added.append(memorial)


class _FakeNotificationBus:
    def __init__(self) -> None:
        self.published: list[LifecycleNotification] = []

    async def publish(self, notification: LifecycleNotification) -> None:
        self.published.append(notification)


async def _seed_cat_with_house(redis) -> tuple[Cat, House]:
    house = House(profile_id=_OWNER, max_cat_capacity=1)
    cat = CatFactory().create_cat(name="Mochi", seed=1, house_id=house.house_id)
    house = house.add_cat(cat.cat_id)
    await RedisHotStateCache(redis).set(cat.cat_id, cat)
    await RedisHouseHotStateCache(redis).set(house.house_id, house)
    return cat, house


def _build_applier(
    redis,
    memorial_repo: _FakeMemorialRepo,
    notification_bus: _FakeNotificationBus,
) -> AdminKillCatApplier:
    side_effects = DeathSideEffects(
        memorial_repository=memorial_repo,
        notification_bus=notification_bus,
        house_hot_state=RedisHouseHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        num_shards=_NUM_SHARDS,
    )
    return AdminKillCatApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
        death_side_effects=side_effects,
    )


async def test_non_silent_kill_emits_death_event_with_admin_cause(redis) -> None:
    cat, _ = await _seed_cat_with_house(redis)
    memorial_repo = _FakeMemorialRepo()
    notification_bus = _FakeNotificationBus()
    applier = _build_applier(redis, memorial_repo, notification_bus)

    cmd = AdminKillCatRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        silent=False,
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    deaths = [e for _sid, e in events if isinstance(e, CatDied)]
    assert len(deaths) == 1
    assert deaths[0].cause == "admin"


async def test_non_silent_kill_writes_memorial_and_notifies(redis) -> None:
    cat, house = await _seed_cat_with_house(redis)
    memorial_repo = _FakeMemorialRepo()
    notification_bus = _FakeNotificationBus()
    applier = _build_applier(redis, memorial_repo, notification_bus)

    cmd = AdminKillCatRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        silent=False,
    )

    await applier.handle(cmd)

    assert len(memorial_repo.added) == 1
    assert memorial_repo.added[0].cat_id == cat.cat_id
    assert memorial_repo.added[0].cause_of_death == "admin"
    assert len(notification_bus.published) == 1
    assert notification_bus.published[0].kind == "cat_died"
    assert notification_bus.published[0].profile_id == _OWNER
    # House slot freed.
    after = await RedisHouseHotStateCache(redis).get(house.house_id)
    assert after is not None
    assert after.cats == []


async def test_silent_kill_skips_memorial_and_notification(redis) -> None:
    cat, house = await _seed_cat_with_house(redis)
    memorial_repo = _FakeMemorialRepo()
    notification_bus = _FakeNotificationBus()
    applier = _build_applier(redis, memorial_repo, notification_bus)

    cmd = AdminKillCatRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        silent=True,
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    assert any(isinstance(e, CatDied) for _sid, e in events)
    assert any(isinstance(e, CatRemovedFromHouse) for _sid, e in events)
    assert memorial_repo.added == []
    assert notification_bus.published == []
    # House slot still freed so re-adoption is unblocked.
    after = await RedisHouseHotStateCache(redis).get(house.house_id)
    assert after is not None
    assert after.cats == []


async def test_handle_returns_already_dead_for_dead_cat(redis) -> None:
    cat, _ = await _seed_cat_with_house(redis)
    dead = cat.die()
    await RedisHotStateCache(redis).set(dead.cat_id, dead)
    memorial_repo = _FakeMemorialRepo()
    notification_bus = _FakeNotificationBus()
    applier = _build_applier(redis, memorial_repo, notification_bus)

    request_id = uuid.uuid4()
    cmd = AdminKillCatRequested(
        cat_id=dead.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        silent=False,
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload == {"error": "already_dead"}
    assert memorial_repo.added == []


async def test_handle_returns_cat_missing_for_unknown_id(redis) -> None:
    memorial_repo = _FakeMemorialRepo()
    notification_bus = _FakeNotificationBus()
    applier = _build_applier(redis, memorial_repo, notification_bus)

    request_id = uuid.uuid4()
    cmd = AdminKillCatRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        silent=False,
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload == {"error": "cat_missing"}
