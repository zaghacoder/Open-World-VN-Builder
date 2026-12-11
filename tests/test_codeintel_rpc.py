from __future__ import annotations

import json
from pathlib import Path

import pytest

from owvn_core.errors import ProjectError
from owvn_core.rpc import RpcError, RpcServer


def call(server: RpcServer, method: str, params: dict | None = None):
    return server.handle(method, params or {})


def _open(tmp_path: Path) -> RpcServer:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "project"), "name": "Code"})
    return server


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def test_code_files_and_read(tmp_path: Path) -> None:
    server = _open(tmp_path)
    _write(Path(server.store.root), "custom/shop.rpy", "label shop:\n    return\n")
    files = call(server, "code.files")["files"]
    entry = next(item for item in files if item["path"] == "custom/shop.rpy")
    assert entry["language"] == "renpy"
    assert entry["editable"] is True
    opened = call(server, "code.read", {"path": "custom/shop.rpy"})
    assert opened["revision"] == entry["revision"]
    with pytest.raises(RpcError) as missing:
        call(server, "code.read", {"path": "custom/none.rpy"})
    assert missing.value.code == -32004
    with pytest.raises(RpcError) as outside:
        call(server, "code.read", {"path": "project.json"})
    assert outside.value.code == -32006


def test_code_search_validates_parameters(tmp_path: Path) -> None:
    server = _open(tmp_path)
    _write(Path(server.store.root), "custom/shop.rpy", "label shop:\n    return\n")
    found = call(server, "code.search", {"query": "shop"})
    assert found["totalMatchCount"] == 1
    with pytest.raises(RpcError) as empty:
        call(server, "code.search", {"query": ""})
    assert empty.value.code == -32602
    with pytest.raises(RpcError):
        call(server, "code.search", {"query": "shop", "owners": "custom"})
    with pytest.raises(RpcError):
        call(server, "code.search", {"query": "shop", "limit": 10_000})


def test_code_diagnostics_and_navigation(tmp_path: Path) -> None:
    server = _open(tmp_path)
    _write(
        Path(server.store.root),
        "custom/story.rpy",
        "label harbor:\n    jump nowhere\n    jump harbor\n",
    )
    _write(Path(server.store.root), "custom/helper.py", "def harbor():\n    return 1\n")
    diagnostics = call(server, "code.diagnostics")
    codes = {item["code"] for item in diagnostics["diagnostics"]}
    assert "renpy-unresolved-label" in codes
    assert diagnostics["summary"]["files"] >= 1
    overridden = call(
        server,
        "code.diagnostics",
        {"paths": ["custom/story.rpy"], "texts": {"custom/story.rpy": "label harbor:\n    pass\n"}},
    )
    assert overridden["summary"]["errors"] == 0
    located = call(
        server, "code.definitions", {"path": "custom/story.rpy", "line": 3, "column": 11}
    )
    assert located["symbol"] == "harbor"
    assert located["locations"][0]["line"] == 1
    refs = call(server, "code.references", {"path": "custom/story.rpy", "line": 3, "column": 11})
    targets = {(item["path"], item["line"]) for item in refs["locations"]}
    assert {("custom/story.rpy", 3), ("custom/helper.py", 1)} <= targets
    unresolved = call(
        server, "code.definitions", {"path": "custom/story.rpy", "line": 2, "column": 11}
    )
    assert unresolved["symbol"] == "nowhere"
    assert unresolved["locations"] == []
    with pytest.raises(RpcError):
        call(server, "code.definitions", {"path": "custom/story.rpy", "line": 0, "column": 1})


