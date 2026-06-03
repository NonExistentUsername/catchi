"""The `happiness` field was renamed from the misspelled `hapiness`. A
backward-compatible `validation_alias` keeps loading data persisted under the
old key (snapshots, hot-state cache, event payloads), so no migration is needed.
"""

from catchi.domain.needs import Needs


def test_loads_legacy_misspelled_key() -> None:
    """Existing persisted data keyed `hapiness` still deserializes."""
    needs = Needs.model_validate({"hapiness": 0.7})
    assert needs.happiness == 0.7


def test_accepts_correct_field_name() -> None:
    assert Needs(happiness=0.7).happiness == 0.7


def test_dump_load_roundtrips() -> None:
    original = Needs(happiness=0.42, hunger=0.1)
    restored = Needs.model_validate_json(original.model_dump_json())
    assert restored.happiness == 0.42
    assert restored.hunger == 0.1
