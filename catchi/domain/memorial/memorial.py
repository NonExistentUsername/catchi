from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from catchi.domain.breed import BreedType
from catchi.domain.lifecycle import LifeStage


class CatMemorial(BaseModel):
    """A frozen record of a cat that has gone to the cat planet.

    Owned by a profile; persisted forever (or until the player asks otherwise).
    """

    model_config = ConfigDict(frozen=True)

    cat_id: uuid.UUID
    profile_id: uuid.UUID

    name: str
    breed: BreedType

    born_at: datetime
    died_at: datetime
    lifespan_seconds: float

    final_stage: LifeStage
    cause_of_death: Literal["old_age", "neglect", "admin"]
    interaction_count: int
