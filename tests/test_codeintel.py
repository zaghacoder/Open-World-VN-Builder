from __future__ import annotations

import json
from pathlib import Path

import pytest

from owvn_core import codeintel
from owvn_core.errors import ProjectError
from owvn_core.store import ProjectStore


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _revision(store: ProjectStore, relative: str) -> str:
    return codeintel.read_file(store, relative)["revision"]


def test_index_and_read_report_owner_language_and_revision(store: ProjectStore) -> None:
    _write(store.root, "custom/shop.rpy", "label shop:\n    return\n")
    _write(store.root, "custom/helper.py", "VALUE = 1\n")
    _write(store.root, "custom/notes.md", "# Notes\n")
    _write(store.root, "custom/icon.png", "not text")

    files = codeintel.index_files(store)
    by_path = {item["path"]: item for item in files}
    assert by_path["custom/shop.rpy"]["owner"] == "custom"
    assert by_path["custom/shop.rpy"]["editable"] is True
    assert by_path["custom/shop.rpy"]["language"] == "renpy"
    assert len(by_path["custom/shop.rpy"]["revision"]) == 64
    assert by_path["custom/helper.py"]["language"] == "python"
    assert by_path["custom/notes.md"]["language"] == "markdown"
    assert "custom/icon.png" not in by_path

    opened = codeintel.read_file(store, "custom/shop.rpy")
    assert opened["text"].startswith("label shop:")
    assert opened["owner"] == "custom"
    with pytest.raises(ProjectError):
        codeintel.read_file(store, "project.json")
    with pytest.raises(ProjectError):
        codeintel.read_file(store, "../outside.rpy")


def test_search_code_scopes_owners_and_reports_columns(store: ProjectStore) -> None:
    _write(store.root, "custom/shop.rpy", 'label shop:\n    e "Shop"\n')
    _write(store.root, "custom/helper.py", "SHOP = 2\n")
    _write(store.root / "build", "game/generated.rpy", "label shop_generated:\n    return\n")

    result = codeintel.search_code(store, "shop")
    assert result["totalMatchCount"] == 4
    assert result["fileCount"] == 3
    assert {item["owner"] for item in result["files"]} == {"custom", "generated"}
    custom = next(item for item in result["files"] if item["path"] == "custom/shop.rpy")
    assert custom["matches"][0]["line"] == 1
    assert custom["matches"][0]["column"] == 7
    assert custom["editable"] is True

    scoped = codeintel.search_code(store, "SHOP", owners=["custom"], case_sensitive=True)
    assert scoped["totalMatchCount"] == 1
    assert scoped["files"][0]["path"] == "custom/helper.py"
    with pytest.raises(ProjectError):
        codeintel.search_code(store, "")
    with pytest.raises(ProjectError):
        codeintel.search_code(store, "[", regex=True)
    with pytest.raises(ProjectError):
        codeintel.search_code(store, "shop", owners=["outside"])


def test_project_diagnostics_cover_syntax_labels_and_validation(store: ProjectStore) -> None:
    _write(
        store.root,
        "custom/extra.rpy",
        'label start:\n    jump missing\n    menu:\n        "Go":\n            pass\n',
    )
    _write(store.root, "custom/broken.py", "def broken(:\n    pass\n")
    _write(store.root, "custom/bad.json", '{"a": }\n')
    _write(store.root, "custom/dup.rpy", "label start:\n    return\n")
    _write(store.root, "custom/bad.md", "```\nunclosed\n")

    result = codeintel.project_diagnostics(store)
    codes = {item["code"] for item in result["diagnostics"]}
    assert "python-syntax" in codes
    assert "json-syntax" in codes
    assert "renpy-unresolved-label" in codes
    assert "renpy-duplicate-label" in codes
    assert "markdown-fence" in codes
    assert result["summary"]["errors"] >= 4
    assert result["summary"]["blocking"] == result["summary"]["errors"]
    error_paths = {item["path"] for item in result["diagnostics"] if item["severity"] == "error"}
    assert "custom/broken.py" in error_paths
    assert "custom/bad.json" in error_paths


def test_diagnostics_accept_unsaved_override(store: ProjectStore) -> None:
    _write(store.root, "custom/live.rpy", "label live:\n    return\n")
    result = codeintel.project_diagnostics(
        store,
        paths=["custom/live.rpy"],
        overrides={"custom/live.rpy": "label live:\n    jump gone\n"},
    )
    assert result["summary"]["source"] == "local"
    assert any(item["code"] == "renpy-unresolved-label" for item in result["diagnostics"])