def test_code_change_set_round_trip(tmp_path: Path) -> None:
    server = _open(tmp_path)
    root = Path(server.store.root)
    _write(root, "custom/shop.rpy", "label shop:\n    return\n")
    revision = call(server, "code.read", {"path": "custom/shop.rpy"})["revision"]
    preview = call(
        server,
        "code.changes.preview",
        {
            "files": [
                {"path": "custom/shop.rpy", "text": "label shop:\n    pass\n", "baseHash": revision}
            ]
        },
    )
    assert preview["applicable"] is True
    assert preview["token"]
    applied = call(server, "code.changes.apply", {"token": preview["token"]})
    assert applied["applied"] is True
    assert (root / "custom/shop.rpy").read_text(encoding="utf-8") == "label shop:\n    pass\n"
    with pytest.raises(RpcError) as replay:
        call(server, "code.changes.apply", {"token": preview["token"]})
    assert replay.value.code == -32011

    listed = call(server, "code.changes.list")["changeSets"]
    assert listed[0]["name"] == applied["changeSet"]
    undo_preview = call(server, "code.changes.undo", {"changeSet": applied["changeSet"]})
    assert undo_preview["applicable"] is True
    undone = call(server, "code.changes.undo", {"changeSet": applied["changeSet"], "apply": True})
    assert undone["reverted"] is True
    assert (root / "custom/shop.rpy").read_text(encoding="utf-8") == "label shop:\n    return\n"
    with pytest.raises(RpcError):
        call(server, "code.changes.undo", {"changeSet": "../escape"})


def test_code_change_conflicts_and_discard(tmp_path: Path) -> None:
    server = _open(tmp_path)
    root = Path(server.store.root)
    _write(root, "custom/shop.rpy", "label shop:\n    return\n")
    preview = call(
        server,
        "code.changes.preview",
        {"files": [{"path": "custom/shop.rpy", "text": "label shop:\n    pass\n"}]},
    )
    assert preview["applicable"] is False
    assert preview["token"] is None
    assert preview["conflicts"][0]["code"] == "revision-required"
    revision = call(server, "code.read", {"path": "custom/shop.rpy"})["revision"]
    staged = call(
        server,
        "code.changes.preview",
        {
            "files": [
                {"path": "custom/shop.rpy", "text": "label shop:\n    pass\n", "baseHash": revision}
            ]
        },
    )
    assert call(server, "code.changes.discard", {"token": staged["token"]})["discarded"] is True
    with pytest.raises(RpcError):
        call(server, "code.changes.apply", {"token": staged["token"]})
    with pytest.raises(RpcError) as read_only:
        call(server, "code.changes.preview", {"files": [{"path": "build/game/a.rpy", "text": "x"}]})
    assert read_only.value.code == -32602


def test_advanced_write_rejects_stale_revision(tmp_path: Path) -> None:
    server = _open(tmp_path)
    root = Path(server.store.root)
    written = call(server, "advanced.write", {"path": "custom/notes.md", "text": "# One\n"})
    assert written["revision"] == written["revision"].lower()
    revision = call(server, "code.read", {"path": "custom/notes.md"})["revision"]
    updated = call(
        server,
        "advanced.write",
        {"path": "custom/notes.md", "text": "# Two\n", "baseHash": revision},
    )
    assert updated["written"] is True
    with pytest.raises(RpcError) as stale:
        call(
            server,
            "advanced.write",
            {"path": "custom/notes.md", "text": "# Three\n", "baseHash": revision},
        )
    assert stale.value.code == -32013
    assert (root / "custom/notes.md").read_text(encoding="utf-8") == "# Two\n"


def test_code_relationships_and_protocol_catalog(tmp_path: Path) -> None:
    server = _open(tmp_path)
    records = call(server, "code.relationships")["records"]
    assert records and all("source" in item for item in records)
    catalog = call(server, "rpc.catalog")
    names = {item["name"] for item in catalog["methods"]}
    assert {"code.files", "code.search", "code.diagnostics", "code.changes.apply"} <= names
    assert "code-intelligence" in catalog["capabilities"]
    assert {
        "scenario.steps",
        "scenario.source",
        "scenario.preview",
        "scenario.save",
        "scenario.create",
        "scenario.list",
        "scenario.validate",
        "scenario.run",
        "scenario.compare",
    } <= names
    assert len(names) == 62
    json.dumps(catalog)


def test_code_methods_require_open_project() -> None:
    server = RpcServer()
    for method in (
        "code.files",
        "code.read",
        "code.search",
        "code.diagnostics",
        "code.definitions",
        "code.references",
        "code.relationships",
        "code.changes.preview",
        "code.changes.apply",
        "code.changes.list",
        "code.changes.undo",
    ):
        with pytest.raises(RpcError) as closed:
            call(server, method)
        assert closed.value.code in {-32002, -32602}
    with pytest.raises(ProjectError):
        raise ProjectError("placeholder")
