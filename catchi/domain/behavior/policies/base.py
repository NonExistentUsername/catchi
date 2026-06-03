from __future__ import annotations

import random
from dataclasses import dataclass, field
from math import exp
from typing import Protocol, TypeVar, runtime_checkable

from catchi.domain.behavior import tuning
from catchi.domain.behavior.memory import MemoryTrace

T = TypeVar("T")


def sigmoid(x: float) -> float:
    """Standard logistic. Callers multiply x by their own steepness constant."""
    if x >= 0:
        z = exp(-x)
        return 1.0 / (1.0 + z)
    z = exp(x)
    return z / (1.0 + z)


def bernoulli(rng: random.Random, p: float) -> bool:
    if p <= 0.0:
        return False
    if p >= 1.0:
        return True
    return rng.random() < p


def weighted_choice(rng: random.Random, options: list[tuple[T, float]]) -> T:
    total = sum(max(0.0, w) for _, w in options)
    if total <= 0.0:
        raise ValueError("weighted_choice: all weights are zero or negative")
    roll = rng.random() * total
    acc = 0.0
    for item, w in options:
        acc += max(0.0, w)
        if roll < acc:
            return item
    return options[-1][0]  # numerical safety net


def sample_intensity(
    rng: random.Random,
    mean: float,
    sigma: float,
    *,
    lo: float = 0.01,
    hi: float = 1.0,
) -> float:
    value = rng.gauss(mean, sigma)
    return max(lo, min(hi, value))


def fatigue(memory: MemoryTrace, interaction_name: str) -> float:
    raw = memory.recent_counts.get(interaction_name, 0.0)
    return min(1.0, raw / tuning.FATIGUE_SOFT_CAP)


from catchi.domain.interactions import Interaction  # noqa: E402
from catchi.domain.needs import Needs  # noqa: E402
from catchi.domain.personality import Personality  # noqa: E402
from catchi.domain.reactions import Reaction  # noqa: E402

from catchi.domain.behavior.state import EffectiveState  # noqa: E402


@dataclass
class _TraceData:
    """Mutable scratch struct policies fill during decide()."""

    stage1_probabilities: dict[str, float] = field(default_factory=dict)
    stage2_probabilities: dict[str, float] = field(default_factory=dict)
    factors: list[tuple[str, float, str]] = field(default_factory=list)
    # each tuple: (name, value, direction) — mirrors FactorContribution


@runtime_checkable
class Policy(Protocol):
    INTERACTION: type[Interaction]
    CANDIDATE_REACTIONS: tuple[type[Reaction], ...]

    def decide(
        self,
        state: EffectiveState,
        personality: Personality,
        needs: Needs,
        memory: MemoryTrace,
        interaction: Interaction,
        rng: random.Random,
    ) -> tuple[Reaction, _TraceData]: ...
