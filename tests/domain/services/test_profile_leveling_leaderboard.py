import uuid
from datetime import datetime, timezone

from catchi.adapters.leaderboard import InMemoryLeaderboard
from catchi.domain.leveling import ProfileLevel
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


class _EventLog:
    async def append(self, shard, event) -> str:
        return "1-0"


def _build(start_xp: int):
    profile = Profile(username="Racer", level=ProfileLevel(total_xp=start_xp))
    board = InMemoryLeaderboard()
    service = ProfileLevelingService(
        num_shards=1,
        profiles_repository=_Profiles(profile),
        event_log=_EventLog(),
        leaderboard=board,
    )
    return service, profile, board


async def _award(service, profile, amount: int):
    return await service.award_experience(
        profile_id=profile.profile_id,
        amount=amount,
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        cat_name="Mochi",
        breed="Persian",
    )


async def test_award_experience_updates_leaderboard() -> None:
    service, profile, board = _build(start_xp=0)

    await _award(service, profile, 30)

    entry = await board.rank_of(profile.profile_id)
    assert entry is not None
    assert entry.total_xp == 30
    assert entry.username == "Racer"


async def test_zero_grant_does_not_touch_leaderboard() -> None:
    service, profile, board = _build(start_xp=0)

    await _award(service, profile, 0)

    assert await board.total() == 0


async def test_leaderboard_failure_does_not_block_grant() -> None:
    class _BoomBoard(InMemoryLeaderboard):
        async def upsert(self, *_args, **_kwargs):
            raise RuntimeError("redis down")

    profile = Profile(level=ProfileLevel(total_xp=0))
    profiles = _Profiles(profile)
    service = ProfileLevelingService(
        num_shards=1,
        profiles_repository=profiles,
        event_log=_EventLog(),
        leaderboard=_BoomBoard(),
    )

    grant = await service.award_experience(
        profile_id=profile.profile_id,
        amount=30,
        cat_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        cat_name="Mochi",
        breed="Persian",
    )

    # The XP grant still succeeds and persists despite the leaderboard error.
    assert grant is not None and grant.total_xp == 30
    assert profiles.profile.level.total_xp == 30
