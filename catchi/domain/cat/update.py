from datetime import datetime

from catchi.domain.cat.cat import Cat
from catchi.domain.lifecycle import default_stage_multipliers
from catchi.domain.needs import PassiveNeedsUpdater


class PassiveCatUpdater:
    def __init__(self, needs_updater: PassiveNeedsUpdater):
        self.needs_updater = needs_updater

    def update_cat(self, cat: Cat, now: datetime) -> Cat:
        seconds_passed = (now - cat.last_tick_update).total_seconds()

        new_needs = self.needs_updater.update_needs(
            cat.needs,
            seconds_passed,
            is_cat_asleep=cat.is_asleep,
            stage_multipliers=default_stage_multipliers(cat.life_stage),
        )

        return cat.with_new_needs(new_needs, last_tick_update=now)
