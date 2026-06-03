from catchi.domain.reactions import (
    Brushed,
    Fed,
    GotWater,
    Petted,
    Played,
    Reaction,
)


def is_success_reaction(reaction: Reaction) -> bool:
    return isinstance(reaction, (Fed, GotWater, Petted, Played, Brushed))
