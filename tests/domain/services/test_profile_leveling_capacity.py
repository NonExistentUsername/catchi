import uuid
from datetime import datetime, timezone

import pytest

from catchi.domain.events import HouseCapacityIncreased
from catchi.domain.house import House
from catchi.domain.leveling import ProfileLevel, total_xp_for_level
from catchi.domain.profile import Profile
from catchi.domain.services.profile_leveling_service import ProfileLevelingService


class _Profiles:
    def __init__(self, profile: Profile) -> None:
        self.profile = profile

    async def get_by_id(self, profile_id) -> Profile:
        return self.profile

    async def get_by_identity(self, *_args) -> Profile:  # pragma: no cover
        raise ValueError

    async def save(self, profile: Profile) -> None:
        self.profile = profile


class _Houses:
    def __init__(self, house: House) -> None:
        self.house = house
        self.saved: list[House] = []

    async def get_by_id(self, house_id) -> House:
        if house_id == self.house.house_id:
            return self.house
        raise ValueError("House not found")

    async def save(self, house: House) -> None:
        self.house = house
        self.saved.append(house)


class _HouseHot:
    def __init__(self) -> None:
        self.store: dict = {}

    async def get(self, house_id):
        return self.store.get(house_id)

    async def set(self, house_id, house) -> None:
        self.store[house_id] = house

    async def delete(self, house_id) -> None:  # pragma: no cover
        self.store.pop(house_id, None)


class _EventLog:
    def __init__(self) -> None:
        self.events: list = []

    async def append(self, shard, event) -> str:
        self.events.append(event)
        return "1-0"


class _Notes:
    def __init__(self) -> None:
        self.published: list = []

    async def publish(self, notification) -> None:
        self.published.append(notification)

    def subscribe(self):  # pragma: no cover
        raise NotImplementedError


def _build(*, start_xp: int, capacity: int = 1):
    house = House(profile_id=uuid.uuid4(), max_cat_capacity=capacity)
    profile = Profile(
        house_id=house.house_id, level=ProfileLevel(total_xp=start_xp)
    )
    houses = _Houses(house)
    hot = _HouseHot()
    hot.store[house.house_id] = house
    elog = _EventLog()
    notes = _Notes()
    service = ProfileLevelingService(
        num_shards=1,
        profiles_repository=_Profiles(profile),
        event_log=elog,
        notification_bus=notes,
        houses_repository=houses,
        house_hot_state=hot,
    )
    return service, profile, houses, hot, elog, notes


async def _award(service, profile, amount):
    return await service.award_experience(
        profile_id=profile.profile_id,
        amount=amount,
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        cat_name="Mochi",
        breed="Persian",
    )


async def test_reaching_level_5_unlocks_a_slot() -> None:
    # One XP shy of level 5; the grant crosses it.
    service, profile, houses, hot, elog, notes = _build(
        start_xp=total_xp_for_level(5) - 1
    )

    await _award(service, profile, 1)

    assert houses.saved and houses.saved[-1].max_cat_capacity == 2
    assert hot.store[houses.house.house_id].max_cat_capacity == 2
    facts = [e for e in elog.events if isinstance(e, HouseCapacityIncreased)]
    assert len(facts) == 1
    assert facts[0].new_capacity == 2 and facts[0].triggered_by_level == 5
    assert any(n.kind == "house_capacity_unlocked" for n in notes.published)


async def test_big_xp_jump_past_both_thresholds_lands_capacity_3() -> None:
    service, profile, houses, hot, elog, notes = _build(start_xp=0)

    await _award(service, profile, total_xp_for_level(10))

    assert hot.store[houses.house.house_id].max_cat_capacity == 3


async def test_level_up_below_threshold_does_not_bump() -> None:
    # Cross into level 2 (no capacity unlock there).
    service, profile, houses, hot, elog, notes = _build(start_xp=0)

    await _award(service, profile, total_xp_for_level(2))

    assert houses.saved == []
    assert not [e for e in elog.events if isinstance(e, HouseCapacityIncreased)]


async def test_unlock_is_idempotent() -> None:
    service, profile, houses, hot, elog, notes = _build(
        start_xp=total_xp_for_level(5) - 1
    )
    await _award(service, profile, 1)  # → level 5, capacity 2
    saved_after_first = len(houses.saved)

    # Another grant that keeps the level at 5 must not bump again.
    await _award(service, profile, 1)
    assert len(houses.saved) == saved_after_first
