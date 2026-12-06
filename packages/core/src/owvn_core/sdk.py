from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import Diagnostic, SDKError


SUPPORTED_RENPY = "8.5.3"


@dataclass(frozen=True, slots=True)
class SDKInfo:
    root: Path
    version: str
    python: Path
    renpy_py: Path

    @property
    def short_version(self) -> str:
        return ".".join(self.version.split(".")[:3])

    def summary(self) -> dict[str, str]:
        return {
            "root": str(self.root),
            "version": self.version,
            "shortVersion": self.short_version,
            "python": str(self.python),
            "renpyPy": str(self.renpy_py),
        }


@dataclass(frozen=True, slots=True)
class ProcessResult:
    ok: bool
    returncode: int | None
    stdout: str
    stderr: str
    report_path: Path | None = None
    report: str = ""
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "returncode": self.returncode,
            "report": str(self.report_path) if self.report_path else None,
            "stdout": self.stdout[-12000:],
            "stderr": self.stderr[-12000:],
            "diagnostics": [item.payload() for item in self.diagnostics],
        }


def _read_version(root: Path) -> str:
    version_file = root / "renpy" / "vc_version.py"
    if not version_file.is_file():
        raise SDKError(f"Not a Ren'Py SDK (missing renpy/vc_version.py): {root}")
    text = version_file.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^version\s*=\s*['\"]([^'\"]+)['\"]", text, re.MULTILINE)
    if not match:
        raise SDKError(f"Cannot read Ren'Py version from {version_file}")
    return match.group(1)


def _find_python(root: Path) -> Path:
    candidates: list[Path] = []
    if os.name == "nt":
        candidates.extend(root.glob("lib/py3-windows-*/python.exe"))
        candidates.extend(root.glob("lib/py3-*/python.exe"))
    else:
        candidates.extend(root.glob("lib/py3-*/python"))
        candidates.extend(root.glob("lib/py3-*/bin/python*"))
    for candidate in sorted(candidates, reverse=True):
        if candidate.is_file():
            return candidate.resolve()
    raise SDKError(
        f"Cannot find the SDK's bundled Python under {root / 'lib'}. A complete Ren'Py {SUPPORTED_RENPY} SDK is required."
    )


def detect_sdk(root: Path | str) -> SDKInfo:
    path = Path(root).expanduser().resolve()
    if not path.is_dir():
        raise SDKError(f"Ren'Py SDK directory does not exist: {path}")
    renpy_py = path / "renpy.py"
    if not renpy_py.is_file():
        raise SDKError(f"Not a Ren'Py SDK (missing renpy.py): {path}")
    version = _read_version(path)
    short = ".".join(version.split(".")[:3])
    if short != SUPPORTED_RENPY:
        raise SDKError(
            f"Ren'Py {version} is installed, but this build targets exactly {SUPPORTED_RENPY}. "
            "Use the external 8.5.3 SDK."
        )
    return SDKInfo(path, version, _find_python(path), renpy_py)


def find_sdk(explicit: str | Path | None = None) -> SDKInfo:
    value = explicit or os.environ.get("RENPY_SDK")
    if not value:
        raise SDKError(
            "No Ren'Py SDK selected. Pass --sdk or set RENPY_SDK to a Ren'Py 8.5.3 SDK directory."
        )
    return detect_sdk(value)


def _environment(*, enable_sound: bool = False) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.setdefault("SDL_AUDIODRIVER", "dummy")
    if enable_sound:
        env.pop("RENPY_DISABLE_SOUND", None)
    else:
        env.setdefault("RENPY_DISABLE_SOUND", "1")
    return env


