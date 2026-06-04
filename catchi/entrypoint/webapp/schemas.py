from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from catchi.domain.profile import (
    MAX_USERNAME_LENGTH,
    MIN_USERNAME_LENGTH,
    normalize_username,
)


class NeedsView(BaseModel):
    hunger: float
    thirst: float
    happiness: float
    cleanliness: float
    sleepiness: float


class PersonalityView(BaseModel):
    playfulness: float
    fearfulness: float
    human_sociability: float
    cat_sociability: float
    aggression: float
    grooming: float
    litterbox_tendency: float


class CatView(BaseModel):
    cat_id: uuid.UUID
    name: str
    breed: str
    needs: NeedsView
    personality: PersonalityView
    mood: str
    sprite_url: str
    interaction_count: int
    is_asleep: bool
    is_dead: bool
    age_seconds: float
    life_stage: str
    lifespan_seconds: float


class FoodItemView(BaseModel):
    item_id: uuid.UUID
    name: str
    food_type: str


class WalletView(BaseModel):
    wallet_id: uuid.UUID
    balance: int


class LevelView(BaseModel):
    level: int
    total_xp: int
    xp_into_level: int
    xp_for_next_level: int


class CapacityUnlockView(BaseModel):
    """The next house-slot unlock: reach `level` to get `capacity` total slots."""

    level: int
    capacity: int


class InventoryView(BaseModel):
    inventory_id: uuid.UUID
    items: list[FoodItemView]
    max_capacity: int


class ShopItemView(BaseModel):
    food_type: str
    price: int


class ShopView(BaseModel):
    name: str
    location: str
    items_for_sale: list[ShopItemView]


class MeResponse(BaseModel):
    profile_id: uuid.UUID
    # Telegram-specific id kept for the current frontend; prefer `profile_id`.
    telegram_id: int
    username: str
    cats: list[CatView]
    max_cat_capacity: int
    next_unlock: CapacityUnlockView | None
    wallet: WalletView
    inventory: InventoryView
    level: LevelView


class LeaderboardEntryView(BaseModel):
    rank: int
    profile_id: uuid.UUID
    username: str
    level: int
    total_xp: int
    is_me: bool = False


class LeaderboardResponse(BaseModel):
    entries: list[LeaderboardEntryView]
    total: int
    # The caller's own row, included even when they fall outside the page so the
    # UI can always show "You are #N".
    me: LeaderboardEntryView | None = None


class UsernameRenameRequest(BaseModel):
    # Bounds mirror the domain rule (and the HTML input) so the three layers agree;
    # the validator applies the canonical trim/charset rule from `normalize_username`.
    username: str = Field(
        min_length=MIN_USERNAME_LENGTH, max_length=MAX_USERNAME_LENGTH
    )

    @field_validator("username")
    @classmethod
    def _validate(cls, value: str) -> str:
        return normalize_username(value)


class InteractRequest(BaseModel):
    cat_id: uuid.UUID
    kind: Literal["pet", "feed", "water", "play", "brush"]
    food_id: uuid.UUID | None = None


class InteractResponse(BaseModel):
    cat: CatView
    wallet: WalletView
    inventory: InventoryView
    reaction: dict[str, Any]
    mood: str
    # Present when the interaction granted XP (a successful interaction); the
    # engine returns the post-grant level so the UI can show progress / a level-up.
    level: LevelView | None = None
    leveled_up: bool = False


class BuyRequest(BaseModel):
    food_type: str


class BuyResponse(BaseModel):
    wallet: WalletView
    inventory: InventoryView


class ShopResponse(BaseModel):
    shop: ShopView
    wallet: WalletView


class CatResponse(BaseModel):
    cat: CatView


class MemorialView(BaseModel):
    cat_id: uuid.UUID
    name: str
    breed: str
    born_at: datetime
    died_at: datetime
    lifespan_seconds: float
    final_stage: str
    cause_of_death: str
    interaction_count: int


class MemorialListResponse(BaseModel):
    memorials: list[MemorialView]


class MemorialDetailResponse(BaseModel):
    memorial: MemorialView


class RenameRequest(BaseModel):
    cat_id: uuid.UUID
    name: str = Field(min_length=1, max_length=32)

    @field_validator("name")
    @classmethod
    def _strip_and_check(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be empty")
        if len(stripped) > 32:
            raise ValueError("name must be at most 32 characters")
        return stripped


class AdminKillRequest(BaseModel):
    silent: bool = False


class AdminReadoptRequest(BaseModel):
    name: str = Field(default="Whiskers", min_length=1, max_length=32)
    purge_old: bool = True


class AdminProfileResponse(BaseModel):
    telegram_id: int
    cat_id: uuid.UUID | None
