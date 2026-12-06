from __future__ import annotations

import pytest
from pydantic import ValidationError

from owvn_core.models import (
    Action,
    ActionCost,
    ActionItemCost,
    ActionVariableCost,
    Character,
    Choice,
    Clue,
    Condition,
    ConditionGroup,
    DayCycle,
    Dialogue,
    DialogueNode,
    Effect,
    Ending,
    Event,
    Item,
    ProjectSettings,
    Quest,
    QuestStage,
    Relationship,
    Resolution,
    Scene,
    SceneOutcome,
    SceneStep,
    Variable,
    unreachable_scene_steps,
)


def dialogue(nodes: list[DialogueNode], entry: str = "n1") -> Dialogue:
    return Dialogue(id="d1", name="D", entry=entry, nodes=nodes)


def test_resolution_must_be_even() -> None:
    with pytest.raises(ValidationError):
        Resolution(width=1921, height=1080)


def test_reserved_character_ids() -> None:
    with pytest.raises(ValidationError):
        Character(id="narrator", name="Narrator")


def test_asset_paths_are_relative() -> None:
    with pytest.raises(ValidationError):
        Character(id="mara", name="Mara", portrait="../secret.png")
    assert Character(id="mara", name="Mara", portrait="cast/mara.png").portrait == "cast/mara.png"


def test_variable_types_and_bounds() -> None:
    with pytest.raises(ValidationError):
        Variable(id="count", name="Count", var_type="int", initial="one")
    with pytest.raises(ValidationError):
        Variable(id="count", name="Count", var_type="int", initial=4, maximum=3)
    value = Variable(id="ratio", name="Ratio", var_type="float", initial=1)
    assert value.initial == 1.0


def test_say_node_requires_text() -> None:
    with pytest.raises(ValidationError):
        DialogueNode(id="n1", type="say")


def test_choice_ids_are_stable_and_unique() -> None:
    node = DialogueNode(
        id="pick",
        type="choice",
        choices=[
            Choice(id="choice_a", text="A", target="n2"),
            Choice(id="choice_b", text="B", target="n3"),
        ],
    )
    scene = dialogue([
        node,
        DialogueNode(id="n2", type="say", text="A"),
        DialogueNode(id="n3", type="say", text="B"),
    ], entry="pick")
    assert scene.nodes[0].choices[0].id == "choice_a"
    with pytest.raises(ValidationError):
        dialogue([
            DialogueNode(
                id="pick",
                type="choice",
                choices=[
                    Choice(id="same", text="A", target="n2"),
                    Choice(id="same", text="B", target="n2"),
                ],
            ),
            DialogueNode(id="n2", type="say", text="A"),
        ], entry="pick")


def test_line_ids_are_derived_and_must_be_unique() -> None:
    first = DialogueNode(id="n1", type="say", text="Hello", line_id="mara_hello")
    choice = DialogueNode(
        id="pick",
        type="choice",
        choices=[Choice(id="stay", text="Stay", target="n2")],
    )
    end = DialogueNode(id="n2", type="end")
    scene = dialogue([first, choice, end], entry="n1")
    assert scene.line_id_for(first) == "mara_hello"
    assert scene.line_id_for(choice, 0) == "line_d1_stay"
    reordered = DialogueNode(
        id="pick",
        type="choice",
        choices=[
            Choice(id="leave", text="Leave", target="n2"),
            Choice(id="stay", text="Stay", target="n2"),
        ],
    )
    assert scene.line_id_for(reordered, 1) == "line_d1_stay"
    legacy = DialogueNode(
        id="pick",
        type="choice",
        choices=[Choice(text="Stay", target="n2")],
    )
    assert scene.line_id_for(legacy, 0) == "line_d1_pick_c1"
    with pytest.raises(ValidationError):
        dialogue(
            [
                DialogueNode(id="n1", type="say", text="A", line_id="same_line"),
                DialogueNode(id="n2", type="say", text="B", line_id="same_line"),
            ]
        )


def test_choices_can_be_gated_by_conditions() -> None:
    condition = Condition(type="variable", variable="visits", op=">=", value=1)
    choice = Choice(id="ask", text="Ask", target="n2", conditions=[condition], line_id="ask_line")
    node = DialogueNode(id="pick", type="choice", choices=[choice])
    scene = dialogue([node, DialogueNode(id="n2", type="end")], entry="pick")
    conditions = scene.nodes[0].choices[0].conditions
    assert conditions is not None
    assert conditions.type == "all"
    assert conditions.children[0].variable == "visits"
    assert scene.nodes[0].choices[0].line_id == "ask_line"


