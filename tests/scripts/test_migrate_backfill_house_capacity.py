import json
import uuid
from pathlib import Path

from catchi.domain.leveling import total_xp_for_level
from scripts.migrate_backfill_house_capacity import backfill_dir


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data))


def _seed(tmp_path: Path, *, total_xp: int, capacity: int) -> str:
    house_id = str(uuid.uuid4())
    pid = str(uuid.uuid4())
    _write(
        tmp_path / "profiles.json",
        {
            pid: {
                "profile_id": pid,
                "house_id": house_id,
                "level": {"total_xp": total_xp},
            }
        },
    )
    _write(
        tmp_path / "houses.json",
        {
            house_id: {
                "house_id": house_id,
                "profile_id": pid,
                "cats": [],
                "max_cat_capacity": capacity,
            }
        },
    )
    return house_id


def _capacity(tmp_path: Path, house_id: str) -> int:
    return json.loads((tmp_path / "houses.json").read_text())[house_id][
        "max_cat_capacity"
    ]


def test_bumps_capacity_for_high_level_profile(tmp_path: Path) -> None:
    house_id = _seed(tmp_path, total_xp=total_xp_for_level(10), capacity=1)

    report = backfill_dir(tmp_path)

    assert report.houses_bumped == 1
    assert _capacity(tmp_path, house_id) == 3


def test_low_level_house_unchanged(tmp_path: Path) -> None:
    house_id = _seed(tmp_path, total_xp=0, capacity=1)

    report = backfill_dir(tmp_path)

    assert report.houses_bumped == 0
    assert _capacity(tmp_path, house_id) == 1


def test_idempotent(tmp_path: Path) -> None:
    house_id = _seed(tmp_path, total_xp=total_xp_for_level(5), capacity=1)

    first = backfill_dir(tmp_path)
    assert first.houses_bumped == 1
    assert _capacity(tmp_path, house_id) == 2

    second = backfill_dir(tmp_path)
    assert second.houses_bumped == 0
    assert _capacity(tmp_path, house_id) == 2


def test_never_lowers_capacity(tmp_path: Path) -> None:
    # An over-provisioned house (e.g. capacity already 3 at level 5) is left alone.
    house_id = _seed(tmp_path, total_xp=total_xp_for_level(5), capacity=3)

    backfill_dir(tmp_path)

    assert _capacity(tmp_path, house_id) == 3
