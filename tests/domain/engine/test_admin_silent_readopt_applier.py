import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache, RedisHouseHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine import AdminSilentReadoptApplier
from catchi.domain.events import (
    AdminSilentReadoptRequested,
    AdminSilentReadopted,
    AdoptedCat,
    CatAddedToHouse,
    CatDied,
    CatRemovedFromHouse,
)
from catchi.domain.house import House
from catchi.domain.profile import Profile, ProfileIdentity


_NUM_SHARDS = 1
_ACTOR = 7777
_TARGET = 1234


class _FakeProfileRepo:
    def __init__(self, profile: Profile) -> None:
        self.profile = profile
        self.saved: list[Profile] = []
        self.missing = False

    async def get_by_identity(self, provider: str, external_id: str) -> Profile:
        if self.missing:
            raise ValueError(f"{provider}:{external_id}")
        return self.profile

    async def save(self, profile: Profile) -> None:
        self.saved.append(profile)
        self.profile = profile


def _build_applier(
    redis,
    profile_repo: _FakeProfileRepo,
    snapshot_store: LocalFileSnapshotStore,
) -> AdminSilentReadoptApplier:
    return AdminSilentReadoptApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
        profile_repository=profile_repo,
        snapshot_store=snapshot_store,
        house_hot_state=RedisHouseHotStateCache(redis),
    )


async def _seed_user(redis) -> tuple[Cat, House, _FakeProfileRepo]:
    profile_id = uuid.uuid4()
    house = House(profile_id=profile_id, max_cat_capacity=1)
    old_cat = CatFactory().create_cat(name="OldFriend", seed=1, house_id=house.house_id)
    house = house.add_cat(old_cat.cat_id)
    await RedisHotStateCache(redis).set(old_cat.cat_id, old_cat)
    await RedisHouseHotStateCache(redis).set(house.house_id, house)
    profile = Profile(
        profile_id=profile_id,
        identities=[ProfileIdentity(provider="telegram", external_id=str(_TARGET))],
        wallet_id=uuid.uuid4(),
        inventory_id=uuid.uuid4(),
        house_id=house.house_id,
    )
    return old_cat, house, _FakeProfileRepo(profile)


