from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from catchi.domain.profile import Profile
from catchi.entrypoint.webapp.cat_resolver import load_user_cats
from catchi.entrypoint.webapp.deps import (
    get_current_profile,
    get_current_telegram_id,
    leaderboard,
    load_wallet_and_inventory,
    profiles_repository,
)
from catchi.entrypoint.webapp.schemas import MeResponse, UsernameRenameRequest
from catchi.entrypoint.webapp.serializers import (
    cat_to_view,
    inventory_to_view,
    level_to_view,
    next_unlock_to_view,
    wallet_to_view,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["profile"])


async def _build_me_response(profile: Profile, telegram_id: int) -> MeResponse:
    wallet, inventory = await load_wallet_and_inventory(profile)
    cats, max_cat_capacity = await load_user_cats(profile)
    return MeResponse(
        profile_id=profile.profile_id,
        telegram_id=telegram_id,
        username=profile.username,
        cats=[cat_to_view(c) for c in cats],
        max_cat_capacity=max_cat_capacity,
        next_unlock=next_unlock_to_view(profile.level),
        wallet=wallet_to_view(wallet),
        inventory=inventory_to_view(inventory),
        level=level_to_view(profile.level),
    )


async def _sync_to_leaderboard(profile: Profile, *, ensure_only: bool) -> None:
    """Reflect the profile on the leaderboard, best-effort.

    The board is a derived, self-healing index, so a Redis hiccup must never fail
    a profile read or an already-persisted rename (matching the engine's guarded
    write). `ensure_only` adds membership without rewriting an existing row — used
    on the polled /api/me path to avoid per-request write churn.
    """
    try:
        if ensure_only:
            await leaderboard.ensure(
                profile.profile_id, profile.level.total_xp, profile.username
            )
        else:
            await leaderboard.upsert(
                profile.profile_id, profile.level.total_xp, profile.username
            )
    except Exception:  # noqa: BLE001 — the index must never block the request
        logger.warning(
            "leaderboard: failed to sync profile_id=%s",
            profile.profile_id,
            exc_info=True,
        )


@router.get("/me", response_model=MeResponse)
async def me(
    profile: Profile = Depends(get_current_profile),
    telegram_id: int = Depends(get_current_telegram_id),
) -> MeResponse:
    # Membership-only: ensures every active player appears on the board even before
    # they earn XP, without rewriting their row on every poll (the engine owns score
    # updates, rename owns the name).
    await _sync_to_leaderboard(profile, ensure_only=True)
    return await _build_me_response(profile, telegram_id)


@router.patch("/me/username", response_model=MeResponse)
async def rename_username(
    body: UsernameRenameRequest,
    profile: Profile = Depends(get_current_profile),
    telegram_id: int = Depends(get_current_telegram_id),
) -> MeResponse:
    updated = profile.with_username(body.username)
    await profiles_repository.save(updated)
    await _sync_to_leaderboard(updated, ensure_only=False)
    return await _build_me_response(updated, telegram_id)
