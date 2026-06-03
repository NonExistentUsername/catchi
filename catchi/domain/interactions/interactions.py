import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.reactions import Reaction


class BaseInteraction(BaseModel):
    model_config = ConfigDict(frozen=True)


class Pet(BaseInteraction):
    type: Literal["Pet"] = "Pet"
    duration_seconds: float = Field(..., gt=0)


class Feed(BaseInteraction):
    type: Literal["Feed"] = "Feed"
    food_id: uuid.UUID


class GiveWater(BaseInteraction):
    type: Literal["GiveWater"] = "GiveWater"
    amount: float = Field(..., gt=0, le=1)


class Play(BaseInteraction):
    type: Literal["Play"] = "Play"
    duration_seconds: float = Field(..., gt=0)


class Brush(BaseInteraction):
    type: Literal["Brush"] = "Brush"
    duration_seconds: float = Field(..., gt=0)


Interaction = Annotated[
    Pet | Feed | GiveWater | Play | Brush,
    Field(discriminator="type"),
]


class InteractionRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    interaction: Interaction
    reaction: Reaction
    at: datetime
