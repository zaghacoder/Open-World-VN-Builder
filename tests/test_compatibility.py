from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from owvn_core.compiler import compile_project
from owvn_core.errors import ProjectError, ValidationFailure
from owvn_core.store import ProjectStore


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_current_project_round_trips_versioned_records(project_root: Path, store: ProjectStore) -> None:
    project = json.loads((project_root / "project.json").read_text(encoding="utf-8"))
    assert project["formatVersion"] == 1
    for path in (project_root / "content").rglob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        assert record["schemaVersion"] == 1, path
    reopened = ProjectStore.open(project_root)
    assert reopened.project.content_version == store.project.content_version


def test_future_project_format_is_rejected_without_modifying_the_file(project_root: Path, store: ProjectStore) -> None:
    project_path = project_root / "project.json"
    raw = json.loads(project_path.read_text(encoding="utf-8"))
    raw["formatVersion"] = 2
    project_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    before = digest(project_path)

    with pytest.raises(ProjectError, match="supports 1"):
        ProjectStore.open(project_root)
    assert digest(project_path) == before
    assert not list(project_root.glob(".owvn/backups/*"))


def test_future_record_schema_is_reported_as_a_migration_failure(project_root: Path, store: ProjectStore) -> None:
    record_path = project_root / "content" / "characters" / "mara.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["schemaVersion"] = 2
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(ValidationFailure) as error:
        ProjectStore.open(project_root)
    failed = [issue for issue in error.value.issues if issue.code == "migration.failed"]
    assert failed
    assert failed[0].path.replace("\\", "/").endswith("content/characters/mara.json")
    assert "supports 1" in failed[0].message


def test_generated_state_declares_save_schema(store: ProjectStore) -> None:
    build = compile_project(store, include_tests=False)
    state = (build.output / "game" / "owvn_generated" / "20_state.rpy").read_text(encoding="utf-8")
    runtime = (build.output / "game" / "owvn_runtime" / "10_core.rpy").read_text(encoding="utf-8")
    assert '"schema_version": 1' in state
    assert "OWVN_SAVE_SCHEMA = 1" in runtime
    assert "save schema %r is newer" in runtime