async def test_creates_new_cat_and_swaps_house_membership(redis, tmp_path) -> None:
    _, house, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    applier = _build_applier(redis, profile_repo, snapshot_store)

    new_cat_id = uuid.uuid4()
    cmd = AdminSilentReadoptRequested(
        cat_id=new_cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    cache = RedisHotStateCache(redis)
    new_cat = await cache.get(new_cat_id)
    assert new_cat is not None
    assert new_cat.name == "Phantom"
    assert new_cat.house_id == house.house_id

    after_house = await RedisHouseHotStateCache(redis).get(house.house_id)
    assert after_house is not None
    assert after_house.cats == [new_cat_id]


async def test_purges_old_cat_when_purge_old_true(redis, tmp_path) -> None:
    old_cat, house, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    await snapshot_store.save(old_cat, last_stream_id="1-0")

    applier = _build_applier(redis, profile_repo, snapshot_store)
    cmd = AdminSilentReadoptRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    cache = RedisHotStateCache(redis)
    assert await cache.get(old_cat.cat_id) is None
    assert await snapshot_store.load_latest(old_cat.cat_id) is None


async def test_rejects_when_purge_old_false_and_house_has_cats(redis, tmp_path) -> None:
    _, house, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    applier = _build_applier(redis, profile_repo, snapshot_store)

    request_id = uuid.uuid4()
    cmd = AdminSilentReadoptRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=False,
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload is not None
    assert payload["error"]["code"] == "house_not_empty"
    # House untouched.
    after = await RedisHouseHotStateCache(redis).get(house.house_id)
    assert after is not None and len(after.cats) == 1


async def test_appends_adopted_and_audit_events_no_death(redis, tmp_path) -> None:
    old_cat, house, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    applier = _build_applier(redis, profile_repo, snapshot_store)

    new_cat_id = uuid.uuid4()
    cmd = AdminSilentReadoptRequested(
        cat_id=new_cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(house.house_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=20)

    adopted = [e for _sid, e in events if isinstance(e, AdoptedCat)]
    audits = [e for _sid, e in events if isinstance(e, AdminSilentReadopted)]
    deaths = [e for _sid, e in events if isinstance(e, CatDied)]
    added = [e for _sid, e in events if isinstance(e, CatAddedToHouse)]
    removed = [e for _sid, e in events if isinstance(e, CatRemovedFromHouse)]

    assert len(adopted) == 1
    assert adopted[0].cat.cat_id == new_cat_id
    assert len(audits) == 1
    assert audits[0].previous_cat_id == old_cat.cat_id
    assert audits[0].target_telegram_id == _TARGET
    assert deaths == []
    assert len(added) == 1
    assert added[0].source == "admin_readopt"
    assert len(removed) == 1
    assert removed[0].reason == "admin_readopt_purge"


async def test_publishes_result(redis, tmp_path) -> None:
    _, _, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    applier = _build_applier(redis, profile_repo, snapshot_store)

    request_id = uuid.uuid4()
    cmd = AdminSilentReadoptRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    cat = Cat(**result["cat"])
    assert cat.name == "Phantom"


class _RecordingHouseHotState:
    """Wraps a real house hot state but records the call order, so we can
    assert old-cat purge happens before new house publication.
    """

    def __init__(self, inner, recorder: list[str]) -> None:
        self._inner = inner
        self._rec = recorder

    async def get(self, house_id):
        return await self._inner.get(house_id)

    async def set(self, house_id, house) -> None:
        self._rec.append("house_set")
        await self._inner.set(house_id, house)

    async def delete(self, house_id) -> None:
        self._rec.append("house_delete")
        await self._inner.delete(house_id)


class _RecordingHotState:
    def __init__(self, inner, recorder: list[str]) -> None:
        self._inner = inner
        self._rec = recorder

    async def get(self, cat_id):
        return await self._inner.get(cat_id)

    async def set(self, cat_id, cat) -> None:
        self._rec.append("cat_set")
        await self._inner.set(cat_id, cat)

    async def delete(self, cat_id) -> None:
        self._rec.append("cat_delete")
        await self._inner.delete(cat_id)


async def test_old_cat_purged_before_new_house_written(redis, tmp_path) -> None:
    old_cat, house, profile_repo = await _seed_user(redis)
    snapshot_store = LocalFileSnapshotStore(tmp_path)

    order: list[str] = []
    applier = AdminSilentReadoptApplier(
        num_shards=_NUM_SHARDS,
        hot_state=_RecordingHotState(RedisHotStateCache(redis), order),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
        profile_repository=profile_repo,
        snapshot_store=snapshot_store,
        house_hot_state=_RecordingHouseHotState(RedisHouseHotStateCache(redis), order),
    )

    cmd = AdminSilentReadoptRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    # The old cat's hot-state delete must precede the new house publish.
    cat_delete_idx = order.index("cat_delete")
    house_set_idx = order.index("house_set")
    assert cat_delete_idx < house_set_idx, (
        f"old cat must be purged before new house is published, but order was {order}"
    )


async def test_returns_profile_missing_when_lookup_fails(redis, tmp_path) -> None:
    profile = Profile(
        identities=[ProfileIdentity(provider="telegram", external_id=str(_TARGET))],
        wallet_id=uuid.uuid4(),
        inventory_id=uuid.uuid4(),
    )
    profile_repo = _FakeProfileRepo(profile)
    profile_repo.missing = True
    snapshot_store = LocalFileSnapshotStore(tmp_path)
    applier = _build_applier(redis, profile_repo, snapshot_store)

    request_id = uuid.uuid4()
    cmd = AdminSilentReadoptRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        target_telegram_id=_TARGET,
        name="Phantom",
        purge_old=True,
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload == {"error": "profile_missing"}