def test_condition_roots_are_normalized_to_groups() -> None:
    leaf = Condition(type="money", op=">=", value=3)
    listed = Choice(id="ask", text="Ask", target="n2", conditions=[leaf])
    direct = Choice(id="ask", text="Ask", target="n2", conditions=leaf)
    empty = Choice(id="ask", text="Ask", target="n2", conditions=[])
    assert listed.conditions is not None and listed.conditions.type == "all"
    assert direct.conditions is not None and direct.conditions.type == "all"
    assert direct.conditions.children[0].type == "money"
    assert empty.conditions is None


def test_nested_condition_groups_round_trip() -> None:
    expression = ConditionGroup(
        type="all",
        children=[
            Condition(type="quest", quest="find_keeper", stage="return"),
            ConditionGroup(
                type="any",
                children=[
                    Condition(type="item", item="lantern", op=">=", value=1),
                    Condition(
                        type="relationship",
                        character="mara",
                        dimension="trust",
                        op=">=",
                        value=2,
                    ),
                ],
            ),
            ConditionGroup(
                type="not",
                children=[Condition(type="variable", variable="visits", op="==", value=0)],
            ),
        ],
    )
    choice = Choice(id="ask", text="Ask", target="n2", conditions=expression)
    dumped = choice.model_dump(mode="json", by_alias=True)
    assert dumped["conditions"]["children"][1]["type"] == "any"
    assert Choice.model_validate(dumped).conditions == expression


def test_not_group_requires_exactly_one_child() -> None:
    leaf = Condition(type="money", op=">=", value=0)
    with pytest.raises(ValidationError):
        ConditionGroup(type="not", children=[])
    with pytest.raises(ValidationError):
        ConditionGroup(type="not", children=[leaf, leaf])


def test_condition_depth_and_node_caps() -> None:
    node: object = Condition(type="money", op=">=", value=0)
    for _ in range(15):
        node = ConditionGroup(type="all", children=[node])
    Choice(id="ask", text="Ask", target="n2", conditions=node)
    with pytest.raises(ValidationError, match="at most 16 levels deep"):
        ConditionGroup(type="all", children=[node])

    leaf = Condition(type="money", op=">=", value=0)
    ConditionGroup(type="all", children=[leaf] * 255)
    with pytest.raises(ValidationError, match="at most 256 nodes"):
        ConditionGroup(type="all", children=[leaf] * 256)


def test_scene_steps_are_unique_and_non_empty() -> None:
    with pytest.raises(ValidationError):
        Scene(id="night", name="Night", steps=[])
    with pytest.raises(ValidationError):
        Scene(
            id="night",
            name="Night",
            steps=[
                SceneStep(id="arrival", dialogue="arrival"),
                SceneStep(id="arrival", dialogue="morning"),
            ],
        )
    scene = Scene(id="night", name="Night", steps=[SceneStep(id="arrival", dialogue="arrival")])
    assert scene.steps[0].dialogue == "arrival"


def test_scene_outcomes_validate_targets_and_cycles() -> None:
    with pytest.raises(ValidationError, match="unknown step"):
        Scene(
            id="night",
            name="Night",
            steps=[
                SceneStep(
                    id="arrival",
                    dialogue="arrival",
                    outcomes=[SceneOutcome(target="missing")],
                )
            ],
        )
    with pytest.raises(ValidationError, match="cycle"):
        Scene(
            id="night",
            name="Night",
            steps=[
                SceneStep(id="arrival", dialogue="arrival", outcomes=[SceneOutcome(target="again")]),
                SceneStep(id="again", dialogue="morning", outcomes=[SceneOutcome(target="arrival")]),
            ],
        )
    scene = Scene(
        id="night",
        name="Night",
        steps=[
            SceneStep(
                id="arrival",
                dialogue="arrival",
                outcomes=[
                    SceneOutcome(label="Stay", target="stay", conditions=[Condition(type="money", op=">=", value=3)]),
                    SceneOutcome(label="Leave", target=None),
                ],
            ),
            SceneStep(id="stay", dialogue="morning"),
        ],
    )
    assert scene.steps[0].outcomes[0].target == "stay"
    assert unreachable_scene_steps(scene.steps) == []


def test_ending_priority_and_shape() -> None:
    with pytest.raises(ValidationError):
        Ending(id="good", name="Good", priority=1001)
    ending = Ending(
        id="good",
        name="Good",
        priority=10,
        conditions=[Condition(type="quest", quest="find_keeper", stage="return")],
        epilogue="The light stays.",
    )
    assert ending.hidden is False


def test_dialogue_rejects_missing_targets() -> None:
    with pytest.raises(ValidationError):
        dialogue([DialogueNode(id="n1", type="jump", target="nope")])


def test_project_settings_need_a_save_directory() -> None:
    with pytest.raises(ValidationError):
        ProjectSettings(save_directory="short")


