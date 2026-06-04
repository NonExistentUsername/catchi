from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.food import FoodType


class ItemForSale(BaseModel):
    food_type: FoodType
    price: int = Field(default=1, ge=0, le=100)


class Shop(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(default="Cats Shop")
    location: str = Field(default="City Center")

    items_for_sale: list[ItemForSale] = Field(default_factory=list)
