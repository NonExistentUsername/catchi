from __future__ import annotations

from dataclasses import dataclass, field

from catchi.domain.breed import BREED_LIFESPAN_MULTIPLIER, BreedType
from catchi.domain.lifecycle.stage import LifeStage


@dataclass(frozen=True)
class StageMultipliers:
    """Per-stage multipliers applied to base need-decay rates and reaction strengths."""

    hunger: float = 1.0
    thirst: float = 1.0
    happiness: float = 1.0
    cleanliness: float = 1.0
    sleepiness_increase: float = 1.0
    reaction_strength: float = 1.0


_DEFAULT_STAGE_MULTIPLIERS: dict[LifeStage, StageMultipliers] = {
    LifeStage.KITTEN: StageMultipliers(
        hunger=1.50,
        thirst=1.40,
        happiness=0.90,
        cleanliness=1.20,
        sleepiness_increase=1.30,
        reaction_strength=1.30,
    ),
    LifeStage.ADOLESCENT: StageMultipliers(
        hunger=1.20,
        thirst=1.10,
        happiness=1.00,
        cleanliness=1.00,
        sleepiness_increase=1.10,
        reaction_strength=1.10,
    ),
    LifeStage.ADULT: StageMultipliers(),
    LifeStage.MATURE: StageMultipliers(
        hunger=0.90,
        thirst=1.00,
        happiness=1.00,
        cleanliness=0.90,
        sleepiness_increase=0.95,
        reaction_strength=0.95,
    ),
    LifeStage.SENIOR: StageMultipliers(
        hunger=0.80,
        thirst=0.90,
        happiness=1.10,
        cleanliness=0.80,
        sleepiness_increase=1.30,
        reaction_strength=0.80,
    ),
}


@dataclass(frozen=True)
class LifecycleConfig:
    """Tunables for the lifecycle system. One instance is shared across the engine."""

    base_lifespan_days: float = 45.0
    breed_multipliers: dict[BreedType, float] = field(
        default_factory=lambda: dict(BREED_LIFESPAN_MULTIPLIER)
    )
    stage_multipliers: dict[LifeStage, StageMultipliers] = field(
        default_factory=lambda: dict(_DEFAULT_STAGE_MULTIPLIERS)
    )

    # Senior-stage death model knobs.
    senior_max_daily_prob: float = 0.50
    senior_neglect_factor_max: float = 3.0
    hard_cap_lifespan_factor: float = 1.5

    def multipliers_for(self, stage: LifeStage) -> StageMultipliers:
        return self.stage_multipliers.get(stage, StageMultipliers())

    def lifespan_seconds(self, breed: BreedType) -> float:
        multiplier = self.breed_multipliers.get(breed, 1.0)
        return self.base_lifespan_days * 86400.0 * multiplier


def default_stage_multipliers(stage: LifeStage) -> StageMultipliers:
    """Pure module-level lookup of the *default* per-stage tuning.

    Use this from the domain core when injecting a LifecycleConfig would create
    awkward plumbing (e.g. apply_reaction, PassiveNeedsUpdater). Tests can still
    bypass this by passing an explicit StageMultipliers to the relevant function.
    """
    return _DEFAULT_STAGE_MULTIPLIERS.get(stage, StageMultipliers())
