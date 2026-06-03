from uuid import uuid4

import pytest

from catchi.domain.house import House


def _house(*, profile_id=None, capacity: int = 1) -> House:
    return House(
        profile_id=profile_id or uuid4(), max_cat_capacity=capacity
    )


def test_with_capacity_raises_cap_immutably() -> None:
    h = _house(capacity=1)
    bigger = h.with_capacity(3)
    assert bigger is not h
    assert bigger.max_cat_capacity == 3
    assert h.max_cat_capacity == 1


def test_with_capacity_below_cat_count_rejected() -> None:
    h = _house(capacity=2).add_cat(uuid4()).add_cat(uuid4())
    with pytest.raises(ValueError):
        h.with_capacity(1)


def test_default_house_has_no_cats() -> None:
    h = _house()
    assert h.cats == []
    assert h.max_cat_capacity == 1
    assert h.can_add_cat() is True


def test_add_cat_appends_immutably() -> None:
    h = _house()
    cat_id = uuid4()

    new_h = h.add_cat(cat_id)

    assert new_h is not h
    assert new_h.cats == [cat_id]
    assert h.cats == []  # original unchanged
    assert new_h.house_id == h.house_id
    assert new_h.max_cat_capacity == h.max_cat_capacity


def test_add_cat_at_capacity_raises() -> None:
    h = _house(capacity=1).add_cat(uuid4())

    with pytest.raises(ValueError, match="House is full"):
        h.add_cat(uuid4())


def test_add_cat_rejects_duplicate() -> None:
    cat_id = uuid4()
    h = _house(capacity=2).add_cat(cat_id)

    with pytest.raises(ValueError, match="already in house"):
        h.add_cat(cat_id)


def test_remove_cat_drops_immutably() -> None:
    cat_id = uuid4()
    other = uuid4()
    h = _house(capacity=2).add_cat(cat_id).add_cat(other)

    new_h = h.remove_cat(cat_id)

    assert new_h.cats == [other]
    assert h.cats == [cat_id, other]
    assert new_h.house_id == h.house_id


def test_remove_cat_missing_raises() -> None:
    h = _house()

    with pytest.raises(ValueError, match="not in house"):
        h.remove_cat(uuid4())


def test_can_add_cat_reflects_capacity() -> None:
    h = _house(capacity=2)
    assert h.can_add_cat() is True

    h = h.add_cat(uuid4())
    assert h.can_add_cat() is True

    h = h.add_cat(uuid4())
    assert h.can_add_cat() is False


def test_capacity_must_be_at_least_one() -> None:
    with pytest.raises(ValueError):
        House(profile_id=uuid4(), max_cat_capacity=0)


def test_house_is_frozen() -> None:
    h = _house()
    with pytest.raises(Exception):
        h.cats = [uuid4()]  # type: ignore[misc]
