from __future__ import annotations

import random
from datetime import datetime
from typing import Callable, Literal

from catchi.domain.cat import Cat
from catchi.domain.events import CatDied, DomainEvent
from catchi.domain.lifecycle import (
    LifeStage,
    LifecycleConfig,
    compute_age_seconds,
    compute_lifespan_seconds,
)
from catchi.domain.lifecycle.stage import STAGE_BOUNDARIES


def _senior_start_frac() -> float:
    for boundary in STAGE_BOUNDARIES:
        if boundary.stage is LifeStage.SENIOR:
            return boundary.start_frac
    return 0.78


_SENIOR_START_FRAC = _senior_start_frac()


def _avg_needs(cat: Cat) -> float:
    n = cat.needs
    return (n.hunger + n.thirst + n.happiness + n.cleanliness) / 4.0


class DeathWatcher:
    """Decides when a cat dies.

    Two paths:
    * **Hard cap**: age > config.hard_cap_lifespan_factor × effective_lifespan.
      Always emits CatDied(cause="old_age"), regardless of awake state.
    * **Senior risk roll**: an awake senior cat rolls each tick. Probability
      scales with `senior_progress` (0 → just-turned-senior, 1 → expected death)
      and with neglect (low average needs amplify the probability up to
      `senior_neglect_factor_max`).

    A separate `seconds_since_last_tick` is required so the per-tick probability
    is consistent regardless of tick rate (the worker may also catch up after
    downtime with a single big tick).
    """

    def __init__(
        self,
        config: LifecycleConfig,
        random_source: Callable[[], float] | None = None,
    ):
        self._config = config
        self._random = random_source or random.random

    def check(
        self, cat: Cat, now: datetime, seconds_since_last_tick: float
    ) -> tuple[Cat, list[DomainEvent]]:
        if cat.is_dead:
            return cat, []

        lifespan = compute_lifespan_seconds(cat.breed, self._config)
        age = compute_age_seconds(cat.born_at, now)
        if lifespan <= 0:
            return cat, []

        # Hard cap — deterministic.
        if age > self._config.hard_cap_lifespan_factor * lifespan:
            return cat.die(), [self._died(cat, now, age, "old_age")]

        # Risk-roll only fires once a cat is in senior; sleeping cats rest.
        if cat.life_stage is not LifeStage.SENIOR or cat.is_asleep:
            return cat, []

        if seconds_since_last_tick <= 0:
            return cat, []

        per_tick_prob = self._per_tick_probability(
            cat, age, lifespan, seconds_since_last_tick
        )
        if per_tick_prob <= 0:
            return cat, []

        if self._random() < per_tick_prob:
            cause = "neglect" if _avg_needs(cat) < 0.3 else "old_age"
            return cat.die(), [self._died(cat, now, age, cause)]

        return cat, []

    def _per_tick_probability(
        self, cat: Cat, age: float, lifespan: float, seconds_since_last_tick: float
    ) -> float:
        senior_window = lifespan * (1.0 - _SENIOR_START_FRAC)
        if senior_window <= 0:
            return 0.0
        senior_progress = max(
            0.0,
            min(1.0, (age - lifespan * _SENIOR_START_FRAC) / senior_window),
        )

        avg = _avg_needs(cat)
        # Care threshold of 0.5 → factor 1.0; care of 0 → factor 1 + 4×0.5 = 3.0.
        neglect_raw = 1.0 + 4.0 * max(0.0, 0.5 - avg)
        neglect_factor = min(self._config.senior_neglect_factor_max, neglect_raw)

        daily_prob = (
            senior_progress * self._config.senior_max_daily_prob * neglect_factor
        )
        return daily_prob * (seconds_since_last_tick / 86400.0)

    @staticmethod
    def _died(
        cat: Cat,
        now: datetime,
        age: float,
        cause: Literal["old_age", "neglect", "admin"],
    ) -> CatDied:
        return CatDied(
            cat_id=cat.cat_id,
            at=now,
            cause=cause,
            final_stage=cat.life_stage,
            age_seconds=age,
        )
