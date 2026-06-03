from __future__ import annotations
import uuid

from pydantic import BaseModel, ConfigDict, Field
from catchi.domain.breed import BreedType
from catchi.domain.personality import Personality
from catchi.domain.needs import Needs
from catchi.domain.interactions import InteractionRecord
from catchi.domain.lifecycle import LifeStage

from datetime import datetime, timezone


class Cat(BaseModel):
    model_config = ConfigDict(frozen=True)

    # Unique identifier for the cat
    cat_id: uuid.UUID

    # House the cat belongs to. Optional during the cat→house migration; once
    # populated it is the shard-routing key and the reverse-lookup target for
    # death side-effects so we don't need to query Profile.
    house_id: uuid.UUID | None = None

    name: str

    # Constants for the cat, influences behavior
    breed: BreedType
    personality: Personality

    # Current needs of the cat, changes over time and interactions
    needs: Needs

    # Current state of the cat, changes over time and interactions
    is_asleep: bool = False
    is_dead: bool = False

    # Lifecycle. Existing serialized cats without these fields default to
    # being freshly-born kittens — the first persist after load freezes the value.
    born_at: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )
    life_stage: LifeStage = LifeStage.KITTEN

    interaction_history: list[InteractionRecord] = Field(default_factory=list)

    last_tick_update: datetime = Field(
        default_factory=lambda: datetime.now(tz=timezone.utc)
    )

    def with_new_needs(self, new_needs: Needs, *, last_tick_update: datetime) -> Cat:
        return self.model_copy(
            update={
                "needs": new_needs,
                "last_tick_update": last_tick_update,
            }
        )

    def with_new_name(self, new_name: str) -> Cat:
        return self.model_copy(update={"name": new_name})

    def with_new_record(self, record: InteractionRecord) -> Cat:
        return self.model_copy(
            update={"interaction_history": [*self.interaction_history, record]}
        )

    def go_to_sleep(self) -> Cat:
        return self.model_copy(update={"is_asleep": True})

    def wake_up(self) -> Cat:
        return self.model_copy(update={"is_asleep": False})

    def with_advanced_stage(self, new_stage: LifeStage) -> Cat:
        return self.model_copy(update={"life_stage": new_stage})

    def die(self) -> Cat:
        # A dead cat is also forced awake so the death overlay isn't masked
        # by sleep visuals on the frontend.
        return self.model_copy(update={"is_dead": True, "is_asleep": False})
