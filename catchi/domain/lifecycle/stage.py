from __future__ import annotations

import enum
from dataclasses import dataclass


class LifeStage(enum.Enum):
    KITTEN = "kitten"
    ADOLESCENT = "adolescent"
    ADULT = "adult"
    MATURE = "mature"
    SENIOR = "senior"


@dataclass(frozen=True)
class StageBoundary:
    stage: LifeStage
    start_frac: float  # inclusive
    end_frac: float  # exclusive (Senior is open-ended)


# Boundaries are fractions of a cat's effective lifespan, so per-breed
# multipliers naturally rescale the stages without re-tuning the table.
STAGE_BOUNDARIES: tuple[StageBoundary, ...] = (
    StageBoundary(LifeStage.KITTEN, 0.00, 0.13),
    StageBoundary(LifeStage.ADOLESCENT, 0.13, 0.31),
    StageBoundary(LifeStage.ADULT, 0.31, 0.56),
    StageBoundary(LifeStage.MATURE, 0.56, 0.78),
    StageBoundary(LifeStage.SENIOR, 0.78, float("inf")),
)


_STAGE_ORDER = {b.stage: i for i, b in enumerate(STAGE_BOUNDARIES)}


def stage_index(stage: LifeStage) -> int:
    return _STAGE_ORDER[stage]


def is_after(stage: LifeStage, other: LifeStage) -> bool:
    return _STAGE_ORDER[stage] > _STAGE_ORDER[other]
