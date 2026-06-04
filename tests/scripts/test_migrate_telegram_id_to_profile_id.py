import json
import uuid
from pathlib import Path

from catchi.domain.profile import default_username_for
from scripts.migrate_telegram_id_to_profile_id import migrate_dir


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data))


def _read(path: Path) -> dict:
    return json.loads(path.read_text())


def _telegram_external_ids(profile: dict) -> list[str]:
    return [
        i["external_id"]
        for i in profile.get("identities", [])
        if i["provider"] == "telegram"
    ]


def test_rekeys_profiles_and_backfills_identity(tmp_path: Path) -> None:
    profiles = tmp_path / "profiles.json"
    _write(
        profiles,
        {
            "100": {
                "telegram_id": 100,
                "wallet_id": None,
                "inventory_id": None,
                "house_id": None,
                "level": {"level": 2, "total_xp": 25},
            }
        },
    )

    report = migrate_dir(tmp_path)

    assert report.profiles_migrated == 1
    data = _read(profiles)
    assert "100" not in data
    (pid,) = list(data.keys())
    uuid.UUID(pid)  # key is now a profile_id
    entry = data[pid]
    assert entry["profile_id"] == pid
    assert "telegram_id" not in entry
    assert _telegram_external_ids(entry) == ["100"]
    # Unrelated fields are preserved.
    assert entry["level"] == {"level": 2, "total_xp": 25}
    # A stable username is persisted (derived from the new profile_id).
    assert report.usernames_backfilled == 1
    assert entry["username"] == default_username_for(uuid.UUID(pid))


def test_repoints_houses_and_memorials_to_profile_id(tmp_path: Path) -> None:
    cat_id = str(uuid.uuid4())
    house_id = str(uuid.uuid4())
    _write(tmp_path / "profiles.json", {"100": {"telegram_id": 100}})
    _write(
        tmp_path / "houses.json",
        {house_id: {"house_id": house_id, "telegram_id": 100, "cats": [cat_id]}},
    )
    _write(
        tmp_path / "memorials.json",
        {"100": [{"cat_id": cat_id, "telegram_id": 100, "name": "Mochi"}]},
    )

    migrate_dir(tmp_path)

    profiles = _read(tmp_path / "profiles.json")
    (pid,) = list(profiles.keys())

    house = _read(tmp_path / "houses.json")[house_id]
    assert house["profile_id"] == pid
    assert "telegram_id" not in house

    memorials = _read(tmp_path / "memorials.json")
    assert pid in memorials
    assert "100" not in memorials
    assert memorials[pid][0]["profile_id"] == pid
    assert "telegram_id" not in memorials[pid][0]


def test_synthesizes_profile_for_orphan_house_owner(tmp_path: Path) -> None:
    house_id = str(uuid.uuid4())
    _write(tmp_path / "profiles.json", {})
    _write(
        tmp_path / "houses.json",
        {house_id: {"house_id": house_id, "telegram_id": 555, "cats": []}},
    )

    report = migrate_dir(tmp_path)

    assert report.profiles_synthesized == 1
    profiles = _read(tmp_path / "profiles.json")
    (pid,) = list(profiles.keys())
    assert _telegram_external_ids(profiles[pid]) == ["555"]
    assert profiles[pid]["username"] == default_username_for(uuid.UUID(pid))
    assert _read(tmp_path / "houses.json")[house_id]["profile_id"] == pid


def test_is_idempotent(tmp_path: Path) -> None:
    cat_id = str(uuid.uuid4())
    house_id = str(uuid.uuid4())
    _write(tmp_path / "profiles.json", {"100": {"telegram_id": 100}})
    _write(
        tmp_path / "houses.json",
        {house_id: {"house_id": house_id, "telegram_id": 100, "cats": [cat_id]}},
    )
    _write(
        tmp_path / "memorials.json",
        {"100": [{"cat_id": cat_id, "telegram_id": 100, "name": "Mochi"}]},
    )

    migrate_dir(tmp_path)
    first = _read(tmp_path / "profiles.json")
    first_houses = _read(tmp_path / "houses.json")
    first_memorials = _read(tmp_path / "memorials.json")

    report = migrate_dir(tmp_path)

    assert report.profiles_migrated == 0
    assert report.profiles_already == 1
    # A second run leaves the stores untouched.
    assert _read(tmp_path / "profiles.json") == first
    assert _read(tmp_path / "houses.json") == first_houses
    assert _read(tmp_path / "memorials.json") == first_memorials


def test_no_files_is_a_noop(tmp_path: Path) -> None:
    report = migrate_dir(tmp_path)
    assert report.profiles_migrated == 0
    assert report.houses_migrated == 0
