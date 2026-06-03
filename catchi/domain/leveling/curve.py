from __future__ import annotations

BASE_XP_PER_LEVEL = 20
"""XP required to advance from level `n` to `n + 1` is ``BASE_XP_PER_LEVEL * n``.

The per-level cost grows linearly, so the cumulative cost is quadratic: early
levels arrive quickly and later ones take progressively longer (a gentle,
escalating curve). Re-tune leveling difficulty by changing this single constant —
existing profiles re-derive their level from ``total_xp`` (see ProfileLevel), so
the change applies retroactively.
"""

MIN_LEVEL = 1


def total_xp_for_level(level: int) -> int:
    """Cumulative XP needed to *reach* `level`. Level 1 needs 0."""
    if level <= MIN_LEVEL:
        return 0
    n = level - 1
    return BASE_XP_PER_LEVEL * n * (n + 1) // 2


def level_for_total_xp(total_xp: int) -> int:
    """Highest level whose cumulative threshold is covered by `total_xp`."""
    if total_xp < 0:
        raise ValueError("total_xp must be non-negative")
    level = MIN_LEVEL
    while total_xp >= total_xp_for_level(level + 1):
        level += 1
    return level


def xp_for_next_level(level: int) -> int:
    """XP span of `level` — the cost to go from `level` to `level + 1`."""
    return BASE_XP_PER_LEVEL * level


def xp_into_level(total_xp: int) -> int:
    """How far `total_xp` has progressed into the current level."""
    return total_xp - total_xp_for_level(level_for_total_xp(total_xp))
