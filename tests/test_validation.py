from __future__ import annotations

from owvn_core.models import (
    ActionCost,
    ActionItemCost,
    ActionVariableCost,
    Character,
    Condition,
    ConditionGroup,
    DialogueNode,
    Effect,
    Ending,
    Scene,
    Variable,
    SceneOutcome,
    SceneStep,
)
from owvn_core.validation import raise_for_errors, validate_bundle


def _codes(issues) -> set[str]:
    return {issue.code for issue in issues}


def test_starter_project_has_no_errors(store) -> None:
    issues = validate_bundle(store.project, store.bundle)
    assert not [issue for issue in issues if issue.severity == "error"]


def test_duplicate_record_ids_are_errors(store) -> None:
    store.bundle.characters.append(Character(id="mara", name="Other Mara"))
    issues = validate_bundle(store.project, store.bundle)
    assert "characters.duplicate_id" in _codes(issues)


def test_missing_speaker_is_an_error(store) -> None:
    store.bundle.dialogues[0].nodes[0].speaker = "ghost"
    issues = validate_bundle(store.project, store.bundle)
    assert "dialogue.missing_speaker" in _codes(issues)


def test_effect_bounds_are_checked(store) -> None:
    node = store.bundle.dialogues[0].nodes[4]
    node.effects = [Effect(type="set_variable", variable="harbor_visits", value=4000)]
    issues = validate_bundle(store.project, store.bundle)
    assert "effect.invalid" in _codes(issues)


def test_unreachable_nodes_and_non_reciprocal_locations_warn(store) -> None:
    store.bundle.dialogues[0].nodes.append(DialogueNode(id="orphan", type="say", text="Lost"))
    store.bundle.locations[0].connections = []
    issues = validate_bundle(store.project, store.bundle)
    codes = _codes(issues)
    assert "dialogue.unreachable_node" in codes
    assert "location.non_reciprocal" in codes


def test_asset_reference_case_mismatch_is_an_error(store, tmp_path) -> None:
    source = tmp_path / "harbor.ttf"
    source.write_bytes(b"not-a-real-font")
    asset = store.import_asset(source, kind="font")
    store.theme.typography.font = asset.path.upper()
    issues = validate_bundle(
        store.project,
        store.bundle,
        root=store.root,
        theme=store.theme,
        assets=store.assets,
    )
    assert "asset.case_mismatch" in _codes(issues)


def test_raise_for_errors_only_raises_errors(store) -> None:
    raise_for_errors(validate_bundle(store.project, store.bundle))


def test_event_effect_references_are_checked(store) -> None:
    store.bundle.events[0].effects = [Effect(type="give_item", item="missing")]
    issues = validate_bundle(store.project, store.bundle)
    assert "effect.invalid" in _codes(issues)


def test_event_condition_references_are_checked(store) -> None:
    store.bundle.events[0].conditions = [
        Condition(type="quest", quest="find_keeper", stage="missing")
    ]
    issues = validate_bundle(store.project, store.bundle)
    assert "condition.invalid" in _codes(issues)


def test_nested_condition_paths_point_at_the_failing_leaf(store) -> None:
    store.bundle.events[0].conditions = ConditionGroup(
        type="all",
        children=[
            Condition(type="quest", quest="find_keeper", stage="return"),
            ConditionGroup(
                type="any",
                children=[
                    Condition(type="money", op=">=", value=0),
                    Condition(type="variable", variable="missing", op="==", value=1),
                ],
            ),
        ],
    )
    issues = validate_bundle(store.project, store.bundle)
    invalid = [issue for issue in issues if issue.code == "condition.invalid"]
    assert invalid
    assert invalid[0].path.endswith("#conditions.children[1].children[1]")
    assert "missing" in invalid[0].message


def test_relationship_references_are_checked(store) -> None:
    store.bundle.events[0].effects = [
        Effect(type="change_relationship", character="mara", dimension="missing", value=1)
    ]
    issues = validate_bundle(store.project, store.bundle)
    assert "effect.invalid" in _codes(issues)
    assert any("relationship" in issue.message for issue in issues)


def test_duplicate_event_ids_are_errors(store) -> None:
    store.bundle.events.append(store.bundle.events[0].model_copy())
    issues = validate_bundle(store.project, store.bundle)
    assert "events.duplicate_id" in _codes(issues)


def test_missing_start_scene_is_an_error(store) -> None:
    store.project.start_scene = "missing"
    issues = validate_bundle(store.project, store.bundle)
    assert "content.start_scene_missing" in _codes(issues)


