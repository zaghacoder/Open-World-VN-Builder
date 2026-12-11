from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from owvn_core.compiler import compile_project
from owvn_core.scenario import load_scenario, run_scenario
from owvn_core.sdk import find_sdk
from owvn_core.store import ProjectStore


EXPERIMENT = Path(__file__).resolve().parents[1] / "experiments" / "game-of-life-parity"
SCENARIO = EXPERIMENT / "scenarios" / "parity-loop.json"
Sdk = os.environ.get("RENPY_SDK")


def _copy(tmp_path: Path) -> Path:
    project = tmp_path / "parity"
    shutil.copytree(EXPERIMENT, project, ignore=shutil.ignore_patterns("build"))
    return project


def test_parity_project_uses_only_native_content(tmp_path: Path) -> None:
    project = _copy(tmp_path)
    store = ProjectStore.open(project)
    bundle = store.bundle
    assert not (project / "custom").exists()
    assert len(bundle.variables) == 11
    assert len(bundle.actions) == 8
    assert len(bundle.locations) == 5
    assert len(bundle.items) == 3
    assert len(bundle.quests) == 1
    assert len(bundle.clues) == 1
    assert len(bundle.relationships) == 1
    assert len(bundle.characters) == 2
    assert len(bundle.dialogues) == 4
    assert len(bundle.events) == 1
    assert len(bundle.encounters) == 1
    assert len(bundle.endings) == 1
    assert len(bundle.scenes) == 1
    settings = store.project.settings
    assert settings.starting_money == 100
    assert settings.clock.start_weekday == "monday"
    assert settings.clock.start_minute == 480
    variables = {item.id: item for item in bundle.variables}
    assert {key: value.initial for key, value in variables.items()} == {
        "health": 100,
        "energy": 100,
        "strength": 3,
        "dexterity": 3,
        "intelligence": 3,
        "perception": 3,
        "submissiveness": 10,
        "dominance": 10,
        "psypower": 0,
        "crimson_dust": 0,
        "campus_pass": False,
    }
    steps = load_scenario(project / "scenarios" / "parity-loop.json").steps
    assert len(steps) == 49
    assert steps[0].label == "health baseline"
    assert steps[0].data == {
        "path": "variables.health",
        "comparison": "equals",
        "expected": 100,
    }


def test_parity_project_generates_a_starting_bag_of_one_laptop(tmp_path: Path) -> None:
    project = _copy(tmp_path)
    store = ProjectStore.open(project)
    cases = (compile_project(store).output / "game" / "testcases.rpy").read_text(encoding="utf-8")
    assert 'owvn_state["inventory"].get("laptop", 0) == 1' in cases


@pytest.mark.integration
@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_parity_scenario_reproduces_the_loop_on_real_renpy(tmp_path: Path) -> None:
    project = _copy(tmp_path)
    store = ProjectStore.open(project)
    sdk = find_sdk()
    scenario = load_scenario(SCENARIO)
    first = run_scenario(store, sdk, scenario, timeout=300)
    assert first.lint.ok, first.lint.report + first.lint.stdout + first.lint.stderr
    assert first.ok, first.errors or first.test.stdout + first.test.stderr
    trace = first.trace
    assert trace is not None
    assert trace["failures"] == []
    assert trace["stepCount"] == 19
    assert trace["assertionCount"] == 28
    final = trace["final"]
    assert final["day"] == 2
    assert final["weekday"] == "tuesday"
    assert final["minute"] == 890
    assert final["money"] == 145
    assert final["inventory"] == {"laptop": 1, "locket": 1}
    assert final["quests"]["the_ledger"] == {"stage": "handed", "state": "complete"}
    assert final["relationships"]["rhea"]["trust"] == 1
    assert final["clues"]["old_ledger"]["day"] == 1
    assert final["variables"]["intelligence"] == 5
    assert final["variables"]["perception"] == 4
    assert final["variables"]["energy"] == 95
    second = run_scenario(
        store, sdk, scenario, trace_path=tmp_path / "second-trace.json", timeout=300
    )
    assert second.ok, second.errors
    assert second.trace == trace
