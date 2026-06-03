from catchi.domain.cat.cat import Cat


class SleepStrategy:
    def do_cat_requires_sleep(self, cat: Cat) -> bool:
        return cat.needs.sleepiness > 0.5

    def do_cat_wants_to_wake_up(self, cat: Cat) -> bool:
        return cat.needs.sleepiness < 0.2
