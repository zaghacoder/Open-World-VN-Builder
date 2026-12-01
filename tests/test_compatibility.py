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
    assert project["formatVersion"] == 2
    for path in (project_root / "content").rglob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        assert record["schemaVersion"] == 2, path
    reopened = ProjectStore.open(project_root)
    assert reopened.project.content_version == store.project.content_version


def test_future_project_format_is_rejected_without_modifying_the_file(project_root: Path, store: ProjectStore) -> None:
    project_path = project_root / "project.json"
    raw = json.loads(project_path.read_text(encoding="utf-8"))
    raw["formatVersion"] = 3
    project_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    before = digest(project_path)

    with pytest.raises(ProjectError, match="supports 2"):
        ProjectStore.open(project_root)
    assert digest(project_path) == before
    assert not list(project_root.glob(".owvn/backups/*"))


def test_future_record_schema_is_reported_as_a_migration_failure(project_root: Path, store: ProjectStore) -> None:
    record_path = project_root / "content" / "characters" / "mara.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["schemaVersion"] = 3
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(ValidationFailure) as error:
        ProjectStore.open(project_root)
    failed = [issue for issue in error.value.issues if issue.code == "migration.failed"]
    assert failed
    assert failed[0].path.replace("\\", "/").endswith("content/characters/mara.json")
    assert "supports 2" in failed[0].message

def _flatten_conditions(value: object) -> object:
    if isinstance(value, list):
        return [_flatten_conditions(item) for item in value]
    if not isinstance(value, dict):
        return value
    flattened = {key: _flatten_conditions(item) for key, item in value.items()}
    conditions = flattened.get("conditions")
    if isinstance(conditions, dict) and conditions.get("type") == "all":
        flattened["conditions"] = [
            _flatten_conditions(item) for item in conditions.get("children", [])
        ]
    return flattened


def test_v1_project_is_backed_up_and_migrated_without_data_loss(
    project_root: Path, store: ProjectStore
) -> None:
    project_path = project_root / "project.json"
    project = json.loads(project_path.read_text(encoding="utf-8"))
    event_path = project_root / "content" / "events" / "lantern_welcome.json"
    original_effects = json.loads(event_path.read_text(encoding="utf-8"))["effects"]
    project["formatVersion"] = 1
    project_path.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    for path in (project_root / "content").rglob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        record = _flatten_conditions(record)
        assert isinstance(record, dict)
        record["schemaVersion"] = 1
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    migrated = ProjectStore.open(project_root)
    assert migrated.project.format_version == 2
    event = json.loads(event_path.read_text(encoding="utf-8"))
    assert event["schemaVersion"] == 2
    assert event["conditions"]["type"] == "all"
    assert event["conditions"]["children"][0]["type"] == "variable"
    assert event["effects"] == original_effects

    backups = list((project_root / ".owvn" / "backups").rglob("*"))
    assert any(path.name.startswith("project.json") for path in backups)
    assert any(path.name.startswith("lantern_welcome.json") for path in backups)

    count = len(backups)
    reopened = ProjectStore.open(project_root)
    assert reopened.project.content_version == migrated.project.content_version
    assert len(list((project_root / ".owvn" / "backups").rglob("*"))) == count


def test_generated_state_declares_save_schema(store: ProjectStore) -> None:
    build = compile_project(store, include_tests=False)
    state = (build.output / "game" / "owvn_generated" / "20_state.rpy").read_text(encoding="utf-8")
    runtime = (build.output / "game" / "owvn_runtime" / "10_core.rpy").read_text(encoding="utf-8")
    assert '"schema_version": 1' in state
    assert "OWVN_SAVE_SCHEMA = 1" in runtime
    assert "save schema %r is newer" in runtime
