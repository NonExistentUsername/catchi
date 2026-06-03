from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.admin import AdminCatPatch
from catchi.domain.behavior import Mood
from catchi.domain.cat import Cat
from catchi.domain.food.types import FoodType
from catchi.domain.interactions import Interaction
from catchi.domain.lifecycle import LifeStage
from catchi.domain.reactions import Reaction


class _BaseEvent(BaseModel):
    """Base for any event. `house_id` is the shard-routing key.

    During the cat→house migration `house_id` is optional so existing
    cat-id-keyed flows keep working; once all emitters are threading
    it through, the default is removed.
    """

    model_config = ConfigDict(frozen=True)

    house_id: uuid.UUID | None = None
    at: datetime


class _BaseCatEvent(_BaseEvent):
    """Cat-scoped event. Carries the cat's UUID as the entity identifier."""

    cat_id: uuid.UUID


class AdoptCatRequested(_BaseCatEvent):
    event_type: Literal["AdoptCatRequested"] = "AdoptCatRequested"
    request_id: uuid.UUID
    name: str


class AdoptedCat(_BaseCatEvent):
    event_type: Literal["AdoptedCat"] = "AdoptedCat"
    cat: Cat


class CatRenameRequested(_BaseCatEvent):
    event_type: Literal["CatRenameRequested"] = "CatRenameRequested"
    request_id: uuid.UUID
    new_name: str


class CatRenamed(_BaseCatEvent):
    event_type: Literal["CatRenamed"] = "CatRenamed"
    new_name: str


class InteractionQueued(_BaseCatEvent):
    event_type: Literal["InteractionQueued"] = "InteractionQueued"
    request_id: uuid.UUID
    interaction: Interaction
    wallet_id: uuid.UUID
    inventory_id: uuid.UUID
    # Owner of the cat, so the engine can grant account-wide XP without a house
    # lookup. Optional for back-compat with events queued before this field
    # existed (the applier simply skips leveling when it's absent).
    profile_id: uuid.UUID | None = None


class InteractionOccurred(_BaseCatEvent):
    event_type: Literal["InteractionOccurred"] = "InteractionOccurred"
    request_id: uuid.UUID
    interaction: Interaction
    reaction: Reaction
    reward_coins: int = 0


class WentToSleep(_BaseCatEvent):
    event_type: Literal["WentToSleep"] = "WentToSleep"


class WokeUp(_BaseCatEvent):
    event_type: Literal["WokeUp"] = "WokeUp"


class MoodChanged(_BaseCatEvent):
    event_type: Literal["MoodChanged"] = "MoodChanged"
    previous_mood: Mood
    new_mood: Mood


class BuyItemQueued(_BaseCatEvent):
    event_type: Literal["BuyItemQueued"] = "BuyItemQueued"
    request_id: uuid.UUID
    food_type: FoodType
    wallet_id: uuid.UUID
    inventory_id: uuid.UUID


class PurchasedItem(_BaseCatEvent):
    event_type: Literal["PurchasedItem"] = "PurchasedItem"
    food_type: FoodType
    price: int


class LifeStageAdvanced(_BaseCatEvent):
    event_type: Literal["LifeStageAdvanced"] = "LifeStageAdvanced"
    previous_stage: LifeStage
    new_stage: LifeStage


class CatDied(_BaseCatEvent):
    event_type: Literal["CatDied"] = "CatDied"
    cause: Literal["old_age", "neglect", "admin"] = "old_age"
    final_stage: LifeStage = LifeStage.SENIOR
    age_seconds: float = 0.0


class AdminCatPatchRequested(_BaseCatEvent):
    event_type: Literal["AdminCatPatchRequested"] = "AdminCatPatchRequested"
    request_id: uuid.UUID
    actor_telegram_id: int
    patch: AdminCatPatch


