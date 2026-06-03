from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.breed import BreedType
from catchi.domain.cat import Cat
from catchi.domain.lifecycle import LifeStage
from catchi.domain.personality import Personality


class NeedsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hunger: float | None = Field(default=None, ge=0, le=1)
    thirst: float | None = Field(default=None, ge=0, le=1)
    sleepiness: float | None = Field(default=None, ge=0, le=1)
    happiness: float | None = Field(default=None, ge=0, le=1)
    cleanliness: float | None = Field(default=None, ge=0, le=1)


class AdminCatPatch(BaseModel):
    """Partial update of any cat field. Only fields set to non-None are applied.

    Excludes:
      - cat_id (immutable identity)
      - is_dead (use the kill endpoint)
      - interaction_history (append-only via interactions)
      - last_tick_update (engine-managed)
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str | None = Field(default=None, min_length=1, max_length=32)
    needs: NeedsPatch | None = None
    is_asleep: bool | None = None
    life_stage: LifeStage | None = None
    breed: BreedType | None = None
    personality: Personality | None = None
    born_at: datetime | None = None


def build_patch_update(cat: Cat, patch: AdminCatPatch) -> dict:
    """Translate an AdminCatPatch into a model_copy(update=...) dict for Cat.

    Nested needs are merged with the cat's current Needs rather than overwritten,
    so a single-field needs patch keeps the other four needs intact.
    """
    update: dict = {}
    if patch.name is not None:
        update["name"] = patch.name
    if patch.is_asleep is not None:
        update["is_asleep"] = patch.is_asleep
    if patch.life_stage is not None:
        update["life_stage"] = patch.life_stage
    if patch.breed is not None:
        update["breed"] = patch.breed
    if patch.personality is not None:
        update["personality"] = patch.personality
    if patch.born_at is not None:
        update["born_at"] = patch.born_at
    if patch.needs is not None:
        needs_update = {
            k: v for k, v in patch.needs.model_dump().items() if v is not None
        }
        if needs_update:
            update["needs"] = cat.needs.model_copy(update=needs_update)
    return update