def test_scene_references_and_steps_are_checked(store) -> None:
    store.bundle.scenes[0].location = "nowhere"
    store.bundle.scenes[0].steps[0].dialogue = "missing"
    issues = validate_bundle(store.project, store.bundle)
    codes = _codes(issues)
    assert "scene.missing_location" in codes
    assert "scene.missing_dialogue" in codes


def test_unreachable_scene_steps_and_outcomes_are_warnings(store) -> None:
    store.bundle.scenes[0].steps = [
        SceneStep(
            id="arrival",
            dialogue="arrival",
            outcomes=[
                SceneOutcome(label="Leave", target="ending"),
                SceneOutcome(label="Never", target="middle"),
            ],
        ),
        SceneStep(id="middle", dialogue="morning"),
        SceneStep(id="ending", dialogue="arrival"),
    ]
    issues = validate_bundle(store.project, store.bundle)
    assert "scene.outcome.unreachable" in _codes(issues)
    assert "scene.step.unreachable" in _codes(issues)
    assert not [issue for issue in issues if issue.severity == "error"]


def test_scene_and_ending_logic_references_are_checked(store) -> None:
    store.bundle.scenes[0].steps[0].conditions = [
        Condition(type="variable", variable="missing", value=1)
    ]
    store.bundle.endings[0].effects = [Effect(type="give_item", item="missing")]
    issues = validate_bundle(store.project, store.bundle)
    assert "condition.invalid" in _codes(issues)
    assert "effect.invalid" in _codes(issues)


def test_all_conditional_choices_warn_about_an_empty_menu(store) -> None:
    choice_node = next(node for node in store.bundle.dialogues[0].nodes if node.type == "choice")
    for choice in choice_node.choices:
        choice.conditions = [Condition(type="variable", variable="harbor_visits", value=0)]
    issues = validate_bundle(store.project, store.bundle)
    assert "dialogue.all_choices_conditional" in _codes(issues)


def test_line_ids_are_unique_across_dialogues(store) -> None:
    morning = next(item for item in store.bundle.dialogues if item.id == "morning")
    morning.nodes[1].line_id = "line_arrival_n1"
    issues = validate_bundle(store.project, store.bundle)
    assert "dialogue.duplicate_line_id" in _codes(issues)


def test_duplicate_scene_and_ending_ids_are_errors(store) -> None:
    store.bundle.scenes.append(Scene(id="harbor_night", name="Other", steps=[SceneStep(id="one", dialogue="arrival")]))
    store.bundle.endings.append(Ending(id="stay_at_harbor", name="Other"))
    issues = validate_bundle(store.project, store.bundle)
    assert "scenes.duplicate_id" in _codes(issues)
    assert "endings.duplicate_id" in _codes(issues)


def test_action_references_costs_and_clues_are_validated(store) -> None:
    action = store.bundle.actions[0]
    action.dialogue = "missing"
    action.locations = ["nowhere"]
    action.cost = ActionCost(
        variables=[ActionVariableCost(variable="missing", amount=1)],
        items=[ActionItemCost(item="missing", quantity=1)],
    )
    issues = validate_bundle(store.project, store.bundle)
    codes = _codes(issues)
    assert "action.missing_dialogue" in codes
    assert "action.missing_location" in codes
    assert "action.missing_cost_variable" in codes
    assert "action.missing_cost_item" in codes


def test_action_cost_variable_types_are_checked(store) -> None:
    store.bundle.variables.append(
        Variable(id="awake", name="Awake", var_type="bool", initial=False)
    )
    action = store.bundle.actions[0]
    action.cost = ActionCost(
        variables=[ActionVariableCost(variable="awake", amount=1)]
    )
    issues = validate_bundle(store.project, store.bundle)
    assert "action.cost_variable_type" in _codes(issues)
    action.cost = ActionCost(
        variables=[ActionVariableCost(variable="harbor_visits", amount=1.5)]
    )
    issues = validate_bundle(store.project, store.bundle)
    assert "action.cost_variable_type" in _codes(issues)


def test_day_cycle_limits_and_recursive_time_are_checked(store) -> None:
    store.project.settings.clock.start_day = 2
    store.project.settings.day_cycle.max_day = 1
    store.project.settings.day_cycle.daily_effects = [
        Effect(type="advance_time", minutes=10)
    ]
    issues = validate_bundle(store.project, store.bundle)
    codes = _codes(issues)
    assert "day_cycle.max_day_before_start" in codes
    assert "day_cycle.recursive_time" in codes


def test_initial_hidden_clue_warns(store) -> None:
    clue = store.bundle.clues[0]
    clue.initial = True
    clue.hidden = True
    issues = validate_bundle(store.project, store.bundle)
    assert "clue.hidden_initial" in _codes(issues)

