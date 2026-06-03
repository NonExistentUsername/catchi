import uuid

from catchi.adapters.snapshot_store import LocalFileSnapshotStore
from catchi.domain.cat import CatFactory


async def test_load_latest_missing_returns_none(tmp_path) -> None:
    store = LocalFileSnapshotStore(tmp_path)
    assert await store.load_latest(uuid.uuid4()) is None


async def test_save_then_load_roundtrips(tmp_path) -> None:
    store = LocalFileSnapshotStore(tmp_path)
    cat = CatFactory().create_cat(name="Mochi", seed=7)

    await store.save(cat, last_stream_id="1234-0")
    loaded = await store.load_latest(cat.cat_id)

    assert loaded is not None
    restored, stream_id = loaded
    assert restored.cat_id == cat.cat_id
    assert restored.name == "Mochi"
    assert stream_id == "1234-0"


async def test_save_overwrites_previous_snapshot(tmp_path) -> None:
    store = LocalFileSnapshotStore(tmp_path)
    cat = CatFactory().create_cat(name="Mochi", seed=7)

    await store.save(cat, last_stream_id="1-0")
    await store.save(cat, last_stream_id="2-0")

    loaded = await store.load_latest(cat.cat_id)
    assert loaded is not None
    _restored, stream_id = loaded
    assert stream_id == "2-0"


async def test_save_creates_directory(tmp_path) -> None:
    nested = tmp_path / "nested" / "snapshots"
    store = LocalFileSnapshotStore(nested)
    cat = CatFactory().create_cat(name="Mochi", seed=7)

    await store.save(cat, last_stream_id="1-0")

    assert (nested / f"{cat.cat_id}.json").exists()
