import pytest

from catchi.domain.leveling import ProfileLevel
from catchi.domain.leveling.curve import BASE_XP_PER_LEVEL, total_xp_for_level


def test_default_is_level_one() -> None:
    level = ProfileLevel()
    assert level.level == 1
    assert level.total_xp == 0


def test_add_experience_is_immutable() -> None:
    level = ProfileLevel()
    new_level, gained = level.add_experience(5)

    assert new_level is not level
    assert level.total_xp == 0  # original untouched
    assert new_level.total_xp == 5
    assert gained == 0  # not enough to level up


def test_add_experience_levels_up() -> None:
    level = ProfileLevel(total_xp=BASE_XP_PER_LEVEL - 1)  # one XP shy of level 2
    new_level, gained = level.add_experience(1)

    assert new_level.level == 2
    assert gained == 1


def test_single_grant_can_cross_multiple_levels() -> None:
    level = ProfileLevel()
    # Enough to vault straight to level 3.
    new_level, gained = level.add_experience(total_xp_for_level(3))

    assert new_level.level == 3
    assert gained == 2


def test_level_is_derived_from_total_xp_on_construction() -> None:
    # Even if a stale/incorrect level is supplied, total_xp wins (auto-heals).
    healed = ProfileLevel(level=99, total_xp=total_xp_for_level(2))
    assert healed.level == 2


def test_add_zero_returns_same_instance() -> None:
    level = ProfileLevel(total_xp=10)
    new_level, gained = level.add_experience(0)
    assert new_level is level
    assert gained == 0


def test_negative_amount_rejected() -> None:
    with pytest.raises(ValueError):
        ProfileLevel().add_experience(-1)
