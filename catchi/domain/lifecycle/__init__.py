from catchi.domain.lifecycle.aging import (
    compute_age_seconds,
    compute_life_fraction,
    compute_lifespan_seconds,
    compute_stage,
)
from catchi.domain.lifecycle.config import (
    LifecycleConfig,
    StageMultipliers,
    default_stage_multipliers,
)
from catchi.domain.lifecycle.stage import (
    STAGE_BOUNDARIES,
    LifeStage,
    StageBoundary,
    is_after,
    stage_index,
)

__all__ = [
    "STAGE_BOUNDARIES",
    "LifeStage",
    "LifecycleConfig",
    "StageBoundary",
    "StageMultipliers",
    "compute_age_seconds",
    "compute_life_fraction",
    "compute_lifespan_seconds",
    "compute_stage",
    "default_stage_multipliers",
    "is_after",
    "stage_index",
]
