from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from owvn_core.errors import ProjectError, ValidationFailure
from owvn_core.models import (
    Character,
    Condition,
    Effect,
    Ending,
    Event,
    Item,
    Quest,
    QuestStage,
    Relationship,
    Scene,
    SceneStep,
)
from owvn_core.store import ProjectStore


def test_create_writes_expected_layout(store) -> None:
    assert (store.root / "project.json").is_file()
    assert (store.root / "content" / "characters" / "mara.json").is_file()
    assert (store.root / "content" / "dialogues" / "arrival.json").is_file()
    assert (store.root / "content" / "scenes" / "harbor_night.json").is_file()
    assert (store.root / "content" / "endings" / "stay_at_harbor.json").is_file()
    assert (store.root / "custom" / "README.md").is_file()
    assert store.project.start_dialogue == "arrival"
    assert store.project.start_scene == "harbor_night"
    assert store.project.engine.version == "8.5.3"
    assert store.project.id.startswith("prj_test_harbor_")


def test_create_refuses_non_empty_directory(tmp_path: Path) -> None:
    target = tmp_path / "taken"
    target.mkdir()
    (target / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ProjectError):
        ProjectStore.create(target, name="Taken")


def test_create_refuses_a_file_target(tmp_path: Path) -> None:
    target = tmp_path / "taken"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(ProjectError):
        ProjectStore.create(target, name="Taken")


def test_open_round_trips_and_summary(store) -> None:
    reopened = ProjectStore.open(store.root)
    assert reopened.summary()["counts"]["dialogues"] == 3
    assert reopened.summary()["counts"]["scenes"] == 1
    assert reopened.summary()["counts"]["endings"] == 1
    assert reopened.project.name == "Test Harbor"


def test_stage_two_project_without_scene_collections_still_opens(store) -> None:
    for kind in ("scenes", "endings"):
        shutil.rmtree(store.root / "content" / kind)
    payload = json.loads((store.root / "project.json").read_text(encoding="utf-8"))
    payload.pop("startScene", None)
    (store.root / "project.json").write_text(json.dumps(payload), encoding="utf-8")
    reopened = ProjectStore.open(store.root)
    assert reopened.bundle.scenes == []
    assert reopened.bundle.endings == []
    assert (reopened.root / "content" / "scenes").is_dir()
    assert (reopened.root / "content" / "endings").is_dir()


def test_save_scene_and_ending_round_trip(store) -> None:
    scene = Scene(
        id="quiet_pier",
        name="Quiet Pier",
        location="harbor",
        steps=[
            SceneStep(id="beat_one", dialogue="arrival"),
            SceneStep(
                id="beat_two",
                dialogue="morning",
                conditions=[Condition(type="quest", quest="find_keeper", stage="return")],
            ),
        ],
    )
    store.save_record("scenes", scene)
    ending = Ending(
        id="quiet_end",
        name="Quiet End",
        priority=5,
        conditions=[Condition(type="quest", quest="find_keeper", stage="return")],
    )
    path = store.save_record("endings", ending)
    reopened = ProjectStore.open(store.root)
    assert reopened.bundle.scene("quiet_pier").steps[1].id == "beat_two"
    assert reopened.bundle.ending("quiet_end").priority == 5
    assert json.loads(path.read_text(encoding="utf-8"))["name"] == "Quiet End"


def test_save_project_rejects_a_missing_start_dialogue(store) -> None:
    before = store.project.content_version
    store.project.start_dialogue = "missing"
    with pytest.raises(ValidationFailure):
        store.save_project()
    assert store.project.content_version == before


def test_save_record_updates_version_and_file(store) -> None:
    before = store.project.content_version
    record = Character(id="keeper", name="Keeper", dialogue_color="#aabbcc")
    path = store.save_record("characters", record)
    assert path.is_file()
    assert store.project.content_version == before + 1
    assert json.loads(path.read_text(encoding="utf-8"))["name"] == "Keeper"


def test_save_record_rejects_dangling_references(store) -> None:
    dialogue = store.bundle.dialogues[0]
    nodes = [
        node.model_copy(update={"speaker": "ghost"}) if node.id == "n1" else node
        for node in dialogue.nodes
    ]
    broken = dialogue.model_copy(update={"nodes": nodes})
    with pytest.raises(ValidationFailure):
        store.save_record("dialogues", broken)


def test_delete_referenced_character_is_rejected(store) -> None:
    with pytest.raises(ValidationFailure):
        store.delete_record("characters", "mara")
    assert (store.root / "content" / "characters" / "mara.json").is_file()


def test_lock_rejects_a_second_writer(store) -> None:
    with store.lock():
        with pytest.raises(ProjectError):
            with store.lock(timeout=0.1):
                pass


def test_snapshot_contains_authored_json_and_custom_code(store) -> None:
    custom = store.root / "custom" / "extras.rpy"
    custom.write_text("label extras:\n    return\n", encoding="utf-8")
    snapshot = store.create_snapshot()
    assert (snapshot / "project.json").is_file()
    assert (snapshot / "content" / "dialogues" / "arrival.json").is_file()
    assert (snapshot / "custom" / "extras.rpy").read_text(encoding="utf-8") == custom.read_text(encoding="utf-8")


def test_open_rejects_missing_project(tmp_path: Path) -> None:
    with pytest.raises(ProjectError):
        ProjectStore.open(tmp_path / "missing")


def test_stage_two_records_round_trip(store) -> None:
    item = Item(id="compass", name="Brass Compass", item_type="key", value=2)
    quest = Quest(
        id="find_way",
        name="Find a way",
        initial_stage="search",
        stages=[
            QuestStage(id="search", name="Search"),
            QuestStage(id="return", name="Return"),
        ],
    )
    relationship = Relationship(
        id="mara_trust",
        name="Mara trust",
        character="mara",
        dimension="trust",
        initial=0,
        minimum=-10,
        maximum=10,
    )
    event = Event(
        id="welcome_more",
        name="Welcome again",
        trigger="start",
        effects=[Effect(type="give_item", item="compass")],
    )
    for kind, record in [
        ("items", item),
        ("quests", quest),
        ("relationships", relationship),
        ("events", event),
    ]:
        path = store.save_record(kind, record)
        assert path.is_file(), kind

    reopened = ProjectStore.open(store.root)
    assert reopened.bundle.item("compass").name == "Brass Compass"
    assert reopened.bundle.quest("find_way").stages[1].id == "return"
    assert reopened.bundle.relationship_for("mara", "trust").maximum == 10
    assert reopened.bundle.event("welcome_more").effects[0].item == "compass"


def test_delete_unreferenced_stage_two_record(store) -> None:
    store.save_record("items", Item(id="spare", name="Spare"))
    store.delete_record("items", "spare")
    assert not (store.root / "content" / "items" / "spare.json").exists()