def _terminate_tree(process: subprocess.Popen[str]) -> None:
    """Stop the command and any child it started, without waiting on open pipes."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        process.kill()
    except OSError:
        pass


def _partial(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def _run(
    sdk: SDKInfo,
    arguments: list[str],
    *,
    timeout: float,
    cwd: Path | None = None,
    enable_sound: bool = False,
) -> subprocess.CompletedProcess[str]:
    command = [str(sdk.python), str(sdk.renpy_py), *arguments]
    # Capture through temporary files instead of pipes. Some Ren'Py launches
    # leave a child process holding the inherited stdout/stderr handles after
    # the main process exits; communicate() then waits for EOF even though the
    # command is finished. Waiting on the process handle avoids that deadlock.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                command,
                cwd=str(cwd or sdk.root),
                env=_environment(enable_sound=enable_sound),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
            )
        except OSError as exc:
            raise SDKError(f"Could not start Ren'Py: {exc}") from exc
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _terminate_tree(process)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            out.seek(0)
            err.seek(0)
            detail = "\n".join(
                part for part in (_partial(out.read()), _partial(err.read())) if part
            )
            message = f"Ren'Py command timed out after {timeout:g}s: {' '.join(arguments)}"
            if detail.strip():
                message += f"\n{detail[-8000:]}"
            raise SDKError(message) from exc
        out.seek(0)
        err.seek(0)
        stdout = _partial(out.read())
        stderr = _partial(err.read())
    return subprocess.CompletedProcess(
        command,
        process.returncode if process.returncode is not None else -1,
        stdout,
        stderr,
    )


_LINT_DIRECT = re.compile(r"^(.+?\.rpy):(\d+)\s+(.+)$")
_LINT_FILE = re.compile(r"^(.+?\.rpy):\s*$")
_LINT_BULLET = re.compile(r"^\s*\* line\s+(\d+)\s+(.+)$")
_TEST_FILE = re.compile(r'^\s*File "([^"]+)", line (\d+)')


def _display_path(value: str, project_root: Path) -> str:
    text = value.strip().replace("\\", "/")
    root = project_root.resolve().as_posix().rstrip("/")
    if text.lower().startswith(root.lower() + "/"):
        return text[len(root) + 1 :]
    return text


def _first_meaningful(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("Ren'Py ") or stripped.startswith("Statistics:"):
            continue
        if stripped.startswith("The game contains") or stripped.startswith("Lint is not"):
            continue
        if stripped.lower().startswith(("status:", "testcase failed", "while running testcase")):
            continue
        return stripped[:500]
    return "Ren'Py reported a failure without details."


def parse_lint_diagnostics(text: str, project_root: Path) -> list[Diagnostic]:
    """Turn Ren'Py lint output into file/line diagnostics.

    Lint emits direct ``path:line message`` records and grouped
    ``path:`` / ``* line N message`` listings. Both forms are accepted.
    """

    found: list[Diagnostic] = []
    current: str | None = None
    seen: set[tuple[str, int | None, str]] = set()

    def add(path: str, line: int | None, message: str) -> None:
        key = (path, line, message)
        if key in seen:
            return
        seen.add(key)
        found.append(
            Diagnostic(
                "error",
                "renpy.lint",
                message.strip(),
                _display_path(path, project_root),
                line,
                "lint",
            )
        )

    for raw in text.splitlines():
        direct = _LINT_DIRECT.match(raw.strip())
        if direct:
            current = direct.group(1)
            add(current, int(direct.group(2)), direct.group(3))
            continue
        header = _LINT_FILE.match(raw.strip())
        if header:
            current = header.group(1)
            continue
        bullet = _LINT_BULLET.match(raw)
        if bullet and current:
            add(current, int(bullet.group(1)), bullet.group(2))
    return found


def parse_test_diagnostics(text: str, project_root: Path) -> list[Diagnostic]:
    """Extract the failing source frame and exception from a Ren'Py test run."""

    path: str | None = None
    line: int | None = None
    message: str | None = None
    for raw in text.splitlines():
        frame = _TEST_FILE.match(raw)
        if frame:
            path, line = frame.group(1), int(frame.group(2))
            continue
        failure = raw.strip()
        if ":" in failure:
            name, detail = failure.split(":", 1)
            leaf = name.rsplit(".", 1)[-1]
            if leaf.endswith(("Error", "Exception", "Failure")) and detail.strip():
                message = f"{name}: {detail.strip()}"
    if message is None:
        lowered = text.lower()
        if "status: failed" in lowered or ("testcase" in lowered and "failed" in lowered):
            message = _first_meaningful(text)
    if message is None:
        return []
    return [
        Diagnostic(
            "error",
            "renpy.test",
            message,
            _display_path(path, project_root) if path else "",
            line,
            "test",
        )
    ]


