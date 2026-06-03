from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Fed(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["Fed"] = "Fed"
    amount: float = Field(gt=0, le=1)


class CatRefusedFood(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatRefusedFood"] = "CatRefusedFood"


class GotWater(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["GotWater"] = "GotWater"
    amount: float = Field(gt=0, le=1)


class CatRefusedWater(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatRefusedWater"] = "CatRefusedWater"


class Petted(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["Petted"] = "Petted"
    happiness_increase: float = Field(gt=0, le=1)


class CatRefusedPetting(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatRefusedPetting"] = "CatRefusedPetting"
    happiness_decrease: float = Field(gt=0, le=1)


class CatBites(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatBites"] = "CatBites"
    happiness_decrease: float = Field(gt=0, le=1)


class CatScratches(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatScratches"] = "CatScratches"
    happiness_decrease: float = Field(gt=0, le=1)


class Played(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["Played"] = "Played"
    happiness_increase: float = Field(gt=0, le=1)


class CatRefusedPlay(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatRefusedPlay"] = "CatRefusedPlay"
    happiness_decrease: float = Field(gt=0, le=1)


class Brushed(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["Brushed"] = "Brushed"
    cleanliness_increase: float = Field(gt=0, le=1)
    happiness_increase: float = Field(gt=0, le=1)


class CatRefusedBrushing(BaseModel):
    model_config = ConfigDict(frozen=True)
    type: Literal["CatRefusedBrushing"] = "CatRefusedBrushing"
    cleanliness_decrease: float = Field(gt=0, le=1)
    happiness_decrease: float = Field(gt=0, le=1)


Reaction = Annotated[
    Fed
    | CatRefusedFood
    | GotWater
    | CatRefusedWater
    | Petted
    | CatRefusedPetting
    | CatBites
    | CatScratches
    | Played
    | CatRefusedPlay
    | Brushed
    | CatRefusedBrushing,
    Field(discriminator="type"),
]
