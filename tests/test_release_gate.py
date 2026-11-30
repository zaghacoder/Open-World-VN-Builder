"""Release-surface checks for the checked-in sample project."""

from __future__ import annotations

import shutil
from pathlib import Path

from owvn_core.rpc import RpcServer

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "harbor"


def test_sample_is_source_only() -> None:
    files = [path for path in SAMPLE.rglob("*") if path.is_file()]
    assert len(files) == 34
    assert not (SAMPLE / "build").exists()
    assert not (SAMPLE / ".owvn").exists()
    assert (SAMPLE / "project.json").is_file()


def test_sample_opens_without_errors(tmp_path: Path) -> None:
    project = tmp_path / "Harbor"
    shutil.copytree(SAMPLE, project)
    snapshot = RpcServer().handle("project.open", {"path": str(project)})
    assert snapshot["project"]["format"] == "owvn.project"
    assert snapshot["project"]["formatVersion"] == 1
    assert snapshot["summary"]["assets"]["total"] == 14
    assert not any(issue["severity"] == "error" for issue in snapshot["issues"])