def test_condition_shapes_are_validated() -> None:
    with pytest.raises(ValidationError):
        Condition(type="variable", value=1)
    with pytest.raises(ValidationError):
        Condition(type="quest", quest="find_keeper", stage="search", op=">")
    with pytest.raises(ValidationError):
        Condition(type="item", item="lantern", value=-1)
    with pytest.raises(ValidationError):
        Condition(type="relationship", character="mara", dimension="trust", value="warm")
    assert Condition(type="variable", variable="visits", value=0).op == "=="


def test_effect_shapes_are_validated() -> None:
    with pytest.raises(ValidationError):
        Effect(type="set_variable", variable="visits")
    with pytest.raises(ValidationError):
        Effect(type="set_quest_stage", quest="find_keeper")
    with pytest.raises(ValidationError):
        Effect(type="give_item", item="lantern", quantity=0)
    with pytest.raises(ValidationError):
        Effect(type="change_relationship", character="mara", dimension="trust", value="warm")
    assert Effect(type="give_item", item="lantern").quantity == 1


def test_quest_stages_are_unique_and_initial() -> None:
    with pytest.raises(ValidationError):
        Quest(
            id="find_keeper",
            name="Find the keeper",
            initial_stage="missing",
            stages=[QuestStage(id="search", name="Search")],
        )
    with pytest.raises(ValidationError):
        Quest(
            id="find_keeper",
            name="Find the keeper",
            initial_stage="search",
            stages=[
                QuestStage(id="search", name="Search"),
                QuestStage(id="search", name="Again"),
            ],
        )
    quest = Quest(
        id="find_keeper",
        name="Find the keeper",
        initial_stage="search",
        stages=[QuestStage(id="search", name="Search")],
    )
    assert quest.initial_stage == "search"


def test_item_and_relationship_bounds() -> None:
    with pytest.raises(ValidationError):
        Item(id="lantern", name="Lantern", item_type="key", value=-1)
    with pytest.raises(ValidationError):
        Item(id="lantern", name="Lantern", icon="../secret.png")
    with pytest.raises(ValidationError):
        Relationship(id="mara_trust", name="Mara trust", character="mara", minimum=10, maximum=0)
    with pytest.raises(ValidationError):
        Relationship(id="mara_trust", name="Mara trust", character="mara", initial=20, maximum=10)
    relationship = Relationship(
        id="mara_trust", name="Mara trust", character="mara", initial=1, minimum=-10, maximum=10
    )
    assert relationship.maximum == 10


def test_event_needs_an_effect_and_trigger_is_known() -> None:
    with pytest.raises(ValidationError):
        Event(id="welcome", name="Welcome", effects=[])
    with pytest.raises(ValidationError):
        Event(
            id="welcome",
            name="Welcome",
            trigger="whenever",
            effects=[Effect(type="give_item", item="lantern")],
        )
    event = Event(
        id="welcome",
        name="Welcome",
        trigger="start",
        conditions=[Condition(type="variable", variable="visits", value=0)],
        effects=[Effect(type="give_item", item="lantern")],
    )
    assert event.once is True


def test_action_costs_are_validated_and_preflight_shaped() -> None:
    cost = ActionCost(
        minutes=30,
        money=5,
        variables=[ActionVariableCost(variable="energy", amount=2)],
        items=[ActionItemCost(item="lantern", quantity=1)],
    )
    assert not cost.is_free()
    assert ActionCost().is_free()
    with pytest.raises(ValidationError):
        ActionVariableCost(variable="energy", amount=0)
    with pytest.raises(ValidationError):
        ActionVariableCost(variable="energy", amount=True)
    with pytest.raises(ValidationError):
        ActionCost(variables=[
            ActionVariableCost(variable="energy"),
            ActionVariableCost(variable="energy"),
        ])
    with pytest.raises(ValidationError):
        ActionCost(minutes=-1)
    with pytest.raises(ValidationError):
        ActionCost(items=[
            ActionItemCost(item="lantern", quantity=0),
        ])


def test_action_usage_policies_and_clue_defaults() -> None:
    action = Action(
        id="explore_pier",
        name="Explore the pier",
        locations=["harbor"],
        once_per_day=True,
        cost=ActionCost(minutes=30),
    )
    assert action.hidden is False
    assert action.category == "General"
    with pytest.raises(ValidationError):
        Action(id="again", name="Again", once=True, once_per_day=True)
    with pytest.raises(ValidationError):
        Action(id="again", name="Again", locations=["harbor", "harbor"])
    clue = Clue(id="ledger", name="Ledger")
    assert clue.initial is False and clue.hidden is False
    cycle = DayCycle()
    assert cycle.enabled is False
    assert cycle.wake_minute == 420
    assert DayCycle(enabled=True, wake_minute=0).wake_minute == 0

