from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from owvn_core.errors import ValidationFailure
from owvn_core.rpc import RpcError, RpcServer, serve
from owvn_core.scenario import scenario_revision


def call(server: RpcServer, method: str, params: dict | None = None):
    return server.handle(method, params)


def test_app_info_lists_protocol_methods() -> None:
    server = RpcServer()
    info = call(server, "app.info")
    assert info["name"] == "Open World VN Builder"
    assert info["protocolVersion"] == 1
    assert info["schemaVersions"] == {"project": 2, "record": 2}
    assert "advanced-custom-edit" in info["capabilities"]
    assert "ai-assisted-authoring" in info["capabilities"]
    assert "recursive-logic" in info["capabilities"]
    assert "localization-import" in info["capabilities"]
    assert info["methods"] == sorted(info["methods"])
    assert "project.create" in info["methods"]
    assert "entity.save" in info["methods"]
    assert "rpc.catalog" in info["methods"]
    assert {"ai.status", "ai.propose", "ai.apply", "ai.discard"} <= set(info["methods"])


def test_rpc_catalog_matches_handshake() -> None:
    server = RpcServer()
    info = call(server, "app.info")
    catalog = call(server, "rpc.catalog")
    assert catalog["protocolVersion"] == info["protocolVersion"]
    assert catalog["schemaVersions"] == info["schemaVersions"]
    assert catalog["capabilities"] == info["capabilities"]
    assert [item["name"] for item in catalog["methods"]] == info["methods"]
    for item in catalog["methods"]:
        assert isinstance(item["params"], dict)
        assert item["summary"]
        assert item["result"]


