import pytest

from catchi.domain.leveling.curve import (
    BASE_XP_PER_LEVEL,
    level_for_total_xp,
    total_xp_for_level,
    xp_for_next_level,
    xp_into_level,
)


def test_level_one_needs_no_xp() -> None:
    assert total_xp_for_level(1) == 0
    assert level_for_total_xp(0) == 1


def test_thresholds_escalate_quadratically() -> None:
    # Cost to reach level n is BASE * (n-1)*n/2 — each level costs more than the last.
    assert total_xp_for_level(2) == BASE_XP_PER_LEVEL  # 20
    assert total_xp_for_level(3) == BASE_XP_PER_LEVEL * 3  # 60
    assert total_xp_for_level(4) == BASE_XP_PER_LEVEL * 6  # 120

    # Per-level cost grows linearly.
    assert xp_for_next_level(1) == BASE_XP_PER_LEVEL
    assert xp_for_next_level(2) == 2 * BASE_XP_PER_LEVEL
    assert xp_for_next_level(3) == 3 * BASE_XP_PER_LEVEL


def test_level_for_total_xp_at_and_between_boundaries() -> None:
    assert level_for_total_xp(BASE_XP_PER_LEVEL - 1) == 1
    assert level_for_total_xp(BASE_XP_PER_LEVEL) == 2  # exactly on the boundary
    assert level_for_total_xp(BASE_XP_PER_LEVEL + 1) == 2
    assert level_for_total_xp(total_xp_for_level(3)) == 3


def test_xp_into_level_resets_each_level() -> None:
    assert xp_into_level(0) == 0
    assert xp_into_level(BASE_XP_PER_LEVEL - 1) == BASE_XP_PER_LEVEL - 1
    # Just crossed into level 2 — progress resets to 0.
    assert xp_into_level(BASE_XP_PER_LEVEL) == 0
    assert xp_into_level(BASE_XP_PER_LEVEL + 5) == 5


def test_negative_total_xp_rejected() -> None:
    with pytest.raises(ValueError):
        level_for_total_xp(-1)
