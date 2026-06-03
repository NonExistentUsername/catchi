from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from catchi.adapters.repositories import LocalFileMemorialRepository
from catchi.domain.breed import BreedType
from catchi.domain.lifecycle import LifeStage
from catchi.domain.memorial import CatMemorial

_PROFILE_A = uuid4()


def _memorial(profile_id=_PROFILE_A, name: str = "Mochi") -> CatMemorial:
    return CatMemorial(
        cat_id=uuid4(),
        profile_id=profile_id,
        name=name,
        breed=BreedType.PERSIAN,
        born_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        died_at=datetime(2026, 2, 14, tzinfo=timezone.utc),
        lifespan_seconds=44 * 86400,
        final_stage=LifeStage.SENIOR,
        cause_of_death="old_age",
        interaction_count=120,
    )


@pytest.fixture
def repo(tmp_path: Path) -> LocalFileMemorialRepository:
    return LocalFileMemorialRepository(str(tmp_path / "memorials.json"))


async def test_add_and_list_roundtrip(repo: LocalFileMemorialRepository) -> None:
    m1 = _memorial(name="A")
    m2 = _memorial(name="B")
    await repo.add(m1)
    await repo.add(m2)

    listed = await repo.list_for(_PROFILE_A)
    names = sorted(m.name for m in listed)
    assert names == ["A", "B"]


async def test_get_returns_specific_memorial(repo: LocalFileMemorialRepository) -> None:
    m1 = _memorial(name="A")
    await repo.add(m1)

    fetched = await repo.get(_PROFILE_A, m1.cat_id)
    assert fetched is not None
    assert fetched.name == "A"


async def test_get_missing_returns_none(repo: LocalFileMemorialRepository) -> None:
    assert await repo.get(_PROFILE_A, uuid4()) is None


async def test_list_for_unknown_user_is_empty(
    repo: LocalFileMemorialRepository,
) -> None:
    assert await repo.list_for(uuid4()) == []


async def test_add_is_idempotent_for_same_cat_id(
    repo: LocalFileMemorialRepository,
) -> None:
    m = _memorial(name="A")
    await repo.add(m)
    await repo.add(m)

    listed = await repo.list_for(_PROFILE_A)
    assert len(listed) == 1


async def test_separate_users_have_separate_buckets(
    repo: LocalFileMemorialRepository,
) -> None:
    pid_a, pid_b = uuid4(), uuid4()
    a = _memorial(profile_id=pid_a, name="UserA-Cat")
    b = _memorial(profile_id=pid_b, name="UserB-Cat")
    await repo.add(a)
    await repo.add(b)

    assert [m.name for m in await repo.list_for(pid_a)] == ["UserA-Cat"]
    assert [m.name for m in await repo.list_for(pid_b)] == ["UserB-Cat"]
