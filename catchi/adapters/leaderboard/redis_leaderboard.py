from __future__ import annotations

import uuid
from typing import Iterable

from redis.asyncio import Redis

from catchi.adapters._redis_helpers import to_str
from catchi.adapters.leaderboard.interface import ILeaderboard, LeaderboardEntry
from catchi.domain.leveling import level_for_total_xp
from catchi.domain.profile import Profile, default_username_for

# A sorted set scores every player by `total_xp` (member = profile_id) and a
# companion hash maps profile_id -> username, so a leaderboard page is served
# entirely from Redis: ZREVRANGE for the ranked ids+scores, HMGET for the names —
# no profile-file scan per request. Both keys live in Redis (shared by the webapp
# and engine processes) and are derived from cold storage, rebuildable any time.
_ZSET_KEY = "leaderboard:xp"
_USERNAME_KEY = "leaderboard:username"
# Set by `rebuild`; its presence means the index reflects cold storage. A Redis
# flush clears it (along with the data), which is the signal to rebuild on boot.
_BUILT_KEY = "leaderboard:meta:built"
# Held briefly while one process rebuilds, so concurrent webapp workers don't all
# scan + rewrite the index at once. Self-expiring in case a holder dies mid-rebuild.
_LOCK_KEY = "leaderboard:meta:rebuild_lock"
_LOCK_TTL_SECONDS = 30


class RedisLeaderboard(ILeaderboard):
    def __init__(self, redis: Redis):
        self._redis = redis

    async def upsert(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        member = str(profile_id)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zadd(_ZSET_KEY, {member: float(total_xp)})
            pipe.hset(_USERNAME_KEY, member, username)
            await pipe.execute()

    async def ensure(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        member = str(profile_id)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zadd(_ZSET_KEY, {member: float(total_xp)}, nx=True)
            pipe.hsetnx(_USERNAME_KEY, member, username)
            await pipe.execute()

    async def top(self, limit: int, offset: int = 0) -> list[LeaderboardEntry]:
        if limit <= 0:
            return []
        rows = await self._redis.zrevrange(
            _ZSET_KEY, offset, offset + limit - 1, withscores=True
        )
        if not rows:
            return []
        members = [to_str(member) for member, _ in rows]
        names = await self._redis.hmget(_USERNAME_KEY, members)
        return [
            self._entry(
                rank=offset + i + 1,
                member=members[i],
                total_xp=int(score),
                raw_name=names[i],
            )
            for i, (_member, score) in enumerate(rows)
        ]

    async def rank_of(self, profile_id: uuid.UUID) -> LeaderboardEntry | None:
        member = str(profile_id)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zrevrank(_ZSET_KEY, member)
            pipe.zscore(_ZSET_KEY, member)
            pipe.hget(_USERNAME_KEY, member)
            rank, score, raw_name = await pipe.execute()
        if rank is None:
            return None
        return self._entry(
            rank=int(rank) + 1,
            member=member,
            total_xp=int(score or 0),
            raw_name=raw_name,
        )

    async def total(self) -> int:
        return int(await self._redis.zcard(_ZSET_KEY))

    async def rebuild(self, profiles: Iterable[Profile]) -> int:
        scores: dict[str, float] = {}
        names: dict[str, str] = {}
        for profile in profiles:
            member = str(profile.profile_id)
            scores[member] = float(profile.level.total_xp)
            names[member] = profile.username
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(_ZSET_KEY, _USERNAME_KEY)
            if scores:
                pipe.zadd(_ZSET_KEY, scores)
                pipe.hset(_USERNAME_KEY, mapping=names)
            # Mark built last; its presence (until a flush) suppresses re-scans.
            pipe.set(_BUILT_KEY, "1")
            await pipe.execute()
        return len(scores)

    async def is_built(self) -> bool:
        return bool(await self._redis.exists(_BUILT_KEY))

    async def try_acquire_rebuild_lock(self) -> bool:
        return bool(
            await self._redis.set(_LOCK_KEY, "1", nx=True, ex=_LOCK_TTL_SECONDS)
        )

    async def release_rebuild_lock(self) -> None:
        await self._redis.delete(_LOCK_KEY)

    def _entry(
        self,
        *,
        rank: int,
        member: str | None,
        total_xp: int,
        raw_name: bytes | str | None,
    ) -> LeaderboardEntry:
        profile_id = uuid.UUID(member)
        # A username-hash miss (e.g. index built before the name was stored) falls
        # back to the same deterministic default the Profile would derive, so a row
        # always has a sensible name.
        username = to_str(raw_name) or default_username_for(profile_id)
        return LeaderboardEntry(
            rank=rank,
            profile_id=profile_id,
            username=username,
            level=level_for_total_xp(total_xp),
            total_xp=total_xp,
        )
