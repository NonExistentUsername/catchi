from datetime import datetime, timezone

from catchi.domain.cat import CatFactory
from catchi.domain.cat.sleep_strategy import SleepStrategy
from catchi.domain.engine import SleepWatcher
from catchi.domain.events import WentToSleep, WokeUp
from catchi.domain.needs import Needs

_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def _cat_with_sleepiness(sleepiness: float, is_asleep: bool):
    cat = CatFactory().create_cat(name="Mochi", seed=1)
    cat = cat.model_copy(
        update={
            "needs": Needs(**{**cat.needs.model_dump(), "sleepiness": sleepiness}),
            "is_asleep": is_asleep,
        }
    )
    return cat


def test_awake_cat_above_threshold_goes_to_sleep() -> None:
    cat = _cat_with_sleepiness(0.8, is_asleep=False)
    watcher = SleepWatcher(SleepStrategy())

    result, events = watcher.check(cat, _NOW)

    assert result.is_asleep is True
    assert len(events) == 1
    assert isinstance(events[0], WentToSleep)


def test_awake_cat_below_threshold_stays_awake() -> None:
    cat = _cat_with_sleepiness(0.3, is_asleep=False)
    watcher = SleepWatcher(SleepStrategy())

    result, events = watcher.check(cat, _NOW)

    assert result.is_asleep is False
    assert events == []


def test_sleeping_cat_below_wake_threshold_wakes_up() -> None:
    cat = _cat_with_sleepiness(0.1, is_asleep=True)
    watcher = SleepWatcher(SleepStrategy())

    result, events = watcher.check(cat, _NOW)

    assert result.is_asleep is False
    assert len(events) == 1
    assert isinstance(events[0], WokeUp)


def test_sleeping_cat_above_wake_threshold_keeps_sleeping() -> None:
    cat = _cat_with_sleepiness(0.4, is_asleep=True)
    watcher = SleepWatcher(SleepStrategy())

    result, events = watcher.check(cat, _NOW)

    assert result.is_asleep is True
    assert events == []


def test_repeated_check_in_same_state_is_idempotent() -> None:
    cat = _cat_with_sleepiness(0.8, is_asleep=False)
    watcher = SleepWatcher(SleepStrategy())

    cat, events_first = watcher.check(cat, _NOW)
    cat, events_second = watcher.check(cat, _NOW)

    assert len(events_first) == 1
    assert events_second == []
