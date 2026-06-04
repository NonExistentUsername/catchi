from __future__ import annotations

import re
import uuid

# Default usernames look like ``User<digits>`` (variable width, e.g. User7,
# User4827, User531662 — not zero-padded). The number is derived deterministically
# from the profile's (already-random) UUID rather than a global counter, so
# generation needs no coordination and no signup-time scan, and the value is
# *stable* across reloads — a record that deserializes without a stored `username`
# re-derives the same default every time (no migration required). Names are not
# unique (uniqueness would require a full scan); rank disambiguates collisions.
_USERNAME_NAMESPACE = 1_000_000  # suffix in [0, 999_999]

MIN_USERNAME_LENGTH = 3
MAX_USERNAME_LENGTH = 20
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


def default_username_for(profile_id: uuid.UUID) -> str:
    """A stable, deterministic ``User<digits>`` default for a profile.

    Derived from the UUID, so it looks random but never changes for a given
    profile and never collides for the same profile across reloads.
    """
    return f"User{profile_id.int % _USERNAME_NAMESPACE}"


def normalize_username(raw: str) -> str:
    """Validate and normalize a user-chosen username, raising ``ValueError``.

    Rules: trimmed length 3–20, alphanumerics and underscore only. Uniqueness is
    intentionally *not* enforced — a global uniqueness check would require scanning
    every profile and defeat the leaderboard's scale goal; rank disambiguates.
    """
    stripped = raw.strip()
    if len(stripped) < MIN_USERNAME_LENGTH:
        raise ValueError(f"username must be at least {MIN_USERNAME_LENGTH} characters")
    if len(stripped) > MAX_USERNAME_LENGTH:
        raise ValueError(f"username must be at most {MAX_USERNAME_LENGTH} characters")
    if not _USERNAME_PATTERN.match(stripped):
        raise ValueError("username may only contain letters, numbers, and underscores")
    return stripped
