from __future__ import annotations

from datetime import datetime

from catchi.domain.cat import Cat
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.events import DomainEvent, WentToSleep, WokeUp


class SleepWatcher:
    """Emits WentToSleep / WokeUp when a ticked cat crosses the sleep thresholds."""

    def __init__(self, strategy: SleepStrategy):
        self._strategy = strategy

    def check(self, cat: Cat, now: datetime) -> tuple[Cat, list[DomainEvent]]:
        if cat.is_dead:
            return cat, []

        if cat.is_asleep:
            if self._strategy.do_cat_wants_to_wake_up(cat):
                return cat.wake_up(), [WokeUp(cat_id=cat.cat_id, at=now)]
            return cat, []

        if self._strategy.do_cat_requires_sleep(cat):
            return cat.go_to_sleep(), [WentToSleep(cat_id=cat.cat_id, at=now)]
        return cat, []
