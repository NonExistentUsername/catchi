from catchi.domain.interactions import Brush, Feed, GiveWater, Pet, Play, Interaction

from catchi.domain.behavior.policies.base import Policy, _TraceData
from catchi.domain.behavior.policies.brush import BrushPolicy
from catchi.domain.behavior.policies.feed import FeedPolicy
from catchi.domain.behavior.policies.pet import PetPolicy
from catchi.domain.behavior.policies.play import PlayPolicy
from catchi.domain.behavior.policies.water import WaterPolicy


POLICIES: dict[type[Interaction], Policy] = {
    Pet: PetPolicy(),
    Feed: FeedPolicy(),
    GiveWater: WaterPolicy(),
    Play: PlayPolicy(),
    Brush: BrushPolicy(),
}

__all__ = [
    "POLICIES",
    "Policy",
    "_TraceData",
    "PetPolicy",
    "FeedPolicy",
    "PlayPolicy",
    "BrushPolicy",
    "WaterPolicy",
]
