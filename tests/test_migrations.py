from __future__ import annotations

import pytest

from owvn_core.errors import MigrationError
from owvn_core.migrations import (
    PROJECT_FORMAT_VERSION,
    RECORD_SCHEMA_VERSION,
    Migration,
    MigrationRegistry,
    project_migrations,
    record_migrations,
)


def increment(document: dict) -> dict:
    updated = dict(document)
    updated["value"] = updated.get("value", 0) + 1
    return updated


def test_migrations_advance_one_version_at_a_time() -> None:
    registry = MigrationRegistry(3, "formatVersion")
    registry.register(Migration(1, 2, increment))
    registry.register(Migration(2, 3, increment))
    migrated = registry.migrate({"formatVersion": 1, "value": 0})
    assert migrated["formatVersion"] == 3
    assert migrated["value"] == 2


def test_register_rejects_a_skip_and_a_duplicate() -> None:
    registry = MigrationRegistry(3, "formatVersion")
    with pytest.raises(ValueError):
        registry.register(Migration(1, 3, increment))
    registry.register(Migration(1, 2, increment))
    with pytest.raises(ValueError):
        registry.register(Migration(1, 2, increment))


def test_missing_step_and_future_version_fail() -> None:
    registry = MigrationRegistry(3, "formatVersion")
    registry.register(Migration(1, 2, increment))
    with pytest.raises(MigrationError):
        registry.migrate({"formatVersion": 1})
    with pytest.raises(MigrationError):
        registry.migrate({"formatVersion": 4})


def test_invalid_or_missing_version_fails() -> None:
    registry = MigrationRegistry(1, "formatVersion")
    for document in ({}, {"formatVersion": 0}, {"formatVersion": "nope"}):
        with pytest.raises(MigrationError):
            registry.migrate(document)


def test_current_versions_are_explicit() -> None:
    assert PROJECT_FORMAT_VERSION == 2
    assert RECORD_SCHEMA_VERSION == 2
    assert project_migrations.migrate({"formatVersion": 1})["formatVersion"] == 2
    assert record_migrations.migrate({"schemaVersion": 1})["schemaVersion"] == 2


def test_flat_conditions_migrate_to_one_all_group() -> None:
    migrated = record_migrations.migrate(
        {
            "schemaVersion": 1,
            "conditions": [
                {"type": "variable", "variable": "visits", "op": ">=", "value": 1}
            ],
        }
    )
    conditions = migrated["conditions"]
    assert conditions["type"] == "all"
    assert len(conditions["children"]) == 1
    assert conditions["children"][0] == {
        "type": "variable",
        "variable": "visits",
        "op": ">=",
        "value": 1,
    }


def test_empty_conditions_migrate_to_absence() -> None:
    migrated = record_migrations.migrate({"schemaVersion": 1, "conditions": []})
    assert "conditions" not in migrated


def test_nested_choice_conditions_are_migrated_without_double_wrapping() -> None:
    migrated = record_migrations.migrate(
        {
            "schemaVersion": 1,
            "nodes": [
                {
                    "id": "pick",
                    "type": "choice",
                    "choices": [
                        {
                            "id": "stay",
                            "text": "Stay",
                            "target": "n2",
                            "conditions": [
                                {
                                    "type": "relationship",
                                    "character": "mara",
                                    "dimension": "trust",
                                    "op": ">=",
                                    "value": 2,
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    )
    conditions = migrated["nodes"][0]["choices"][0]["conditions"]
    assert conditions["type"] == "all"
    assert conditions["children"][0]["type"] == "relationship"


def test_migration_preserves_extensions_and_is_idempotent() -> None:
    original = {
        "schemaVersion": 1,
        "conditions": [{"type": "money", "op": ">=", "value": 3}],
        "extensions": {"studios": {"conditions": ["custom"]}},
    }
    first = record_migrations.migrate(original)
    assert first["extensions"] == original["extensions"]
    assert record_migrations.migrate(first) == first


def test_future_content_version_is_rejected() -> None:
    with pytest.raises(MigrationError, match="supports 2"):
        record_migrations.migrate({"schemaVersion": 3})
