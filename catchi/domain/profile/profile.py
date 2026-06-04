from __future__ import annotations

import uuid

from pydantic import BaseModel, Field, model_validator

from catchi.domain.leveling import ProfileLevel
from catchi.domain.profile.identity import ProfileIdentity, Provider
from catchi.domain.profile.username import default_username_for, normalize_username


class Profile(BaseModel):
    # `profile_id` is the account's own, platform-agnostic identity. External
    # accounts (Telegram, Discord, web) attach via `identities` and are resolved
    # to a profile only at the edges — the domain never keys off a platform id.
    profile_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    identities: list[ProfileIdentity] = Field(default_factory=list)

    # Public display name shown on the leaderboard. Empty means "not yet
    # assigned"; the validator below fills a stable `User<digits>` default derived
    # from `profile_id`, so new and legacy records (no `username` key) both get a
    # consistent name with no migration. Users can override it via rename.
    username: str = ""

    wallet_id: uuid.UUID | None = None
    inventory_id: uuid.UUID | None = None
    house_id: uuid.UUID | None = None

    # Account-wide prestige level, grown by caring for cats. Defaults to level 1
    # so profiles that predate the field (no `level` key in profiles.json)
    # deserialize cleanly and persist the field on their next save — no migration.
    level: ProfileLevel = Field(default_factory=ProfileLevel)

    # Legacy `telegram_id` / `cat_id` fields are intentionally absent — identity
    # now lives in `identities` and cat ownership lives on House. Pydantic ignores
    # unknown keys by default, so existing JSON records deserialize fine and the
    # stale keys are dropped on the next save (the migration backfills `identities`).

    @model_validator(mode="after")
    def _ensure_username(self) -> Profile:
        if not self.username:
            self.username = default_username_for(self.profile_id)
            # Mark it set so the derived default survives model_dump(exclude_unset=True).
            self.__pydantic_fields_set__.add("username")
        return self

    def with_username(self, username: str) -> Profile:
        """Return a Profile with a validated `username` set (copy-on-write).

        Raises ValueError on an invalid name (see `normalize_username`), so the
        domain can't persist an empty/garbage username even if a caller skips the
        request-layer validation.
        """
        return self.model_copy(update={"username": normalize_username(username)})

    def identity_for(self, provider: Provider) -> ProfileIdentity | None:
        return next((i for i in self.identities if i.provider == provider), None)

    def has_identity(self, provider: Provider, external_id: str) -> bool:
        return any(
            i.provider == provider and i.external_id == external_id
            for i in self.identities
        )

    def with_identity(self, identity: ProfileIdentity) -> Profile:
        """Return a Profile with `identity` linked (no-op if already present)."""
        if self.has_identity(identity.provider, identity.external_id):
            return self
        return self.model_copy(update={"identities": [*self.identities, identity]})

    def gain_experience(self, amount: int) -> tuple[Profile, int]:
        """Grant `amount` XP, returning a new Profile and the number of levels gained.

        Copy-on-write: the original Profile is left unchanged.
        """
        new_level, levels_gained = self.level.add_experience(amount)
        if new_level is self.level:
            return self, 0
        return self.model_copy(update={"level": new_level}), levels_gained