def test_definitions_and_references_use_renpy_and_python_symbols(store: ProjectStore) -> None:
    _write(
        store.root,
        "custom/story.rpy",
        "define narrator = Character(None)\nlabel harbor:\n    jump harbor\n",
    )
    _write(store.root, "custom/helper.py", "def harbor():\n    return 1\n")

    found = codeintel.definitions(store, "custom/story.rpy", 3, 11)
    assert found["symbol"] == "harbor"
    assert {item["path"] for item in found["locations"]} == {"custom/story.rpy", "custom/helper.py"}
    assert all(item["lineText"] == "harbor" for item in found["locations"])

    refs = codeintel.references(store, "custom/story.rpy", 3, 11)
    assert refs["symbol"] == "harbor"
    custom_refs = {
        (item["path"], item["line"])
        for item in refs["locations"]
        if item["path"].startswith("custom/")
    }
    assert custom_refs == {
        ("custom/story.rpy", 2),
        ("custom/story.rpy", 3),
        ("custom/helper.py", 1),
    }
    assert codeintel.symbol_at("label harbor:\n", 1, 8)[0] == "harbor"


def test_change_set_preview_requires_current_revision(store: ProjectStore) -> None:
    _write(store.root, "custom/shop.rpy", "label shop:\n    return\n")
    current = _revision(store, "custom/shop.rpy")

    missing = codeintel.preview_change_set(
        store, [{"path": "custom/shop.rpy", "text": "label shop:\n    pass\n"}]
    )
    assert missing["applicable"] is False
    assert missing["conflicts"][0]["code"] == "revision-required"

    stale = codeintel.preview_change_set(
        store,
        [{"path": "custom/shop.rpy", "text": "label shop:\n    pass\n", "baseHash": "0" * 64}],
    )
    assert stale["conflicts"][0]["code"] == "stale-revision"

    _write(store.root, "custom/folder/old.txt", "old\n")
    preview = codeintel.preview_change_set(
        store,
        [
            {
                "path": "custom/shop.rpy",
                "text": "label shop:\n    pass\n",
                "baseHash": current,
            },
            {"path": "custom/new.rpy", "text": "label new:\n    return\n"},
            {
                "path": "custom/folder/old.txt",
                "delete": True,
                "baseHash": _revision(store, "custom/folder/old.txt"),
            },
        ],
    )
    assert preview["applicable"] is True
    assert preview["summary"] == {
        "fileCount": 3,
        "created": 1,
        "updated": 1,
        "deleted": 1,
        "conflictCount": 0,
    }
    assert "custom/new.rpy" in preview["files"][1]["diff"]
    applied = codeintel.apply_change_set(store, preview)
    assert applied["applied"] is True
    assert applied["backup"]
    assert applied["changeSet"]
    assert (store.root / "custom/new.rpy").is_file()
    assert not (store.root / "custom/folder/old.txt").exists()
    assert codeintel.list_change_sets(store)[0]["name"] == applied["changeSet"]

    dry_run = codeintel.revert_change_set(store, applied["changeSet"])
    assert dry_run["applicable"] is True
    assert (store.root / "custom/new.rpy").is_file()
    reverted = codeintel.revert_change_set(store, applied["changeSet"], apply=True)
    assert reverted["reverted"] is True
    assert not (store.root / "custom/new.rpy").exists()
    assert (store.root / "custom/folder/old.txt").read_text(encoding="utf-8") == "old\n"
    assert "return" in (store.root / "custom/shop.rpy").read_text(encoding="utf-8")


def test_change_set_can_revert_one_file_or_report_conflicts(store: ProjectStore) -> None:
    _write(store.root, "custom/a.rpy", "label a:\n    return\n")
    _write(store.root, "custom/b.rpy", "label b:\n    return\n")
    preview = codeintel.preview_change_set(
        store,
        [
            {
                "path": "custom/a.rpy",
                "text": "label a:\n    pass\n",
                "baseHash": _revision(store, "custom/a.rpy"),
            },
            {
                "path": "custom/b.rpy",
                "text": "label b:\n    pass\n",
                "baseHash": _revision(store, "custom/b.rpy"),
            },
        ],
    )
    applied = codeintel.apply_change_set(store, preview)
    reverted = codeintel.revert_change_set(
        store, applied["changeSet"], files=["custom/a.rpy"], apply=True
    )
    assert reverted["files"][0]["path"] == "custom/a.rpy"
    assert "return" in (store.root / "custom/a.rpy").read_text(encoding="utf-8")
    assert "pass" in (store.root / "custom/b.rpy").read_text(encoding="utf-8")

    _write(store.root, "custom/b.rpy", "label b:\n    changed\n")
    conflict = codeintel.revert_change_set(store, applied["changeSet"], files=["custom/b.rpy"])
    assert conflict["applicable"] is False
    assert conflict["conflicts"][0]["code"] == "changed-after-apply"


def test_relationship_map_uses_existing_generated_files(store: ProjectStore) -> None:
    _write(
        store.root,
        "build/game/owvn_content/characters.json",
        json.dumps({"characters": []}),
    )
    _write(store.root, "build/game/owvn_generated/10_characters.rpy", "label x:\n    return\n")
    mapped = codeintel.relationship_map(store)
    assert mapped["records"]
    character = next(item for item in mapped["records"] if item["kind"] == "characters")
    assert character["generatedData"] == "build/game/owvn_content/characters.json"
    assert character["generatedScript"] == "build/game/owvn_generated/10_characters.rpy"
