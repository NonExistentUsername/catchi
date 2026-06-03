from catchi.domain.leveling import ProfileLevel
from catchi.domain.leveling.curve import BASE_XP_PER_LEVEL
from catchi.domain.profile import Profile


def test_new_profile_starts_at_level_one() -> None:
    profile = Profile(telegram_id=1)
    assert profile.level == ProfileLevel()


def test_gain_experience_is_copy_on_write() -> None:
    profile = Profile(telegram_id=1)
    new_profile, gained = profile.gain_experience(5)

    assert new_profile is not profile
    assert profile.level.total_xp == 0
    assert new_profile.level.total_xp == 5
    assert gained == 0


def test_gain_experience_levels_up() -> None:
    profile = Profile(telegram_id=1, level=ProfileLevel(total_xp=BASE_XP_PER_LEVEL - 1))
    new_profile, gained = profile.gain_experience(1)

    assert new_profile.level.level == 2
    assert gained == 1


def test_gain_zero_returns_same_profile() -> None:
    profile = Profile(telegram_id=1)
    new_profile, gained = profile.gain_experience(0)
    assert new_profile is profile
    assert gained == 0


def test_legacy_record_without_level_backfills_to_level_one() -> None:
    # Profiles serialized before the `level` field existed (and with the dropped
    # legacy `cat_id`) must still deserialize cleanly.
    legacy = {"telegram_id": 7, "cat_id": "ignored"}
    profile = Profile(**legacy)
    assert profile.level == ProfileLevel()
