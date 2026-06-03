from pathlib import Path
from uuid import uuid4

import pytest

from catchi.adapters.repositories import LocalFileProfileRepository
from catchi.domain.profile import Profile, ProfileIdentity


@pytest.fixture
def repo(tmp_path: Path) -> LocalFileProfileRepository:
    return LocalFileProfileRepository(str(tmp_path / "profiles.json"))


async def test_save_and_get_by_id_roundtrip(repo) -> None:
    profile = Profile(
        identities=[ProfileIdentity(provider="telegram", external_id="42")],
        wallet_id=uuid4(),
    )
    await repo.save(profile)

    fetched = await repo.get_by_id(profile.profile_id)
    assert fetched.profile_id == profile.profile_id
    assert fetched.wallet_id == profile.wallet_id
    assert fetched.identity_for("telegram").external_id == "42"


async def test_get_by_identity_resolves_linked_account(repo) -> None:
    profile = Profile(
        identities=[ProfileIdentity(provider="telegram", external_id="42")]
    )
    await repo.save(profile)

    fetched = await repo.get_by_identity("telegram", "42")
    assert fetched.profile_id == profile.profile_id


async def test_get_by_identity_missing_raises(repo) -> None:
    with pytest.raises(ValueError, match="Profile not found"):
        await repo.get_by_identity("telegram", "does-not-exist")


async def test_get_by_id_missing_raises(repo) -> None:
    with pytest.raises(ValueError, match="Profile not found"):
        await repo.get_by_id(uuid4())


async def test_multiple_identities_resolve_to_one_profile(repo) -> None:
    profile = Profile(
        identities=[
            ProfileIdentity(provider="telegram", external_id="42"),
            ProfileIdentity(provider="discord", external_id="snow#1"),
        ]
    )
    await repo.save(profile)

    by_tg = await repo.get_by_identity("telegram", "42")
    by_discord = await repo.get_by_identity("discord", "snow#1")
    assert by_tg.profile_id == by_discord.profile_id == profile.profile_id


async def test_save_overwrites_by_profile_id(repo) -> None:
    profile = Profile(
        identities=[ProfileIdentity(provider="telegram", external_id="42")]
    )
    await repo.save(profile)
    wallet_id = uuid4()
    await repo.save(profile.model_copy(update={"wallet_id": wallet_id}))

    fetched = await repo.get_by_id(profile.profile_id)
    assert fetched.wallet_id == wallet_id
