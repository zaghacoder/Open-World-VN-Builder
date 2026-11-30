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
    assert payload["schemaVersions"] == {"project": 1, "record": 1}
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
    blocked = run_cli(
        "lint", str(project), "--sdk", str(tmp_path / "missing-sdk"), cwd=tmp_path
    )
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
