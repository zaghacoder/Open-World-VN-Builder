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
    STEP_FIELDS,
    STEP_FORM,
    compare_traces,
    diff_details,
    diff_steps,
    difference_summary,
    generate_suite,
    list_scenarios,
    load_scenario,
    load_trace,
    preview_scenario,
    resolve_scenario_path,
    resolve_trace_path,
    run_scenario,
    save_scenario,
    scenario_revision,
    serialize_ordered,
    starter_document,
    trace_outcome,
    trace_path,
)
from owvn_core.rpc import RpcServer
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

TRACE = {
    "format": "owvn.trace",
    "formatVersion": 1,
    "steps": [{"index": 1, "label": "walk", "kind": "action", "ok": True, "expected": True}],
    "stepCount": 1,
    "assertionCount": 0,
    "checkpointCount": 0,
    "assertions": [],
    "checkpoints": [],
    "failures": [],
    "final": {"day": 1, "money": 12, "relationships": {"mara": {"trust": 1}}},
}


def _write_trace(path: Path, **overrides: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**TRACE, **overrides}), encoding="utf-8")
    return path


def test_scenario_directory_lists_valid_invalid_and_baselines(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    shutil.copy(SCENARIO, folder / "fourteen-days.json")
    (folder / "broken.json").write_text("{not json", encoding="utf-8")
    (folder / "notes.txt").write_text("ignored", encoding="utf-8")
    entries = {item["path"]: item for item in list_scenarios(tmp_path)}
    assert list(entries) == ["scenarios/broken.json", "scenarios/fourteen-days.json"]
    good = entries["scenarios/fourteen-days.json"]
    assert good["valid"] is True
    assert good["name"] == load_scenario(folder / "fourteen-days.json").name
    assert good["steps"] == 52
    assert good["baseline"] is None
    assert entries["scenarios/broken.json"]["valid"] is False
    assert "invalid JSON" in entries["scenarios/broken.json"]["error"]

    _write_trace(trace_path(tmp_path, good["name"]))
    listed = {item["path"]: item for item in list_scenarios(tmp_path)}
    assert listed["scenarios/fourteen-days.json"]["baseline"].startswith("scenarios/traces/")
    assert list_scenarios(tmp_path / "missing") == []


def test_scenario_and_trace_references_resolve_safely(tmp_path: Path) -> None:
    folder = tmp_path / "scenarios"
    folder.mkdir()
    shutil.copy(SCENARIO, folder / "fourteen-days.json")
    assert resolve_scenario_path(tmp_path, "fourteen-days") == (folder / "fourteen-days.json").resolve()
    assert resolve_scenario_path(tmp_path, "scenarios/fourteen-days") == (
        folder / "fourteen-days.json"
    ).resolve()
    display = load_scenario(folder / "fourteen-days.json").name
    assert resolve_scenario_path(tmp_path, display) == (folder / "fourteen-days.json").resolve()
    with pytest.raises(ProjectError, match="does not exist"):
        resolve_scenario_path(tmp_path, display.upper())
    assert trace_path(tmp_path, "Day 1: loop!") == folder / "traces" / "Day_1_loop.json"
    assert trace_path(tmp_path, "  ") == folder / "traces" / "scenario.json"
    for reference in ("missing", "scenarios/missing.json"):
        with pytest.raises(ProjectError, match="does not exist"):
            resolve_scenario_path(tmp_path, reference)
    with pytest.raises(ProjectError, match="does not exist"):
        resolve_trace_path(tmp_path, "scenarios/traces/missing.json")


def test_trace_outcome_summarises_failures_and_baseline(tmp_path: Path) -> None:
    baseline = _write_trace(tmp_path / "baseline.json")
    matched = trace_outcome(load_trace(baseline), baseline=load_trace(baseline), trace_path=baseline)
    assert matched["ok"] is True
    assert matched["comparison"]["equal"] is True
    assert matched["tracePath"] == str(baseline)

    drifted = _write_trace(
        tmp_path / "drifted.json",
        final={"day": 1, "money": 14, "relationships": {"mara": {"trust": 2}}},
        failures=[{"index": 2, "label": "night", "message": "step outcome"}],
    )
    outcome = trace_outcome(load_trace(drifted), baseline=load_trace(baseline), trace_path=drifted)
    assert outcome["ok"] is False
    assert outcome["failures"] == [{"index": 2, "label": "night", "message": "step outcome"}]
    assert outcome["comparison"]["equal"] is False
    assert outcome["comparison"]["groups"] == [
        {"group": "money", "differences": 1},
        {"group": "relationships", "differences": 1},
    ]

    lonely = trace_outcome(TRACE | {"failures": [], "final": {}})
    assert lonely["comparison"] is None
    assert lonely["tracePath"] is None
    assert difference_summary([]) == []

@pytest.mark.integration
@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_saved_baseline_is_compared_after_a_real_run(tmp_path: Path) -> None:
    project = tmp_path / "harbor"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("build", ".git"))
    server = RpcServer()
    opened = server.handle("project.open", {"path": str(project)})
    assert opened["root"] == str(project.resolve())
    scenarios = project / "scenarios"
    shutil.copy(SCENARIO, scenarios / "loop.json")
    listed = server.handle("scenario.list", {})["scenarios"]
    assert [item["path"] for item in listed] == [
        "scenarios/fourteen-days.json",
        "scenarios/loop.json",
    ]
    assert all(item["baseline"] is None for item in listed)
    name = next(item for item in listed if item["path"] == "scenarios/loop.json")["name"]

    saved = server.handle("scenario.run", {"name": "loop", "saveBaseline": True, "timeout": 300})
    assert saved["ok"] is True, saved["errors"]
    assert saved["savedBaseline"] is True
    assert saved["outcome"]["ok"] is True
    assert saved["outcome"]["comparison"] is None
    baseline = Path(saved["tracePath"])
    assert baseline == scenarios / "traces" / (baseline.name)
    assert load_trace(baseline)["final"]["day"] == 14
    listed = {item["path"]: item for item in server.handle("scenario.list", {})["scenarios"]}
    assert listed["scenarios/loop.json"]["baseline"].startswith("scenarios/traces/")
    assert listed["scenarios/fourteen-days.json"]["baseline"].startswith("scenarios/traces/")

    again = server.handle("scenario.run", {"name": "loop", "timeout": 300})
    assert again["ok"] is True, again["errors"]
    assert again["savedBaseline"] is False
    assert again["outcome"]["comparison"]["equal"] is True

    compared = server.handle("scenario.compare", {"name": "loop"})
    assert compared["mode"] == "baseline"
    assert compared["equal"] is True
    assert compared["differences"] == []
    assert name


