from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from owvn_core.compiler import compile_project
from owvn_core.localization import export_localization
from owvn_core.models import Condition, ConditionGroup
from owvn_core.sdk import find_sdk, run_lint, run_test
from owvn_core.store import ProjectStore


pytestmark = pytest.mark.integration


Sdk = os.environ.get("RENPY_SDK")


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_real_sdk_lint_and_testcases(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Harbor", name="Harbor Integration")
    result = compile_project(store, include_tests=True)
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    for suite in (
        "owvn_foundation",
        "owvn_progression",
        "owvn_story",
        "owvn_world",
        "owvn_presentation",
        "owvn_ui",
    ):
        test = run_test(result.output, sdk, suite, timeout=90)
        assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_real_lint_failure_becomes_a_file_line_diagnostic(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Harbor", name="Harbor Lint Probe")
    result = compile_project(store, include_tests=False)
    custom = result.output / "game" / "custom"
    custom.mkdir(parents=True, exist_ok=True)
    (custom / "probe.rpy").write_text(
        "label owvn_diag_probe:\n    jump owvn_missing_label\n", encoding="utf-8"
    )
    lint = run_lint(result.output, find_sdk(), output_dir=tmp_path / "lint", timeout=60)
    assert not lint.ok
    assert lint.diagnostics
    assert lint.diagnostics[0].path == "game/custom/probe.rpy"
    assert lint.diagnostics[0].line == 2
    assert "nonexistent label" in lint.diagnostics[0].message


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_real_missing_testcase_becomes_a_diagnostic(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Harbor", name="Harbor Test Probe")
    result = compile_project(store, include_tests=True)
    test = run_test(result.output, find_sdk(), "owvn_missing_suite", timeout=30)
    assert not test.ok
    assert test.diagnostics
    assert "not found" in test.diagnostics[0].message.lower()


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_conditional_choice_is_hidden_at_runtime(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Conditional", name="Conditional Integration")
    choice_node = next(
        node for node in store.bundle.dialogues[0].nodes if node.type == "choice"
    )
    choice_node.choices[1].conditions = ConditionGroup(
        type="all",
        children=[
            Condition(type="variable", variable="harbor_visits", op=">=", value=1),
            ConditionGroup(
                type="any",
                children=[
                    Condition(type="money", op=">=", value=0),
                    Condition(type="item", item="lantern", op=">=", value=1),
                ],
            ),
        ],
    )
    result = compile_project(store, include_tests=False)
    test_file = result.output / "game" / "condition_tests.rpy"
    test_file.write_text(
        "testsuite owvn_condition_check:\n"
        "    before testcase:\n"
        "        run Jump(\"start\")\n"
        "    testcase hidden_choice:\n"
        "        advance until screen \"choice\"\n"
        "        assert eval (len(renpy.get_screen(\"choice\").scope[\"items\"]) == 1)\n"
        "        assert eval (renpy.substitute(renpy.get_screen(\"choice\").scope[\"items\"][0].caption) == \"Stay a while\")\n"
        "        exit\n",
        encoding="utf-8",
    )
    sdk = find_sdk()
    test = run_test(result.output, sdk, "owvn_condition_check", timeout=90)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_recursive_condition_truth_table_runs_in_renpy(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Recursive", name="Recursive Integration")
    result = compile_project(store, include_tests=False)
    true_leaf = {
        "type": "variable",
        "variable": "harbor_visits",
        "op": "==",
        "value": 0,
    }
    nested: dict = true_leaf
    for _ in range(17):
        nested = {"type": "all", "children": [nested]}
    too_deep = json.dumps(nested)
    test_file = result.output / "game" / "recursive_tests.rpy"
    test_file.write_text(
        "init python:\n"
        "    _owvn_json_condition = owvn_content.events[0][\"conditions\"]\n"
        "\n"
        "testsuite owvn_recursive_logic_check:\n"
        "    before testcase:\n"
        "        run Jump(\"start\")\n"
        "    testcase truth_table:\n"
        "        assert eval (owvn_conditions_met(None) is True)\n"
        "        assert eval (owvn_conditions_met(_owvn_json_condition) is True)\n"
        '        assert eval (owvn_conditions_met({"type": "all", "children": []}) is False)\n'
        '        assert eval (owvn_conditions_met({"type": "not", "children": []}) is False)\n'
        '        assert eval (owvn_conditions_met({"type": "not", "children": [{"type": "money", "op": ">=", "value": 999}]}) is True)\n'
        '        assert eval (owvn_conditions_met({"type": "all", "children": [{"type": "variable", "variable": "harbor_visits", "op": "==", "value": 0}, {"type": "any", "children": [{"type": "money", "op": ">=", "value": 999}, {"type": "money", "op": "<", "value": 999}]}]}) is True)\n'
        '        assert eval (owvn_conditions_met({"type": "all", "children": [{"type": "variable", "variable": "harbor_visits", "op": "==", "value": 0}, {"type": "not", "children": [{"type": "money", "op": ">=", "value": 0}]}]}) is False)\n'
        '        assert eval (owvn_conditions_met([{"type": "variable", "variable": "harbor_visits", "op": "==", "value": 0}]) is True)\n'
        f"        assert eval (owvn_conditions_met({too_deep}) is False)\n"
        "        exit\n",
        encoding="utf-8",
    )
    test = run_test(result.output, find_sdk(), "owvn_recursive_logic_check", timeout=90)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_translated_dialogue_displays_in_real_renpy(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Translated", name="Translated Harbor")
    exported = export_localization(store.bundle, tmp_path / "es.json", language="es")
    path = Path(exported["json"])
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["lines"][0]["translation"] = "Hola desde el puerto."
    choice = next(line for line in payload["lines"] if line["kind"] == "choice")
    choice["translation"] = "Quedarse un rato."
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    store.import_localization(path)

    result = compile_project(store, include_tests=True)
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    test = run_test(result.output, sdk, "owvn_localization", timeout=90)
    assert test.ok, test.stdout + test.stderr
