"""Environment and project checks for reproducible setup."""

from __future__ import annotations

import importlib.metadata
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .errors import OWVNError, ValidationFailure
from .sdk import detect_sdk
from .store import ProjectStore

MINIMUM_PYTHON = (3, 12)
MINIMUM_NODE = (22, 12)


def repo_root(start: Path | None = None) -> Path | None:
    """Find the repository by its build metadata, if the caller is inside it."""

    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file() and (
            candidate / "packages" / "core" / "src" / "owvn_core"
        ).is_dir():
            return candidate
    return None


def _check(checks: list[dict[str, str]], check_id: str, label: str, status: str, detail: str) -> None:
    checks.append({"id": check_id, "label": label, "status": status, "detail": detail})


def _command_version(command: str, arguments: list[str]) -> str | None:
    executable = shutil.which(command)
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return (result.stdout or result.stderr).strip().splitlines()[0] if (result.stdout or result.stderr).strip() else ""


def _parse_lock(path: Path) -> dict[str, str]:
    expected: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or "==" not in line:
            continue
        name, version = line.split("==", 1)
        expected[name.strip().lower()] = version.strip()
    return expected


def _node_at_least(version: str, minimum: tuple[int, int]) -> bool:
    try:
        parts = version.lstrip("v").split(".")
        return (int(parts[0]), int(parts[1])) >= minimum
    except (AttributeError, IndexError, ValueError):
        return False


def run_doctor(
    *,
    root: Path | None = None,
    sdk: str | None = None,
    project: str | None = None,
) -> dict[str, Any]:
    """Run read-only environment checks and return a stable JSON payload."""

    checks: list[dict[str, str]] = []
    resolved_root = repo_root(root)

    python_ok = sys.version_info >= MINIMUM_PYTHON
    _check(
        checks,
        "python",
        "Python",
        "pass" if python_ok else "fail",
        f"{sys.version.split()[0]} at {sys.executable}",
    )

    try:
        pydantic_version = importlib.metadata.version("pydantic")
        pydantic_ok = int(pydantic_version.split(".", 1)[0]) >= 2
        _check(
            checks,
            "pydantic",
            "Pydantic",
            "pass" if pydantic_ok else "fail",
            pydantic_version,
        )
    except importlib.metadata.PackageNotFoundError:
        _check(checks, "pydantic", "Pydantic", "fail", "not installed")

    node_version = _command_version("node", ["--version"])
    if node_version is None:
        _check(checks, "node", "Node.js", "warn", "not found; Studio cannot run")
    else:
        _check(
            checks,
            "node",
            "Node.js",
            "pass" if _node_at_least(node_version, MINIMUM_NODE) else "fail",
            f"{node_version} (minimum {MINIMUM_NODE[0]}.{MINIMUM_NODE[1]})",
        )
    npm_version = _command_version("npm", ["--version"])
    _check(
        checks,
        "npm",
        "npm",
        "pass" if npm_version else "warn",
        npm_version or "not found; Studio install cannot run",
    )

    if resolved_root is None:
        _check(checks, "repo", "Repository", "warn", "not running inside the source checkout")
    else:
        _check(checks, "repo", "Repository", "pass", str(resolved_root))
        lock_path = resolved_root / "requirements.lock"
        if not lock_path.is_file():
            _check(checks, "lock", "Python lockfile", "fail", f"missing {lock_path}")
        else:
            expected = _parse_lock(lock_path)
            mismatches: list[str] = []
            missing: list[str] = []
            for name, version in expected.items():
                try:
                    actual = importlib.metadata.version(name)
                except importlib.metadata.PackageNotFoundError:
                    missing.append(name)
                    continue
                if actual != version:
                    mismatches.append(f"{name} {actual} != {version}")
            if missing or mismatches:
                details = []
                if missing:
                    details.append("missing " + ", ".join(sorted(missing)))
                if mismatches:
                    details.append("mismatch " + ", ".join(mismatches))
                _check(checks, "lock", "Python lockfile", "fail", "; ".join(details))
            else:
                _check(
                    checks,
                    "lock",
                    "Python lockfile",
                    "pass",
                    f"{len(expected)} packages pinned",
                )
        node_lock = resolved_root / "apps" / "studio" / "package-lock.json"
        _check(
            checks,
            "node-lock",
            "Node lockfile",
            "pass" if node_lock.is_file() else "fail",
            str(node_lock) if node_lock.is_file() else f"missing {node_lock}",
        )

    sdk_path = sdk or os.environ.get("RENPY_SDK")
    if not sdk_path:
        _check(
            checks,
            "sdk",
            "Ren'Py SDK",
            "warn",
            "not configured; lint, tests, and launch are unavailable (set RENPY_SDK)",
        )
    else:
        try:
            info = detect_sdk(sdk_path)
            _check(checks, "sdk", "Ren'Py SDK", "pass", f"{info.version} at {info.root}")
        except OWVNError as exc:
            _check(checks, "sdk", "Ren'Py SDK", "fail", str(exc))

    if project:
        try:
            store = ProjectStore.open(project)
            summary = store.summary()
            _check(
                checks,
                "project",
                "Project",
                "pass",
                f"{summary['name']} ({summary['id']}) at {store.root}",
            )
            audit = store.audit()
            warning_count = audit["counts"]["warnings"]
            _check(
                checks,
                "audit",
                "Project audit",
                "pass" if warning_count == 0 else "warn",
                f"{warning_count} warning(s); {audit['backups']['count']} backup(s), {audit['backups']['bytes']} bytes",
            )
        except ValidationFailure as exc:
            details = "; ".join(issue.format() for issue in exc.issues) or str(exc)
            _check(checks, "project", "Project", "fail", details)
        except OWVNError as exc:
            _check(checks, "project", "Project", "fail", str(exc))

    counts = {
        "pass": sum(item["status"] == "pass" for item in checks),
        "warn": sum(item["status"] == "warn" for item in checks),
        "fail": sum(item["status"] == "fail" for item in checks),
    }
    return {"ok": counts["fail"] == 0, "checks": checks, "counts": counts}
