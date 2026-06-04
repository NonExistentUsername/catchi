"""Rebuild the Redis-backed leaderboard index from cold storage.

The leaderboard is a derived index (a Redis sorted set scored by `total_xp` plus a
profile_id -> username hash). It is kept live by the engine on every XP grant and
self-heals on webapp startup when empty, but this script forces a full rebuild from
`data/profiles.json` — useful after a manual data edit or to repopulate a flushed
Redis without restarting the app. Idempotent: it replaces the index wholesale.

Run from the repo root:

    poetry run python scripts/rebuild_leaderboard.py
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from redis.asyncio import Redis

from catchi.adapters.leaderboard import RedisLeaderboard, load_and_rebuild
from catchi.adapters.repositories import LocalFileProfileRepository
from catchi.config import settings

logger = logging.getLogger(__name__)


async def _rebuild() -> int:
    data_dir = Path(settings.data_dir)
    profiles_repository = LocalFileProfileRepository(str(data_dir / "profiles.json"))
    redis_client: Redis = Redis.from_url(settings.redis_url, decode_responses=False)
    try:
        leaderboard = RedisLeaderboard(redis_client)
        return await load_and_rebuild(leaderboard, profiles_repository)
    finally:
        await redis_client.aclose()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    count = asyncio.run(_rebuild())
    logger.info("leaderboard rebuild complete: %d players indexed", count)


if __name__ == "__main__":
    main()
