from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*arguments: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "packages" / "core" / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "owvn_core", *arguments],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_init_validate_compile(tmp_path: Path) -> None:
    project = tmp_path / "Demo World"
    init = run_cli("init", str(project), "--name", "Demo World", cwd=tmp_path)
    assert init.returncode == 0, init.stderr
    assert (project / "project.json").is_file()
    validate = run_cli("validate", str(project), cwd=tmp_path)
    assert validate.returncode == 0, validate.stderr
    assert "OK Demo World" in validate.stdout
    assert "3 dialogues" in validate.stdout
    assert "1 scenes" in validate.stdout
    assert "1 endings" in validate.stdout
    compile_result = run_cli("compile", str(project), cwd=tmp_path)
    assert compile_result.returncode == 0, compile_result.stderr
    assert (project / "build" / "dev" / "game" / "script.rpy").is_file()


def test_validate_reports_errors_for_bad_json(tmp_path: Path) -> None:
    project = tmp_path / "Broken"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    (project / "content" / "characters" / "mara.json").write_text("{", encoding="utf-8")
    result = run_cli("validate", str(project), cwd=tmp_path)
    assert result.returncode == 1
    assert "Invalid JSON" in result.stderr


def test_localization_export_writes_csv_and_json(tmp_path: Path) -> None:
    project = tmp_path / "Localized"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    output = project / "localization"
    result = run_cli(
        "localization",
        "export",
        str(project),
        "--output",
        str(output),
        "--language",
        "en",
        "--json",
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert '"lineCount"' in result.stdout
    assert (output / "strings.csv").is_file()
    assert (output / "strings.json").is_file()


def test_ai_status_rejects_remote_http_without_a_key(tmp_path: Path) -> None:
    result = run_cli(
        "ai",
        "status",
        "--base-url",
        "http://example.com/v1",
        "--api-key-env",
        "OWVN_TEST_MISSING_KEY",
        "--json",
        cwd=tmp_path,
    )
    assert result.returncode == 1
    assert "Environment variable OWVN_TEST_MISSING_KEY is not set" in result.stderr
    missing = run_cli(
        "ai",
        "status",
        "--base-url",
        "http://example.com/v1",
        cwd=tmp_path,
    )
    assert missing.returncode == 1
    assert "Remote AI endpoints must use HTTPS" in missing.stderr
    assert "apiKey" not in missing.stderr


def test_protocol_catalog_is_machine_readable(tmp_path: Path) -> None:
    result = run_cli("protocol", "--json", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["protocolVersion"] == 1
    assert payload["schemaVersions"] == {"project": 2, "record": 2}
    assert [item["name"] for item in payload["methods"]] == sorted(
        item["name"] for item in payload["methods"]
    )


def test_doctor_checks_toolchain_and_project(tmp_path: Path) -> None:
    project = tmp_path / "Doctor World"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    result = run_cli(
        "doctor",
        "--root",
        str(ROOT),
        "--project",
        str(project),
        "--json",
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"]
    checks = {item["id"]: item for item in payload["checks"]}
    assert checks["python"]["status"] == "pass"
    assert checks["lock"]["status"] == "pass"
    assert checks["project"]["status"] == "pass"
    assert checks["audit"]["status"] == "pass"


def test_doctor_rejects_missing_sdk(tmp_path: Path) -> None:
    result = run_cli(
        "doctor",
        "--root",
        str(ROOT),
        "--sdk",
        str(tmp_path / "missing-sdk"),
        "--json",
        cwd=tmp_path,
    )
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert not payload["ok"]
    assert next(item for item in payload["checks"] if item["id"] == "sdk")["status"] == "fail"


def test_audit_clean_starter(tmp_path: Path) -> None:
    project = tmp_path / "Audited"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    result = run_cli("audit", str(project), "--json", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"]
    assert payload["counts"] == {"errors": 0, "warnings": 0}


def test_lint_requires_custom_code_trust(tmp_path: Path) -> None:
    project = tmp_path / "Custom"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    (project / "custom" / "probe.py").write_text("VALUE = 1\n", encoding="utf-8")
    blocked = run_cli("lint", str(project), "--sdk", str(tmp_path / "missing-sdk"), cwd=tmp_path)
    assert blocked.returncode == 1
    assert "custom executable code" in blocked.stderr
    assert "custom/probe.py" in blocked.stderr
    trusting = run_cli(
        "lint",
        str(project),
        "--sdk",
        str(tmp_path / "missing-sdk"),
        "--trust-custom-code",
        cwd=tmp_path,
    )
    assert trusting.returncode == 1
    assert "trust" not in trusting.stderr.lower()


def test_schema_export(tmp_path: Path) -> None:
    result = run_cli("schema", "export", "--output", str(tmp_path / "schemas"), cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "schemas" / "project.schema.json").is_file()


def test_serve_exposes_json_rpc_over_stdio(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "packages" / "core" / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    request = '{"jsonrpc":"2.0","id":1,"method":"app.info","params":{}}\n'
    result = subprocess.run(
        [sys.executable, "-m", "owvn_core", "serve"],
        cwd=tmp_path,
        env=env,
        input=request,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert '"version"' in result.stdout
    assert '"methods"' in result.stdout


def test_code_editor_cli_round_trip(tmp_path: Path) -> None:
    project = tmp_path / "Code World"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    files = run_cli("code", "files", str(project), "--json", cwd=tmp_path)
    assert files.returncode == 0, files.stderr
    listing = json.loads(files.stdout)["files"]
    assert any(item["path"] == "custom/README.md" and item["editable"] for item in listing)
    read = run_cli("code", "read", "custom/README.md", str(project), "--json", cwd=tmp_path)
    assert read.returncode == 0, read.stderr
    opened = json.loads(read.stdout)
    assert opened["owner"] == "custom"
    spec = tmp_path / "change.json"
    spec.write_text(
        json.dumps(
            {
                "files": [
                    {
                        "path": "custom/README.md",
                        "text": opened["text"] + "\nCLI note.\n",
                        "baseHash": opened["revision"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    preview = run_cli("code", "changes", "preview", str(spec), str(project), "--json", cwd=tmp_path)
    assert preview.returncode == 0, preview.stderr
    assert json.loads(preview.stdout)["applicable"]
    applied = run_cli("code", "changes", "apply", str(spec), str(project), "--json", cwd=tmp_path)
    assert applied.returncode == 0, applied.stderr
    applied_payload = json.loads(applied.stdout)
    name = applied_payload["changeSet"]
    assert (project / "custom" / "README.md").read_text(encoding="utf-8").endswith("CLI note.\n")
    listed = run_cli("code", "changes", "list", str(project), "--json", cwd=tmp_path)
    assert listed.returncode == 0, listed.stderr
    assert any(item["name"] == name for item in json.loads(listed.stdout)["changeSets"])
    shown = run_cli("code", "changes", "show", name, str(project), "--json", cwd=tmp_path)
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["name"] == name
    undo = run_cli(
        "code",
        "changes",
        "undo",
        name,
        str(project),
        "--file",
        "custom/README.md",
        "--apply",
        "--json",
        cwd=tmp_path,
    )
    assert undo.returncode == 0, undo.stderr
    assert json.loads(undo.stdout)["reverted"]
    assert (
        not (project / "custom" / "README.md").read_text(encoding="utf-8").endswith("CLI note.\n")
    )


def test_scenario_validate_and_compare_cli(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.json"
    scenario.write_text(
        json.dumps(
            {
                "format": "owvn.scenario",
                "formatVersion": 1,
                "name": "CLI probe",
                "steps": [{"type": "sleep", "label": "night"}],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    valid = run_cli("scenario", "validate", str(scenario), "--json", cwd=tmp_path)
    assert valid.returncode == 0, valid.stderr
    payload = json.loads(valid.stdout)
    assert payload["name"] == "CLI probe"
    assert payload["steps"] == 1
    assert Path(payload["path"]) == scenario.resolve()

    listed = run_cli("scenario", "list", str(tmp_path), "--json", cwd=tmp_path)
    assert listed.returncode == 0, listed.stderr
    assert json.loads(listed.stdout)["scenarios"] == []

    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    (scenarios / "probe.json").write_text(scenario.read_text(encoding="utf-8"), encoding="utf-8")
    listed = run_cli("scenario", "list", str(tmp_path), cwd=tmp_path)
    assert listed.returncode == 0, listed.stderr
    assert "CLI probe: 1 steps, valid, -" in listed.stdout
    named = run_cli("scenario", "validate", "probe", str(tmp_path), "--json", cwd=tmp_path)
    assert named.returncode == 0, named.stderr
    assert json.loads(named.stdout)["steps"] == 1
    (scenarios / "traces").mkdir()
    (scenarios / "traces" / "CLI_probe.json").write_text("{", encoding="utf-8")
    listed = run_cli("scenario", "list", str(tmp_path), cwd=tmp_path)
    assert "baseline" in listed.stdout

    scenario.write_text(json.dumps({"format": "owvn.scenario"}), encoding="utf-8")
    broken = run_cli("scenario", "validate", str(scenario), "--json", cwd=tmp_path)
    assert broken.returncode != 0
    assert "formatVersion" in broken.stderr

    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps(
            {
                "format": "owvn.trace",
                "formatVersion": 1,
                "steps": [],
                "failures": [],
                "final": {"day": 3, "money": 12},
            }
        ),
        encoding="utf-8",
    )
    candidate = tmp_path / "candidate.json"
    candidate.write_text(
        json.dumps(
            {
                "format": "owvn.trace",
                "formatVersion": 1,
                "steps": [],
                "failures": [],
                "final": {"day": 3, "money": 7},
            }
        ),
        encoding="utf-8",
    )
    matching = run_cli("scenario", "compare", str(baseline), str(baseline), "--json", cwd=tmp_path)
    assert matching.returncode == 0, matching.stderr
    assert json.loads(matching.stdout)["equal"] is True
    drifted = run_cli("scenario", "compare", str(baseline), str(candidate), "--json", cwd=tmp_path)
    assert drifted.returncode != 0
    differences = json.loads(drifted.stdout)["differences"]
    assert differences == [{"path": "money", "expected": 12, "actual": 7}]


def test_scenario_preview_and_save_cli(tmp_path: Path) -> None:
    project = tmp_path / "harbor"
    made = run_cli("init", str(project), "--name", "Harbor", cwd=tmp_path)
    assert made.returncode == 0, made.stderr
    starter = tmp_path / "starter.json"
    starter.write_text(
        json.dumps(
            {
                "format": "owvn.scenario",
                "formatVersion": 1,
                "name": "Opening night",
                "steps": [{"type": "checkpoint", "label": "start"}],
            }
        ),
        encoding="utf-8",
    )
    created = run_cli(
        "scenario", "save", str(project), "--save-as", "Opening night", "--file", str(starter), cwd=tmp_path
    )
    assert created.returncode == 0, created.stderr
    assert "Created scenarios/Opening_night.json" in created.stdout
    saved_file = project / "scenarios" / "Opening_night.json"
    assert saved_file.is_file()

    preview = run_cli(
        "scenario", "preview", str(project), "Opening night", "--file", str(starter), "--json", cwd=tmp_path
    )
    assert preview.returncode == 0, preview.stderr
    assert json.loads(preview.stdout)["steps"] == 1

    document = json.loads(saved_file.read_text(encoding="utf-8"))
    document["steps"].append({"type": "sleep", "label": "night"})
    edited = tmp_path / "edited.json"
    edited.write_text(json.dumps(document), encoding="utf-8")
    report = run_cli("scenario", "preview", str(project), "Opening night", "--file", str(edited), cwd=tmp_path)
    assert report.returncode == 0, report.stderr
    assert "1 step(s) added or changed" in report.stdout

    saved = run_cli("scenario", "save", str(project), "Opening night", "--file", str(edited), cwd=tmp_path)
    assert saved.returncode == 0, saved.stderr
    assert "Saved scenarios/Opening_night.json: 2 step(s)" in saved.stdout
    assert "backup:" in saved.stdout

    duplicate = run_cli(
        "scenario", "save", str(project), "--save-as", "Opening night", "--file", str(edited), cwd=tmp_path
    )
    assert duplicate.returncode != 0
    assert "already exists" in duplicate.stderr

    broken = tmp_path / "broken.json"
    broken.write_text("{ nope", encoding="utf-8")
    invalid = run_cli("scenario", "preview", str(project), "Opening night", "--file", str(broken), cwd=tmp_path)
    assert invalid.returncode != 0
    assert "Invalid JSON" in invalid.stderr or "Invalid" in invalid.stdout
