from __future__ import annotations

import uuid
from typing import Iterable

from catchi.adapters.leaderboard.interface import ILeaderboard, LeaderboardEntry
from catchi.domain.leveling import level_for_total_xp
from catchi.domain.profile import Profile, default_username_for


class InMemoryLeaderboard(ILeaderboard):
    """A simple, dependency-free leaderboard for tests.

    Mirrors `RedisLeaderboard` observable behaviour exactly: ordered by `total_xp`
    descending, equal scores broken by member id **descending** (matching Redis
    ZREVRANGE), and a missing/blank username falls back to the same deterministic
    default the Profile would derive.
    """

    def __init__(self) -> None:
        self._xp: dict[uuid.UUID, int] = {}
        self._names: dict[uuid.UUID, str] = {}
        self._built = False
        self._lock_held = False

    async def upsert(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        self._xp[profile_id] = total_xp
        self._names[profile_id] = username

    async def ensure(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        self._xp.setdefault(profile_id, total_xp)
        self._names.setdefault(profile_id, username)

    def _ordered(self) -> list[uuid.UUID]:
        # Stable two-pass sort: member descending, then score descending — so equal
        # scores keep member-descending order, exactly like Redis ZREVRANGE.
        pids = sorted(self._xp, key=str, reverse=True)
        pids.sort(key=lambda pid: self._xp[pid], reverse=True)
        return pids

    async def top(self, limit: int, offset: int = 0) -> list[LeaderboardEntry]:
        if limit <= 0:
            return []
        ordered = self._ordered()[offset : offset + limit]
        return [
            self._entry(rank=offset + i + 1, profile_id=pid)
            for i, pid in enumerate(ordered)
        ]

    async def rank_of(self, profile_id: uuid.UUID) -> LeaderboardEntry | None:
        if profile_id not in self._xp:
            return None
        rank = self._ordered().index(profile_id) + 1
        return self._entry(rank=rank, profile_id=profile_id)

    async def total(self) -> int:
        return len(self._xp)

    async def rebuild(self, profiles: Iterable[Profile]) -> int:
        self._xp.clear()
        self._names.clear()
        count = 0
        for profile in profiles:
            self._xp[profile.profile_id] = profile.level.total_xp
            self._names[profile.profile_id] = profile.username
            count += 1
        self._built = True
        return count

    async def is_built(self) -> bool:
        return self._built

    async def try_acquire_rebuild_lock(self) -> bool:
        if self._lock_held:
            return False
        self._lock_held = True
        return True

    async def release_rebuild_lock(self) -> None:
        self._lock_held = False

    def _entry(self, *, rank: int, profile_id: uuid.UUID) -> LeaderboardEntry:
        total_xp = self._xp[profile_id]
        username = self._names.get(profile_id) or default_username_for(profile_id)
        return LeaderboardEntry(
            rank=rank,
            profile_id=profile_id,
            username=username,
            level=level_for_total_xp(total_xp),
            total_xp=total_xp,
        )
