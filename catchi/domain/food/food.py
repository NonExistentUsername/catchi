import uuid

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.food.types import FoodType
from catchi.domain.item import Item


class Food(Item):
    model_config = ConfigDict(frozen=True)

    name: str
    food_type: FoodType
