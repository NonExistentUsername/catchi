from __future__ import annotations

from datetime import datetime

from catchi.domain.breed import BreedType
from catchi.domain.lifecycle.config import LifecycleConfig
from catchi.domain.lifecycle.stage import STAGE_BOUNDARIES, LifeStage


def compute_age_seconds(born_at: datetime, now: datetime) -> float:
    return max(0.0, (now - born_at).total_seconds())


def compute_lifespan_seconds(breed: BreedType, config: LifecycleConfig) -> float:
    return config.lifespan_seconds(breed)


def compute_life_fraction(
    born_at: datetime, breed: BreedType, now: datetime, config: LifecycleConfig
) -> float:
    """Fraction of effective lifespan elapsed. May exceed 1.0 for overdue cats."""
    lifespan = compute_lifespan_seconds(breed, config)
    if lifespan <= 0:
        return 0.0
    return compute_age_seconds(born_at, now) / lifespan


def compute_stage(
    born_at: datetime, breed: BreedType, now: datetime, config: LifecycleConfig
) -> LifeStage:
    frac = compute_life_fraction(born_at, breed, now, config)
    for boundary in STAGE_BOUNDARIES:
        if boundary.start_frac <= frac < boundary.end_frac:
            return boundary.stage
    return STAGE_BOUNDARIES[-1].stage
