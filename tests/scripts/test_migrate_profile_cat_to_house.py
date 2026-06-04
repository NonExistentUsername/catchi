import json
import uuid
from pathlib import Path

import pytest

from catchi.adapters.repositories import (
    LocalFileCatRepository,
    LocalFileHouseRepository,
    LocalFileProfileRepository,
)
from scripts.migrate_profile_cat_to_house import migrate


def _profile(profile_id: str, cat_id: str | None) -> dict:
    """A profile in the post-identity-migration shape (keyed by profile_id)."""
    return {
        "profile_id": profile_id,
        "identities": [{"provider": "telegram", "external_id": "100"}],
        "cat_id": cat_id,
        "wallet_id": None,
        "inventory_id": None,
    }


@pytest.fixture
def repos(tmp_path: Path):
    profiles_path = tmp_path / "profiles.json"
    houses_path = tmp_path / "houses.json"
    cats_path = tmp_path / "cats.json"
    return (
        LocalFileProfileRepository(str(profiles_path)),
        LocalFileHouseRepository(str(houses_path)),
        profiles_path,
        houses_path,
        LocalFileCatRepository(str(cats_path)),
        cats_path,
    )


async def test_migrates_profile_with_cat_id(repos) -> None:
    profiles_repo, houses_repo, profiles_path, houses_path, _, _ = repos
    cat_id = uuid.uuid4()
    pid = str(uuid.uuid4())
    profiles_path.write_text(json.dumps({pid: _profile(pid, str(cat_id))}))

    report = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )

    assert report.migrated == 1
    assert report.already_migrated == 0

    profiles_after = json.loads(profiles_path.read_text())
    assert profiles_after[pid]["house_id"] is not None
    # Raw cat_id remains in the JSON until the next Profile.save() call,
    # because the migration manipulates raw dicts. Loading + saving via the
    # Profile model drops the legacy key.
    assert profiles_after[pid]["cat_id"] == str(cat_id)
    profile = await profiles_repo.get_by_id(uuid.UUID(pid))
    await profiles_repo.save(profile)
    profiles_resaved = json.loads(profiles_path.read_text())
    assert "cat_id" not in profiles_resaved[pid]

    house_id = uuid.UUID(profiles_after[pid]["house_id"])
    house = await houses_repo.get_by_id(house_id)
    assert house.profile_id == uuid.UUID(pid)
    assert house.cats == [cat_id]
    assert house.max_cat_capacity == 1


async def test_skips_profile_without_cat_id(repos) -> None:
    profiles_repo, houses_repo, profiles_path, _, _, _ = repos
    pid = str(uuid.uuid4())
    profiles_path.write_text(json.dumps({pid: _profile(pid, None)}))

    report = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )

    assert report.migrated == 0
    assert report.no_cat_id == 1

    profiles_after = json.loads(profiles_path.read_text())
    assert (
        "house_id" not in profiles_after[pid]
        or profiles_after[pid].get("house_id") is None
    )


async def test_idempotent(repos) -> None:
    profiles_repo, houses_repo, profiles_path, _, _, _ = repos
    cat_id = uuid.uuid4()
    pid = str(uuid.uuid4())
    profiles_path.write_text(json.dumps({pid: _profile(pid, str(cat_id))}))

    first = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )
    assert first.migrated == 1

    second = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )
    assert second.migrated == 0
    assert second.already_migrated == 1


async def test_backfills_cat_house_id_in_cold_storage(repos, tmp_path: Path) -> None:
    profiles_repo, houses_repo, profiles_path, _, cats_repo, cats_path = repos
    cat_id = uuid.uuid4()
    pid = str(uuid.uuid4())
    profiles_path.write_text(json.dumps({pid: _profile(pid, str(cat_id))}))
    # Seed cats.json with the legacy cat record (no house_id yet).
    cats_path.write_text(
        json.dumps(
            {
                str(cat_id): {
                    "cat_id": str(cat_id),
                    "name": "Legacy",
                    "breed": "PERSIAN",
                    "personality": {
                        "neuroticism": 0.5,
                        "extraversion": 0.5,
                        "openness": 0.5,
                        "agreeableness": 0.5,
                        "conscientiousness": 0.5,
                    },
                    "needs": {"hunger": 0.5, "fun": 0.5, "energy": 0.5, "social": 0.5},
                    "is_asleep": False,
                    "is_dead": False,
                    "interaction_history": [],
                    "born_at": "2026-01-01T00:00:00+00:00",
                    "last_tick_update": "2026-01-01T00:00:00+00:00",
                    "life_stage": "kitten",
                }
            }
        )
    )

    await migrate(
        profiles_repository=profiles_repo,
        houses_repository=houses_repo,
        cats_repository=cats_repo,
    )

    profiles_after = json.loads(profiles_path.read_text())
    cats_after = json.loads(cats_path.read_text())
    assert cats_after[str(cat_id)]["house_id"] == profiles_after[pid]["house_id"]


async def test_idempotent_when_house_exists_but_profile_unmarked(repos) -> None:
    """If a previous run wrote houses.json but crashed before updating
    profiles.json, the next run must reuse the existing house — not mint a
    duplicate house with a fresh UUID.
    """
    profiles_repo, houses_repo, profiles_path, houses_path, _, _ = repos
    cat_id = uuid.uuid4()
    existing_house_id = uuid.uuid4()
    pid = str(uuid.uuid4())

    profiles_path.write_text(json.dumps({pid: _profile(pid, str(cat_id))}))
    houses_path.write_text(
        json.dumps(
            {
                str(existing_house_id): {
                    "house_id": str(existing_house_id),
                    "profile_id": pid,
                    "cats": [str(cat_id)],
                    "max_cat_capacity": 1,
                    "created_at": "2026-01-01T00:00:00+00:00",
                }
            }
        )
    )

    report = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )
    assert report.migrated == 1

    profiles_after = json.loads(profiles_path.read_text())
    houses_after = json.loads(houses_path.read_text())
    assert profiles_after[pid]["house_id"] == str(existing_house_id)
    assert len(houses_after) == 1
    assert str(existing_house_id) in houses_after


async def test_migrates_multiple_users(repos) -> None:
    profiles_repo, houses_repo, profiles_path, _, _, _ = repos
    cat_a = uuid.uuid4()
    cat_b = uuid.uuid4()
    pid_a, pid_b = str(uuid.uuid4()), str(uuid.uuid4())
    profiles_path.write_text(
        json.dumps(
            {
                pid_a: _profile(pid_a, str(cat_a)),
                pid_b: _profile(pid_b, str(cat_b)),
            }
        )
    )

    report = await migrate(
        profiles_repository=profiles_repo, houses_repository=houses_repo
    )

    assert report.migrated == 2

    profiles_after = json.loads(profiles_path.read_text())
    h1 = await houses_repo.get_by_id(uuid.UUID(profiles_after[pid_a]["house_id"]))
    h2 = await houses_repo.get_by_id(uuid.UUID(profiles_after[pid_b]["house_id"]))
    assert h1.cats == [cat_a]
    assert h2.cats == [cat_b]
    assert h1.house_id != h2.house_id
