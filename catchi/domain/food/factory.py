import random
import uuid
from typing import assert_never

from catchi.domain.food.food import Food
from catchi.domain.food.types import FoodType

_FOOD_NAMES: dict[FoodType, tuple[str, ...]] = {
    FoodType.APPLE: (
        "Crisp Apple",
        "Honeycrisp Apple",
        "Red Delicious Apple",
        "Golden Apple",
        "Granny Smith Apple",
    ),
    FoodType.BANANA: (
        "Ripe Banana",
        "Sweet Banana",
        "Mini Banana",
        "Cavendish Banana",
    ),
    FoodType.CHICKEN: (
        "Roast Chicken",
        "Grilled Chicken",
        "Chicken Tender",
        "Chicken Drumstick",
        "Fried Chicken",
    ),
    FoodType.BEEF: (
        "Beef Stew",
        "Prime Beef",
        "Beef Jerky",
        "Tender Steak",
        "Ground Beef",
    ),
    FoodType.FISH: (
        "Grilled Salmon",
        "Tuna Fillet",
        "Sardine Snack",
        "Mackerel",
        "Fresh Trout",
    ),
    FoodType.COOKIES: (
        "Chocolate Chip Cookie",
        "Oatmeal Cookie",
        "Butter Cookie",
        "Sugar Cookie",
    ),
    FoodType.CAKE: (
        "Chocolate Cake",
        "Vanilla Cake",
        "Strawberry Shortcake",
        "Carrot Cake",
    ),
}


class FoodFactory:
    def generate_food_name(
        self,
        food_type: FoodType,
        seed: int | None = None,
    ) -> str:
        rng = random.Random(seed)

        names = _FOOD_NAMES.get(food_type)

        if names is None:
            assert_never(food_type)

        return rng.choice(names)

    def create_food(
        self,
        food_type: FoodType,
        seed: int | None = None,
        food_id: uuid.UUID | None = None,
    ) -> Food:
        name = self.generate_food_name(food_type=food_type, seed=seed)

        return Food(
            name=name,
            food_type=food_type,
            item_id=food_id if food_id is not None else uuid.uuid4(),
        )
