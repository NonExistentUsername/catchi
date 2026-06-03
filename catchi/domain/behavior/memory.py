from __future__ import annotations

from datetime import datetime
from math import exp

from pydantic import BaseModel, ConfigDict, Field

from catchi.domain.behavior import tuning
from catchi.domain.interactions import InteractionRecord
from catchi.domain.reactions import (
    Brushed,
    CatBites,
    CatRefusedBrushing,
    CatRefusedFood,
    CatRefusedPetting,
    CatRefusedPlay,
    CatRefusedWater,
    CatScratches,
    Fed,
    GotWater,
    Petted,
    Played,
    Reaction,
)


REACTION_VALENCE: dict[type[Reaction], float] = {
    Petted: +1.0,
    Played: +1.0,
    Brushed: +0.8,
    Fed: +0.9,
    GotWater: +0.7,
    CatRefusedPetting: -0.3,
    CatRefusedPlay: -0.3,
    CatRefusedBrushing: -0.4,
    CatRefusedFood: -0.2,
    CatRefusedWater: -0.2,
    CatScratches: -0.8,
    CatBites: -1.0,
}


class MemoryTrace(BaseModel):
    model_config = ConfigDict(frozen=True)

    bond: float = Field(ge=0.0, le=1.0)
    wariness: float = Field(ge=0.0, le=1.0)
    recent_counts: dict[str, float] = Field(default_factory=dict)
    per_channel_valence: dict[str, float] = Field(default_factory=dict)
    last_record: InteractionRecord | None = None
    streak: int = 0

    @classmethod
    def from_history(
        cls,
        history: list[InteractionRecord],
        now: datetime,
    ) -> "MemoryTrace":
        if not history:
            return cls(bond=0.0, wariness=0.0)

        # Compute streak first so the recovery multiplier is available during
        # bond accumulation.
        streak = 0
        for record in reversed(history):
            v = REACTION_VALENCE[type(record.reaction)]
            sign = 1 if v > 0 else -1
            if streak == 0:
                streak = sign
            elif (streak > 0 and sign > 0) or (streak < 0 and sign < 0):
                streak += sign
            else:
                break

        # Bond gains are scaled by (1 + RECOVERY_SCALE × max(0, -streak)) so
        # rebuilding after a negative run is slightly faster than usual.
        recovery_multiplier = 1.0 + tuning.RECOVERY_SCALE * max(0, -streak)

        bond_raw = 0.0
        wariness_raw = 0.0
        recent_counts: dict[str, float] = {}
        per_channel_valence: dict[str, float] = {}

        for record in history:
            age_s = (now - record.at).total_seconds()
            v = REACTION_VALENCE[type(record.reaction)]
            fatigue_weight = exp(-age_s / tuning.FATIGUE_HALFLIFE_S)
            itype = type(record.interaction).__name__

            if v > 0:
                bond_raw += (
                    v * recovery_multiplier * exp(-age_s / tuning.BOND_HALFLIFE_S)
                )
            else:
                wariness_raw += (
                    -v
                    * tuning.NEGATIVITY_BIAS
                    * exp(-age_s / tuning.WARINESS_HALFLIFE_S)
                )

            recent_counts[itype] = recent_counts.get(itype, 0.0) + fatigue_weight
            per_channel_valence[itype] = (
                per_channel_valence.get(itype, 0.0) + v * fatigue_weight
            )

        bond = 1.0 - exp(-bond_raw / tuning.BOND_SATURATION_SCALE)
        wariness = 1.0 - exp(-wariness_raw / tuning.WARINESS_SATURATION_SCALE)

        last_record = history[-1]
        if isinstance(last_record.reaction, (CatBites, CatScratches)):
            age = (now - last_record.at).total_seconds()
            if age < tuning.COOLDOWN_WINDOW_S:
                wariness = min(1.0, wariness + tuning.COOLDOWN_BUMP)

        return cls(
            bond=bond,
            wariness=wariness,
            recent_counts=recent_counts,
            per_channel_valence=per_channel_valence,
            last_record=last_record,
            streak=streak,
        )
