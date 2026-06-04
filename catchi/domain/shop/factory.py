import random
from datetime import datetime

from catchi.domain.food import Food, FoodType
from catchi.domain.needs import food_type_to_hunger_increase
from catchi.domain.shop.shop import ItemForSale, Shop


class ShopFactory:
    def __init__(
        self,
        items_amount_for_sale: int = 5,
        min_price: int = 1,
        max_price: int = 25,
    ):
        self.items_amount_for_sale = items_amount_for_sale
        self.min_price = min_price
        self.max_price = max_price

    def get_seed_from_datetime(self, dt: datetime) -> int:
        # Leave only day, month, and year to ensure the same seed for the same day
        return int(dt.strftime("%Y%m%d"))

    def create_price_for_food(self, food_type: FoodType, rnd: random.Random) -> int:
        base_price_coef = food_type_to_hunger_increase(food_type)  # [0.0; 1.0]

        variability = rnd.randint(-1, 1)  # -1, 0, or +1

        price = (
            int(base_price_coef * self.max_price) + variability * 2
        )  # variability can change price by up to 2 units

        return max(self.min_price, min(price, self.max_price))

    def create_food_for_sale(self, current_datetime: datetime) -> list[ItemForSale]:
        seed = self.get_seed_from_datetime(current_datetime)
        rng = random.Random(seed)

        shuffled_food_types = list(FoodType)
        rng.shuffle(shuffled_food_types)

        food_items: list[ItemForSale] = []
        for index in range(self.items_amount_for_sale):
            food_type = shuffled_food_types[index % len(shuffled_food_types)]

            price = self.create_price_for_food(food_type, rng)

            food_items.append(ItemForSale(food_type=food_type, price=price))

        return food_items

    def create_shop(self, current_datetime: datetime) -> Shop:
        items_for_sale = self.create_food_for_sale(current_datetime)
        return Shop(items_for_sale=items_for_sale)
