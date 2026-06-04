from __future__ import annotations

from datetime import datetime, timezone

from catchi.adapters.leaderboard import LeaderboardEntry
from catchi.config import settings
from catchi.domain.cat import Cat
from catchi.domain.inventory import Inventory
from catchi.domain.leveling import ProfileLevel, next_capacity_unlock
from catchi.domain.lifecycle import (
    LifecycleConfig,
    compute_age_seconds,
    compute_lifespan_seconds,
)
from catchi.domain.memorial import CatMemorial
from catchi.domain.shop import Shop
from catchi.domain.wallet import Wallet
from catchi.entrypoint.webapp.deps import compute_mood
from catchi.entrypoint.webapp.schemas import (
    CapacityUnlockView,
    CatView,
    FoodItemView,
    InventoryView,
    LeaderboardEntryView,
    LevelView,
    MemorialView,
    NeedsView,
    PersonalityView,
    ShopItemView,
    ShopView,
    WalletView,
)
from catchi.entrypoint.webapp.sprite_map import idle_sprite_url, sleep_sprite_url

_LIFECYCLE_CONFIG = LifecycleConfig(
    base_lifespan_days=settings.engine_base_lifespan_days
)


def cat_to_view(cat: Cat) -> CatView:
    mood = compute_mood(cat)
    sprite_url = (
        sleep_sprite_url(cat.breed) if cat.is_asleep else idle_sprite_url(cat.breed)
    )
    now = datetime.now(tz=timezone.utc)
    return CatView(
        cat_id=cat.cat_id,
        name=cat.name,
        breed=cat.breed.value,
        needs=NeedsView.model_validate(cat.needs, from_attributes=True),
        personality=PersonalityView.model_validate(
            cat.personality, from_attributes=True
        ),
        mood=mood.value,
        sprite_url=sprite_url,
        interaction_count=len(cat.interaction_history),
        is_asleep=cat.is_asleep,
        is_dead=cat.is_dead,
        age_seconds=compute_age_seconds(cat.born_at, now),
        life_stage=cat.life_stage.value,
        lifespan_seconds=compute_lifespan_seconds(cat.breed, _LIFECYCLE_CONFIG),
    )


def memorial_to_view(memorial: CatMemorial) -> MemorialView:
    return MemorialView(
        cat_id=memorial.cat_id,
        name=memorial.name,
        breed=memorial.breed.value,
        born_at=memorial.born_at,
        died_at=memorial.died_at,
        lifespan_seconds=memorial.lifespan_seconds,
        final_stage=memorial.final_stage.value,
        cause_of_death=memorial.cause_of_death,
        interaction_count=memorial.interaction_count,
    )


def wallet_to_view(wallet: Wallet) -> WalletView:
    return WalletView.model_validate(wallet, from_attributes=True)


def level_to_view(level: ProfileLevel) -> LevelView:
    return LevelView.model_validate(level, from_attributes=True)


def leaderboard_entry_to_view(
    entry: LeaderboardEntry, *, is_me: bool = False
) -> LeaderboardEntryView:
    return LeaderboardEntryView(
        rank=entry.rank,
        profile_id=entry.profile_id,
        username=entry.username,
        level=entry.level,
        total_xp=entry.total_xp,
        is_me=is_me,
    )


def next_unlock_to_view(level: ProfileLevel) -> CapacityUnlockView | None:
    unlock = next_capacity_unlock(level.level)
    if unlock is None:
        return None
    unlock_level, capacity = unlock
    return CapacityUnlockView(level=unlock_level, capacity=capacity)


def inventory_to_view(inventory: Inventory) -> InventoryView:
    return InventoryView(
        inventory_id=inventory.inventory_id,
        items=[
            FoodItemView(
                item_id=item.item_id,
                name=item.name,
                food_type=item.food_type.value,
            )
            for item in inventory.items
        ],
        max_capacity=inventory.max_capacity,
    )


def shop_to_view(shop: Shop) -> ShopView:
    return ShopView(
        name=shop.name,
        location=shop.location,
        items_for_sale=[
            ShopItemView(food_type=i.food_type.value, price=i.price)
            for i in shop.items_for_sale
        ],
    )
