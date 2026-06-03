from catchi.domain.leveling import house_capacity_for_level, next_capacity_unlock


def test_capacity_grows_at_unlock_levels() -> None:
    assert house_capacity_for_level(1) == 1
    assert house_capacity_for_level(4) == 1
    assert house_capacity_for_level(5) == 2
    assert house_capacity_for_level(9) == 2
    assert house_capacity_for_level(10) == 3
    assert house_capacity_for_level(50) == 3


def test_next_unlock_points_to_the_following_threshold() -> None:
    assert next_capacity_unlock(1) == (5, 2)
    assert next_capacity_unlock(4) == (5, 2)
    assert next_capacity_unlock(5) == (10, 3)
    assert next_capacity_unlock(9) == (10, 3)


def test_next_unlock_is_none_when_fully_unlocked() -> None:
    assert next_capacity_unlock(10) is None
    assert next_capacity_unlock(99) is None
