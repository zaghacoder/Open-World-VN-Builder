from __future__ import annotations

from pathlib import Path

from owvn_core.store import ProjectStore


def _codes(result: dict) -> set[str]:
    return {issue["code"] for issue in result["issues"]}


def test_clean_starter_audit_has_no_warnings(store: ProjectStore) -> None:
    result = store.audit()
    assert result["ok"]
    assert result["counts"] == {"errors": 0, "warnings": 0}
    assert result["assets"] == {"registered": 0, "referenced": 0}
    assert result["backups"] == {"count": 0, "bytes": 0}


def test_audit_reports_orphan_and_unregistered_assets(store: ProjectStore, tmp_path: Path) -> None:
    source = tmp_path / "unused.png"
    source.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    asset = store.import_asset(source)
    assert asset.kind == "image"

    result = store.audit()
    assert "asset.orphan" in _codes(result)
    assert result["assets"]["registered"] == 1

    extra = store.root / "assets" / "images" / "stray.png"
    extra.write_bytes(b"stray")
    result = store.audit()
    assert "asset.unregistered_file" in _codes(result)


def test_backup_preview_is_read_only(store: ProjectStore) -> None:
    original = store.bundle.characters[0]
    changed = original.model_copy(update={"name": "Changed"})
    store.save_record("characters", changed)
    entry = next(
        item for item in store.list_backups() if "content/characters/mara.json" in item["files"]
    )
    before = (store.root / "content" / "characters" / "mara.json").read_bytes()
    preview = store.preview_backup(entry["name"])
    after = (store.root / "content" / "characters" / "mara.json").read_bytes()
    assert before == after
    changed_file = next(
        item for item in preview["files"] if item["path"] == "content/characters/mara.json"
    )
    assert changed_file["action"] == "update"
