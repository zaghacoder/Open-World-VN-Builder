from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .errors import MigrationError


@dataclass(frozen=True, slots=True)
class Migration:
    from_version: int
    to_version: int
    apply: Callable[[dict[str, Any]], dict[str, Any]]
    description: str = ""


class MigrationRegistry:
    def __init__(self, target_version: int, version_key: str) -> None:
        self.target_version = target_version
        self.version_key = version_key
        self._migrations: dict[int, Migration] = {}

    def register(self, migration: Migration) -> None:
        if migration.to_version != migration.from_version + 1:
            raise ValueError("Migrations must advance exactly one version")
        if migration.from_version in self._migrations:
            raise ValueError(f"A migration from version {migration.from_version} is already registered")
        self._migrations[migration.from_version] = migration

    def migrate(self, document: dict[str, Any], path: str = "") -> dict[str, Any]:
        try:
            version = int(document.get(self.version_key, 0))
        except (TypeError, ValueError) as exc:
            raise MigrationError(f"Invalid {self.version_key} in {path or 'document'}") from exc
        if version > self.target_version:
            raise MigrationError(
                f"{path or 'Document'} uses format version {version}, but this build supports {self.target_version}. Update OWVN."
            )
        if version < 1:
            raise MigrationError(f"{path or 'Document'} has no supported format version")
        current = dict(document)
        while version < self.target_version:
            migration = self._migrations.get(version)
            if migration is None:
                raise MigrationError(
                    f"No migration is registered from {self.version_key} {version} to {version + 1} for {path or 'document'}"
                )
            current = migration.apply(current)
            version = migration.to_version
            current[self.version_key] = version
        return current


PROJECT_FORMAT_VERSION = 2
RECORD_SCHEMA_VERSION = 2

_GROUP_TYPES = {"all", "any", "not"}


def _normalize_condition_value(value: Any, wrap_leaf: bool = True) -> Any:
    if value is None:
        return None
    if isinstance(value, list):
        if not value:
            return None
        return {
            "type": "all",
            "children": [
                _normalize_condition_value(item, wrap_leaf=False) for item in value
            ],
        }
    if isinstance(value, dict):
        kind = value.get("type")
        if kind in _GROUP_TYPES:
            migrated = dict(value)
            children = migrated.get("children")
            if isinstance(children, list):
                migrated["children"] = [
                    _normalize_condition_value(item, wrap_leaf=False)
                    for item in children
                ]
            return migrated
        if wrap_leaf:
            return {"type": "all", "children": [dict(value)]}
        return dict(value)
    return value


def _migrate_condition_documents(value: Any) -> Any:
    """Walk record/dialogue/scene JSON and wrap v1 flat condition lists."""

    if isinstance(value, list):
        return [_migrate_condition_documents(item) for item in value]
    if not isinstance(value, dict):
        return value
    migrated: dict[str, Any] = {}
    for key, item in value.items():
        if key == "extensions":
            migrated[key] = item
            continue
        if key == "conditions":
            normalized = _normalize_condition_value(item)
            if normalized is not None:
                migrated[key] = normalized
            continue
        migrated[key] = _migrate_condition_documents(item)
    return migrated


def _project_v1_to_v2(document: dict[str, Any]) -> dict[str, Any]:
    return {**document, "formatVersion": 2}


def _record_v1_to_v2(document: dict[str, Any]) -> dict[str, Any]:
    return _migrate_condition_documents({**document, "schemaVersion": 2})


project_migrations = MigrationRegistry(PROJECT_FORMAT_VERSION, "formatVersion")
record_migrations = MigrationRegistry(RECORD_SCHEMA_VERSION, "schemaVersion")

project_migrations.register(
    Migration(
        1,
        2,
        _project_v1_to_v2,
        "Project format v2; record-level condition expressions are introduced.",
    )
)
record_migrations.register(
    Migration(
        1,
        2,
        _record_v1_to_v2,
        "Content model v2; flat condition lists become recursive all/any/not groups.",
    )
)
