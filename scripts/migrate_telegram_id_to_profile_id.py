"""One-shot migration from Telegram-keyed identity to `profile_id` identity.

Separates the internal account key (`profile_id`) from the external Telegram
identity so other platforms (Discord, web) can attach later. Rewrites the local
JSON stores:

  - profiles.json: re-key each entry from `telegram_id` to a freshly minted
    `profile_id`; add `identities: [{provider:"telegram", external_id:<tg>}]` and
    drop the `telegram_id` field. Other keys (wallet_id/inventory_id/house_id/
    level, and any legacy `cat_id`) are preserved untouched.
  - houses.json: replace each house's `telegram_id` with the owner's `profile_id`
    (minting a profile on the fly for any owner missing from profiles.json).
  - memorials.json: re-key buckets from `telegram_id` to `profile_id` and set
    each memorial's `profile_id`.

Cats/snapshots need no change — they key by `house_id` (a UUID), already
platform-agnostic.

Idempotent: already-migrated entries (profiles carrying `identities`, houses
carrying `profile_id`, memorial buckets keyed by a UUID) are left as-is. Run
this BEFORE `migrate_profile_cat_to_house.py`.

Run from the repo root:
    poetry run python scripts/migrate_telegram_id_to_profile_id.py
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from catchi.adapters.repositories._atomic_write import atomic_write_text
from catchi.config import settings
from catchi.domain.profile import default_username_for

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MigrationReport:
    profiles_migrated: int
    profiles_already: int
    houses_migrated: int
    memorial_buckets_migrated: int
    profiles_synthesized: int
    usernames_backfilled: int


def _backfill_username(raw: dict, pid: str) -> bool:
    """Persist a stable default `username` when absent. Returns True if one was set.

    Once `profile_id` is durable, the username is derived from it deterministically;
    persisting it here makes the display name durable in cold storage too (visible to
    `model_dump(exclude_unset=...)` and to the leaderboard rebuild).
    """
    if raw.get("username"):
        return False
    raw["username"] = default_username_for(uuid.UUID(pid))
    return True


def _read(path: Path) -> dict:
    try:
        with open(path, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _write(path: Path, data: dict) -> None:
    if not data:
        return
    atomic_write_text(str(path), json.dumps(data, indent=4))


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def migrate_data(
    *, profiles: dict, houses: dict, memorials: dict
) -> tuple[dict, dict, dict, MigrationReport]:
    """Pure transform over the three stores. Returns the rewritten stores."""
    tg_to_pid: dict[str, str] = {}
    new_profiles: dict[str, dict] = {}
    profiles_migrated = 0
    profiles_already = 0
    synthesized = 0
    usernames_backfilled = 0

    for key, raw in profiles.items():
        if "identities" in raw or "profile_id" in raw:
            pid = str(raw.get("profile_id") or key)
            raw["profile_id"] = pid
            usernames_backfilled += _backfill_username(raw, pid)
            new_profiles[pid] = raw
            for ident in raw.get("identities", []):
                if ident.get("provider") == "telegram":
                    tg_to_pid[str(ident["external_id"])] = pid
            profiles_already += 1
            continue

        tg_str = str(raw.get("telegram_id", key))
        pid = str(uuid.uuid4())
        raw.pop("telegram_id", None)
        raw["profile_id"] = pid
        raw["identities"] = [{"provider": "telegram", "external_id": tg_str}]
        usernames_backfilled += _backfill_username(raw, pid)
        new_profiles[pid] = raw
        tg_to_pid[tg_str] = pid
        profiles_migrated += 1

    def pid_for_telegram(tg_str: str) -> str:
        nonlocal synthesized, usernames_backfilled
        if tg_str not in tg_to_pid:
            pid = str(uuid.uuid4())
            new_profiles[pid] = {
                "profile_id": pid,
                "username": default_username_for(uuid.UUID(pid)),
                "identities": [{"provider": "telegram", "external_id": tg_str}],
                "wallet_id": None,
                "inventory_id": None,
                "house_id": None,
                "level": {"level": 1, "total_xp": 0},
            }
            tg_to_pid[tg_str] = pid
            synthesized += 1
            usernames_backfilled += 1
        return tg_to_pid[tg_str]

    houses_migrated = 0
    for raw in houses.values():
        if "profile_id" in raw and "telegram_id" not in raw:
            continue
        tg = raw.pop("telegram_id", None)
        if tg is not None:
            raw["profile_id"] = pid_for_telegram(str(tg))
            houses_migrated += 1

    new_memorials: dict[str, list] = {}
    buckets_migrated = 0
    for key, bucket in memorials.items():
        if _is_uuid(key):
            new_memorials.setdefault(key, []).extend(bucket)
            continue
        pid = pid_for_telegram(str(key))
        for memorial in bucket:
            memorial.pop("telegram_id", None)
            memorial["profile_id"] = pid
        new_memorials.setdefault(pid, []).extend(bucket)
        buckets_migrated += 1

    report = MigrationReport(
        profiles_migrated=profiles_migrated,
        profiles_already=profiles_already,
        houses_migrated=houses_migrated,
        memorial_buckets_migrated=buckets_migrated,
        profiles_synthesized=synthesized,
        usernames_backfilled=usernames_backfilled,
    )
    return new_profiles, houses, new_memorials, report


def migrate_dir(data_dir: Path) -> MigrationReport:
    profiles_path = data_dir / "profiles.json"
    houses_path = data_dir / "houses.json"
    memorials_path = data_dir / "memorials.json"

    new_profiles, new_houses, new_memorials, report = migrate_data(
        profiles=_read(profiles_path),
        houses=_read(houses_path),
        memorials=_read(memorials_path),
    )

    _write(profiles_path, new_profiles)
    _write(houses_path, new_houses)
    _write(memorials_path, new_memorials)
    return report


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    report = migrate_dir(Path(settings.data_dir))
    logger.info(
        "identity migration complete: profiles_migrated=%d already=%d "
        "synthesized=%d houses=%d memorial_buckets=%d usernames_backfilled=%d",
        report.profiles_migrated,
        report.profiles_already,
        report.profiles_synthesized,
        report.houses_migrated,
        report.memorial_buckets_migrated,
        report.usernames_backfilled,
    )


if __name__ == "__main__":
    main()
