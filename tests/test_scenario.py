from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from owvn_core.compiler import generated_suites
from owvn_core.errors import ProjectError
from owvn_core.scenario import (
    FORMAT,
    FORMAT_VERSION,
    compare_traces,
    generate_suite,
    load_scenario,
    load_trace,
    run_scenario,
)
from owvn_core.sdk import find_sdk
from owvn_core.store import ProjectStore


Sdk = os.environ.get("RENPY_SDK")
SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "harbor"
SCENARIO = SAMPLE / "scenarios" / "fourteen-days.json"


def _scenario(**overrides: object) -> dict:
    payload = {
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "name": "Trace probe",
        "steps": [
            {"type": "action", "id": "walk_the_pier", "label": "walk"},
            {"type": "sleep", "label": "night"},
        ],
    }
    payload.update(overrides)
    return payload


def _write(tmp_path: Path, payload: dict, name: str = "scenario.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def test_harbor_scenario_loads() -> None:
    scenario = load_scenario(SCENARIO)
    assert scenario.name == "Harbor fourteen-day loop"
    kinds = [step.kind for step in scenario.steps]
    assert kinds.count("sleep") == 13
    assert kinds.count("action") == 5
    assert kinds.count("assert") == 28
    assert kinds.count("checkpoint") == 4
    assert scenario.steps[-1].kind == "checkpoint"


def test_generated_suite_is_deterministic_and_uses_python_literals() -> None:
    scenario = load_scenario(SCENARIO)
    first = generate_suite(scenario)
    assert first == generate_suite(load_scenario(SCENARIO))
    assert "testsuite owvn_scenario:" in first
    assert "owvn_test_action('walk_the_pier')" in first
    assert " 'equals', True," in first
    assert " 'equals', False," in first
    assert "true," not in first.replace("NotAvailable", "")
    assert first.rstrip().endswith("exit")


@pytest.mark.parametrize(
    "payload,message",
    [
        ({"format": "owvn.other"}, "format must be"),
        ({"formatVersion": 99}, "formatVersion must be"),
        ({"steps": []}, "steps must be a non-empty list"),
        ({"unknown": True}, r"unknown field\(s\)"),
        ({"steps": [{"type": "teleport"}]}, "not supported"),
        ({"steps": [{"type": "action", "id": "Bad Id"}]}, "not a valid action id"),
        ({"steps": [{"type": "advance", "minutes": 0}]}, "positive integer"),
        ({"steps": [{"type": "assert", "path": "day"}]}, "exactly one of"),
        (
            {"steps": [{"type": "assert", "path": "day", "equals": 1, "contains": "x"}]},
            "exactly one of",
        ),
        ({"steps": [{"type": "assert", "path": "not a path", "equals": 1}]}, "dotted trace path"),
        ({"steps": [{"type": "travel", "destination": "a", "location": "b"}]}, "not both"),
        (
            {"steps": [{"type": "sleep", "label": "night"}, {"type": "sleep", "label": "night"}]},
            "duplicate label",
        ),
        ({"steps": [{"type": "sleep", "loop": True}]}, r"unknown field\(s\)"),
    ],
)
def test_invalid_scenarios_are_rejected(tmp_path: Path, payload: dict, message: str) -> None:
    path = _write(tmp_path, _scenario(**payload))
    with pytest.raises(ProjectError, match=message):
        load_scenario(path)


def test_broken_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ProjectError, match="invalid JSON"):
        load_scenario(path)
    with pytest.raises(ProjectError, match="does not exist"):
        load_scenario(tmp_path / "missing.json")


def test_compare_traces_reports_field_level_differences() -> None:
    expected = {"final": {"day": 3, "money": 10, "clues": {"ledger": {"day": 1}}}}
    matching = {"final": {"day": 3, "money": 10, "clues": {"ledger": {"day": 1}}}}
    assert compare_traces(expected, matching) == {"equal": True, "differences": []}
    drifted = {"final": {"day": 4, "money": 10, "clues": {"ledger": {"day": 2}}}}
    result = compare_traces(expected, drifted)
    assert result["equal"] is False
    assert [item["path"] for item in result["differences"]] == ["clues.ledger.day", "day"]
    assert result["differences"][1] == {"path": "day", "expected": 3, "actual": 4}


