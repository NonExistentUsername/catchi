import uuid

import pytest

from catchi.adapters.hot_state import RedisHotStateCache
from catchi.domain.cat import CatFactory


@pytest.fixture
def cache(redis) -> RedisHotStateCache:
    return RedisHotStateCache(redis)


async def test_get_missing_returns_none(cache) -> None:
    assert await cache.get(uuid.uuid4()) is None


async def test_set_then_get_roundtrips(cache) -> None:
    cat_id = uuid.uuid4()
    cat = CatFactory().create_cat(name="Mochi", new_cat_id=cat_id, seed=1)

    await cache.set(cat_id, cat)
    restored = await cache.get(cat_id)

    assert restored is not None
    assert restored.cat_id == cat.cat_id
    assert restored.name == cat.name
    assert restored.breed == cat.breed


async def test_delete_removes_entry(cache) -> None:
    cat_id = uuid.uuid4()
    cat = CatFactory().create_cat(name="Mochi", new_cat_id=cat_id, seed=1)

    await cache.set(cat_id, cat)
    await cache.delete(cat_id)

    assert await cache.get(cat_id) is None


async def test_iter_keys_yields_all_cats(cache) -> None:
    cat_ids = [uuid.uuid4() for _ in range(3)]
    for cid in cat_ids:
        await cache.set(cid, CatFactory().create_cat(name="x", new_cat_id=cid, seed=1))

    seen = {cid async for cid in cache.iter_keys()}

    assert seen == set(cat_ids)


async def test_get_treats_incompatible_entry_as_miss(cache, redis) -> None:
    # A legacy/incompatible cached cat must not crash reads — it reads as a miss
    # so the caller recovers from the snapshot/event log and re-warms.
    cat_id = uuid.uuid4()
    await redis.set(f"cat:{cat_id}", '{"cat_id": "not-a-uuid", "bogus": true}')
    assert await cache.get(cat_id) is None


async def test_get_many_skips_incompatible_entries(cache, redis) -> None:
    good_id = uuid.uuid4()
    bad_id = uuid.uuid4()
    await cache.set(
        good_id, CatFactory().create_cat(name="ok", new_cat_id=good_id, seed=1)
    )
    await redis.set(f"cat:{bad_id}", "{}")

    out = await cache.get_many([good_id, bad_id])

    assert good_id in out
    assert bad_id not in out