class AdminCatPatched(_BaseCatEvent):
    event_type: Literal["AdminCatPatched"] = "AdminCatPatched"
    actor_telegram_id: int
    patch: AdminCatPatch


class AdminKillCatRequested(_BaseCatEvent):
    event_type: Literal["AdminKillCatRequested"] = "AdminKillCatRequested"
    request_id: uuid.UUID
    actor_telegram_id: int
    silent: bool = False


class AdminSilentReadoptRequested(_BaseCatEvent):
    """cat_id is the NEW cat_id about to be created; target user is target_telegram_id."""

    event_type: Literal["AdminSilentReadoptRequested"] = "AdminSilentReadoptRequested"
    request_id: uuid.UUID
    actor_telegram_id: int
    target_telegram_id: int
    name: str = "Whiskers"
    purge_old: bool = True


class AdminSilentReadopted(_BaseCatEvent):
    event_type: Literal["AdminSilentReadopted"] = "AdminSilentReadopted"
    actor_telegram_id: int
    target_telegram_id: int
    previous_cat_id: uuid.UUID | None = None


class ProfileLeveledUp(_BaseCatEvent):
    """Account-wide prestige level-up. Carries `cat_id`/`house_id` purely for
    shard routing (it's emitted while processing a cat/house event); the level
    itself belongs to the owning `profile_id`, not the cat."""

    event_type: Literal["ProfileLeveledUp"] = "ProfileLeveledUp"
    profile_id: uuid.UUID
    new_level: int
    total_xp: int


# House-scoped events (no cat_id; they belong to a house identified by house_id)


class HouseCreationRequested(_BaseEvent):
    event_type: Literal["HouseCreationRequested"] = "HouseCreationRequested"
    request_id: uuid.UUID
    # Optional only for backward-compat: events appended before the
    # telegram_id→profile_id migration carry a `telegram_id` (ignored as an
    # extra key) and no `profile_id`. Such records are historical commands that
    # have already been consumed, so they're never re-handled — keeping the field
    # optional just lets them deserialize during stream scans/replay instead of
    # crashing. Newly emitted events always set `profile_id`.
    profile_id: uuid.UUID | None = None
    initial_capacity: int = 1


class HouseCreated(_BaseEvent):
    event_type: Literal["HouseCreated"] = "HouseCreated"
    request_id: uuid.UUID
    # Optional only for backward-compat — see HouseCreationRequested.
    profile_id: uuid.UUID | None = None
    max_cat_capacity: int


class CatAddedToHouse(_BaseCatEvent):
    event_type: Literal["CatAddedToHouse"] = "CatAddedToHouse"
    source: Literal["adoption", "admin_readopt"] = "adoption"


class CatRemovedFromHouse(_BaseCatEvent):
    event_type: Literal["CatRemovedFromHouse"] = "CatRemovedFromHouse"
    reason: Literal["death", "admin_kill", "admin_readopt_purge"] = "death"


class HouseCapacityIncreased(_BaseEvent):
    """A house gained a cat slot because its owner reached an unlock level."""

    event_type: Literal["HouseCapacityIncreased"] = "HouseCapacityIncreased"
    profile_id: uuid.UUID
    new_capacity: int
    triggered_by_level: int


DomainEvent = Annotated[
    AdoptCatRequested
    | AdoptedCat
    | CatRenameRequested
    | CatRenamed
    | InteractionQueued
    | InteractionOccurred
    | WentToSleep
    | WokeUp
    | MoodChanged
    | BuyItemQueued
    | PurchasedItem
    | LifeStageAdvanced
    | CatDied
    | ProfileLeveledUp
    | AdminCatPatchRequested
    | AdminCatPatched
    | AdminKillCatRequested
    | AdminSilentReadoptRequested
    | AdminSilentReadopted
    | HouseCreationRequested
    | HouseCreated
    | CatAddedToHouse
    | CatRemovedFromHouse
    | HouseCapacityIncreased,
    Field(discriminator="event_type"),
]