def test_compare_traces_accepts_raw_state_documents() -> None:
    assert compare_traces({"day": 1}, {"final": {"day": 1}})["equal"] is True


def test_load_trace_requires_the_trace_format(tmp_path: Path) -> None:
    path = tmp_path / "trace.json"
    path.write_text(
        json.dumps({"format": "owvn.trace", "formatVersion": 1, "final": {}}), encoding="utf-8"
    )
    assert load_trace(path)["final"] == {}
    path.write_text(json.dumps({"day": 1}), encoding="utf-8")
    with pytest.raises(ProjectError, match="Trace format must be"):
        load_trace(path)
    path.write_text(json.dumps({"format": "owvn.trace", "formatVersion": 2, "final": {}}), "utf-8")
    with pytest.raises(ProjectError, match="formatVersion"):
        load_trace(path)


@pytest.mark.integration
@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_harbor_scenario_runs_reproducibly_on_real_renpy(tmp_path: Path) -> None:
    project = tmp_path / "harbor"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("build", ".git"))
    store = ProjectStore.open(project)
    sdk = find_sdk()
    scenario = load_scenario(SCENARIO)
    first = run_scenario(store, sdk, scenario, timeout=300)
    assert first.lint.ok, first.lint.report + first.lint.stdout + first.lint.stderr
    assert first.ok, first.errors or first.test.stdout + first.test.stderr
    assert first.trace is not None
    assert first.trace["failures"] == []
    assert first.trace["final"]["day"] == 14
    assert len(first.trace["steps"]) == 20
    assert len(first.trace["checkpoints"]) == 5
    assert first.trace_path == first.build.output / "scenario-trace" / "result.json"
    assert "owvn_scenario" not in generated_suites(first.build.output)
    second = run_scenario(
        store, sdk, scenario, trace_path=tmp_path / "second-trace.json", timeout=300
    )
    assert second.ok, second.errors
    assert first.trace == second.trace
    assert compare_traces(first.trace, second.trace) == {"equal": True, "differences": []}


@pytest.mark.integration
@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_scenario_failures_are_reported(tmp_path: Path) -> None:
    project = tmp_path / "harbor"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("build", ".git"))
    store = ProjectStore.open(project)
    sdk = find_sdk()
    payload = _scenario(
        steps=[
            {"type": "assert", "label": "wrong money", "path": "money", "equals": 999},
            # Harbor starts at 08:00, so ten minutes never reaches the next day, and
            # the step's declared expectation is deliberately wrong.
            {"type": "advance", "label": "short wait", "minutes": 10, "expect": False},
        ]
    )
    scenario = load_scenario(_write(tmp_path, payload))
    run = run_scenario(store, sdk, scenario, timeout=300)
    assert run.lint.ok, run.lint.report
    assert not run.ok
    assert run.trace is not None
    failures = run.trace["failures"]
    assert len(failures) == 2
    assert any("money" in item["message"] for item in failures)
    assert any("step outcome" in item["message"] for item in failures)
    assert [item["label"] for item in run.trace["steps"]] == ["short wait"]
    assert run.trace["steps"][0]["ok"] is True


@pytest.mark.integration
@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_mutated_project_produces_a_focused_trace_diff(tmp_path: Path) -> None:
    project = tmp_path / "harbor"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("build", ".git"))
    scenario = load_scenario(SCENARIO)
    sdk = find_sdk()
    baseline = run_scenario(ProjectStore.open(project), sdk, scenario, timeout=300)
    assert baseline.ok, baseline.errors

    action_path = project / "content" / "actions" / "share_a_meal.json"
    action = json.loads(action_path.read_text(encoding="utf-8"))
    action["effects"][0]["value"] = 2
    action_path.write_text(json.dumps(action, indent=2), encoding="utf-8")
    mutated = run_scenario(ProjectStore.open(project), sdk, scenario, timeout=300)
    assert mutated.trace is not None
    assert not mutated.ok
    assert any("mara.trust" in item["message"] for item in mutated.trace["failures"])
    comparison = compare_traces(baseline.trace, mutated.trace)
    assert comparison["equal"] is False
    assert comparison["differences"] == [
        {"path": "relationships.mara.trust", "expected": 3, "actual": 4}
    ]
