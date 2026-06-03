"""Backfill house capacity for players who already passed an unlock level.

House capacity unlocks at profile levels 5 (+1) and 10 (+1), applied on level-up
by the engine. Players who were already above those levels when the feature
shipped never got a level-up event, so this one-shot script grants their slots:
for each profile with a house, set the house `max_cat_capacity` to at least
`house_capacity_for_level(profile.level)`.

Idempotent: capacity is only ever raised (`max(current, target)`), so re-running
changes nothing. Run from the repo root:

    poetry run python scripts/migrate_backfill_house_capacity.py
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from catchi.adapters.repositories._atomic_write import atomic_write_text
from catchi.config import settings
from catchi.domain.leveling import house_capacity_for_level, level_for_total_xp

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackfillReport:
    houses_bumped: int
    houses_unchanged: int


def _read(path: Path) -> dict:
    try:
        with open(path, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _profile_level(raw: dict) -> int:
    """Level from a stored profile record (derive from total_xp to be robust)."""
    level_block = raw.get("level") or {}
    total_xp = level_block.get("total_xp")
    if total_xp is not None:
        return level_for_total_xp(int(total_xp))
    return int(level_block.get("level", 1))


def backfill(*, profiles: dict, houses: dict) -> tuple[dict, BackfillReport]:
    """Pure transform: raise each owner's house capacity to their level's target."""
    bumped = 0
    unchanged = 0
    for raw in profiles.values():
        house_id = raw.get("house_id")
        if not house_id or str(house_id) not in houses:
            continue
        target = house_capacity_for_level(_profile_level(raw))
        house = houses[str(house_id)]
        current = int(house.get("max_cat_capacity", 1))
        if current < target:
            house["max_cat_capacity"] = target
            bumped += 1
        else:
            unchanged += 1
    return houses, BackfillReport(houses_bumped=bumped, houses_unchanged=unchanged)


def backfill_dir(data_dir: Path) -> BackfillReport:
    profiles_path = data_dir / "profiles.json"
    houses_path = data_dir / "houses.json"
    new_houses, report = backfill(
        profiles=_read(profiles_path), houses=_read(houses_path)
    )
    if new_houses:
        atomic_write_text(str(houses_path), json.dumps(new_houses, indent=4))
    return report


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    report = backfill_dir(Path(settings.data_dir))
    logger.info(
        "house-capacity backfill complete: bumped=%d unchanged=%d",
        report.houses_bumped,
        report.houses_unchanged,
    )


if __name__ == "__main__":
    main()
