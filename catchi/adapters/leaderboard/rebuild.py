from __future__ import annotations

from typing import Protocol

from catchi.adapters.leaderboard.interface import ILeaderboard
from catchi.domain.profile import Profile


class _ProfilesSource(Protocol):
    async def list_all(self) -> list[Profile]: ...


async def load_and_rebuild(leaderboard: ILeaderboard, profiles: _ProfilesSource) -> int:
    """Force a full rebuild of the index from cold storage. Returns players indexed."""
    return await leaderboard.rebuild(await profiles.list_all())


async def rebuild_if_needed(
    leaderboard: ILeaderboard, profiles: _ProfilesSource
) -> int | None:
    """Rebuild the index once on cold start, guarded against concurrent workers.

    Returns the number of players indexed, or None if skipped — either the index is
    already built, or another process holds the rebuild lock. Safe to call on every
    boot: a populated board is a no-op; a flushed Redis (no `built` sentinel)
    triggers exactly one rebuild from `profiles.json` (the source of truth).
    """
    if not await leaderboard.try_acquire_rebuild_lock():
        return None
    try:
        if await leaderboard.is_built():
            return None
        return await load_and_rebuild(leaderboard, profiles)
    finally:
        await leaderboard.release_rebuild_lock()
