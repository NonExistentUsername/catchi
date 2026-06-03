from __future__ import annotations

CAPACITY_UNLOCK_LEVELS: tuple[int, ...] = (5, 10)
"""Profile levels at which the house gains +1 cat slot. Tune in one place."""

BASE_HOUSE_CAPACITY = 1


def house_capacity_for_level(level: int) -> int:
    """How many cats a house may hold at the given profile level.

    Base 1, +1 per crossed unlock level (so level 5 → 2, level 10 → 3).
    """
    return BASE_HOUSE_CAPACITY + sum(
        1 for unlock in CAPACITY_UNLOCK_LEVELS if level >= unlock
    )


def next_capacity_unlock(level: int) -> tuple[int, int] | None:
    """The next slot unlock as ``(unlock_level, capacity_after)``, or None if the
    player has already unlocked every slot."""
    for unlock in CAPACITY_UNLOCK_LEVELS:
        if level < unlock:
            return unlock, house_capacity_for_level(unlock)
    return None
