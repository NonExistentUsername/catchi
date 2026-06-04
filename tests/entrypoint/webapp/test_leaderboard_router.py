import uuid

import pytest

from catchi.adapters.leaderboard import InMemoryLeaderboard
from catchi.domain.profile import Profile
from catchi.entrypoint.webapp.routers import leaderboard as leaderboard_router
from catchi.entrypoint.webapp.routers import profile as profile_router
from catchi.entrypoint.webapp.schemas import UsernameRenameRequest


@pytest.fixture
def board(monkeypatch) -> InMemoryLeaderboard:
    board = InMemoryLeaderboard()
    monkeypatch.setattr(leaderboard_router, "leaderboard", board)
    return board


async def test_get_leaderboard_returns_ranked_entries(board) -> None:
    top = uuid.uuid4()
    me = Profile(username="Me")
    await board.upsert(top, 100, "Top")
    await board.upsert(me.profile_id, 10, me.username)

    resp = await leaderboard_router.get_leaderboard(profile=me, limit=50, offset=0)

    assert resp.total == 2
    assert [e.username for e in resp.entries] == ["Top", "Me"]
    assert resp.entries[0].is_me is False
    assert resp.entries[1].is_me is True


async def test_get_leaderboard_includes_me_when_off_page(board) -> None:
    # Fill the page with higher-ranked players; the caller sits below the page.
    for _ in range(3):
        await board.upsert(uuid.uuid4(), 1000, "Whale")
    me = Profile(username="Underdog")
    await board.upsert(me.profile_id, 5, me.username)

    resp = await leaderboard_router.get_leaderboard(profile=me, limit=2, offset=0)

    assert len(resp.entries) == 2
    assert all(not e.is_me for e in resp.entries)
    assert resp.me is not None
    assert resp.me.is_me is True
    assert resp.me.rank == 4
    assert resp.me.username == "Underdog"


async def test_get_leaderboard_me_absent_when_not_ranked(board) -> None:
    await board.upsert(uuid.uuid4(), 100, "Someone")
    stranger = Profile(username="Ghost")

    resp = await leaderboard_router.get_leaderboard(
        profile=stranger, limit=50, offset=0
    )

    assert resp.me is None


def test_username_rename_request_normalizes() -> None:
    assert UsernameRenameRequest(username="  Mittens ").username == "Mittens"


@pytest.mark.parametrize("bad", ["ab", "has space", "x" * 40])
def test_username_rename_request_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        UsernameRenameRequest(username=bad)


async def test_leaderboard_sync_is_best_effort(monkeypatch) -> None:
    # A Redis failure must never propagate out of a profile read / rename — the
    # board is a derived, self-healing index.
    class _BoomBoard:
        async def ensure(self, *_args):
            raise RuntimeError("redis down")

        async def upsert(self, *_args):
            raise RuntimeError("redis down")

    monkeypatch.setattr(profile_router, "leaderboard", _BoomBoard())
    profile = Profile(username="Survivor")

    await profile_router._sync_to_leaderboard(profile, ensure_only=True)
    await profile_router._sync_to_leaderboard(profile, ensure_only=False)
