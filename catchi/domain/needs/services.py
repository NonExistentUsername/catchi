from typing import assert_never

from catchi.domain.food.types import FoodType


def food_type_to_hunger_increase(food_type: FoodType) -> float:
    match food_type:
        case FoodType.APPLE:
            return 0.05
        case FoodType.BANANA:
            return 0.05
        case FoodType.CHICKEN:
            return 0.35
        case FoodType.BEEF:
            return 0.35
        case FoodType.FISH:
            return 0.4
        case FoodType.COOKIES:
            return 0.15
        case FoodType.CAKE:
            return 0.2
        case _:
            assert_never(food_type)
