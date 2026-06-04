"""One-shot migration from `profile.cat_id` ownership to `house.cats` ownership.

For each profile that carries a `cat_id` but no `house_id`:
  - Mint a fresh `house_id`.
  - Save a `House` record (cats=[cat_id], max_cat_capacity=1) to `houses.json`.
  - Set `profile.house_id` in `profiles.json` (the legacy `cat_id` JSON key is
    no longer in the Profile model, so the next save by the running app
    drops it; the migration just adds `house_id`).
  - Backfill `cat.house_id` in `cats.json` for the existing cat record so
    DeathSideEffects and other reverse lookups work without a profile hop.

Idempotent: profiles that already have `house_id` are skipped.

Assumes profiles are already keyed by `profile_id` (run
`migrate_telegram_id_to_profile_id.py` first) — house ownership is set from the
profile's `profile_id`.

Run from the repo root:
    poetry run python scripts/migrate_profile_cat_to_house.py
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from catchi.adapters.repositories import (
    LocalFileCatRepository,
    LocalFileHouseRepository,
    LocalFileProfileRepository,
)
from catchi.config import settings
from catchi.domain.house import House

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MigrationReport:
    migrated: int
    already_migrated: int
    no_cat_id: int


def _existing_house_id_for(houses_data: dict, cat_id: uuid.UUID) -> uuid.UUID | None:
    """Return the house_id that already owns this cat, if any.

    A previous run may have crashed after writing the house but before
    updating the profile. Reusing that house keeps the migration idempotent
    instead of minting a duplicate.
    """
    cat_id_str = str(cat_id)
    for house_id_str, raw in houses_data.items():
        if cat_id_str in raw.get("cats", []):
            return uuid.UUID(house_id_str)
    return None


async def migrate(
    *,
    profiles_repository: LocalFileProfileRepository,
    houses_repository: LocalFileHouseRepository,
    cats_repository: LocalFileCatRepository | None = None,
) -> MigrationReport:
    profiles_data = (
        profiles_repository._read_json_file()
    )  # noqa: SLF001 — script-level direct access
    houses_data = houses_repository._read_json_file()  # noqa: SLF001
    cats_data = (
        cats_repository._read_json_file() if cats_repository else None
    )  # noqa: SLF001
    migrated = 0
    already_migrated = 0
    no_cat_id = 0

    # Per-profile writes are intentional: if the script is killed mid-run,
    # already-migrated profiles stay migrated. Re-runs find existing houses
    # by cat_id (see _existing_house_id_for) and don't mint duplicates.
    for profile_key, raw in list(profiles_data.items()):
        if raw.get("house_id"):
            already_migrated += 1
            continue

        cat_id_str = raw.get("cat_id")
        if not cat_id_str:
            no_cat_id += 1
            continue

        cat_id = uuid.UUID(cat_id_str)
        profile_id = uuid.UUID(str(raw.get("profile_id", profile_key)))

        existing_house_id = _existing_house_id_for(houses_data, cat_id)
        if existing_house_id is not None:
            house_id = existing_house_id
        else:
            house = House(
                house_id=uuid.uuid4(),
                profile_id=profile_id,
                cats=[cat_id],
                max_cat_capacity=1,
                created_at=datetime.now(tz=timezone.utc),
            )
            await houses_repository.save(house)
            houses_data[str(house.house_id)] = house.model_dump(mode="json")
            house_id = house.house_id

        raw["house_id"] = str(house_id)
        profiles_data[profile_key] = raw
        profiles_repository._save_json_file(profiles_data)  # noqa: SLF001

        # Backfill the cat's denormalized house_id in cold storage so
        # DeathSideEffects and downstream lookups don't need a profile hop.
        if cats_data is not None and cat_id_str in cats_data:
            cats_data[cat_id_str]["house_id"] = str(house_id)
            cats_repository._save_json_file(cats_data)  # noqa: SLF001

        migrated += 1
        logger.info(
            "migrated profile profile_id=%s -> house=%s with cat=%s",
            profile_id,
            house_id,
            cat_id,
        )

    return MigrationReport(
        migrated=migrated,
        already_migrated=already_migrated,
        no_cat_id=no_cat_id,
    )


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    data_dir = Path(settings.data_dir)
    profiles_repository = LocalFileProfileRepository(str(data_dir / "profiles.json"))
    houses_repository = LocalFileHouseRepository(str(data_dir / "houses.json"))
    cats_repository = LocalFileCatRepository(str(data_dir / "cats.json"))

    report = await migrate(
        profiles_repository=profiles_repository,
        houses_repository=houses_repository,
        cats_repository=cats_repository,
    )
    logger.info(
        "migration complete: migrated=%d already_migrated=%d skipped_no_cat=%d",
        report.migrated,
        report.already_migrated,
        report.no_cat_id,
    )


if __name__ == "__main__":
    asyncio.run(main())
