from __future__ import annotations

import abc
import uuid
from dataclasses import dataclass
from typing import Iterable

from catchi.domain.profile import Profile


@dataclass(frozen=True)
class LeaderboardEntry:
    """A single ranked row: 1-based `rank`, the player, their level and total XP."""

    rank: int
    profile_id: uuid.UUID
    username: str
    level: int
    total_xp: int


class ILeaderboard(abc.ABC):
    """Port for a scalable, level-ranked leaderboard.

    Ranking is by `total_xp` (level is monotonic in XP; XP is the natural tiebreak).
    Implementations are expected to back this with an index that makes top-page reads
    and per-user rank lookups sub-linear in the number of players.
    """

    @abc.abstractmethod
    async def upsert(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        """Insert or update a player's score and display name (authoritative write)."""

    @abc.abstractmethod
    async def ensure(self, profile_id: uuid.UUID, total_xp: int, username: str) -> None:
        """Insert a player only if absent; a no-op if already ranked.

        Used on hot read paths (e.g. /api/me polling) to guarantee membership
        without rewriting an existing score/name on every call.
        """

    @abc.abstractmethod
    async def top(self, limit: int, offset: int = 0) -> list[LeaderboardEntry]:
        """The `limit` highest-ranked players starting at `offset` (0-based)."""

    @abc.abstractmethod
    async def rank_of(self, profile_id: uuid.UUID) -> LeaderboardEntry | None:
        """A single player's current entry, or None if they aren't ranked yet."""

    @abc.abstractmethod
    async def total(self) -> int:
        """Total number of ranked players."""

    @abc.abstractmethod
    async def rebuild(self, profiles: Iterable[Profile]) -> int:
        """Repopulate the whole index from cold storage and mark it built.

        Returns players indexed. Clears any prior contents first.
        """

    # --- Cold-start coordination (see `rebuild`'s `rebuild_from_repo` helper) ---

    @abc.abstractmethod
    async def is_built(self) -> bool:
        """Whether the index has been built since the backing store was last reset.

        False after a fresh boot or a Redis flush — the trigger to rebuild.
        """

    @abc.abstractmethod
    async def try_acquire_rebuild_lock(self) -> bool:
        """Best-effort cross-process lock so only one worker rebuilds. Self-expiring."""

    @abc.abstractmethod
    async def release_rebuild_lock(self) -> None:
        """Release the rebuild lock acquired by `try_acquire_rebuild_lock`."""
