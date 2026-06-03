import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.event_log import RedisStreamEventLog, compute_shard
from catchi.adapters.hot_state import RedisHotStateCache
from catchi.adapters.interaction_bus import RedisInteractionResultBus
from catchi.domain.admin import AdminCatPatch, NeedsPatch
from catchi.domain.cat import Cat, CatFactory
from catchi.domain.engine import AdminCatPatchApplier
from catchi.domain.events import AdminCatPatched, AdminCatPatchRequested
from catchi.domain.lifecycle import LifeStage


_NUM_SHARDS = 1
_ACTOR = 7777


@pytest.fixture
def applier(redis) -> AdminCatPatchApplier:
    return AdminCatPatchApplier(
        num_shards=_NUM_SHARDS,
        hot_state=RedisHotStateCache(redis),
        event_log=RedisStreamEventLog(redis),
        result_bus=RedisInteractionResultBus(redis),
    )


async def _seed_cat(redis) -> Cat:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    await RedisHotStateCache(redis).set(cat.cat_id, cat)
    return cat


async def test_handle_patches_name(applier, redis) -> None:
    cat = await _seed_cat(redis)
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(name="Pepper"),
    )

    await applier.handle(cmd)

    stored = await RedisHotStateCache(redis).get(cat.cat_id)
    assert stored is not None
    assert stored.name == "Pepper"
    assert stored.breed == cat.breed


async def test_handle_patches_partial_needs(applier, redis) -> None:
    cat = await _seed_cat(redis)
    original_thirst = cat.needs.thirst
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(needs=NeedsPatch(hunger=0.0)),
    )

    await applier.handle(cmd)

    stored = await RedisHotStateCache(redis).get(cat.cat_id)
    assert stored is not None
    assert stored.needs.hunger == 0.0
    # Other needs preserved.
    assert stored.needs.thirst == original_thirst


async def test_handle_patches_life_stage(applier, redis) -> None:
    cat = await _seed_cat(redis)
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(life_stage=LifeStage.SENIOR),
    )

    await applier.handle(cmd)

    stored = await RedisHotStateCache(redis).get(cat.cat_id)
    assert stored is not None
    assert stored.life_stage == LifeStage.SENIOR


async def test_handle_appends_patched_fact(applier, redis) -> None:
    cat = await _seed_cat(redis)
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(name="Pepper"),
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, AdminCatPatched)]
    assert len(facts) == 1
    assert facts[0].cat_id == cat.cat_id
    assert facts[0].actor_telegram_id == _ACTOR
    assert facts[0].patch.name == "Pepper"


async def test_handle_publishes_result(applier, redis) -> None:
    cat = await _seed_cat(redis)
    request_id = uuid.uuid4()
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(name="Pepper"),
    )

    await applier.handle(cmd)

    bus = RedisInteractionResultBus(redis)
    result = await bus.wait(request_id, timeout_seconds=1)
    assert result is not None
    assert "cat" in result
    restored = Cat(**result["cat"])
    assert restored.name == "Pepper"


async def test_handle_publishes_error_when_cat_missing(applier, redis) -> None:
    request_id = uuid.uuid4()
    cmd = AdminCatPatchRequested(
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(name="Pepper"),
    )

    result = await applier.handle(cmd)
    assert result is None

    bus = RedisInteractionResultBus(redis)
    payload = await bus.wait(request_id, timeout_seconds=1)
    assert payload == {"error": "cat_missing"}


async def test_empty_patch_returns_unchanged_cat(applier, redis) -> None:
    cat = await _seed_cat(redis)
    request_id = uuid.uuid4()
    cmd = AdminCatPatchRequested(
        cat_id=cat.cat_id,
        at=datetime.now(tz=timezone.utc),
        request_id=request_id,
        actor_telegram_id=_ACTOR,
        patch=AdminCatPatch(),
    )

    await applier.handle(cmd)

    log = RedisStreamEventLog(redis)
    shard = compute_shard(cat.cat_id, _NUM_SHARDS)
    events = await log.read_after(shard, "0", count=10)
    facts = [e for _sid, e in events if isinstance(e, AdminCatPatched)]
    assert facts == []