def test_project_lifecycle_and_snapshot(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    snapshot = call(server, "project.create", {"path": str(root), "name": "Harbor"})
    assert snapshot["project"]["name"] == "Harbor"
    assert snapshot["root"] == str(root.resolve())
    assert snapshot["summary"]["counts"]["dialogues"] == 3
    assert snapshot["summary"]["counts"]["scenes"] == 1
    assert snapshot["summary"]["counts"]["endings"] == 1
    assert snapshot["summary"]["counts"]["items"] == 1
    assert snapshot["summary"]["startScene"] == "harbor_night"
    assert {entity["id"] for entity in snapshot["entities"]["characters"]} == {"mara"}

    updated = call(server, "project.update", {"project": {"name": "New Harbor"}})
    assert updated["project"]["name"] == "New Harbor"
    assert call(server, "project.snapshot")["project"]["name"] == "New Harbor"

    reopened = RpcServer()
    assert call(reopened, "project.open", {"path": str(root)})["project"]["name"] == "New Harbor"


def test_custom_code_requires_explicit_acknowledgement(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    custom = root / "custom" / "probe.py"
    custom.parent.mkdir(exist_ok=True)
    custom.write_text("VALUE = 1\n", encoding="utf-8")

    snapshot = call(server, "project.snapshot")
    assert snapshot["summary"]["customCode"] == ["custom/probe.py"]

    (root / "scenarios").mkdir()
    (root / "scenarios" / "probe.json").write_text(
        json.dumps(
            {
                "format": "owvn.scenario",
                "formatVersion": 1,
                "name": "Probe",
                "steps": [{"type": "sleep", "label": "night"}],
            }
        ),
        encoding="utf-8",
    )

    for method in ("project.lint", "project.test", "project.launch", "scenario.run"):
        params = {"sdk": str(tmp_path / "missing-sdk")}
        if method == "scenario.run":
            params["name"] = "probe"
        with pytest.raises(RpcError) as error:
            call(server, method, params)
        assert error.value.code == -32013
        assert error.value.data["count"] == 1
        assert error.value.data["files"] == ["custom/probe.py"]


def test_custom_non_code_files_do_not_require_trust(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    (root / "custom" / "notes.md").write_text("Notes\n", encoding="utf-8")
    snapshot = call(server, "project.snapshot")
    assert snapshot["summary"]["customCode"] == []


def test_localization_export_returns_files_and_line_count(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    exported = call(server, "localization.export", {"language": "en"})
    assert exported["lineCount"] > 0
    assert Path(exported["csv"]).is_file()
    assert Path(exported["json"]).is_file()
    assert exported["language"] == "en"


def test_localization_preview_and_import_round_trip(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    exported = call(server, "localization.export", {"language": "es"})
    path = Path(exported["json"])
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["lines"][0]["translation"] = "Hola."
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    preview = call(server, "localization.preview", {"path": str(path)})
    assert preview["ok"] is True
    assert preview["language"] == "es"
    assert preview["translatedCount"] == 1

    imported = call(server, "localization.import", {"path": str(path)})
    assert imported["snapshot"]["summary"]["translations"] == [
        {"language": "es", "lineCount": 1, "translatedCount": 1}
    ]
    assert (root / "localization" / "es.json").is_file()


def test_entity_save_and_delete_round_trip(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    record = {
        "id": "tide",
        "name": "Tide",
        "description": "A variable",
        "type": "int",
        "initial": 3,
        "minimum": 0,
        "maximum": 10,
        "scope": "world",
        "tags": [],
    }
    snapshot = call(server, "entity.save", {"kind": "variables", "record": record})
    assert any(item["id"] == "tide" for item in snapshot["entities"]["variables"])

    deleted = call(server, "entity.delete", {"kind": "variables", "id": "tide"})
    assert all(item["id"] != "tide" for item in deleted["entities"]["variables"])


def test_backup_list_and_restore_round_trip(tmp_path: Path) -> None:
    server = RpcServer()
    snapshot = call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    original = next(item for item in snapshot["entities"]["characters"] if item["id"] == "mara")
    changed = {**original, "name": "Mara Changed"}
    call(server, "entity.save", {"kind": "characters", "record": changed})
    backups = call(server, "backup.list")["backups"]
    assert backups
    entry = next(item for item in backups if "content/characters/mara.json" in item["files"])
    preview = call(server, "backup.preview", {"name": entry["name"]})
    changed_file = next(
        item for item in preview["files"] if item["path"] == "content/characters/mara.json"
    )
    assert changed_file["action"] == "update"
    assert preview["updates"] >= 1
    restored = call(server, "backup.restore", {"name": entry["name"]})
    assert restored["restored"] == ["content/characters/mara.json"]
    assert restored["recoverySnapshot"]
    mara = next(item for item in restored["snapshot"]["entities"]["characters"] if item["id"] == "mara")
    assert mara["name"] == original["name"]

    with pytest.raises(Exception):
        call(server, "backup.restore", {"name": "../outside"})
    with pytest.raises(Exception):
        call(server, "backup.restore", {"name": entry["name"], "files": "project.json"})


def test_invalid_entity_is_reported_with_issue_data(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    with pytest.raises(ValidationFailure) as caught:
        call(server, "entity.save", {"kind": "items", "record": {"id": "bad", "name": "Bad", "value": -1}})
    assert caught.value.issues


def test_advanced_read_and_write_stays_inside_project(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    written = call(server, "advanced.write", {"path": "custom/notes.md", "text": "# Notes\n"})
    assert written["written"] is True
    assert written["created"] is True
    opened = call(server, "advanced.read", {"path": "custom/notes.md"})
    assert opened["text"] == "# Notes\n"
    assert opened["owner"] == "custom"
    assert opened["editable"] is True
    files = call(server, "advanced.files")["files"]
    entry = next(item for item in files if item["path"] == "custom/notes.md")
    assert entry["owner"] == "custom"
    assert entry["editable"] is True

    for path in ("../outside.txt", "project.json", "assets/registry.json", "custom/icon.png"):
        with pytest.raises(Exception):
            call(server, "advanced.read", {"path": path})
    for path in ("../outside.txt", "project.json", "build/script.rpy", "custom/icon.png"):
        with pytest.raises(Exception):
            call(server, "advanced.write", {"path": path, "text": "no"})
    with pytest.raises(Exception):
        call(server, "advanced.write", {"path": "custom/large.rpy", "text": "x" * 512_001})
    with pytest.raises(Exception):
        call(server, "advanced.write", {"path": "custom/binary.rpy", "text": "x\x00y"})

    real = tmp_path / "harbor" / "custom" / "real.rpy"
    real.write_text("label real:\n    return\n", encoding="utf-8")
    link = tmp_path / "harbor" / "custom" / "link.rpy"
    try:
        link.symlink_to(real)
    except OSError:
        pass
    else:
        assert all(item["path"] != "custom/link.rpy" for item in call(server, "advanced.files")["files"])
        with pytest.raises(Exception):
            call(server, "advanced.read", {"path": "custom/link.rpy"})
        with pytest.raises(Exception):
            call(server, "advanced.write", {"path": "custom/link.rpy", "text": "no"})


def test_custom_edits_and_deletes_can_be_restored(tmp_path: Path) -> None:
    server = RpcServer()
    call(server, "project.create", {"path": str(tmp_path / "harbor"), "name": "Harbor"})
    call(server, "advanced.write", {"path": "custom/notes.md", "text": "# One\n"})
    call(server, "advanced.write", {"path": "custom/notes.md", "text": "# Two\n"})

    backups = call(server, "backup.list")["backups"]
    entry = next(
        item
        for item in backups
        if item["reason"] == "custom-write" and "custom/notes.md" in item["files"]
    )
    call(server, "backup.restore", {"name": entry["name"], "files": ["custom/notes.md"]})
    assert call(server, "advanced.read", {"path": "custom/notes.md"})["text"] == "# One\n"

    deleted = call(server, "advanced.delete", {"path": "custom/notes.md"})
    assert deleted["deleted"] is True
    with pytest.raises(Exception):
        call(server, "advanced.read", {"path": "custom/notes.md"})
    deleted_backup = next(
        item
        for item in call(server, "backup.list")["backups"]
        if item["reason"] == "custom-delete"
    )
    call(server, "backup.restore", {"name": deleted_backup["name"]})
    assert call(server, "advanced.read", {"path": "custom/notes.md"})["text"] == "# One\n"


def test_serve_handles_parse_and_request_errors() -> None:
    stdin = io.StringIO(
        "{not json\n"
        + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "nope"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "project.snapshot", "params": []})
        + "\n"
    )
    stdout = io.StringIO()
    assert serve(stdin, stdout) == 0
    responses = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert responses[0]["error"]["code"] == -32700
    assert responses[0]["id"] is None
    assert responses[1]["error"]["code"] == -32601
    assert responses[2]["error"]["code"] == -32602


def test_serve_exposes_validation_issue_payload(tmp_path: Path) -> None:
    root = tmp_path / "harbor"
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "project.create", "params": {"path": str(root), "name": "Harbor"}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "entity.save",
            "params": {"kind": "items", "record": {"id": "bad", "name": "Bad", "value": -1}},
        },
    ]
    stdin = io.StringIO("".join(json.dumps(request) + "\n" for request in requests))
    stdout = io.StringIO()
    serve(stdin, stdout)
    responses = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert "result" in responses[0]
    assert responses[1]["error"]["code"] == -32000
    assert responses[1]["error"]["data"]["issues"][0]["severity"] == "error"


def test_scenario_methods_list_validate_and_compare(tmp_path: Path) -> None:
    import shutil

    sample = Path(__file__).resolve().parents[1] / "examples" / "harbor" / "scenarios"
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    assert call(server, "scenario.list")["scenarios"] == []

    (root / "scenarios").mkdir()
    shutil.copy(sample / "fourteen-days.json", root / "scenarios" / "loop.json")
    (root / "scenarios" / "broken.json").write_text("{}", encoding="utf-8")
    listed = call(server, "scenario.list")["scenarios"]
    assert [item["path"] for item in listed] == ["scenarios/broken.json", "scenarios/loop.json"]
    assert listed[0]["valid"] is False
    assert listed[1]["valid"] is True
    assert listed[1]["steps"] == 52

    summary = call(server, "scenario.validate", {"name": "loop"})
    assert summary["name"] == listed[1]["name"]
    assert summary["report"]["kinds"]["assert"] == 28
    assert summary["report"]["baseline"] is None

    info = call(server, "app.info")
    assert "scenario-traces" in info["capabilities"]
    assert {"scenario.list", "scenario.validate", "scenario.run", "scenario.compare"} <= set(
        info["methods"]
    )

    for params in ({"name": "missing"}, {"name": "broken"}, {}):
        with pytest.raises(RpcError) as caught:
            call(server, "scenario.validate", params)
        assert caught.value.code in (-32014, -32602)


def test_scenario_compare_reports_field_differences(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    baseline = {
        "format": "owvn.trace",
        "formatVersion": 1,
        "steps": [],
        "assertions": [],
        "checkpoints": [],
        "failures": [],
        "final": {"day": 2, "money": 10, "relationships": {"mara": {"trust": 1}}},
    }
    traces = root / "scenarios" / "traces"
    traces.mkdir(parents=True)
    (traces / "Loop.json").write_text(json.dumps(baseline), encoding="utf-8")
    (traces / "Loop-name.json").write_text(json.dumps(baseline), encoding="utf-8")
    (traces / "drift.json").write_text(
        json.dumps(baseline | {"final": baseline["final"] | {"money": 12}}), encoding="utf-8"
    )

    same = call(
        server, "scenario.compare", {"expected": "scenarios/traces/Loop.json", "actual": "scenarios/traces/Loop-name.json"}
    )
    assert same["mode"] == "explicit"
    assert same["equal"] is True
    assert same["differences"] == []

    drift = call(
        server, "scenario.compare", {"expected": "scenarios/traces/Loop.json", "actual": "scenarios/traces/drift.json"}
    )
    assert drift["equal"] is False
    assert drift["differences"] == [{"path": "money", "expected": 10, "actual": 12}]
    assert drift["groups"] == [{"group": "money", "differences": 1}]

    with pytest.raises(RpcError) as missing:
        call(server, "scenario.compare", {"expected": "scenarios/traces/Loop.json"})
    assert missing.value.code == -32602
    with pytest.raises(RpcError):
        call(server, "scenario.compare", {"expected": "scenarios/traces/gone.json", "actual": "scenarios/traces/Loop.json"})
    with pytest.raises(RpcError):
        call(
            server,
            "scenario.compare",
            {"expected": "scenarios/traces/Loop.json", "actual": "scenarios/traces/absent.json"},
        )


def test_scenario_source_preview_and_save_round_trip(tmp_path: Path) -> None:
    import shutil

    sample = Path(__file__).resolve().parents[1] / "examples" / "harbor"
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    (root / "scenarios").mkdir()
    shutil.copy(sample / "scenarios" / "fourteen-days.json", root / "scenarios" / "loop.json")

    source = call(server, "scenario.source", {"name": "loop"})
    assert source["path"] == "scenarios/loop.json"
    assert source["steps"] == 52
    assert source["revision"] == scenario_revision(source["text"])

    unchanged = call(server, "scenario.preview", {"name": "loop", "text": source["text"]})
    assert unchanged["valid"] is True and unchanged["changed"] is False

    document = json.loads(source["text"])
    first_assert = next(step for step in document["steps"] if "equals" in step)
    first_assert["equals"] = 4242
    edited = call(server, "scenario.preview", {"name": "loop", "text": document})
    assert edited["valid"] is True
    assert edited["changed"] is True
    assert sum(edited["changes"]) == 1

    broken = call(server, "scenario.preview", {"name": "loop", "text": "{ nope"})
    assert broken["valid"] is False
    assert broken["error"].startswith("Invalid JSON")

    with pytest.raises(RpcError) as stale:
        call(server, "scenario.save", {"name": "loop", "text": document, "baseHash": "0" * 64})
    assert stale.value.code == -32013

    saved = call(
        server,
        "scenario.save",
        {"name": "loop", "text": document, "baseHash": source["revision"]},
    )
    assert saved["path"] == "scenarios/loop.json"
    assert saved["created"] is False
    assert saved["backup"] and Path(saved["backup"]).is_file()
    assert saved["report"]["kinds"]["assert"] == 28
    reopened = call(server, "scenario.source", {"name": "loop"})
    assert first_assert in json.loads(reopened["text"])["steps"]

    for params in ({"name": "loop"}, {"text": "{}"}, {"name": "loop", "text": "{}", "baseHash": 5}):
        with pytest.raises(RpcError) as invalid:
            call(server, "scenario.save", params)
        assert invalid.value.code == -32602
    with pytest.raises(RpcError) as missing:
        call(server, "scenario.source", {"name": "absent"})
    assert missing.value.code == -32014


def test_scenario_steps_returns_the_editor_vocabulary(tmp_path: Path) -> None:
    import shutil

    sample = Path(__file__).resolve().parents[1] / "examples" / "harbor"
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    (root / "scenarios").mkdir()
    shutil.copy(sample / "scenarios" / "fourteen-days.json", root / "scenarios" / "loop.json")

    view = call(server, "scenario.steps", {"name": "loop"})
    assert view["path"] == "scenarios/loop.json"
    assert len(view["steps"]) == 52
    assert view["steps"][0] == {
        "type": "assert",
        "label": "arrival notice",
        "path": "clues.arrival_notice.day",
        "equals": 1,
    }
    assert view["kinds"] == {"assert": 28, "action": 5, "checkpoint": 4, "travel": 2, "sleep": 13}
    assert {field["name"] for field in view["form"]["assert"]} == {
        "path",
        "comparison",
        "value",
    }
    assert view["form"]["checkpoint"] == []
    source = call(server, "scenario.source", {"name": "loop"})
    assert view["revision"] == source["revision"]

    preview = call(server, "scenario.preview", {"name": "loop", "text": source["text"]})
    assert preview["edits"] == []

    document = json.loads(source["text"])
    document["steps"][0]["equals"] = 7
    edited = call(server, "scenario.preview", {"name": "loop", "text": document})
    assert edited["edits"] == [
        {
            "index": 0,
            "kind": "assert",
            "label": "arrival notice",
            "change": "edited",
            "fields": [{"field": "equals", "before": 1, "after": 7}],
        }
    ]

def test_scenario_create_builds_a_starter_and_refuses_duplicates(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    created = call(server, "scenario.create", {"name": "Opening night"})
    assert created["path"] == "scenarios/Opening_night.json"
    assert created["created"] is True
    assert created["steps"] == 2
    assert '"format": "owvn.scenario"' in created["text"]
    listed = call(server, "scenario.list")["scenarios"]
    assert [(item["path"], item["valid"]) for item in listed] == [("scenarios/Opening_night.json", True)]

    with pytest.raises(RpcError) as duplicate:
        call(server, "scenario.create", {"name": "Opening night"})
    assert duplicate.value.code == -32013
    with pytest.raises(RpcError) as unnamed:
        call(server, "scenario.create", {"name": "  "})
    assert unnamed.value.code == -32602


def test_scenario_editing_needs_no_sdk_or_custom_code_trust(tmp_path: Path) -> None:
    server = RpcServer()
    root = tmp_path / "harbor"
    call(server, "project.create", {"path": str(root), "name": "Harbor"})
    (root / "custom" / "probe.py").write_text("VALUE = 1\n", encoding="utf-8")
    created = call(server, "scenario.create", {"name": "Trusted"})
    source = call(server, "scenario.source", {"name": "Trusted"})
    assert created["path"] == "scenarios/Trusted.json"
    assert source["steps"] == 2
    assert call(server, "scenario.preview", {"name": "Trusted", "text": source["text"]})["valid"]
