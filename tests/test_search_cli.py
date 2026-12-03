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


def test_search_cli_json_and_human_output(tmp_path: Path) -> None:
    project = tmp_path / "Demo"
    assert run_cli("init", str(project), "--name", "Harbor Demo", cwd=tmp_path).returncode == 0
    result = run_cli("search", "Harbor", str(project), "--json", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["matchCount"] > 0
    assert payload["documentCount"] > 0
    assert payload["options"]["kinds"]
    human = run_cli("search", "Harbor", str(project), "--kind", "locations", cwd=tmp_path)
    assert human.returncode == 0, human.stderr
    assert "match(es)" in human.stdout
    assert "Location:" in human.stdout


def test_refactor_cli_preview_then_apply_with_backup(tmp_path: Path) -> None:
    project = tmp_path / "Demo"
    assert run_cli("init", str(project), "--name", "Harbor Demo", cwd=tmp_path).returncode == 0
    preview = run_cli("refactor", "Harbor", "Cove", str(project), "--json", cwd=tmp_path)
    assert preview.returncode == 0, preview.stderr
    payload = json.loads(preview.stdout)
    assert payload["applicable"] is True
    assert "Preview only" in run_cli(
        "refactor", "Harbor", "Cove", str(project), cwd=tmp_path
    ).stdout
    applied = run_cli(
        "refactor", "Harbor", "Cove", str(project), "--apply", "--json", cwd=tmp_path
    )
    assert applied.returncode == 0, applied.stderr
    result = json.loads(applied.stdout)
    assert result["backupName"]
    assert (project / "project.json").is_file()
    project_data = json.loads((project / "project.json").read_text(encoding="utf-8"))
    assert project_data["name"] == "Cove Demo"
    assert (project / ".owvn" / "backups" / result["backupName"]).is_dir()
    assert (project / "content" / "scenes" / "harbor_night.json").is_file()


def test_cli_search_and_refactor_reject_invalid_input(tmp_path: Path) -> None:
    project = tmp_path / "Demo"
    assert run_cli("init", str(project), cwd=tmp_path).returncode == 0
    assert run_cli("search", "  ", str(project), cwd=tmp_path).returncode == 1
    invalid = run_cli("search", "(", str(project), "--regex", cwd=tmp_path)
    assert invalid.returncode == 1
    assert "Invalid regular expression" in invalid.stderr
    bad_kind = run_cli("search", "x", str(project), "--kind", "nope", cwd=tmp_path)
    assert bad_kind.returncode == 2
