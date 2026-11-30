from __future__ import annotations

import os
from pathlib import Path

from .errors import CompileError


def repo_root() -> Path:
    override = os.environ.get("OWVN_ROOT")
    if override:
        path = Path(override).resolve()
        if not (path / "framework").is_dir():
            raise CompileError(f"OWVN_ROOT does not contain framework/: {path}")
        return path
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "framework").is_dir():
            return parent
    raise CompileError(
        "Cannot locate the OWVN framework. Install the package in the repository or set OWVN_ROOT."
    )


def runtime_dir() -> Path:
    return repo_root() / "framework" / "runtime"


def schema_output_dir() -> Path:
    return repo_root() / "packages" / "schema"


def project_file(root: Path) -> Path:
    return root / "project.json"


def metadata_dir(root: Path) -> Path:
    return root / ".owvn"


def content_dir(root: Path) -> Path:
    return root / "content"


def custom_dir(root: Path) -> Path:
    return root / "custom"


def assets_dir(root: Path) -> Path:
    return root / "assets"


def default_output(root: Path) -> Path:
    return root / "build" / "dev"
