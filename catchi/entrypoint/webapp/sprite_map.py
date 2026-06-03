from __future__ import annotations

from pathlib import Path

from catchi.domain.breed import BreedType


TEXTURES_ROOT = Path(__file__).parent / "textures"
LITTLE_KITTIES = TEXTURES_ROOT / "LittleKitties"


BREED_TO_PACK: dict[BreedType, str] = {
    BreedType.SIAMESE: "Siamese",
    BreedType.SPHYNX: "BrownCat",
    BreedType.PERSIAN: "White-DifferentEyes",
    BreedType.MAINE_COON: "TigerCatPaid",
    BreedType.BENGAL: "TigerCatPaid",
    BreedType.SAVANNAH: "TigerCatPaid",
    BreedType.CALICO: "ThreeColorPaid",
    BreedType.JAPANESE_BOBTAIL: "ThreeColorPaid",
    BreedType.TURKISH_VAN: "White-DifferentEyes",
    BreedType.RAGDOLL: "White-DifferentEyes",
    BreedType.ABYSSINIAN: "BrownCat",
    BreedType.NORWEGIAN_FOREST_CAT: "BrownCat",
    BreedType.LYKOI: "BlackCat",
}

DEFAULT_PACK = "CatClassical/BlueCollar"


def pack_for(breed: BreedType) -> str:
    return BREED_TO_PACK.get(breed, DEFAULT_PACK)


def _pack_dir(pack: str) -> Path:
    root = LITTLE_KITTIES / pack
    png = root / "PNG"
    if png.is_dir():
        return png
    return root


def _sprite_url_with_prefix(breed: BreedType, prefix: str) -> str | None:
    pack = pack_for(breed)
    directory = _pack_dir(pack)
    if not directory.is_dir():
        directory = _pack_dir(DEFAULT_PACK)

    candidates = sorted(
        f.name
        for f in directory.iterdir()
        if f.suffix.lower() == ".png"
        and f.name.lower().startswith(prefix)
        and not f.name.lower().startswith(f"{prefix}2")
    )
    if not candidates:
        return None
    rel = directory.relative_to(TEXTURES_ROOT)
    return f"/textures/{rel.as_posix()}/{candidates[0]}"


def idle_sprite_url(breed: BreedType) -> str:
    """Return a public /textures URL for the idle sprite sheet of a given breed."""
    url = _sprite_url_with_prefix(breed, "idle")
    if url is not None:
        return url

    # Fall back to any PNG in the pack directory.
    pack = pack_for(breed)
    directory = _pack_dir(pack)
    if not directory.is_dir():
        directory = _pack_dir(DEFAULT_PACK)
    pngs = sorted(
        f.name for f in directory.iterdir() if f.suffix.lower() == ".png"
    )
    frame_file = pngs[0] if pngs else "IdleCatt.png"
    rel = directory.relative_to(TEXTURES_ROOT)
    return f"/textures/{rel.as_posix()}/{frame_file}"


def sleep_sprite_url(breed: BreedType) -> str:
    """Return the sleeping sprite sheet URL, falling back to the idle sprite."""
    url = _sprite_url_with_prefix(breed, "sleep")
    if url is not None:
        return url
    return idle_sprite_url(breed)
