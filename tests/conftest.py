from __future__ import annotations

from pathlib import Path

import pytest

from owvn_core.store import ProjectStore


@pytest.fixture()
def project_root(tmp_path: Path) -> Path:
    return tmp_path / "project"


@pytest.fixture()
def store(project_root: Path) -> ProjectStore:
    return ProjectStore.create(project_root, name="Test Harbor")
