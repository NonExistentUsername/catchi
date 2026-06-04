import uuid

import pytest

from catchi.adapters.leaderboard import (
    InMemoryLeaderboard,
    RedisLeaderboard,
    rebuild_if_needed,
)
from catchi.domain.leveling import ProfileLevel, level_for_total_xp, total_xp_for_level
from catchi.domain.profile import Profile, default_username_for

# Both implementations must behave identically; every test runs against each.


@pytest.fixture(params=["in_memory", "redis"])
def board(request, redis):
    if request.param == "in_memory":
        return InMemoryLeaderboard()
    return RedisLeaderboard(redis)


async def test_top_orders_by_xp_descending(board) -> None:
    low, mid, high = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await board.upsert(low, 10, "Low")
    await board.upsert(high, 100, "High")
    await board.upsert(mid, 50, "Mid")

    entries = await board.top(limit=10)

    assert [e.username for e in entries] == ["High", "Mid", "Low"]
    assert [e.rank for e in entries] == [1, 2, 3]
    assert entries[0].profile_id == high
    assert entries[0].total_xp == 100


async def test_level_is_derived_from_xp(board) -> None:
    pid = uuid.uuid4()
    xp = total_xp_for_level(5)
    await board.upsert(pid, xp, "Climber")

    entry = (await board.top(limit=1))[0]
    assert entry.level == level_for_total_xp(xp)
    assert entry.level == 5


async def test_upsert_updates_existing_score(board) -> None:
    pid = uuid.uuid4()
    await board.upsert(pid, 10, "Grower")
    await board.upsert(pid, 999, "Grower")

    assert await board.total() == 1
    assert (await board.rank_of(pid)).total_xp == 999


async def test_rank_of_returns_one_based_rank(board) -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    await board.upsert(a, 100, "A")
    await board.upsert(b, 10, "B")

    assert (await board.rank_of(a)).rank == 1
    assert (await board.rank_of(b)).rank == 2
    assert await board.rank_of(uuid.uuid4()) is None


async def test_top_paginates_with_offset(board) -> None:
    ids = [uuid.uuid4() for _ in range(5)]
    for i, pid in enumerate(ids):
        await board.upsert(pid, (5 - i) * 10, f"U{i}")  # U0 highest .. U4 lowest

    page = await board.top(limit=2, offset=2)
    assert [e.rank for e in page] == [3, 4]
    assert [e.username for e in page] == ["U2", "U3"]


async def test_upsert_updates_display_name(board) -> None:
    pid = uuid.uuid4()
    await board.upsert(pid, 10, "Old")
    await board.upsert(pid, 10, "New")  # rename re-upserts name + score

    assert (await board.rank_of(pid)).username == "New"


async def test_ensure_is_insert_only(board) -> None:
    pid = uuid.uuid4()
    await board.ensure(pid, 10, "First")
    await board.ensure(pid, 999, "Second")  # already present -> no-op

    entry = await board.rank_of(pid)
    assert entry.total_xp == 10
    assert entry.username == "First"
    assert await board.total() == 1


async def test_equal_xp_tiebreak_is_identical_across_impls(board) -> None:
    # Equal scores must rank by member id DESCENDING in BOTH backends (Redis
    # ZREVRANGE order), so prod and tests never disagree on tied players.
    a, b, c = uuid.UUID(int=1), uuid.UUID(int=2), uuid.UUID(int=3)
    for pid in (a, b, c):
        await board.upsert(pid, 50, f"U{pid.int}")

    order = [e.profile_id for e in await board.top(limit=10)]
    assert order == [c, b, a]
    assert (await board.rank_of(b)).rank == 2


async def test_blank_username_falls_back_to_default(board) -> None:
    # A missing/blank name renders the deterministic default in BOTH backends.
    pid = uuid.uuid4()
    await board.upsert(pid, 10, "")

    assert (await board.rank_of(pid)).username == default_username_for(pid)


async def test_rebuild_marks_built_and_lock_is_exclusive(board) -> None:
    assert await board.is_built() is False
    await board.rebuild([])
    assert await board.is_built() is True

    assert await board.try_acquire_rebuild_lock() is True
    assert await board.try_acquire_rebuild_lock() is False  # already held
    await board.release_rebuild_lock()
    assert await board.try_acquire_rebuild_lock() is True


async def test_rebuild_if_needed_runs_once(board) -> None:
    class _Repo:
        def __init__(self, profiles):
            self._profiles = profiles

        async def list_all(self):
            return self._profiles

    repo = _Repo([Profile(username="Alpha", level=ProfileLevel(total_xp=10))])

    assert await rebuild_if_needed(board, repo) == 1
    assert await rebuild_if_needed(board, repo) is None  # already built -> skip
    assert await board.total() == 1


async def test_rebuild_replaces_index_from_profiles(board) -> None:
    await board.upsert(uuid.uuid4(), 5, "Stale")  # should be wiped by rebuild

    p1 = Profile(username="Alpha", level=ProfileLevel(total_xp=100))
    p2 = Profile(username="Beta", level=ProfileLevel(total_xp=50))
    count = await board.rebuild([p1, p2])

    assert count == 2
    assert await board.total() == 2
    assert [e.username for e in await board.top(limit=10)] == ["Alpha", "Beta"]


async def test_empty_board_reads(board) -> None:
    assert await board.total() == 0
    assert await board.top(limit=10) == []


async def test_redis_username_miss_falls_back_to_default(redis) -> None:
    # Score present in the ZSET but no username hash entry (e.g. index half-built):
    # the row must still render with the deterministic default name.
    board = RedisLeaderboard(redis)
    pid = uuid.uuid4()
    await redis.zadd("leaderboard:xp", {str(pid): 10.0})

    entry = (await board.top(limit=1))[0]
    assert entry.username == default_username_for(pid)
