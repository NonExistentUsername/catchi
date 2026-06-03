from pathlib import Path
from uuid import uuid4

import pytest

from catchi.adapters.repositories import LocalFileHouseRepository
from catchi.domain.house import House


@pytest.fixture
def repo(tmp_path: Path) -> LocalFileHouseRepository:
    return LocalFileHouseRepository(str(tmp_path / "houses.json"))


async def test_save_and_get_roundtrip(repo: LocalFileHouseRepository) -> None:
    cat_id = uuid4()
    profile_id = uuid4()
    house = House(profile_id=profile_id).add_cat(cat_id)

    await repo.save(house)
    fetched = await repo.get_by_id(house.house_id)

    assert fetched.house_id == house.house_id
    assert fetched.profile_id == profile_id
    assert fetched.cats == [cat_id]
    assert fetched.max_cat_capacity == 1


async def test_get_missing_raises(repo: LocalFileHouseRepository) -> None:
    with pytest.raises(ValueError, match="House not found"):
        await repo.get_by_id(uuid4())


async def test_save_overwrites(repo: LocalFileHouseRepository) -> None:
    house = House(profile_id=uuid4())
    await repo.save(house)

    updated = house.add_cat(uuid4())
    await repo.save(updated)

    fetched = await repo.get_by_id(house.house_id)
    assert len(fetched.cats) == 1


async def test_separate_houses_persist_independently(
    repo: LocalFileHouseRepository,
) -> None:
    pid_a, pid_b = uuid4(), uuid4()
    a = House(profile_id=pid_a)
    b = House(profile_id=pid_b)

    await repo.save(a)
    await repo.save(b)

    fa = await repo.get_by_id(a.house_id)
    fb = await repo.get_by_id(b.house_id)

    assert fa.profile_id == pid_a
    assert fb.profile_id == pid_b
