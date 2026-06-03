import uuid


def compute_shard(cat_id: uuid.UUID, num_shards: int) -> int:
    """Deterministic shard index for a cat across processes.

    Uses UUID.int instead of hash() because hash() is randomized per-process.
    """
    return cat_id.int % num_shards
