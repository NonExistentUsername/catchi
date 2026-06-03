"""Factories seed a local `random.Random(seed)` rather than the global RNG.

These tests lock in that a given seed still yields a reproducible result (so the
isolation refactor didn't change behavior) without mutating global random state.
"""

from catchi.domain.breed import BreedType
from catchi.domain.cat import CatFactory
from catchi.domain.food import FoodFactory, FoodType
from catchi.domain.personality import PersonalityFactory


def test_personality_is_deterministic_per_seed() -> None:
    a = PersonalityFactory().generate_random_personality(seed=42)
    b = PersonalityFactory().generate_random_personality(seed=42)
    assert a == b


def test_personality_differs_across_seeds() -> None:
    a = PersonalityFactory().generate_random_personality(seed=1)
    b = PersonalityFactory().generate_random_personality(seed=2)
    assert a != b


def test_create_personality_is_deterministic_per_breed() -> None:
    factory = PersonalityFactory()
    assert factory.create_personality(BreedType.PERSIAN) == factory.create_personality(
        BreedType.PERSIAN
    )


def test_food_name_is_deterministic_per_seed() -> None:
    a = FoodFactory().generate_food_name(FoodType.FISH, seed=7)
    b = FoodFactory().generate_food_name(FoodType.FISH, seed=7)
    assert a == b


def test_select_breed_is_deterministic_per_seed() -> None:
    assert CatFactory().select_breed(seed=5) == CatFactory().select_breed(seed=5)


def test_factories_do_not_mutate_global_random_state() -> None:
    import random

    random.seed(123)
    expected = [random.random() for _ in range(3)]

    random.seed(123)
    first = random.random()
    # Interleave factory calls that previously reseeded the global RNG.
    PersonalityFactory().generate_random_personality(seed=999)
    FoodFactory().generate_food_name(FoodType.CAKE, seed=999)
    CatFactory().select_breed(seed=999)
    rest = [random.random() for _ in range(2)]

    assert [first, *rest] == expected
