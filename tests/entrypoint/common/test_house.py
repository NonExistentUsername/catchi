import uuid
from datetime import datetime, timezone

import pytest

from catchi.adapters.hot_state import RedisHouseHotStateCache
from catchi.adapters.repositories import (
    LocalFileHouseRepository,
    LocalFileProfileRepository,
)
from catchi.domain.house import House
from catchi.domain.profile import Profile
from catchi.entrypoint.common.house import get_or_create_house, read_user_house


@pytest.fixture
def deps(redis, tmp_path):
    house_hot_state = RedisHouseHotStateCache(redis)
    houses_repo = LocalFileHouseRepository(str(tmp_path / "houses.json"))
    profiles_repo = LocalFileProfileRepository(str(tmp_path / "profiles.json"))
    return house_hot_state, houses_repo, profiles_repo


async def test_read_user_house_warms_cache_on_cold_hit(deps) -> None:
    house_hot_state, houses_repo, _ = deps
    house = House(
        house_id=uuid.uuid4(),
        profile_id=uuid.uuid4(),
        cats=[],
        max_cat_capacity=1,
        created_at=datetime.now(tz=timezone.utc),
    )
    await houses_repo.save(house)
    profile = Profile(house_id=house.house_id)

    # Cache is empty — first read pulls from cold storage.
    assert await house_hot_state.get(house.house_id) is None
    result = await read_user_house(
        profile, house_hot_state=house_hot_state, houses_repository=houses_repo
    )
    assert result is not None
    assert result.house_id == house.house_id

    # Cache should now be warmed.
    cached = await house_hot_state.get(house.house_id)
    assert cached is not None
    assert cached.house_id == house.house_id


async def test_read_user_house_returns_none_when_house_id_missing(deps) -> None:
    house_hot_state, houses_repo, _ = deps
    profile = Profile(house_id=None)
    assert (
        await read_user_house(
            profile, house_hot_state=house_hot_state, houses_repository=houses_repo
        )
        is None
    )


async def test_get_or_create_house_returns_none_when_referenced_house_missing(
    deps,
) -> None:
    """When profile.house_id is set but the house is missing from both hot
    state and cold storage, do NOT silently create a new house. Return None
    so the caller can surface an error.
    """
    house_hot_state, houses_repo, profiles_repo = deps
    dangling_house_id = uuid.uuid4()
    profile = Profile(house_id=dangling_house_id)

    # No event_log/result_bus needed — should return None before reaching them.
    result = await get_or_create_house(
        profile=profile,
        profiles_repository=profiles_repo,
        houses_repository=houses_repo,
        house_hot_state=house_hot_state,
        event_log=None,  # type: ignore[arg-type]
        result_bus=None,  # type: ignore[arg-type]
        num_shards=1,
        timeout_seconds=1.0,
    )
    assert result is None
