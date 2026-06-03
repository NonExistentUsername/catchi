from __future__ import annotations

from datetime import datetime

from catchi.domain.cat import Cat, PassiveCatUpdater
from catchi.domain.engine.death_watcher import DeathWatcher
from catchi.domain.engine.life_stage_watcher import LifeStageWatcher
from catchi.domain.engine.mood_watcher import MoodWatcher
from catchi.domain.engine.sleep_watcher import SleepWatcher
from catchi.domain.events import CatDied, DomainEvent


class TickProcessor:
    """Runs one deterministic tick over a Cat and returns any transition events."""

    def __init__(
        self,
        passive_updater: PassiveCatUpdater,
        sleep_watcher: SleepWatcher,
        mood_watcher: MoodWatcher,
        life_stage_watcher: LifeStageWatcher | None = None,
        death_watcher: DeathWatcher | None = None,
    ):
        self._passive = passive_updater
        self._sleep = sleep_watcher
        self._mood = mood_watcher
        self._life_stage = life_stage_watcher
        self._death = death_watcher

    def process(self, cat: Cat, now: datetime) -> tuple[Cat, list[DomainEvent]]:
        # Dead cats freeze in place — no decay, no transitions.
        if cat.is_dead:
            return cat, []

        pre = cat
        seconds_passed = max(0.0, (now - pre.last_tick_update).total_seconds())
        ticked = self._passive.update_cat(pre, now)

        events: list[DomainEvent] = []

        ticked, sleep_events = self._sleep.check(ticked, now)
        events.extend(sleep_events)

        ticked, mood_events = self._mood.check(pre, ticked, now)
        events.extend(mood_events)

        if self._life_stage is not None:
            ticked, stage_events = self._life_stage.check(ticked, now)
            events.extend(stage_events)

        if self._death is not None:
            ticked, death_events = self._death.check(ticked, now, seconds_passed)
            events.extend(death_events)
            # If the cat just died, drop any other transitions emitted this
            # tick — they'd be confusing ("WokeUp + CatDied" for the same cat).
            if any(isinstance(e, CatDied) for e in death_events):
                events = [e for e in events if isinstance(e, CatDied)]

        return ticked, events