def _project_with_scenarios(tmp_path: Path) -> ProjectStore:
    """A throw-away copy of the sample, never the checked-in project itself."""

    project = tmp_path / "harbor"
    shutil.copytree(SAMPLE, project, ignore=shutil.ignore_patterns("build", ".owvn"))
    store = ProjectStore(project)
    store.load()
    return store


def _copied_scenario(store: ProjectStore) -> Path:
    return store.root / "scenarios" / "fourteen-days.json"


def test_preview_accepts_unchanged_text_and_flags_a_single_edit(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    text = _copied_scenario(store).read_text(encoding="utf-8")
    preview = preview_scenario(store.root, text, reference="scenarios/fourteen-days.json")
    assert preview.valid is True
    assert preview.changed is False
    assert preview.steps == 52
    assert set(preview.changes) == {False}
    assert preview.kinds["assert"] == 28

    document = json.loads(text)
    document["steps"][0]["equals"] = 999
    edited = preview_scenario(store.root, document, reference="scenarios/fourteen-days.json")
    assert edited.valid is True and edited.changed is True
    assert edited.changes.count(True) == 1
    assert edited.changes[0] is True

    shorter = json.loads(text)
    shorter["steps"].pop(3)
    removed = preview_scenario(store.root, shorter, reference="scenarios/fourteen-days.json")
    assert removed.valid is True and removed.steps == 51
    assert removed.changes.count(True) == 0


def test_preview_reports_json_and_schema_errors_without_writing(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    before = target.read_text(encoding="utf-8")

    broken = preview_scenario(store.root, '{\n  "format": ', reference="scenarios/fourteen-days.json")
    assert broken.valid is False
    assert broken.error and broken.error.startswith("Invalid JSON: line 2")

    document = json.loads(before)
    document["steps"][0]["type"] = "teleport"
    unsupported = preview_scenario(store.root, document, reference="scenarios/fourteen-days.json")
    assert unsupported.valid is False
    assert unsupported.error and "teleport" in unsupported.error

    assert target.read_text(encoding="utf-8") == before
    assert not list(target.parent.glob(".preview-*"))
    assert [entry["name"] for entry in list_scenarios(store.root)] == [
        load_scenario(target).name
    ]


def test_diff_steps_pairs_replacements_positionally() -> None:
    from owvn_core.scenario import ScenarioStep

    before = (
        ScenarioStep(1, "sleep", "a", {}),
        ScenarioStep(2, "sleep", "b", {}),
        ScenarioStep(3, "sleep", "c", {}),
    )
    after = (
        ScenarioStep(1, "sleep", "a", {}),
        ScenarioStep(2, "sleep", "b2", {}),
        ScenarioStep(3, "sleep", "c", {}),
    )
    assert diff_steps(before, after) == [False, True, False]
    assert diff_steps(before, before + (ScenarioStep(4, "sleep", "d", {}),)) == [
        False,
        False,
        False,
        True,
    ]
    assert diff_steps((), before) == [True, True, True]


def test_save_scenario_validates_backs_up_and_refuses_stale_writes(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    original = target.read_text(encoding="utf-8")
    document = json.loads(original)
    document["steps"][0]["label"] = "renamed opening"

    saved = save_scenario(
        store,
        document,
        reference="scenarios/fourteen-days.json",
        base_hash=scenario_revision(original),
    )
    assert saved.created is False
    assert saved.renamed_from is None
    assert saved.backup is not None and saved.backup.is_file()
    assert "renamed opening" in target.read_text(encoding="utf-8")
    assert saved.revision == scenario_revision(target.read_text(encoding="utf-8"))

    with pytest.raises(ProjectError, match="changed on disk"):
        save_scenario(
            store,
            document,
            reference="scenarios/fourteen-days.json",
            base_hash=scenario_revision(original),
        )
    with pytest.raises(ProjectError, match="Invalid scenario"):
        save_scenario(store, {"format": FORMAT}, reference="scenarios/fourteen-days.json")
    with pytest.raises(ProjectError, match="does not exist"):
        resolve_scenario_path(store.root, "scenarios/absent.json")


def test_save_scenario_creates_and_refuses_duplicates(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    saved = save_scenario(store, starter_document("Day 1: loop"), new_name="Day 1: loop")
    assert saved.created is True
    assert saved.path.name == "Day_1_loop.json"
    assert saved.path.parent == (store.root / "scenarios").resolve()
    assert len(load_scenario(saved.path).steps) == 2
    text = saved.path.read_text(encoding="utf-8")
    assert text.index('"format"') < text.index('"name"') < text.index('"steps"')

    with pytest.raises(ProjectError, match="already exists"):
        save_scenario(store, starter_document("Day 1: loop"), new_name="Day 1: loop")
    with pytest.raises(ProjectError, match="needs a name"):
        save_scenario(store, starter_document("x"))


def test_renaming_a_scenario_moves_its_saved_baseline(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    several = _copied_scenario(store)
    original = load_scenario(several)
    old_trace = trace_path(store.root, original.name)
    old_trace.parent.mkdir(parents=True, exist_ok=True)
    old_trace.write_text("{}", encoding="utf-8")

    document = json.loads(several.read_text(encoding="utf-8"))
    document["name"] = "Harbor renamed loop"
    saved = save_scenario(store, document, reference="scenarios/fourteen-days.json")

    new_trace = trace_path(store.root, "Harbor renamed loop")
    assert saved.renamed_from == original.name
    assert new_trace.is_file() and not old_trace.exists()
    assert saved.baseline == new_trace


def test_ordered_serializer_round_trips() -> None:
    value = {"format": FORMAT, "steps": [{"type": "sleep", "label": "night", "expect": True}], "empty": []}
    text = serialize_ordered(value)
    assert json.loads(text) == value
    assert text.index('"format"') < text.index('"steps"')
    assert '"empty": []' in text

def test_preview_names_the_fields_that_changed(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    document = json.loads(target.read_text(encoding="utf-8"))
    edited = next(step for step in document["steps"] if "equals" in step)
    edited["equals"] = 4242
    edited["label"] = "renamed assertion"

    preview = preview_scenario(
        store.root, document, reference="scenarios/fourteen-days.json"
    )
    assert preview.valid is True
    assert len(preview.edits) == 1
    edit = preview.edits[0]
    assert edit["change"] == "edited"
    assert edit["kind"] == "assert"
    assert edit["fields"] == [
        {"field": "label", "before": "arrival notice", "after": "renamed assertion"},
        {"field": "equals", "before": 1, "after": 4242},
    ]


def test_preview_reports_added_and_removed_steps(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    document = json.loads(target.read_text(encoding="utf-8"))
    removed = document["steps"].pop(0)
    document["steps"].append({"type": "checkpoint", "label": "the end"})

    preview = preview_scenario(
        store.root, document, reference="scenarios/fourteen-days.json"
    )
    changes = [edit["change"] for edit in preview.edits]
    assert "added" in changes and "removed" in changes
    added = next(edit for edit in preview.edits if edit["change"] == "added")
    assert added["label"] == "the end"
    assert added["fields"] == []
    assert preview.edits[0]["index"] == 0
    assert removed["label"]


def test_step_form_describes_the_fields_the_loader_accepts() -> None:
    assert set(STEP_FORM) == set(STEP_FIELDS)
    for kind, fields in STEP_FORM.items():
        if kind == "assert":
            continue
        for entry in fields:
            assert entry["name"] in STEP_FIELDS[kind]
    assert {entry["name"] for entry in STEP_FORM["assert"]} == {
        "path",
        "comparison",
        "value",
    }
    assert STEP_FIELDS["assert"] >= {"path", "equals", "notEquals", "contains"}


def test_an_interrupted_rename_is_finished_on_the_next_listing(tmp_path: Path) -> None:
    from owvn_core import scenario as scenario_support

    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    document = json.loads(target.read_text(encoding="utf-8"))
    before = trace_path(store.root, document["name"])
    before.parent.mkdir(parents=True, exist_ok=True)
    before.write_text('{"format": "owvn-scenario-trace"}\n', encoding="utf-8")
    renamed = trace_path(store.root, "Interrupted rename")

    # The journal is written before the scenario is replaced, so this is the
    # exact state a crash between the write and the trace move leaves behind.
    scenario_support._begin_baseline_move(store.root, before, renamed)
    assert (store.root / "scenarios" / ".rename-journal.json").is_file()

    list_scenarios(store.root)
    assert renamed.is_file()
    assert not before.exists()
    assert not (store.root / "scenarios" / ".rename-journal.json").exists()
    assert [entry["path"] for entry in list_scenarios(store.root)] == [
        "scenarios/fourteen-days.json"
    ]


def test_a_clean_rename_leaves_no_journal(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    target = _copied_scenario(store)
    document = json.loads(target.read_text(encoding="utf-8"))
    before = trace_path(store.root, document["name"])
    before.parent.mkdir(parents=True, exist_ok=True)
    before.write_text('{"format": "owvn-scenario-trace"}\n', encoding="utf-8")
    document["name"] = "Clean rename"

    saved = save_scenario(store, document, reference="scenarios/fourteen-days.json")
    assert saved.baseline == trace_path(store.root, "Clean rename")
    assert saved.baseline.is_file()
    assert not before.exists()
    assert not (store.root / "scenarios" / ".rename-journal.json").exists()


def test_diff_details_pairs_replacements_and_reports_edits() -> None:
    from owvn_core.scenario import ScenarioStep

    before = (
        ScenarioStep(1, "advance", "a", {"minutes": 30, "expect": True}),
        ScenarioStep(2, "assert", "b", {"path": "day", "comparison": "equals", "expected": 1}),
    )
    after = (
        ScenarioStep(1, "advance", "a", {"minutes": 45, "expect": True}),
        ScenarioStep(2, "assert", "b", {"path": "day", "comparison": "contains", "expected": 1}),
    )
    edits = diff_details(before, after)
    assert [edit["index"] for edit in edits] == [0, 1]
    assert edits[0]["fields"] == [{"field": "minutes", "before": 30, "after": 45}]
    assert [field["field"] for field in edits[1]["fields"]] == ["comparison"]

def test_a_journal_pointing_outside_the_traces_folder_is_discarded(tmp_path: Path) -> None:
    store = _project_with_scenarios(tmp_path)
    _copied_scenario(store)
    journal = store.root / "scenarios" / ".rename-journal.json"
    journal.write_text(
        json.dumps({"from": "../README.md", "to": "scenarios/traces/x.json"}),
        encoding="utf-8",
    )
    outside = tmp_path / "escape.json"
    assert list_scenarios(store.root)
    assert not journal.exists()
    assert not outside.exists()
    assert not (store.root / "scenarios" / "traces" / "x.json").exists()
