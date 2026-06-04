import random
import uuid
from datetime import datetime, timezone

from catchi.domain.breed import BreedType
from catchi.domain.cat.cat import Cat
from catchi.domain.lifecycle import LifeStage
from catchi.domain.needs import Needs
from catchi.domain.personality import Personality, PersonalityFactory


class CatFactory:
    def __init__(self):
        self.personality_factory = PersonalityFactory()

    def select_breed(self, seed: int | None = None) -> BreedType:
        rng = random.Random(seed)
        return rng.choice(list(BreedType))

    def create_needs(self) -> Needs:
        return Needs()

    def create_cat(
        self,
        name: str,
        new_cat_id: uuid.UUID | None = None,
        seed: int | None = None,
        born_at: datetime | None = None,
        house_id: uuid.UUID | None = None,
    ) -> Cat:
        breed = self.select_breed(seed)

        personality = self.personality_factory.create_personality(breed=breed)

        now = born_at or datetime.now(tz=timezone.utc)
        return Cat(
            cat_id=new_cat_id if new_cat_id is not None else uuid.uuid4(),
            house_id=house_id,
            name=name,
            needs=self.create_needs(),
            breed=breed,
            personality=personality,
            born_at=now,
            last_tick_update=now,
            life_stage=LifeStage.KITTEN,
        )
