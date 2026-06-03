"""Legacy events (pre telegram_id→profile_id migration) must still deserialize.

House events written by an older build carry a `telegram_id` and no
`profile_id`. They're historical, already-consumed records, so the engine never
re-handles them — but the stream decoder must not choke on them during scans or
replay. `profile_id` is therefore optional on these events purely for decoding.
"""

import uuid
from datetime import datetime, timezone

from pydantic import TypeAdapter

from catchi.domain.events import (
    DomainEvent,
    HouseCreated,
    HouseCreationRequested,
)

_ADAPTER: TypeAdapter = TypeAdapter(DomainEvent)


def _legacy_house_created() -> dict:
    return {
        "event_type": "HouseCreated",
        "house_id": str(uuid.uuid4()),
        "at": datetime.now(tz=timezone.utc).isoformat(),
        "request_id": str(uuid.uuid4()),
        "telegram_id": 472519122,  # legacy owner key, dropped on the new model
        "max_cat_capacity": 1,
    }


def _legacy_house_creation_requested() -> dict:
    return {
        "event_type": "HouseCreationRequested",
        "house_id": str(uuid.uuid4()),
        "at": datetime.now(tz=timezone.utc).isoformat(),
        "request_id": str(uuid.uuid4()),
        "telegram_id": 472519122,
        "initial_capacity": 1,
    }


def test_legacy_house_created_decodes_with_null_profile_id() -> None:
    event = _ADAPTER.validate_python(_legacy_house_created())
    assert isinstance(event, HouseCreated)
    assert event.profile_id is None
    assert event.max_cat_capacity == 1


def test_legacy_house_creation_requested_decodes_with_null_profile_id() -> None:
    event = _ADAPTER.validate_python(_legacy_house_creation_requested())
    assert isinstance(event, HouseCreationRequested)
    assert event.profile_id is None


def test_new_house_events_still_carry_profile_id() -> None:
    pid = uuid.uuid4()
    created = HouseCreated(
        house_id=uuid.uuid4(),
        at=datetime.now(tz=timezone.utc),
        request_id=uuid.uuid4(),
        profile_id=pid,
        max_cat_capacity=2,
    )
    # Round-trips through the discriminated-union adapter unchanged.
    restored = _ADAPTER.validate_json(_ADAPTER.dump_json(created))
    assert isinstance(restored, HouseCreated)
    assert restored.profile_id == pid
