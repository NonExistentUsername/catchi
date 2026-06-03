import uuid
from pydantic import BaseModel, ConfigDict, Field
from catchi.domain.item import Item
from catchi.domain.food.types import FoodType


class Food(Item):
    model_config = ConfigDict(frozen=True)

    name: str
    food_type: FoodType
