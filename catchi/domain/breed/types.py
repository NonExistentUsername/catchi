import enum

# Visually iconic (instantly recognizable)

# Maine Coon – massive, fluffy, tufted ears. Great "tank" or gentle giant character.
# Sphynx – hairless, wrinkly, alien-looking. Perfect for a quirky or mysterious personality.
# Persian – flat face, luxurious long fur. Classic "fancy/royal" archetype.
# Scottish Fold – folded ears, round face. Adorable and distinct.
# Siamese – sleek body, color points, blue eyes. Vocal/sassy personality fits well.

# Patterns & colors that pop

# Bengal – wild leopard-like spots. Feels exotic and athletic.
# Calico/Tortoiseshell (not a breed but a coat) – great for variety since no two look alike.
# Russian Blue – elegant silver-blue coat, green eyes. Mysterious/stealthy vibe.
# Turkish Van – white with colored head/tail, loves water. Unique swimming mechanic potential.

# Fun personality hooks

# Ragdoll – goes limp when held. Could be a lazy/sleepy character class.
# Abyssinian – ticked coat, highly active. Fits an energetic/speedy role.
# Munchkin – short legs, cute proportions. Built-in charm factor.
# Norwegian Forest Cat – rugged, double-coated, mythic vibe (Viking cat!).
# Japanese Bobtail – short bunny-like tail, tied to maneki-neko lucky cat folklore.

# Wild cards for flair

# Savannah – serval hybrid, tall and spotted. Great rare/legendary tier.
# Selkirk Rex / Cornish Rex / Devon Rex – curly coats, elf-like features.
# Lykoi – "werewolf cat." Perfect for a spooky or event-exclusive unit.


class BreedType(enum.Enum):
    MAINE_COON = "Maine Coon"
    SPHYNX = "Sphynx"
    PERSIAN = "Persian"
    SCOTTISH_FOLD = "Scottish Fold"
    SIAMESE = "Siamese"
    BENGAL = "Bengal"
    CALICO = "Calico"
    RUSSIAN_BLUE = "Russian Blue"
    TURKISH_VAN = "Turkish Van"
    RAGDOLL = "Ragdoll"
    ABYSSINIAN = "Abyssinian"
    MUNCHKIN = "Munchkin"
    NORWEGIAN_FOREST_CAT = "Norwegian Forest Cat"
    JAPANESE_BOBTAIL = "Japanese Bobtail"
    SAVANNAH = "Savannah"
    SELKIRK_REX = "Selkirk Rex"
    CORNISH_REX = "Cornish Rex"
    DEVON_REX = "Devon Rex"
    LYKOI = "Lykoi"


# Lifespan tuning per breed. Effective lifespan = base × multiplier.
# Long-lived: docile breeds (Persian, Calico, Norwegian Forest, Maine Coon).
# Short-lived: wild blood / fragile coats (Lykoi, Savannah, Munchkin).
BREED_LIFESPAN_MULTIPLIER: dict[BreedType, float] = {
    BreedType.MAINE_COON: 1.10,
    BreedType.SPHYNX: 0.90,
    BreedType.PERSIAN: 1.20,
    BreedType.SCOTTISH_FOLD: 0.95,
    BreedType.SIAMESE: 1.05,
    BreedType.BENGAL: 0.95,
    BreedType.CALICO: 1.15,
    BreedType.RUSSIAN_BLUE: 1.10,
    BreedType.TURKISH_VAN: 1.00,
    BreedType.RAGDOLL: 1.05,
    BreedType.ABYSSINIAN: 0.95,
    BreedType.MUNCHKIN: 0.85,
    BreedType.NORWEGIAN_FOREST_CAT: 1.15,
    BreedType.JAPANESE_BOBTAIL: 1.00,
    BreedType.SAVANNAH: 0.85,
    BreedType.SELKIRK_REX: 1.00,
    BreedType.CORNISH_REX: 0.95,
    BreedType.DEVON_REX: 0.95,
    BreedType.LYKOI: 0.80,
}
