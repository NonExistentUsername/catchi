from catchi.domain.needs import Needs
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


def _adjust(needs: Needs, *, strength: float, **deltas: float) -> Needs:
    updates: dict[str, float] = {}
    for field, delta in deltas.items():
        current = getattr(needs, field)
        updates[field] = max(0.0, min(1.0, current + delta * strength))
    return needs.model_copy(update=updates)


def apply_reaction(needs: Needs, reaction: Reaction, *, strength: float = 1.0) -> Needs:
    """Apply a reaction's needs delta. `strength` scales every numeric delta
    (positive or negative) so callers can express stage-based amplification.
    Refusal reactions with no delta are unaffected."""
    match reaction:
        case Fed(amount=a):
            return _adjust(needs, strength=strength, hunger=+a)
        case GotWater(amount=a):
            return _adjust(needs, strength=strength, thirst=+a)
        case Petted(happiness_increase=h):
            return _adjust(needs, strength=strength, happiness=+h)
        case Played(happiness_increase=h):
            return _adjust(needs, strength=strength, happiness=+h)
        case Brushed(cleanliness_increase=c, happiness_increase=h):
            return _adjust(needs, strength=strength, cleanliness=+c, happiness=+h)
        case CatRefusedBrushing(cleanliness_decrease=c, happiness_decrease=h):
            return _adjust(needs, strength=strength, cleanliness=-c, happiness=-h)
        case (
            CatRefusedPetting(happiness_decrease=h)
            | CatBites(happiness_decrease=h)
            | CatScratches(happiness_decrease=h)
            | CatRefusedPlay(happiness_decrease=h)
        ):
            return _adjust(needs, strength=strength, happiness=-h)
        case CatRefusedFood() | CatRefusedWater():
            return needs
        case _:
            raise NotImplementedError(
                f"apply_reaction: unhandled reaction type {type(reaction).__name__!r}"
            )
