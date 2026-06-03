import pytest
from fastapi import HTTPException

from catchi.config import settings
from catchi.entrypoint.webapp.deps import get_current_admin_telegram_id


def test_admits_admin_telegram_id(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_telegram_ids", frozenset({42}))
    assert get_current_admin_telegram_id(telegram_id=42) == 42


def test_rejects_non_admin_telegram_id(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_telegram_ids", frozenset({42}))
    with pytest.raises(HTTPException) as err:
        get_current_admin_telegram_id(telegram_id=99)
    assert err.value.status_code == 403
    assert err.value.detail == "not_admin"


def test_rejects_when_admin_set_empty(monkeypatch) -> None:
    monkeypatch.setattr(settings, "admin_telegram_ids", frozenset())
    with pytest.raises(HTTPException) as err:
        get_current_admin_telegram_id(telegram_id=42)
    assert err.value.status_code == 403
