from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from owvn_core.compiler import compile_project
from owvn_core.localization import export_localization
from owvn_core.models import (
    Action,
    ActionCost,
    ActionItemCost,
    ActionVariableCost,
    Clue,
    Condition,
    ConditionGroup,
    DayCycle,
    Effect,
)
from owvn_core.sdk import find_sdk, run_lint, run_test
from owvn_core.store import ProjectStore


pytestmark = pytest.mark.integration


Sdk = os.environ.get("RENPY_SDK")
SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "harbor"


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
        "owvn_gameplay",
        "owvn_gameplay_ui",
        "owvn_ui",
    ):
        test = run_test(result.output, sdk, suite, timeout=150)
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
    test = run_test(result.output, sdk, "owvn_condition_check", timeout=150)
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
    test = run_test(result.output, find_sdk(), "owvn_recursive_logic_check", timeout=150)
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
    test = run_test(result.output, sdk, "owvn_localization", timeout=150)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_actions_are_atomic_and_day_cycle_semantics_hold_in_real_renpy(tmp_path: Path) -> None:
    store = ProjectStore.create(tmp_path / "Semantics", name="Semantics Harbor")
    store.delete_record("actions", "walk_the_pier")
    variable = store.bundle.variables[0]
    variable.initial = 2
    store.save_record("variables", variable)
    item = store.bundle.items[0]
    item.initial_quantity = 1
    item.stackable = True
    store.save_record("items", item)
    store.save_record("clues", Clue(id="harbor_ledger", name="Harbor Ledger", initial=True))
    store.save_record("clues", Clue(id="second_clue", name="Second Clue"))

    store.save_record(
        "actions",
        Action(
            id="rollback_probe",
            name="Rollback Probe",
            locations=["harbor"],
            cost=ActionCost(
                minutes=30,
                money=2,
                variables=[ActionVariableCost(variable="harbor_visits", amount=1)],
                items=[ActionItemCost(item="lantern", quantity=1)],
            ),
            effects=[Effect(type="discover_clue", clue="second_clue")],
        ),
    )
    store.save_record(
        "actions",
        Action(
            id="plain_probe",
            name="Plain Probe",
            locations=["harbor"],
            cost=ActionCost(minutes=5),
            effects=[
                Effect(type="add_variable", variable="harbor_visits", value=1),
                Effect(type="give_item", item="lantern", quantity=1),
                Effect(type="discover_clue", clue="second_clue"),
            ],
        ),
    )
    store.save_record(
        "actions",
        Action(
            id="once_probe",
            name="Once Probe",
            locations=["harbor"],
            cost=ActionCost(minutes=1),
            once=True,
        ),
    )
    store.save_record(
        "actions",
        Action(
            id="daily_probe",
            name="Daily Probe",
            locations=["harbor"],
            cost=ActionCost(minutes=1),
            once_per_day=True,
        ),
    )
    store.save_record(
        "actions",
        Action(
            id="cooldown_probe",
            name="Cooldown Probe",
            locations=["harbor"],
            cost=ActionCost(minutes=10),
            cooldown_minutes=60,
        ),
    )
    store.save_record(
        "actions",
        Action(
            id="expensive_probe",
            name="Expensive Probe",
            locations=["harbor"],
            cost=ActionCost(money=999),
        ),
    )
    store.project.settings.day_cycle = DayCycle(enabled=True, wake_minute=420, max_day=3)
    store.save_project()

    result = compile_project(store, include_tests=False)
    (result.output / "game" / "stage13_tests.rpy").write_text(
        "testsuite owvn_stage13_semantics:\n"
        "    before testcase:\n"
        "        run Jump(\"start\")\n"
        "    testcase action_semantics:\n"
        "        pause until screen \"say\"\n"
        "        assert eval (owvn_state[\"schema_version\"] == 2)\n"
        "        assert eval (owvn_clue_count() == 1)\n"
        "        assert eval (owvn_has_clue(\"harbor_ledger\"))\n"
        "        run Function(owvn_test_fail_next_action, \"rollback_probe\")\n"
        "        run Function(owvn_test_action, \"rollback_probe\")\n"
        "        assert eval (owvn_action_used(\"rollback_probe\") == 0)\n"
        "        assert eval (owvn_money() == 12)\n"
        "        assert eval (owvn_variables[\"harbor_visits\"] == 2)\n"
        "        assert eval (owvn_item_count(\"lantern\") == 1)\n"
        "        assert eval (owvn_state[\"clock\"][\"day\"] == 1 and owvn_state[\"clock\"][\"minute\"] == 480)\n"
        "        assert eval (not owvn_has_clue(\"second_clue\"))\n"
        "        assert eval (owvn_action_available(\"plain_probe\"))\n"
        "        run Function(owvn_test_action, \"plain_probe\")\n"
        "        assert eval (owvn_action_used(\"plain_probe\") == 1)\n"
        "        assert eval (owvn_variables[\"harbor_visits\"] == 3)\n"
        "        assert eval (owvn_item_count(\"lantern\") == 2)\n"
        "        assert eval (owvn_has_clue(\"second_clue\"))\n"
        "        assert eval (owvn_clock_total() == 485)\n"
        "        run Function(owvn_test_action, \"once_probe\")\n"
        "        assert eval (not owvn_action_available(\"once_probe\"))\n"
        "        run Function(owvn_test_action, \"daily_probe\")\n"
        "        assert eval (not owvn_action_available(\"daily_probe\"))\n"
        "        assert eval (not owvn_action_available(\"expensive_probe\"))\n"
        "        run Function(owvn_test_sleep)\n"
        "        assert eval (owvn_state[\"clock\"][\"day\"] == 2 and owvn_state[\"clock\"][\"minute\"] == 420)\n"
        "        assert eval (owvn_action_available(\"daily_probe\"))\n"
        "        run Function(owvn_test_action, \"cooldown_probe\")\n"
        "        assert eval (not owvn_action_available(\"cooldown_probe\"))\n"
        "        assert eval (\"Available again in\" in owvn_action_reason(\"cooldown_probe\"))\n"
        "        run Function(owvn_test_sleep)\n"
        "        assert eval (owvn_state[\"clock\"][\"day\"] == 3 and owvn_state[\"clock\"][\"minute\"] == 420)\n"
        "        assert eval (owvn_action_available(\"cooldown_probe\"))\n"
        "        assert eval (not owvn_can_sleep())\n"
        "        exit\n"
        "    testcase save_migration:\n"
        "        pause until screen \"say\"\n"
        "        $ owvn_state.pop(\"actions\", None)\n"
        "        $ owvn_state.pop(\"clues\", None)\n"
        "        $ owvn_state[\"schema_version\"] = 1\n"
        "        run Function(owvn_after_load)\n"
        "        assert eval (owvn_state[\"schema_version\"] == 2)\n"
        "        assert eval (owvn_state[\"actions\"] == {})\n"
        "        assert eval (owvn_has_clue(\"harbor_ledger\"))\n"
        "        exit\n",
        encoding="utf-8",
    )
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    test = run_test(result.output, sdk, "owvn_stage13_semantics", timeout=150)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_gameplay_prose_localization_reaches_real_renpy(tmp_path: Path) -> None:
    project = tmp_path / "Harbor"
    shutil.copytree(SAMPLE, project)
    store = ProjectStore.open(project)
    exported = export_localization(store.bundle, tmp_path / "fr.json", language="fr")
    path = Path(exported["json"])
    payload = json.loads(path.read_text(encoding="utf-8"))
    translations = {
        "owvn_action_mend_nets_name": "Réparer les filets",
        "owvn_action_mend_nets_description": "Rapiécer les filets déchirés par la tempête.",
        "owvn_action_mend_nets_result_text": "La flotte paie la réparation.",
        "owvn_clue_arrival_notice_name": "Un avis à chaque fenêtre",
    }
    for line in payload["lines"]:
        if line["lineId"] in translations:
            line["translation"] = translations[line["lineId"]]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    store.import_localization(path)

    result = compile_project(store, include_tests=False)
    suite = """testsuite owvn_stage14_localization:
    before testcase:
        run Jump("start")
    testcase localized_prose:
        pause until screen "say"
        $ owvn_set_language("fr")
        assert eval (owvn_language() == "fr")
        assert eval (owvn_action_text(owvn_action("mend_nets"), "name") == "Réparer les filets")
        assert eval (owvn_action_text(owvn_action("mend_nets"), "description") == "Rapiécer les filets déchirés par la tempête.")
        assert eval (owvn_clue_text(owvn_clue("arrival_notice"), "name") == "Un avis à chaque fenêtre")
        $ owvn_variables["energy"] = 10
        $ result = owvn_test_action("mend_nets")
        assert eval (result["ok"])
        assert eval (result["actionName"] == "Réparer les filets")
        assert eval (result["text"] == "La flotte paie la réparation.")
        exit
"""
    (result.output / "game" / "stage14_localization_tests.rpy").write_text(suite, encoding="utf-8")
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    test = run_test(result.output, sdk, "owvn_stage14_localization", timeout=150)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_action_audio_rollback_in_real_renpy(tmp_path: Path) -> None:
    project = tmp_path / "Harbor"
    shutil.copytree(SAMPLE, project)
    store = ProjectStore.open(project)
    store.save_record(
        "actions",
        Action(
            id="audio_probe",
            name="Audio Probe",
            locations=["harbor"],
            cost=ActionCost(minutes=1),
            effects=[Effect(type="play_music", asset="audio/harbor_theme.wav")],
        ),
    )
    result = compile_project(store, include_tests=False)
    suite = """testsuite owvn_stage14_audio:
    before testcase:
        run Jump("start")
    testcase audio_rollback:
        pause until screen "say"
        $ owvn_variables["energy"] = 10
        $ owvn_play_music("audio/harbor_ambience.wav", 0)
        pause 1.0
        assert eval ("harbor_ambience.wav" in (renpy.music.get_playing("music") or ""))
        $ owvn_test_fail_after_next_action("audio_probe")
        $ failed = owvn_test_action("audio_probe")
        assert eval (failed["ok"] is False)
        pause 1.5
        assert eval ("harbor_ambience.wav" in (renpy.music.get_playing("music") or ""))
        $ played = owvn_test_action("audio_probe")
        assert eval (played["ok"])
        pause 1.5
        assert eval ("harbor_theme.wav" in (renpy.music.get_playing("music") or ""))
        exit
"""
    (result.output / "game" / "stage14_audio_tests.rpy").write_text(suite, encoding="utf-8")
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    test = run_test(result.output, sdk, "owvn_stage14_audio", timeout=150, enable_sound=True)
    assert test.ok, test.stdout + test.stderr


