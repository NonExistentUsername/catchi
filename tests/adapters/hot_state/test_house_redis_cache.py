import uuid

import pytest

from catchi.adapters.hot_state import RedisHouseHotStateCache
from catchi.domain.house import House


@pytest.fixture
def cache(redis) -> RedisHouseHotStateCache:
    return RedisHouseHotStateCache(redis)


async def test_get_missing_returns_none(cache) -> None:
    assert await cache.get(uuid.uuid4()) is None


async def test_set_then_get_roundtrips(cache) -> None:
    house = House(profile_id=uuid.uuid4())
    await cache.set(house.house_id, house)

    restored = await cache.get(house.house_id)
    assert restored is not None
    assert restored.house_id == house.house_id
    assert restored.profile_id == house.profile_id


async def test_get_treats_legacy_house_as_miss(cache, redis) -> None:
    # A pre-`profile_id` house left in Redis by an older build must read as a
    # cache miss (so callers fall back to migrated cold storage) instead of
    # raising a ValidationError and 500ing.
    house_id = uuid.uuid4()
    legacy = (
        '{"house_id": "%s", "telegram_id": 472519122, "cats": [], '
        '"max_cat_capacity": 1, "created_at": "2026-05-06T17:58:57.554553Z"}'
        % house_id
    )
    await redis.set(f"house:{house_id}", legacy)

    assert await cache.get(house_id) is None
