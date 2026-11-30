from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from owvn_core.compiler import compile_project
from owvn_core.models import Condition, Effect, Item, Location, Schedule
from owvn_core.store import ProjectStore
from owvn_core.validation import validate_bundle


def _codes(issues) -> set[str]:
    return {issue.code for issue in issues}


def test_starter_world_summary(store) -> None:
    summary = store.summary()
    assert summary["startLocation"] == "harbor"
    assert summary["clock"] == {"startDay": 1, "startWeekday": "monday", "startMinute": 480}
    assert summary["startingMoney"] == 12
    assert summary["counts"]["schedules"] == 1
    assert summary["counts"]["encounters"] == 1
    assert summary["counts"]["dialogues"] == 3


def test_map_coordinates_are_a_pair() -> None:
    with pytest.raises(ValueError, match="both mapX and mapY"):
        Location(id="pier", name="Pier", map_x=10)


def test_non_stackable_items_start_with_at_most_one() -> None:
    with pytest.raises(ValueError, match="at most one"):
        Item(id="lantern", name="Lantern", stackable=False, initial_quantity=2)


def test_time_condition_needs_a_window() -> None:
    with pytest.raises(ValueError, match="weekday or a daypart"):
        Condition(type="time")


def test_money_condition_needs_a_non_negative_amount() -> None:
    with pytest.raises(ValueError, match="non-negative amount"):
        Condition(type="money", value=-1)


def test_advance_time_effect_needs_minutes() -> None:
    with pytest.raises(ValueError, match="needs minutes"):
        Effect(type="advance_time")


def test_missing_start_location_is_an_error(store) -> None:
    store.project.start_location = "missing"
    assert "world.start_location_missing" in _codes(validate_bundle(store.project, store.bundle))


def test_missing_start_location_is_a_warning(store) -> None:
    store.project.start_location = None
    issues = validate_bundle(store.project, store.bundle)
    assert "world.no_start_location" in _codes(issues)
    assert not [item for item in issues if item.severity == "error"]


def test_unreachable_location_warns(store) -> None:
    store.bundle.locations.append(Location(id="island", name="Island"))
    assert "location.unreachable" in _codes(validate_bundle(store.project, store.bundle))


def test_overlapping_unconditional_schedules_warn(store) -> None:
    first = store.bundle.schedules[0]
    store.bundle.schedules.append(first.model_copy(update={"id": "other_shift"}))
    assert "schedule.overlap" in _codes(validate_bundle(store.project, store.bundle))


def test_schedule_and_encounter_references_are_checked(store) -> None:
    schedule = store.bundle.schedules[0]
    schedule.character = "ghost"
    schedule.location = "nowhere"
    encounter = store.bundle.encounters[0]
    encounter.dialogue = "missing"
    issues = validate_bundle(store.project, store.bundle)
    codes = _codes(issues)
    assert "schedule.missing_character" in codes
    assert "schedule.missing_location" in codes
    assert "encounter.missing_dialogue" in codes


def test_condition_and_effect_world_types_validate(store) -> None:
    store.bundle.events[0].conditions = [Condition(type="time", weekday="monday", daypart="morning")]
    store.bundle.events[0].effects = [
        Effect(type="advance_time", minutes=30),
        Effect(type="change_money", value=-2),
    ]
    assert not [item for item in validate_bundle(store.project, store.bundle) if item.severity == "error"]


def test_compile_writes_world_records_and_label(store) -> None:
    result = compile_project(store)
    game = result.output / "game"
    assert (game / "owvn_runtime" / "30_world.rpy").is_file()
    encounters = (game / "owvn_generated" / "40_encounters.rpy").read_text(encoding="utf-8")
    assert "label owvn_encounter_mara_on_the_pier:" in encounters
    payload = json.loads((game / "owvn_content" / "schedules.json").read_text(encoding="utf-8"))
    assert payload[0]["id"] == "mara_harbor_day"
    state = (game / "owvn_generated" / "20_state.rpy").read_text(encoding="utf-8")
    assert '"money": 12' in state


def test_stage_three_project_without_world_collections_opens(store: ProjectStore) -> None:
    for kind in ("schedules", "encounters"):
        shutil.rmtree(store.root / "content" / kind)
    payload = json.loads((store.root / "project.json").read_text(encoding="utf-8"))
    payload.pop("startLocation", None)
    (store.root / "project.json").write_text(json.dumps(payload), encoding="utf-8")
    reopened = ProjectStore.open(store.root)
    assert reopened.bundle.schedules == []
    assert reopened.bundle.encounters == []
    assert (reopened.root / "content" / "schedules").is_dir()
    assert (reopened.root / "content" / "encounters").is_dir()
