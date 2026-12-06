from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from owvn_core import sdk as sdk_module
from owvn_core.errors import SDKError
from owvn_core.sdk import SDKInfo, detect_sdk, find_sdk, run_lint, run_test


def fake_sdk(root: Path, version: str = "8.5.3.26051504") -> Path:
    (root / "renpy").mkdir(parents=True)
    (root / "renpy" / "vc_version.py").write_text(
        f'version = "{version}"\n', encoding="utf-8"
    )
    (root / "renpy.py").write_text("# fake\n", encoding="utf-8")
    lib = root / "lib" / "py3-windows-x86_64"
    lib.mkdir(parents=True)
    (lib / "python.exe").write_bytes(b"fake")
    return root


def test_detects_exact_version(tmp_path: Path) -> None:
    sdk = detect_sdk(fake_sdk(tmp_path / "sdk"))
    assert sdk.version == "8.5.3.26051504"
    assert sdk.short_version == "8.5.3"
    assert sdk.python.is_file()


def test_rejects_other_versions(tmp_path: Path) -> None:
    with pytest.raises(SDKError):
        detect_sdk(fake_sdk(tmp_path / "sdk", "8.4.1.1"))


def test_find_sdk_uses_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = fake_sdk(tmp_path / "sdk")
    monkeypatch.setenv("RENPY_SDK", str(root))
    assert find_sdk().root == root.resolve()


def test_find_sdk_requires_a_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RENPY_SDK", raising=False)
    with pytest.raises(SDKError):
        find_sdk()


def test_environment_only_enables_sound_when_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("RENPY_DISABLE_SOUND", raising=False)
    monkeypatch.delenv("SDL_AUDIODRIVER", raising=False)
    muted = sdk_module._environment()
    assert muted["RENPY_DISABLE_SOUND"] == "1"
    assert muted["SDL_AUDIODRIVER"] == "dummy"
    audible = sdk_module._environment(enable_sound=True)
    assert "RENPY_DISABLE_SOUND" not in audible
    assert audible["SDL_AUDIODRIVER"] == "dummy"


def test_lint_problems_fail_even_when_renpy_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk = SDKInfo(tmp_path, "8.5.3.26051504", tmp_path / "python.exe", tmp_path / "renpy.py")

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="game/script.rpy:12 The jump is to nonexistent label 'missing'.\n",
            stderr="",
        )

    monkeypatch.setattr(sdk_module, "_run", fake_run)
    result = run_lint(tmp_path / "build", sdk, output_dir=tmp_path / "lint")
    assert not result.ok
    assert result.diagnostics[0].path == "game/script.rpy"
    assert result.diagnostics[0].line == 12


@pytest.mark.skipif(os.name != "nt", reason="process-tree timeout coverage is Windows-specific")
def test_run_timeout_kills_child_process_tree(tmp_path: Path) -> None:
    script = tmp_path / "renpy.py"
    script.write_text(
        "import subprocess\n"
        "import sys\n"
        "import time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])\n"
        "time.sleep(10)\n",
        encoding="utf-8",
    )
    sdk = SDKInfo(tmp_path, "8.5.3.26051504", Path(sys.executable), script)
    started = time.monotonic()
    with pytest.raises(SDKError, match="timed out"):
        sdk_module._run(sdk, [], timeout=1)
    assert time.monotonic() - started < 8


@pytest.mark.skipif(os.name != "nt", reason="inherited-handle coverage is Windows-specific")
def test_run_does_not_wait_for_inherited_output_handles(tmp_path: Path) -> None:
    release = tmp_path / "release.txt"
    script = tmp_path / "renpy.py"
    script.write_text(
        "import pathlib\n"
        "import subprocess\n"
        "import sys\n"
        "release = sys.argv[1]\n"
        "child = (\n"
        "    \"import pathlib, sys, time\\n\"\n"
        "    \"path = pathlib.Path(sys.argv[1])\\n\"\n"
        "    \"while not path.exists():\\n\"\n"
        "    \"    time.sleep(0.02)\\n\"\n"
        ")\n"
        "subprocess.Popen([sys.executable, \"-c\", child, release])\n"
        "print(\"parent done\", flush=True)\n",
        encoding="utf-8",
    )
    sdk = SDKInfo(tmp_path, "8.5.3.26051504", Path(sys.executable), script)
    started = time.monotonic()
    try:
        result = sdk_module._run(sdk, [str(release)], timeout=5)
    finally:
        release.write_text("release", encoding="utf-8")
    assert time.monotonic() - started < 3
    assert result.returncode == 0
    assert "parent done" in result.stdout


def test_test_timeout_becomes_a_structured_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdk = SDKInfo(tmp_path, "8.5.3.26051504", tmp_path / "python.exe", tmp_path / "renpy.py")

    def timeout(*args, **kwargs):
        raise SDKError(
            "Ren'Py command timed out after 10s\n"
            '  File "game/testcases.rpy", line 19, in test_arrival\n'
            "Exception: Expected line tests.arrival.opening\n"
        )

    monkeypatch.setattr(sdk_module, "_run", timeout)
    result = run_test(tmp_path / "build", sdk, "owvn_story", timeout=10)
    assert not result.ok
    assert result.diagnostics[0].path == "game/testcases.rpy"
    assert result.diagnostics[0].line == 19
    assert "Expected line" in result.diagnostics[0].message
