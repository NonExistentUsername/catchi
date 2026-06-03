from __future__ import annotations

from dataclasses import dataclass

from catchi.domain.food import Food


@dataclass(frozen=True)
class InteractionContext:
    food: Food | None = None
