from __future__ import annotations

import json
from pathlib import Path

import pytest

from owvn_core.compiler import (
    _renpy_text,
    build_summary,
    compile_project,
    content_pack,
    generated_suites,
)
from owvn_core.errors import CompileError
from owvn_core.localization import export_localization
from owvn_core.models import (
    Condition,
    ConditionGroup,
    Dialogue,
    DialogueNode,
    Item,
    SceneOutcome,
    SceneStep,
)


def test_compile_writes_playable_layout(store) -> None:
    result = compile_project(store)
    game = result.output / "game"
    for relative in [
        "script.rpy",
        "options.rpy",
        "testcases.rpy",
        "owvn_runtime/00_content.rpy",
        "owvn_generated/30_dialogue.rpy",
        "owvn_content/manifest.json",
    ]:
        assert (game / relative).is_file(), relative
    text = (game / "owvn_generated" / "30_dialogue.rpy").read_text(encoding="utf-8")
    assert 'owvn_choose("choice_stay", "line_arrival_choice_stay")' in text
    cases = (game / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_foundation" in cases
    assert "testsuite owvn_ui" in cases
    assert "choice_stay" in cases
    assert generated_suites(result.output) == [
        "owvn_foundation",
        "owvn_progression",
        "owvn_story",
        "owvn_world",
        "owvn_presentation",
        "owvn_gameplay",
        "owvn_gameplay_ui",
        "owvn_ui",
    ]


def test_compile_is_deterministic(store, tmp_path: Path) -> None:
    first = compile_project(store, tmp_path / "one")
    second = compile_project(store, tmp_path / "two")
    assert first.content_hash == second.content_hash
    assert first.files == second.files


def test_release_build_excludes_tests(store) -> None:
    result = compile_project(store, include_tests=False)
    assert not (result.output / "game" / "testcases.rpy").exists()


def test_content_hash_matches_manifest(store) -> None:
    manifest, payload = content_pack(store.project, store.bundle)
    assert manifest["contentHash"]
    assert payload["dialogues"][0]["id"] == "arrival"


def test_compile_refuses_source_directories(store) -> None:
    with pytest.raises(CompileError):
        compile_project(store, store.root / "content" / "build")


def test_compile_refuses_foreign_non_empty_directory(store, tmp_path: Path) -> None:
    output = tmp_path / "foreign"
    output.mkdir()
    (output / "keep.txt").write_text("do not replace", encoding="utf-8")
    with pytest.raises(CompileError):
        compile_project(store, output)


def test_build_manifest_hashes_every_listed_file(store) -> None:
    result = compile_project(store)
    manifest = json.loads((result.output / "build-manifest.json").read_text(encoding="utf-8"))
    assert manifest["contentHash"] == result.content_hash
    assert "game/script.rpy" in manifest["files"]
    summary = build_summary(result)
    assert summary["files"] > 10


def test_compile_refuses_hand_edited_generated_files(store) -> None:
    first = compile_project(store)
    script = first.output / "game" / "script.rpy"
    script.write_text(script.read_text(encoding="utf-8") + "\n# hand edit\n", encoding="utf-8")
    with pytest.raises(CompileError, match="edited by hand"):
        compile_project(store)
    assert compile_project(store, force=True).content_hash == first.content_hash


def test_no_choice_dialogue_still_gets_ui_tests(store) -> None:
    store.bundle.dialogues = [
        Dialogue(
            id="simple",
            name="Simple",
            entry="only",
            nodes=[DialogueNode(id="only", type="say", text="One line.")],
        )
    ]
    store.bundle.scenes = []
    store.bundle.endings = []
    store.bundle.schedules = []
    store.bundle.encounters = []
    store.project.start_dialogue = "simple"
    store.project.start_scene = None
    result = compile_project(store)
    cases = (result.output / "game" / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_foundation" in cases
    assert "testsuite owvn_ui" in cases
    assert "arrival_smoke" in cases
    assert "arrival_branches" not in cases
    assert generated_suites(result.output) == [
        "owvn_foundation",
        "owvn_world",
        "owvn_presentation",
        "owvn_gameplay",
        "owvn_gameplay_ui",
        "owvn_ui",
    ]


def test_renpy_text_escapes_interpolation_and_tags() -> None:
    assert _renpy_text("a[b]{c}") == "a[[b]{{c}"


def test_compile_writes_every_content_collection(store) -> None:
    result = compile_project(store)
    game = result.output / "game"
    for relative in [
        "owvn_content/events.json",
        "owvn_content/quests.json",
        "owvn_content/items.json",
        "owvn_content/relationships.json",
        "owvn_content/scenes.json",
        "owvn_content/endings.json",
        "owvn_content/schedules.json",
        "owvn_content/encounters.json",
        "owvn_content/actions.json",
        "owvn_content/clues.json",
    ]:
        assert (game / relative).is_file(), relative
    manifest = json.loads((game / "owvn_content" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["events"] == 1
    assert manifest["counts"]["quests"] == 1
    assert manifest["counts"]["items"] == 1
    assert manifest["counts"]["relationships"] == 1
    assert manifest["counts"]["scenes"] == 1
    assert manifest["counts"]["endings"] == 1
    assert manifest["counts"]["actions"] == 1
    assert manifest["counts"]["clues"] == 1
    scenes = (game / "owvn_generated" / "35_scenes.rpy").read_text(encoding="utf-8")
    assert "label owvn_scene_harbor_night:" in scenes
    assert 'owvn_scene_step("harbor_night", "morning")' in scenes
    script = (game / "script.rpy").read_text(encoding="utf-8")
    assert "owvn_finish_story()" in script
    assert "call screen owvn_ending" in script


def test_branching_scenes_generate_labels_merges_and_endings(store) -> None:
    scene = store.bundle.scenes[0]
    scene.steps = [
        SceneStep(
            id="arrival",
            dialogue="arrival",
            outcomes=[
                SceneOutcome(
                    label="Trust Mara",
                    target="merge",
                    conditions=[Condition(type="money", op=">=", value=5)],
                ),
                SceneOutcome(label="Leave quietly", target=None),
            ],
        ),
        SceneStep(id="middle", dialogue="morning"),
        SceneStep(
            id="merge",
            dialogue="morning",
            outcomes=[SceneOutcome(label="Finish", target=None)],
        ),
    ]
    result = compile_project(store)
    text = (result.output / "game" / "owvn_generated" / "35_scenes.rpy").read_text(
        encoding="utf-8"
    )
    assert "label owvn_scene_harbor_night:" in text
    assert "label owvn_scene_harbor_night__arrival:" in text
    assert "label owvn_scene_harbor_night__merge:" in text
    assert "jump owvn_scene_harbor_night__merge" in text
    assert "return" in text
    assert "if owvn_conditions_met(" in text


def test_generated_state_contains_runtime_collections(store) -> None:
    result = compile_project(store)
    state = (result.output / "game" / "owvn_generated" / "20_state.rpy").read_text(encoding="utf-8")
    for key in [
        "quests",
        "inventory",
        "relationships",
        "events",
        "last_line",
        "scene",
        "scene_step",
        "ending",
        "endings",
    ]:
        assert '"' + key + '"' in state
    dialogue = (result.output / "game" / "owvn_generated" / "30_dialogue.rpy").read_text(
        encoding="utf-8"
    )
    assert "owvn_apply_effect" in dialogue
    assert "set_quest_stage" in dialogue


def test_generated_tests_cover_stage_two_save_and_ui(store) -> None:
    cases = (compile_project(store).output / "game" / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_progression" in cases
    assert "run Rollback()" in cases
    assert "testsuite owvn_ui" in cases
    assert 'click "Journal"' in cases
    assert 'click "Bag"' in cases
    assert 'click "Bonds"' in cases
    assert 'click "History"' in cases
    assert 'click "Endings"' in cases


def test_generated_progression_test_uses_initial_item_quantities(store) -> None:
    store.save_record(
        "items", Item(id="spare_key", name="Spare Key", stackable=False, initial_quantity=1)
    )
    store.save_record(
        "items", Item(id="ration", name="Ration", stackable=True, initial_quantity=3)
    )
    cases = (compile_project(store).output / "game" / "testcases.rpy").read_text(encoding="utf-8")
    assert 'owvn_state["inventory"].get("spare_key", 0) == 1' in cases
    assert 'owvn_state["inventory"].get("ration", 0) == 3' in cases


def test_conditional_choice_is_generated(store) -> None:
    node = next(item for item in store.bundle.dialogues[0].nodes if item.type == "choice")
    node.choices[0].conditions = [
        Condition(type="variable", variable="harbor_visits", op=">=", value=1)
    ]
    first = compile_project(store)
    text = (first.output / "game" / "owvn_generated" / "30_dialogue.rpy").read_text(
        encoding="utf-8"
    )
    assert "if owvn_conditions_met(" in text
    assert "'variable': 'harbor_visits'" in text
    assert "'value': 1" in text


def test_recursive_conditions_are_generated_for_every_gate_site(store) -> None:
    expression = ConditionGroup(
        type="all",
        children=[
            Condition(type="quest", quest="find_keeper", stage="return"),
            ConditionGroup(
                type="any",
                children=[
                    Condition(type="item", item="lantern", op=">=", value=1),
                    Condition(type="money", op=">=", value=5),
                ],
            ),
            ConditionGroup(
                type="not",
                children=[
                    Condition(
                        type="variable", variable="harbor_visits", op=">=", value=99
                    )
                ],
            ),
        ],
    )
    choice_node = next(item for item in store.bundle.dialogues[0].nodes if item.type == "choice")
    choice_node.choices[0].conditions = expression
    store.bundle.scenes[0].steps[0].conditions = expression
    store.bundle.endings[0].conditions = expression
    store.bundle.events[0].conditions = expression
    store.bundle.schedules[0].conditions = expression
    store.bundle.encounters[0].conditions = expression

    result = compile_project(store)
    dialogue = (result.output / "game" / "owvn_generated" / "30_dialogue.rpy").read_text(
        encoding="utf-8"
    )
    scenes = (result.output / "game" / "owvn_generated" / "35_scenes.rpy").read_text(
        encoding="utf-8"
    )
    for text in (dialogue, scenes):
        assert "'type': 'any'" in text
        assert "'type': 'not'" in text
        assert "'children'" in text

    expected = expression.model_dump(mode="json", by_alias=True, exclude_none=True)
    for filename, collection in (
        ("events.json", "events"),
        ("endings.json", "endings"),
        ("schedules.json", "schedules"),
        ("encounters.json", "encounters"),
    ):
        records = json.loads(
            (result.output / "game" / "owvn_content" / filename).read_text(encoding="utf-8")
        )
        record = next(item for item in records if item["id"] == getattr(store.bundle, collection)[0].id)
        assert record["conditions"] == expected


def test_generated_story_suite_asserts_endings(store) -> None:
    cases = (compile_project(store).output / "game" / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_story" in cases
    assert 'owvn_state["ending"] == "stay_at_harbor"' in cases
    assert 'pause until screen "owvn_ending"' in cases
    assert 'click "Endings"' in cases


def test_compile_embeds_translations_and_translated_dialogue(store, tmp_path: Path) -> None:
    exported = export_localization(store.bundle, tmp_path / "es.json", language="es")
    path = Path(exported["json"])
    payload = json.loads(path.read_text(encoding="utf-8"))
    say = next(line for line in payload["lines"] if line["kind"] == "say")
    choice = next(line for line in payload["lines"] if line["kind"] == "choice")
    say["translation"] = "Hola, viajero."
    choice["translation"] = "Quedarse."
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    store.import_localization(path)

    result = compile_project(store, tmp_path / "build")
    game = result.output / "game"
    dialogue = (game / "owvn_generated" / "30_dialogue.rpy").read_text(encoding="utf-8")
    assert "owvn_t(" in dialogue
    assert "owvn_line_text" in dialogue
    assert "_owvn_choice_text_" in dialogue
    assert '"[owvn_line_text]"' in dialogue
    translations = json.loads(
        (game / "owvn_content" / "translations.json").read_text(encoding="utf-8")
    )
    assert translations["es"]["format"] == "owvn.localization"
    assert any(
        line["translation"] == "Hola, viajero." for line in translations["es"]["lines"]
    )
    testcases = (game / "testcases.rpy").read_text(encoding="utf-8")
    assert "testsuite owvn_localization:" in testcases
    assert "translated_dialogue" in testcases
