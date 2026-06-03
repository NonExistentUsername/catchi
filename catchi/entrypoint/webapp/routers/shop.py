from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from catchi.config import settings
from catchi.domain.food import FoodType
from catchi.domain.inventory import Inventory
from catchi.domain.profile import Profile, get_wallet
from catchi.domain.shop import ShopFactory
from catchi.domain.wallet import Wallet
from catchi.entrypoint.common.house import read_user_house
from catchi.entrypoint.common.shop import buy_item
from catchi.entrypoint.webapp._engine_result import require_engine_result
from catchi.entrypoint.webapp.deps import (
    event_log,
    get_current_profile,
    house_hot_state_cache,
    houses_repository,
    interaction_result_bus,
    load_wallet_and_inventory,
    profiles_repository,
    wallets_repository,
)
from catchi.entrypoint.webapp.schemas import (
    BuyRequest,
    BuyResponse,
    ShopResponse,
)
from catchi.entrypoint.webapp.serializers import (
    inventory_to_view,
    shop_to_view,
    wallet_to_view,
)

router = APIRouter(prefix="/api/shop", tags=["shop"])


@router.get("", response_model=ShopResponse)
async def get_shop(
    profile: Profile = Depends(get_current_profile),
) -> ShopResponse:
    wallet = await get_wallet(wallets_repository, profiles_repository, profile)
    shop = ShopFactory().create_shop(datetime.now(tz=timezone.utc))
    return ShopResponse(shop=shop_to_view(shop), wallet=wallet_to_view(wallet))


@router.post("/buy", response_model=BuyResponse)
async def buy_item_route(
    payload: BuyRequest,
    profile: Profile = Depends(get_current_profile),
) -> BuyResponse:
    try:
        food_type = FoodType(payload.food_type)
    except ValueError:
        raise HTTPException(status_code=400, detail="unknown_food")

    house = await read_user_house(
        profile,
        house_hot_state=house_hot_state_cache,
        houses_repository=houses_repository,
    )
    if house is None or not house.cats:
        raise HTTPException(status_code=400, detail="no_cat")
    cat_id = house.cats[0]

    wallet, inventory = await load_wallet_and_inventory(profile)

    result = await buy_item(
        cat_id=cat_id,
        food_type=food_type,
        wallet_id=wallet.wallet_id,
        inventory_id=inventory.inventory_id,
        event_log=event_log,
        result_bus=interaction_result_bus,
        num_shards=settings.engine_num_shards,
        timeout_seconds=settings.interaction_result_timeout_seconds,
    )
    result = require_engine_result(result)

    new_wallet = Wallet(**result["wallet"])
    new_inventory = Inventory(**result["inventory"])
    return BuyResponse(
        wallet=wallet_to_view(new_wallet),
        inventory=inventory_to_view(new_inventory),
    )
