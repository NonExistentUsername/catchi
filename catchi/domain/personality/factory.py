import random
from catchi.domain.breed import BreedType
from catchi.domain.personality.personality import Personality, PersonalityInfluence


_BREED_INFLUENCES: dict[BreedType, PersonalityInfluence] = {
    # Gentle giant: friendly with people and other cats, playful but even-tempered.
    BreedType.MAINE_COON: PersonalityInfluence(
        strength=0.5,
        playfulness=0.2,
        fearfulness=-0.2,
        human_sociability=0.4,
        cat_sociability=0.3,
        aggression=-0.3,
        grooming=0.1,
        litterbox_tendency=0.1,
    ),
    # Extremely people-oriented, attention-seeking, curious. No fur to self-groom.
    BreedType.SPHYNX: PersonalityInfluence(
        strength=0.5,
        playfulness=0.3,
        fearfulness=-0.2,
        human_sociability=0.5,
        cat_sociability=0.2,
        aggression=-0.2,
        grooming=-0.3,
        litterbox_tendency=0.0,
    ),
    # Docile, quiet, reserved; long coat mats without human help.
    BreedType.PERSIAN: PersonalityInfluence(
        strength=0.5,
        playfulness=-0.3,
        fearfulness=0.2,
        human_sociability=-0.1,
        cat_sociability=-0.1,
        aggression=-0.3,
        grooming=-0.3,
        litterbox_tendency=-0.1,
    ),
    # Placid, sweet-tempered, gets along with people and pets.
    BreedType.SCOTTISH_FOLD: PersonalityInfluence(
        strength=0.4,
        playfulness=0.1,
        fearfulness=-0.1,
        human_sociability=0.3,
        cat_sociability=0.2,
        aggression=-0.2,
        grooming=0.1,
        litterbox_tendency=0.1,
    ),
    # Vocal, demanding, deeply bonded to humans, jealous of other cats.
    BreedType.SIAMESE: PersonalityInfluence(
        strength=0.5,
        playfulness=0.2,
        fearfulness=-0.1,
        human_sociability=0.3,
        cat_sociability=-0.2,
        aggression=-0.1,
        grooming=0.1,
        litterbox_tendency=0.1,
    ),
    # Athletic, high-energy, strong prey drive, can be territorial.
    BreedType.BENGAL: PersonalityInfluence(
        strength=0.6,
        playfulness=0.5,
        fearfulness=-0.2,
        human_sociability=0.1,
        cat_sociability=-0.1,
        aggression=0.2,
        grooming=0.1,
        litterbox_tendency=-0.1,
    ),
    # Coat pattern, not a breed; mild "tortitude" — sassy and independent.
    BreedType.CALICO: PersonalityInfluence(
        strength=0.3,
        playfulness=0.1,
        fearfulness=0.0,
        human_sociability=-0.1,
        cat_sociability=-0.1,
        aggression=0.1,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # Shy with strangers, loyal to family, fastidious, sensitive to change.
    BreedType.RUSSIAN_BLUE: PersonalityInfluence(
        strength=0.5,
        playfulness=0.0,
        fearfulness=0.3,
        human_sociability=-0.1,
        cat_sociability=-0.2,
        aggression=-0.3,
        grooming=0.3,
        litterbox_tendency=0.2,
    ),
    # Energetic, agile, famously water-loving; independent, not a lap cat.
    BreedType.TURKISH_VAN: PersonalityInfluence(
        strength=0.5,
        playfulness=0.4,
        fearfulness=-0.2,
        human_sociability=0.1,
        cat_sociability=0.0,
        aggression=0.0,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # Trusting, docile, goes limp when held; extremely gentle and people-bonded.
    BreedType.RAGDOLL: PersonalityInfluence(
        strength=0.6,
        playfulness=-0.1,
        fearfulness=-0.4,
        human_sociability=0.5,
        cat_sociability=0.2,
        aggression=-0.4,
        grooming=0.0,
        litterbox_tendency=0.1,
    ),
    # Tireless athlete, endlessly curious, confident, not a lap cat.
    BreedType.ABYSSINIAN: PersonalityInfluence(
        strength=0.5,
        playfulness=0.5,
        fearfulness=-0.3,
        human_sociability=0.2,
        cat_sociability=0.1,
        aggression=0.0,
        grooming=0.1,
        litterbox_tendency=0.0,
    ),
    # Cheerful, sociable, playful despite short legs; gets along with everyone.
    BreedType.MUNCHKIN: PersonalityInfluence(
        strength=0.4,
        playfulness=0.2,
        fearfulness=-0.1,
        human_sociability=0.2,
        cat_sociability=0.2,
        aggression=-0.1,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # Rugged, self-sufficient, calm; thick coat they tend well themselves.
    BreedType.NORWEGIAN_FOREST_CAT: PersonalityInfluence(
        strength=0.5,
        playfulness=0.2,
        fearfulness=-0.2,
        human_sociability=0.1,
        cat_sociability=0.2,
        aggression=-0.2,
        grooming=0.2,
        litterbox_tendency=0.1,
    ),
    # Active, vocal, carries toys; loves people and gets along with pets.
    BreedType.JAPANESE_BOBTAIL: PersonalityInfluence(
        strength=0.5,
        playfulness=0.4,
        fearfulness=-0.2,
        human_sociability=0.3,
        cat_sociability=0.2,
        aggression=-0.1,
        grooming=0.1,
        litterbox_tendency=0.0,
    ),
    # Serval hybrid: huge energy, strong prey drive, wary of strangers.
    BreedType.SAVANNAH: PersonalityInfluence(
        strength=0.7,
        playfulness=0.5,
        fearfulness=-0.3,
        human_sociability=0.0,
        cat_sociability=-0.3,
        aggression=0.3,
        grooming=0.0,
        litterbox_tendency=-0.2,
    ),
    # Easygoing, patient, tolerant; the laid-back rex.
    BreedType.SELKIRK_REX: PersonalityInfluence(
        strength=0.4,
        playfulness=0.1,
        fearfulness=-0.2,
        human_sociability=0.3,
        cat_sociability=0.2,
        aggression=-0.2,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # Acrobatic, kitten-like for life, very affectionate with humans.
    BreedType.CORNISH_REX: PersonalityInfluence(
        strength=0.5,
        playfulness=0.5,
        fearfulness=-0.2,
        human_sociability=0.4,
        cat_sociability=0.1,
        aggression=-0.1,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # "Monkey cat": mischievous, velcro-cat, constantly needs to be near people.
    BreedType.DEVON_REX: PersonalityInfluence(
        strength=0.5,
        playfulness=0.5,
        fearfulness=-0.2,
        human_sociability=0.5,
        cat_sociability=0.2,
        aggression=-0.1,
        grooming=0.0,
        litterbox_tendency=0.0,
    ),
    # "Werewolf cat": dog-like loyalty, prey drive, partial coat needs care.
    BreedType.LYKOI: PersonalityInfluence(
        strength=0.5,
        playfulness=0.3,
        fearfulness=-0.1,
        human_sociability=0.2,
        cat_sociability=0.1,
        aggression=0.1,
        grooming=-0.1,
        litterbox_tendency=0.0,
    ),
}


class PersonalityFactory:
    def get_personality_influence(self, breed: BreedType) -> PersonalityInfluence:
        return _BREED_INFLUENCES.get(breed, PersonalityInfluence())

    def generate_random_personality(
        self, seed: int | str | None = None
    ) -> Personality:
        # Use normal distribution around 0.5 for more realistic personalities
        rng = random.Random(seed)

        return Personality(
            playfulness=min(max(rng.gauss(0.5, 0.15), 0), 1),
            fearfulness=min(max(rng.gauss(0.5, 0.15), 0), 1),
            human_sociability=min(max(rng.gauss(0.5, 0.15), 0), 1),
            cat_sociability=min(max(rng.gauss(0.5, 0.15), 0), 1),
            aggression=min(max(rng.gauss(0.5, 0.15), 0), 1),
            grooming=min(max(rng.gauss(0.5, 0.15), 0), 1),
            litterbox_tendency=min(max(rng.gauss(0.5, 0.15), 0), 1),
        )

    def create_personality(self, breed: BreedType) -> Personality:
        base_personality = self.generate_random_personality(seed=breed.value)
        influence = self.get_personality_influence(breed)
        return influence.apply_to_personality(base_personality)
