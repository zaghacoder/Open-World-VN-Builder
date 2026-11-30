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


PROJECT_FORMAT_VERSION = 1
RECORD_SCHEMA_VERSION = 1

project_migrations = MigrationRegistry(PROJECT_FORMAT_VERSION, "formatVersion")
record_migrations = MigrationRegistry(RECORD_SCHEMA_VERSION, "schemaVersion")
