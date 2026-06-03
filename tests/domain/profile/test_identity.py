from catchi.domain.profile import Profile, ProfileIdentity


def test_new_profile_has_a_generated_id_and_no_identities() -> None:
    profile = Profile()
    assert profile.profile_id is not None
    assert profile.identities == []


def test_identity_for_returns_matching_provider() -> None:
    tg = ProfileIdentity(provider="telegram", external_id="123")
    profile = Profile(identities=[tg])

    assert profile.identity_for("telegram") == tg
    assert profile.identity_for("discord") is None


def test_has_identity() -> None:
    profile = Profile(
        identities=[ProfileIdentity(provider="telegram", external_id="123")]
    )
    assert profile.has_identity("telegram", "123") is True
    assert profile.has_identity("telegram", "999") is False
    assert profile.has_identity("discord", "123") is False


def test_with_identity_appends_when_absent() -> None:
    profile = Profile()
    linked = profile.with_identity(
        ProfileIdentity(provider="discord", external_id="abc")
    )

    assert linked is not profile  # copy-on-write
    assert profile.identities == []
    assert linked.has_identity("discord", "abc")


def test_with_identity_is_idempotent() -> None:
    tg = ProfileIdentity(provider="telegram", external_id="123")
    profile = Profile(identities=[tg])

    same = profile.with_identity(tg)

    assert same is profile  # no duplicate appended
    assert len(same.identities) == 1


def test_legacy_record_without_identities_loads_clean() -> None:
    # A pre-migration record (keyed by telegram_id, with the dropped legacy keys)
    # must still deserialize: unknown keys are ignored, identities defaults empty.
    legacy = {"telegram_id": 7, "cat_id": "ignored", "wallet_id": None}
    profile = Profile(**legacy)
    assert profile.identities == []
    assert profile.profile_id is not None
