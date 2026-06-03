from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from catchi.domain.leveling.curve import (
    level_for_total_xp,
    xp_for_next_level,
    xp_into_level,
)


class ProfileLevel(BaseModel):
    """Account-wide prestige level derived from accumulated experience.

    `total_xp` is the single source of truth; `level` is always kept consistent
    with it via the curve (so the two can never diverge, and re-tuning the curve
    re-derives the level on next load). The value object is immutable —
    `add_experience` returns a new instance.
    """

    model_config = ConfigDict(frozen=True)

    level: int = Field(default=1, ge=1)
    total_xp: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _derive_level(self) -> ProfileLevel:
        expected = level_for_total_xp(self.total_xp)
        if self.level != expected:
            object.__setattr__(self, "level", expected)
        return self

    def add_experience(self, amount: int) -> tuple[ProfileLevel, int]:
        """Grant `amount` XP, returning the new value object and levels gained."""
        if amount < 0:
            raise ValueError("amount must be non-negative")
        if amount == 0:
            return self, 0
        new = ProfileLevel(total_xp=self.total_xp + amount)
        return new, new.level - self.level

    @property
    def xp_into_level(self) -> int:
        """XP earned toward the next level (resets to 0 on level-up)."""
        return xp_into_level(self.total_xp)

    @property
    def xp_for_next_level(self) -> int:
        """Total XP the current level spans before the next one."""
        return xp_for_next_level(self.level)
