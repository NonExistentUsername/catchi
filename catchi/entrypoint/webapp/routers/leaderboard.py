from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Query

from catchi.domain.profile import Profile
from catchi.entrypoint.webapp.deps import get_current_profile, leaderboard
from catchi.entrypoint.webapp.schemas import LeaderboardEntryView, LeaderboardResponse
from catchi.entrypoint.webapp.serializers import leaderboard_entry_to_view

router = APIRouter(prefix="/api", tags=["leaderboard"])

MAX_PAGE_SIZE = 100


@router.get("/leaderboard", response_model=LeaderboardResponse)
async def get_leaderboard(
    profile: Profile = Depends(get_current_profile),
    limit: int = Query(default=50, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
) -> LeaderboardResponse:
    # The three reads are independent — dispatch them concurrently so the endpoint
    # latency is the slowest one, not their sum.
    entries, total, me_entry = await asyncio.gather(
        leaderboard.top(limit, offset),
        leaderboard.total(),
        leaderboard.rank_of(profile.profile_id),
    )
    me_view: LeaderboardEntryView | None = (
        leaderboard_entry_to_view(me_entry, is_me=True) if me_entry else None
    )

    return LeaderboardResponse(
        entries=[
            leaderboard_entry_to_view(e, is_me=e.profile_id == profile.profile_id)
            for e in entries
        ],
        total=total,
        me=me_view,
    )
