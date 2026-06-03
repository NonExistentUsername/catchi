from __future__ import annotations

from datetime import datetime

from catchi.domain.cat import Cat
from catchi.domain.events import DomainEvent, LifeStageAdvanced
from catchi.domain.lifecycle import LifecycleConfig, compute_stage, is_after


class LifeStageWatcher:
    """Emits LifeStageAdvanced when the cat's age crosses into a later stage.

    Monotonic only — never regresses. Skips dead cats.
    """

    def __init__(self, config: LifecycleConfig):
        self._config = config

    def check(self, cat: Cat, now: datetime) -> tuple[Cat, list[DomainEvent]]:
        if cat.is_dead:
            return cat, []

        derived_stage = compute_stage(cat.born_at, cat.breed, now, self._config)
        if not is_after(derived_stage, cat.life_stage):
            return cat, []

        previous = cat.life_stage
        advanced = cat.with_advanced_stage(derived_stage)
        return advanced, [
            LifeStageAdvanced(
                cat_id=cat.cat_id,
                at=now,
                previous_stage=previous,
                new_stage=derived_stage,
            )
        ]