@pytest.mark.skipif(not Sdk, reason="set RENPY_SDK to a Ren'Py 8.5.3 SDK")
def test_sample_native_gameplay_loop_survives_fourteen_days(tmp_path: Path) -> None:
    project = tmp_path / "Harbor"
    shutil.copytree(SAMPLE, project)
    store = ProjectStore.open(project)
    result = compile_project(store, include_tests=False)
    suite = """testsuite owvn_stage131_harbor:
    before testcase:
        run Jump("start")
    testcase harbor_loop:
        pause until screen "say"
        assert eval (owvn_has_clue("arrival_notice"))
        assert eval (owvn_variables["energy"] == 6)
        assert eval (owvn_variables["lantern_fixed"] is False)
        assert eval (owvn_money() == 12)
        assert eval (owvn_action_available("walk_the_pier"))
        run Function(owvn_test_action, "walk_the_pier")
        assert eval (owvn_has_clue("harbor_ledger"))
        assert eval (owvn_action_reason("share_a_meal") is None)
        run Function(owvn_test_action, "mend_nets")
        assert eval (owvn_variables["energy"] == 4)
        assert eval (owvn_money() == 20)
        assert eval (owvn_action_reason("mend_nets") is not None)
        run Function(owvn_travel, "lighthouse")
        assert eval (owvn_state["location"] == "lighthouse")
        run Function(owvn_test_action, "search_the_tidepools")
        assert eval (owvn_has_clue("tidepool_token"))
        assert eval (owvn_variables["energy"] == 3)
        assert eval ("Available again in" in owvn_action_reason("search_the_tidepools"))
        run Function(owvn_travel, "harbor")
        assert eval (owvn_action_available("mend_the_lantern"))
        run Function(owvn_test_action, "mend_the_lantern")
        assert eval (owvn_variables["lantern_fixed"] is True)
        assert eval (owvn_has_clue("keeper_note"))
        assert eval (not owvn_action_available("mend_the_lantern"))
        run Function(owvn_test_action, "share_a_meal")
        assert eval (owvn_money() == 18)
        assert eval (owvn_relationship("mara", "trust") == 3)
        run Function(owvn_test_sleep)
        assert eval (owvn_state["clock"]["day"] == 2 and owvn_state["clock"]["minute"] == 420)
        assert eval (owvn_variables["energy"] == 10)
        assert eval (owvn_can_sleep())
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        run Function(owvn_test_sleep)
        assert eval (owvn_state["clock"]["day"] == 14 and owvn_state["clock"]["minute"] == 420)
        assert eval (owvn_action_available("walk_the_pier"))
        assert eval (not owvn_can_sleep())
        exit
"""
    (result.output / "game" / "stage131_tests.rpy").write_text(suite, encoding="utf-8")
    sdk = find_sdk()
    lint = run_lint(result.output, sdk, output_dir=tmp_path / "lint", timeout=120)
    assert lint.ok, lint.report + lint.stdout + lint.stderr
    test = run_test(result.output, sdk, "owvn_stage131_harbor", timeout=150)
    assert test.ok, test.stdout + test.stderr

