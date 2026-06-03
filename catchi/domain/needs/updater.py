from catchi.domain.lifecycle import StageMultipliers
from catchi.domain.needs.needs import Needs


class PassiveNeedsUpdater:
    def __init__(
        self,
        hunger_decay_per_second: float = 0.0001,
        thirst_decay_per_second: float = 0.0001,
        happiness_decay_per_second: float = 0.00005,
        cleanliness_decay_per_second: float = 0.00002,
        sleepiness_increase_per_second: float = 0.0003,
        sleepiness_decay_per_second: float = 0.001,
        min_happiness_allowed: float = 0.3,
    ):
        self.hunger_decay_per_second = hunger_decay_per_second
        self.thirst_decay_per_second = thirst_decay_per_second
        self.happiness_decay_per_second = happiness_decay_per_second
        self.cleanliness_decay_per_second = cleanliness_decay_per_second
        self.min_happiness_allowed = min_happiness_allowed

        self.sleepiness_increase_per_second = sleepiness_increase_per_second
        self.sleepiness_decay_per_second = sleepiness_decay_per_second

    def update_needs(
        self,
        needs: Needs,
        seconds_passed: float,
        is_cat_asleep: bool = False,
        stage_multipliers: StageMultipliers | None = None,
    ) -> Needs:
        m = stage_multipliers or StageMultipliers()
        new_hunger = max(
            0.0,
            needs.hunger - self.hunger_decay_per_second * m.hunger * seconds_passed,
        )
        new_thirst = max(
            0.0,
            needs.thirst - self.thirst_decay_per_second * m.thirst * seconds_passed,
        )
        new_happiness = max(
            self.min_happiness_allowed,
            needs.happiness
            - self.happiness_decay_per_second * m.happiness * seconds_passed,
        )
        new_cleanliness = max(
            0.0,
            needs.cleanliness
            - self.cleanliness_decay_per_second * m.cleanliness * seconds_passed,
        )

        if is_cat_asleep:
            new_sleepiness = max(
                0.0,
                needs.sleepiness - self.sleepiness_decay_per_second * seconds_passed,
            )
        else:
            new_sleepiness = min(
                1.0,
                needs.sleepiness
                + self.sleepiness_increase_per_second
                * m.sleepiness_increase
                * seconds_passed,
            )

        return Needs(
            hunger=new_hunger,
            thirst=new_thirst,
            happiness=new_happiness,
            cleanliness=new_cleanliness,
            sleepiness=new_sleepiness,
        )
