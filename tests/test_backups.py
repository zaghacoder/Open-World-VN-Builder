from __future__ import annotations

import json
from pathlib import Path

import pytest

from owvn_core.cli import build_parser
from owvn_core.store import ProjectStore


def test_backups_are_listed_and_can_restore_one_file(store: ProjectStore) -> None:
    original = store.bundle.characters[0].model_copy(deep=True)
    changed = original.model_copy(update={"name": "Mara Changed"}, deep=True)
    store.save_record("characters", changed)

    backups = store.list_backups()
    assert backups
    entry = next(item for item in backups if item["reason"] == "characters-mara")
    assert "content/characters/mara.json" in entry["files"]

    result = store.restore_backup(entry["name"], files=["content/characters/mara.json"])
    assert result["restored"] == ["content/characters/mara.json"]
    assert Path(result["recoverySnapshot"]).is_dir()
    assert store.bundle.characters[0].name == original.name


def test_backup_restore_cli_takes_name_then_project_option() -> None:
    args = build_parser().parse_args(["backup", "restore", "20260101T000000Z-manual-abc", "--project", "examples/harbor"])
    assert args.name == "20260101T000000Z-manual-abc"
    assert args.project == "examples/harbor"


def test_restore_rejects_traversal_and_unknown_files(store: ProjectStore) -> None:
    with pytest.raises(Exception):
        store.restore_backup("../outside")
    with pytest.raises(Exception):
        store.restore_backup("missing")

    original = store.bundle.characters[0].model_copy(deep=True)
    store.save_record("characters", original.model_copy(update={"name": "Later"}, deep=True))
    entry = next(item for item in store.list_backups() if item["reason"] == "characters-mara")
    with pytest.raises(Exception):
        store.restore_backup(entry["name"], files=["../project.json"])


def test_failed_restore_rolls_back_the_current_project(store: ProjectStore) -> None:
    target = store.root / "content" / "characters" / "mara.json"
    before = target.read_text(encoding="utf-8")
    backup = store.root / ".owvn" / "backups" / "20260101T000000000000Z-broken-abcdef"
    (backup / "content" / "characters").mkdir(parents=True)
    (backup / "content" / "characters" / "mara.json").write_text("{}\n", encoding="utf-8")

    with pytest.raises(Exception):
        store.restore_backup(backup.name)

    assert target.read_text(encoding="utf-8") == before
    assert store.bundle.characters[0].name == "Mara"


def test_backup_list_includes_json_payload_without_raw_contents(store: ProjectStore) -> None:
    record = store.bundle.characters[0].model_copy(update={"name": "Backup Payload"}, deep=True)
    store.save_record("characters", record)
    payload = json.loads(json.dumps(store.list_backups()))
    assert payload[0]["name"]
    assert "files" in payload[0] and "size" in payload[0]
