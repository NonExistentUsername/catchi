from __future__ import annotations

import uuid


def short_cat_id(cat_id: uuid.UUID) -> str:
    """Truncated cat id for log lines."""
    return str(cat_id)[:8]
