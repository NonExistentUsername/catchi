from datetime import datetime, timedelta, timezone

from catchi.domain.cat import CatFactory, PassiveCatUpdater
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.engine import MoodWatcher, SleepWatcher, TickProcessor
from catchi.domain.events import WentToSleep
from catchi.domain.needs import Needs, PassiveNeedsUpdater


def _processor() -> TickProcessor:
    return TickProcessor(
        passive_updater=PassiveCatUpdater(PassiveNeedsUpdater()),
        sleep_watcher=SleepWatcher(SleepStrategy()),
        mood_watcher=MoodWatcher(),
    )


def test_freshly_adopted_cat_does_not_immediately_fall_asleep() -> None:
    """A cat with default needs must not go to sleep on the first tick."""
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    just_after = cat.last_tick_update + timedelta(seconds=1)

    new_cat, events = _processor().process(cat, just_after)

    assert new_cat.is_asleep is False
    assert events == []


def test_tick_decays_needs_when_awake() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    later = cat.last_tick_update + timedelta(seconds=100)

    new_cat, events = _processor().process(cat, later)

    assert new_cat.needs.hunger < cat.needs.hunger
    assert new_cat.needs.thirst < cat.needs.thirst


def test_tick_emits_sleep_event_when_threshold_crossed() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    cat = cat.model_copy(
        update={
            "needs": Needs(**{**cat.needs.model_dump(), "sleepiness": 0.49}),
        }
    )
    # 100 s of awake time pushes sleepiness past 0.5.
    later = cat.last_tick_update + timedelta(seconds=100)

    new_cat, events = _processor().process(cat, later)

    assert new_cat.is_asleep is True
    assert any(isinstance(e, WentToSleep) for e in events)


def test_tick_on_sleeping_cat_decays_sleepiness() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    cat = cat.model_copy(
        update={
            "needs": Needs(**{**cat.needs.model_dump(), "sleepiness": 0.9}),
            "is_asleep": True,
        }
    )
    later = cat.last_tick_update + timedelta(seconds=100)

    new_cat, _events = _processor().process(cat, later)

    assert new_cat.is_asleep is True
    assert new_cat.needs.sleepiness < cat.needs.sleepiness


def test_sub_second_ticks_accumulate_decay() -> None:
    """At 20 Hz (50 ms per tick) decay must still advance, not truncate to zero."""
    processor = _processor()
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    original_hunger = cat.needs.hunger

    now = cat.last_tick_update
    for _ in range(40):  # 40 × 50 ms = 2 simulated seconds
        now = now + timedelta(milliseconds=50)
        cat, _events = processor.process(cat, now)

    assert cat.needs.hunger < original_hunger


def test_tick_is_deterministic_given_same_inputs() -> None:
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    at = cat.last_tick_update + timedelta(seconds=30)

    result_a, events_a = _processor().process(cat, at)
    result_b, events_b = _processor().process(cat, at)

    assert result_a.needs == result_b.needs
    assert result_a.is_asleep == result_b.is_asleep
    assert [type(e).__name__ for e in events_a] == [
        type(e).__name__ for e in events_b
    ]
