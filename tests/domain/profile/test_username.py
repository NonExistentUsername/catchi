import uuid

import pytest

from catchi.domain.profile import Profile, default_username_for, normalize_username


def test_default_username_is_user_plus_digits() -> None:
    name = default_username_for(uuid.UUID(int=472519122))
    assert name == "User519122"


def test_default_username_is_deterministic() -> None:
    pid = uuid.uuid4()
    assert default_username_for(pid) == default_username_for(pid)


def test_profile_autofills_username_from_profile_id() -> None:
    pid = uuid.uuid4()
    profile = Profile(profile_id=pid)
    assert profile.username == default_username_for(pid)


def test_profile_preserves_explicit_username() -> None:
    profile = Profile(username="Mittens")
    assert profile.username == "Mittens"


def test_username_survives_round_trip_without_stored_field() -> None:
    # A legacy record (no `username` key) must derive the SAME default every load,
    # not a fresh random one — the validator is deterministic in profile_id.
    pid = uuid.uuid4()
    first = Profile(profile_id=pid)
    reloaded = Profile.model_validate({"profile_id": str(pid)})
    assert reloaded.username == first.username


def test_with_username_is_copy_on_write() -> None:
    profile = Profile()
    renamed = profile.with_username("Whiskers")
    assert renamed.username == "Whiskers"
    assert profile.username != "Whiskers"
    assert renamed.profile_id == profile.profile_id


def test_with_username_normalizes_and_validates() -> None:
    assert Profile().with_username("  Whiskers ").username == "Whiskers"


@pytest.mark.parametrize("bad", ["", "ab", "has space", "x" * 21])
def test_with_username_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        Profile().with_username(bad)


def test_backfilled_username_survives_exclude_unset() -> None:
    # The derived default must be marked "set" so it isn't dropped by a
    # model_dump(exclude_unset=True) consumer (events/snapshots/patches).
    profile = Profile(profile_id=uuid.uuid4())
    dumped = profile.model_dump(exclude_unset=True)
    assert dumped["username"] == profile.username


def test_normalize_username_trims_and_accepts_valid() -> None:
    assert normalize_username("  Mittens_1 ") == "Mittens_1"


@pytest.mark.parametrize(
    "bad",
    ["ab", "a" * 21, "has space", "emoji😺", "no-dash"],
)
def test_normalize_username_rejects_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        normalize_username(bad)
