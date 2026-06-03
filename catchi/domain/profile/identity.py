from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

Provider = Literal["telegram", "discord", "web"]


class ProfileIdentity(BaseModel):
    """A single external account linked to a Profile.

    `external_id` is always stored as a string (Telegram numeric id as text, a
    Discord snowflake, a web account id, ...) so the domain never assumes a
    platform-specific id shape.
    """

    model_config = ConfigDict(frozen=True)

    provider: Provider
    external_id: str
