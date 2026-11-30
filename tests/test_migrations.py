from __future__ import annotations

import pytest

from owvn_core.errors import MigrationError
from owvn_core.migrations import Migration, MigrationRegistry, record_migrations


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


def test_record_registry_accepts_current_documents() -> None:
    assert record_migrations.migrate({"schemaVersion": 1})["schemaVersion"] == 1
