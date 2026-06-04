from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request, status

from catchi.config import settings
from catchi.domain.behavior import EffectiveState, Mood
from catchi.domain.behavior.memory import MemoryTrace
from catchi.domain.inventory import Inventory
from catchi.domain.profile import (
    Profile,
    get_inventory,
    get_profile_for_telegram,
    get_wallet,
)
from catchi.domain.wallet import Wallet
from catchi.entrypoint.common.deps import build_entrypoint_deps
from catchi.entrypoint.webapp.auth import InvalidInitData, validate_init_data

_deps = build_entrypoint_deps()

cats_repository = _deps.cats_repository
profiles_repository = _deps.profiles_repository
wallets_repository = _deps.wallets_repository
inventories_repository = _deps.inventories_repository
memorials_repository = _deps.memorials_repository
houses_repository = _deps.houses_repository
cat_updater = _deps.cat_updater
redis_client = _deps.redis_client
event_log = _deps.event_log
hot_state_cache = _deps.hot_state_cache
house_hot_state_cache = _deps.house_hot_state_cache
snapshot_store = _deps.snapshot_store
interaction_result_bus = _deps.interaction_result_bus
cat_read_adapter = _deps.cat_read_adapter
leaderboard = _deps.leaderboard


def get_current_telegram_id(
    request: Request,
    x_telegram_init_data: str | None = Header(default=None),
) -> int:
    raw = x_telegram_init_data or request.query_params.get("tgWebAppData")
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Telegram initData",
        )
    try:
        user = validate_init_data(raw, settings.telegram_bot_token)
    except InvalidInitData as err:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(err))
    return user.telegram_id


async def get_current_profile(
    telegram_id: int = Depends(get_current_telegram_id),
) -> Profile:
    """Resolve the authenticated Telegram user to their Profile (creating it on
    first contact). The only Telegram-aware seam is `get_current_telegram_id`;
    everything downstream works off `profile.profile_id`."""
    return await get_profile_for_telegram(profiles_repository, telegram_id)


def get_current_admin_telegram_id(
    telegram_id: int = Depends(get_current_telegram_id),
) -> int:
    if telegram_id not in settings.admin_telegram_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="not_admin")
    return telegram_id


def compute_mood(cat) -> Mood:
    memory = MemoryTrace.from_history(
        cat.interaction_history, datetime.now(timezone.utc)
    )
    state = EffectiveState.derive(cat.personality, cat.needs, memory)
    return Mood.classify(state, cat.personality)


async def load_wallet_and_inventory(profile: Profile) -> tuple[Wallet, Inventory]:
    """Lazily load (creating on first access) the profile's wallet and inventory."""
    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    inventory = await get_inventory(
        inventories_repository, profiles_repository, profile
    )
    return wallet, inventory
