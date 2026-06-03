import uuid
from datetime import datetime, timezone

from pydantic import TypeAdapter

from catchi.domain.behavior import Mood
from catchi.domain.cat import CatFactory
from catchi.domain.events import (
    AdoptedCat,
    CatDied,
    DomainEvent,
    CatRenamed,
    CatRenameRequested,
    InteractionOccurred,
    InteractionQueued,
    LifeStageAdvanced,
    MoodChanged,
    PurchasedItem,
    WentToSleep,
    WokeUp,
)
from catchi.domain.lifecycle import LifeStage
from catchi.domain.food.types import FoodType
from catchi.domain.interactions import Feed, Pet
from catchi.domain.reactions import Fed, Petted


_CAT_ID = uuid.uuid4()
_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
_ADAPTER: TypeAdapter = TypeAdapter(DomainEvent)


def _roundtrip(event: DomainEvent) -> DomainEvent:
    return _ADAPTER.validate_python(_ADAPTER.dump_python(event, mode="json"))


def test_cat_rename_requested_roundtrip() -> None:
    event = CatRenameRequested(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        new_name="Pepper",
    )
    restored = _roundtrip(event)
    assert isinstance(restored, CatRenameRequested)
    assert restored.new_name == "Pepper"


def test_cat_renamed_roundtrip() -> None:
    event = CatRenamed(cat_id=_CAT_ID, at=_NOW, new_name="Pepper")
    restored = _roundtrip(event)
    assert isinstance(restored, CatRenamed)
    assert restored.new_name == "Pepper"


def test_adopted_cat_roundtrip() -> None:
    cat = CatFactory().create_cat(name="Whiskers", new_cat_id=_CAT_ID, seed=42)
    event = AdoptedCat(cat_id=_CAT_ID, at=_NOW, cat=cat)

    restored = _roundtrip(event)

    assert isinstance(restored, AdoptedCat)
    assert restored.cat.cat_id == _CAT_ID
    assert restored.cat.name == "Whiskers"


def test_interaction_queued_roundtrip() -> None:
    event = InteractionQueued(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        interaction=Feed(food_id=uuid.uuid4()),
        wallet_id=uuid.uuid4(),
        inventory_id=uuid.uuid4(),
    )

    restored = _roundtrip(event)

    assert isinstance(restored, InteractionQueued)
    assert isinstance(restored.interaction, Feed)


def test_interaction_occurred_roundtrip() -> None:
    event = InteractionOccurred(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        interaction=Pet(duration_seconds=10.0),
        reaction=Petted(happiness_increase=0.1),
        reward_coins=2,
    )

    restored = _roundtrip(event)

    assert isinstance(restored, InteractionOccurred)
    assert isinstance(restored.interaction, Pet)
    assert isinstance(restored.reaction, Petted)
    assert restored.reward_coins == 2


def test_interaction_occurred_with_fed_reaction_roundtrip() -> None:
    event = InteractionOccurred(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        interaction=Feed(food_id=uuid.uuid4()),
        reaction=Fed(amount=0.3),
        reward_coins=1,
    )

    restored = _roundtrip(event)

    assert isinstance(restored.reaction, Fed)
    assert restored.reaction.amount == 0.3


def test_went_to_sleep_roundtrip() -> None:
    event = WentToSleep(cat_id=_CAT_ID, at=_NOW)
    restored = _roundtrip(event)
    assert isinstance(restored, WentToSleep)


def test_woke_up_roundtrip() -> None:
    event = WokeUp(cat_id=_CAT_ID, at=_NOW)
    restored = _roundtrip(event)
    assert isinstance(restored, WokeUp)


def test_mood_changed_roundtrip() -> None:
    event = MoodChanged(
        cat_id=_CAT_ID,
        at=_NOW,
        previous_mood=Mood.CONTENT,
        new_mood=Mood.GRUMPY,
    )

    restored = _roundtrip(event)

    assert isinstance(restored, MoodChanged)
    assert restored.previous_mood is Mood.CONTENT
    assert restored.new_mood is Mood.GRUMPY


def test_purchased_item_roundtrip() -> None:
    event = PurchasedItem(
        cat_id=_CAT_ID,
        at=_NOW,
        food_type=FoodType.CHICKEN,
        price=5,
    )

    restored = _roundtrip(event)

    assert isinstance(restored, PurchasedItem)
    assert restored.food_type is FoodType.CHICKEN
    assert restored.price == 5


def test_life_stage_advanced_roundtrip() -> None:
    event = LifeStageAdvanced(
        cat_id=_CAT_ID,
        at=_NOW,
        previous_stage=LifeStage.KITTEN,
        new_stage=LifeStage.ADOLESCENT,
    )
    restored = _roundtrip(event)
    assert isinstance(restored, LifeStageAdvanced)
    assert restored.previous_stage is LifeStage.KITTEN
    assert restored.new_stage is LifeStage.ADOLESCENT


def test_cat_died_roundtrip() -> None:
    event = CatDied(
        cat_id=_CAT_ID,
        at=_NOW,
        cause="neglect",
        final_stage=LifeStage.SENIOR,
        age_seconds=3_888_000.0,
    )
    restored = _roundtrip(event)
    assert isinstance(restored, CatDied)
    assert restored.cause == "neglect"
    assert restored.final_stage is LifeStage.SENIOR
    assert restored.age_seconds == 3_888_000.0


def test_discriminator_picks_correct_variant() -> None:
    queued = InteractionQueued(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        interaction=Pet(duration_seconds=5.0),
        wallet_id=uuid.uuid4(),
        inventory_id=uuid.uuid4(),
    )
    occurred = InteractionOccurred(
        cat_id=_CAT_ID,
        at=_NOW,
        request_id=uuid.uuid4(),
        interaction=Pet(duration_seconds=5.0),
        reaction=Petted(happiness_increase=0.05),
    )

    assert type(_roundtrip(queued)) is InteractionQueued
    assert type(_roundtrip(occurred)) is InteractionOccurred
