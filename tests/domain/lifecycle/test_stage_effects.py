"""Per-stage gameplay effects: decay rates and reaction strength."""

from datetime import timedelta

from catchi.domain.behavior.applier import apply_reaction
from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.lifecycle import (
    LifeStage,
    StageMultipliers,
    default_stage_multipliers,
)
from catchi.domain.needs import Needs, PassiveNeedsUpdater
from catchi.domain.reactions import Petted


def test_kitten_loses_hunger_faster_than_adult() -> None:
    base = PassiveNeedsUpdater()
    starting = Needs(hunger=1.0, thirst=1.0, happiness=1.0, cleanliness=1.0)
    seconds = 60.0

    adult = base.update_needs(
        starting, seconds, stage_multipliers=default_stage_multipliers(LifeStage.ADULT)
    )
    kitten = base.update_needs(
        starting, seconds, stage_multipliers=default_stage_multipliers(LifeStage.KITTEN)
    )

    assert kitten.hunger < adult.hunger
    assert kitten.thirst < adult.thirst


def test_senior_loses_hunger_slower_than_adult() -> None:
    base = PassiveNeedsUpdater()
    starting = Needs(hunger=1.0, thirst=1.0, happiness=1.0, cleanliness=1.0)
    seconds = 60.0

    adult = base.update_needs(
        starting, seconds, stage_multipliers=default_stage_multipliers(LifeStage.ADULT)
    )
    senior = base.update_needs(
        starting, seconds, stage_multipliers=default_stage_multipliers(LifeStage.SENIOR)
    )

    assert senior.hunger > adult.hunger
    assert senior.cleanliness > adult.cleanliness


def test_passive_cat_updater_uses_cat_life_stage() -> None:
    """Same Cat at two different stages decays differently end-to-end."""
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    later = cat.last_tick_update + timedelta(seconds=120)
    updater = PassiveCatUpdater(PassiveNeedsUpdater())

    kitten = updater.update_cat(cat.with_advanced_stage(LifeStage.KITTEN), later)
    senior = updater.update_cat(cat.with_advanced_stage(LifeStage.SENIOR), later)

    assert kitten.needs.hunger < senior.needs.hunger


def test_reaction_strength_scales_petted_delta() -> None:
    needs = Needs(happiness=0.5)
    reaction = Petted(happiness_increase=0.10)

    base = apply_reaction(needs, reaction, strength=1.0)
    boosted = apply_reaction(needs, reaction, strength=1.5)
    muted = apply_reaction(needs, reaction, strength=0.5)

    assert base.happiness == 0.6
    assert boosted.happiness > base.happiness
    assert muted.happiness < base.happiness


def test_default_stage_multipliers_for_kitten_overreacts() -> None:
    assert default_stage_multipliers(LifeStage.KITTEN).reaction_strength > 1.0
    assert default_stage_multipliers(LifeStage.SENIOR).reaction_strength < 1.0


def test_explicit_stage_multipliers_override_defaults() -> None:
    needs = Needs(happiness=0.5)
    custom = StageMultipliers(reaction_strength=2.0)
    boosted = apply_reaction(
        needs, Petted(happiness_increase=0.1), strength=custom.reaction_strength
    )
    assert boosted.happiness == 0.7