def _failure_diagnostic(source: str, text: str) -> Diagnostic:
    return Diagnostic("error", f"renpy.{source}", _first_meaningful(text), source=source)


def run_lint(
    project_root: Path | str,
    sdk: SDKInfo,
    *,
    output_dir: Path | str | None = None,
    timeout: float = 180.0,
) -> ProcessResult:
    project = Path(project_root).resolve()
    directory = Path(output_dir).resolve() if output_dir else project / ".owvn" / "lint"
    directory.mkdir(parents=True, exist_ok=True)
    report_path = directory / "lint-report.txt"
    try:
        result = _run(sdk, [str(project), "lint", str(report_path)], timeout=timeout)
    except SDKError as exc:
        combined = str(exc)
        diagnostics = parse_lint_diagnostics(combined, project)
        if not diagnostics:
            diagnostics = [_failure_diagnostic("lint", combined)]
        return ProcessResult(False, None, "", combined, report_path, "", diagnostics)
    report = report_path.read_text(encoding="utf-8-sig", errors="replace") if report_path.is_file() else ""
    combined = "\n".join([result.stdout, result.stderr, report])
    diagnostics = parse_lint_diagnostics(combined, project)
    # Ren'Py 8.5.3 exits 0 even when lint reports problems, so the parsed
    # report is the authority. A crashed run still fails through returncode.
    ok = result.returncode == 0 and not diagnostics
    if not ok and not diagnostics:
        diagnostics = [_failure_diagnostic("lint", combined)]
    return ProcessResult(
        ok,
        result.returncode,
        result.stdout,
        result.stderr,
        report_path,
        report,
        diagnostics,
    )


def run_test(
    project_root: Path | str,
    sdk: SDKInfo,
    suite: str = "owvn_foundation",
    *,
    timeout: float = 120.0,
    enable_sound: bool = False,
) -> ProcessResult:
    project = Path(project_root).resolve()
    try:
        result = _run(
            sdk,
            [str(project), "test", suite, "--hide-header", "--hide-execution", "all"],
            timeout=timeout,
            enable_sound=enable_sound,
        )
    except SDKError as exc:
        combined = str(exc)
        diagnostics = parse_test_diagnostics(combined, project)
        if not diagnostics:
            diagnostics = [_failure_diagnostic("test", combined)]
        return ProcessResult(False, None, "", combined, diagnostics=diagnostics)
    combined = "\n".join([result.stdout, result.stderr])
    ok = result.returncode == 0 and "status: passed" in combined.lower()
    diagnostics = parse_test_diagnostics(combined, project)
    if not ok and not diagnostics:
        diagnostics = [_failure_diagnostic("test", combined)]
    return ProcessResult(
        ok,
        result.returncode,
        result.stdout,
        result.stderr,
        diagnostics=diagnostics,
    )


def launch_game(project_root: Path | str, sdk: SDKInfo) -> subprocess.Popen[bytes]:
    project = Path(project_root).resolve()
    command = [str(sdk.python), str(sdk.renpy_py), str(project)]
    try:
        return subprocess.Popen(
            command,
            cwd=str(sdk.root),
            env=_environment(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise SDKError(f"Could not launch Ren'Py: {exc}") from exc


def platform_summary() -> dict[str, str]:
    return {"platform": sys.platform, "python": sys.version.split()[0]}
