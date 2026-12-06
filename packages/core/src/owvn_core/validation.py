from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Iterable

from pydantic import ValidationError as PydanticValidationError

from .bundle import ContentBundle
from .errors import Issue, ValidationFailure
from .models import (
    LINE_ID_PATTERN,
    AssetRegistry,
    Condition,
    ConditionGroup,
    Dialogue,
    Effect,
    Project,
    Quest,
    Relationship,
    Schedule,
    Theme,
    Variable,
    unreachable_scene_steps,
)


def issues_from_pydantic(exc: PydanticValidationError, path: str) -> list[Issue]:
    issues: list[Issue] = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()))
        where = f"{path}.{location}" if path and location else path or location
        issues.append(
            Issue(
                severity="error",
                code="schema.invalid",
                message=str(error.get("msg", "Invalid value")),
                path=where,
            )
        )
    return issues


def _check_unique(items: Iterable[object], kind: str, issues: list[Issue]) -> None:
    seen: dict[str, int] = {}
    for index, item in enumerate(items):
        record_id = getattr(item, "id", None)
        if record_id is None:
            continue
        if record_id in seen:
            issues.append(
                Issue(
                    "error",
                    f"{kind}.duplicate_id",
                    f"Duplicate {kind} id {record_id!r}",
                    f"{kind}[{index}]",
                )
            )
        else:
            seen[record_id] = index


def _reachable_nodes(dialogue: Dialogue) -> set[str]:
    nodes = {node.id: node for node in dialogue.nodes}
    seen: set[str] = set()
    queue: deque[str] = deque([dialogue.entry])
    while queue:
        node_id = queue.popleft()
        if node_id in seen or node_id not in nodes:
            continue
        seen.add(node_id)
        node = nodes[node_id]
        if node.next:
            queue.append(node.next)
        if node.target:
            queue.append(node.target)
        for choice in node.choices:
            queue.append(choice.target)
    return seen


def _effect_compatible(variable: Variable, effect_type: str, value: object) -> str | None:
    if effect_type == "add_variable" and variable.var_type in {"bool", "string"}:
        return f"Cannot add to {variable.var_type} variable {variable.id!r}"
    if variable.var_type == "bool" and not isinstance(value, bool):
        return f"Bool variable {variable.id!r} needs a true/false value"
    if variable.var_type == "int" and (not isinstance(value, int) or isinstance(value, bool)):
        return f"Int variable {variable.id!r} needs an integer value"
    if variable.var_type == "float" and (
        not isinstance(value, (int, float)) or isinstance(value, bool)
    ):
        return f"Float variable {variable.id!r} needs a numeric value"
    if variable.var_type == "string" and not isinstance(value, str):
        return f"String variable {variable.id!r} needs a text value"
    if variable.options and isinstance(value, str) and value not in variable.options:
        return f"Value {value!r} is not one of the options for variable {variable.id!r}"
    if (
        effect_type == "set_variable"
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
    ):
        if variable.minimum is not None and value < variable.minimum:
            return f"Value {value!r} is below the minimum for variable {variable.id!r}"
        if variable.maximum is not None and value > variable.maximum:
            return f"Value {value!r} is above the maximum for variable {variable.id!r}"
    return None


def _condition_problem(
    condition: Condition,
    variables: dict[str, Variable],
    quests: dict[str, Quest],
    items: set[str],
    characters: set[str],
    relationships: dict[tuple[str, str], Relationship],
    clues: set[str],
) -> str | None:
    if condition.type == "variable":
        variable = variables.get(condition.variable or "")
        if variable is None:
            return f"Condition uses missing variable {condition.variable!r}"
        if condition.op not in {"==", "!="} and variable.var_type not in {"int", "float"}:
            return f"Ordering comparison is not valid for {variable.var_type} variable {variable.id!r}"
    elif condition.type == "quest":
        quest = quests.get(condition.quest or "")
        if quest is None:
            return f"Condition uses missing quest {condition.quest!r}"
        if condition.stage not in {stage.id for stage in quest.stages}:
            return f"Condition uses missing stage {condition.stage!r} in quest {quest.id!r}"
    elif condition.type == "item":
        if condition.item not in items:
            return f"Condition uses missing item {condition.item!r}"
    elif condition.type == "relationship":
        if condition.character not in characters:
            return f"Condition uses missing character {condition.character!r}"
        if (condition.character, condition.dimension) not in relationships:
            return (
                "Condition uses missing relationship "
                f"{condition.character!r}/{condition.dimension!r}"
            )
    elif condition.type == "clue":
        if condition.clue not in clues:
            return f"Condition uses missing clue {condition.clue!r}"
    return None


def _effect_problem(
    effect: Effect,
    variables: dict[str, Variable],
    quests: dict[str, Quest],
    items: set[str],
    characters: set[str],
    relationships: dict[tuple[str, str], Relationship],
    clues: set[str],
) -> str | None:
    if effect.type in {"set_variable", "add_variable"}:
        variable = variables.get(effect.variable or "")
        if variable is None:
            return f"changes missing variable {effect.variable!r}"
        return _effect_compatible(variable, effect.type, effect.value)
    if effect.type == "set_quest_stage":
        quest = quests.get(effect.quest or "")
        if quest is None:
            return f"uses missing quest {effect.quest!r}"
        if effect.stage not in {stage.id for stage in quest.stages}:
            return f"uses missing stage {effect.stage!r} in quest {quest.id!r}"
        return None
    if effect.type in {"give_item", "remove_item"}:
        if effect.item not in items:
            return f"uses missing item {effect.item!r}"
        return None
    if effect.type == "change_relationship":
        if effect.character not in characters:
            return f"uses missing character {effect.character!r}"
        if (effect.character, effect.dimension) not in relationships:
            return (
                "uses missing relationship "
                f"{effect.character!r}/{effect.dimension!r}"
            )
        return None
    if effect.type == "discover_clue":
        if effect.clue not in clues:
            return f"discovers missing clue {effect.clue!r}"
        return None
    if effect.type in {
        "advance_time",
        "change_money",
        "play_music",
        "play_sound",
        "stop_music",
    }:
        return None
    return f"has unsupported effect type {effect.type!r}"


def _check_effects(
    effects: list[Effect],
    path: str,
    label: str,
    context: tuple[
        dict[str, Variable],
        dict[str, Quest],
        set[str],
        set[str],
        dict[tuple[str, str], Relationship],
        set[str],
    ],
    issues: list[Issue],
) -> None:
    for effect in effects:
        problem = _effect_problem(effect, *context)
        if problem:
            issues.append(
                Issue(
                    "error",
                    "effect.invalid",
                    f"{label}: {problem}",
                    path,
                )
            )


def _check_conditions(
    conditions: ConditionGroup | None,
    path: str,
    label: str,
    context: tuple[
        dict[str, Variable],
        dict[str, Quest],
        set[str],
        set[str],
        dict[tuple[str, str], Relationship],
        set[str],
    ],
    issues: list[Issue],
) -> None:
    if conditions is None:
        return
    _check_condition_node(conditions, path, label, context, issues, "conditions")


def _check_condition_node(
    condition: Condition | ConditionGroup,
    path: str,
    label: str,
    context: tuple[
        dict[str, Variable],
        dict[str, Quest],
        set[str],
        set[str],
        dict[tuple[str, str], Relationship],
        set[str],
    ],
    issues: list[Issue],
    pointer: str,
) -> None:
    if isinstance(condition, ConditionGroup):
        for index, child in enumerate(condition.children):
            _check_condition_node(
                child,
                path,
                label,
                context,
                issues,
                f"{pointer}.children[{index}]",
            )
        return
    problem = _condition_problem(condition, *context)
    if problem:
        issues.append(
            Issue(
                "error",
                "condition.invalid",
                f"{label}: {problem}",
                f"{path}#{pointer}",
            )
        )


def _schedule_segments(schedule: Schedule) -> list[tuple[int, int]]:
    if schedule.start_minute < schedule.end_minute:
        return [(schedule.start_minute, schedule.end_minute)]
    return [(schedule.start_minute, 1440), (0, schedule.end_minute)]


def _schedules_overlap(first: Schedule, second: Schedule) -> bool:
    for start_a, end_a in _schedule_segments(first):
        for start_b, end_b in _schedule_segments(second):
            if max(start_a, start_b) < min(end_a, end_b):
                return True
    return False


def _shared_weekday(first: Schedule, second: Schedule) -> bool:
    if not first.weekdays or not second.weekdays:
        return True
    return bool(set(first.weekdays) & set(second.weekdays))


def _reachable_locations(bundle: ContentBundle, start: str) -> set[str]:
    locations = {location.id: location for location in bundle.locations}
    seen: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        location_id = queue.popleft()
        if location_id in seen or location_id not in locations:
            continue
        seen.add(location_id)
        queue.extend(locations[location_id].connections)
    return seen


def _asset_file(root: Path, path: str) -> Path:
    relative = path.replace("\\", "/")
    if relative.startswith("assets/"):
        return root / relative
    return root / "assets" / relative


def asset_references(project: Project, bundle: ContentBundle, theme: Theme) -> list[tuple[str, str, str]]:
    references: list[tuple[str, str, str]] = []

    def add(path: str | None, label: str, where: str) -> None:
        if path:
            references.append((path, label, where))

    add(theme.typography.font, "theme font", "theme.json.typography.font")
    add(theme.menu_background, "menu background", "theme.json.menuBackground")
    for character in bundle.characters:
        add(character.portrait, "character portrait", f"characters/{character.id}.json")
        add(character.voice, "character voice", f"characters/{character.id}.json")
    for location in bundle.locations:
        add(location.background, "location background", f"locations/{location.id}.json")
        add(location.music, "location music", f"locations/{location.id}.json")
        add(location.ambience, "location ambience", f"locations/{location.id}.json")
    for item in bundle.items:
        add(item.icon, "item icon", f"items/{item.id}.json")
    for sprite in bundle.sprites:
        add(sprite.base, "sprite base", f"sprites/{sprite.id}.json")
        for layer in sprite.layers:
            for attribute in layer.attributes:
                add(attribute.image, "sprite layer", f"sprites/{sprite.id}.json")
    for scene in bundle.scenes:
        add(scene.background, "scene background", f"scenes/{scene.id}.json")
        add(scene.music, "scene music", f"scenes/{scene.id}.json")
        add(scene.ambience, "scene ambience", f"scenes/{scene.id}.json")
    for dialogue in bundle.dialogues:
        for node in dialogue.nodes:
            add(node.sound, "dialogue sound", f"dialogues/{dialogue.id}.json#{node.id}")
            for effect in node.effects:
                add(effect.asset, "sound effect", f"dialogues/{dialogue.id}.json#{node.id}")
    for event in bundle.events:
        for effect in event.effects:
            add(effect.asset, "sound effect", f"events/{event.id}.json")
    for ending in bundle.endings:
        for effect in ending.effects:
            add(effect.asset, "sound effect", f"endings/{ending.id}.json")
    for scene in bundle.scenes:
        for step in scene.steps:
            for effect in step.effects:
                add(effect.asset, "sound effect", f"scenes/{scene.id}.json#{step.id}")
    for encounter in bundle.encounters:
        for effect in encounter.effects:
            add(effect.asset, "sound effect", f"encounters/{encounter.id}.json")
    for action in bundle.actions:
        for effect in action.effects:
            add(effect.asset, "sound effect", f"actions/{action.id}.json")
    return references


def validate_bundle(
    project: Project,
    bundle: ContentBundle,
    *,
    root: Path | None = None,
    theme: Theme | None = None,
    assets: AssetRegistry | None = None,
) -> list[Issue]:
    issues: list[Issue] = []
    _check_unique(bundle.characters, "characters", issues)
    _check_unique(bundle.locations, "locations", issues)
    _check_unique(bundle.variables, "variables", issues)
    _check_unique(bundle.dialogues, "dialogues", issues)

    line_ids: dict[str, str] = {}
    for dialogue in bundle.dialogues:
        path = f"dialogues/{dialogue.id}.json"
        for node in dialogue.nodes:
            entries: list[tuple[str, str]] = []
            if node.type == "say":
                entries.append((dialogue.line_id_for(node), node.id))
            elif node.type == "choice":
                entries.extend(
                    (dialogue.line_id_for(node, index), node.id)
                    for index in range(len(node.choices))
                )
            for line_id, node_id in entries:
                if re.fullmatch(LINE_ID_PATTERN, line_id) is None:
                    issues.append(
                        Issue(
                            "error",
                            "dialogue.invalid_line_id",
                            f"Line ID {line_id!r} does not match {LINE_ID_PATTERN}",
                            f"{path}#{node_id}",
                        )
                    )
                previous = line_ids.get(line_id)
                if previous is not None:
                    issues.append(
                        Issue(
                            "error",
                            "dialogue.duplicate_line_id",
                            f"Line ID {line_id!r} is already used by {previous}",
                            f"{path}#{node_id}",
                        )
                    )
                else:
                    line_ids[line_id] = f"{dialogue.id}/{node_id}"
    _check_unique(bundle.events, "events", issues)
    _check_unique(bundle.quests, "quests", issues)
    _check_unique(bundle.items, "items", issues)
    _check_unique(bundle.relationships, "relationships", issues)
    _check_unique(bundle.scenes, "scenes", issues)
    _check_unique(bundle.endings, "endings", issues)
    _check_unique(bundle.schedules, "schedules", issues)
    _check_unique(bundle.encounters, "encounters", issues)
    _check_unique(bundle.actions, "actions", issues)
    _check_unique(bundle.clues, "clues", issues)
    _check_unique(bundle.sprites, "sprites", issues)

    characters = {item.id for item in bundle.characters}
    locations = {item.id for item in bundle.locations}
    variables = {item.id: item for item in bundle.variables}
    dialogues = {item.id: item for item in bundle.dialogues}
    scenes = {item.id: item for item in bundle.scenes}
    quests = {item.id: item for item in bundle.quests}
    items = {item.id for item in bundle.items}
    relationships = {
        (item.character, item.dimension): item for item in bundle.relationships
    }
    sprites = {item.id: item for item in bundle.sprites}
    clues = {item.id for item in bundle.clues}
    context = (variables, quests, items, characters, relationships, clues)

    if not bundle.characters:
        issues.append(Issue("error", "content.no_characters", "At least one character is required"))
    if not bundle.dialogues:
        issues.append(Issue("error", "content.no_dialogues", "At least one dialogue is required"))

    if project.start_dialogue not in dialogues:
        issues.append(
            Issue(
                "error",
                "content.start_missing",
                f"Start dialogue {project.start_dialogue!r} does not exist",
                "project.json.startDialogue",
            )
        )
    if project.start_scene is not None and project.start_scene not in scenes:
        issues.append(
            Issue(
                "error",
                "content.start_scene_missing",
                f"Start scene {project.start_scene!r} does not exist",
                "project.json.startScene",
            )
        )
    if project.start_location is not None and project.start_location not in locations:
        issues.append(
            Issue(
                "error",
                "world.start_location_missing",
                f"Start location {project.start_location!r} does not exist",
                "project.json.startLocation",
            )
        )
    elif project.start_location is None and bundle.locations:
        issues.append(
            Issue(
                "warning",
                "world.no_start_location",
                "No start location is set; the runtime falls back to the first location",
                "project.json.startLocation",
            )
        )

    for quest in bundle.quests:
        stage_ids = [stage.id for stage in quest.stages]
        if len(stage_ids) != len(set(stage_ids)):
            issues.append(
                Issue(
                    "error",
                    "quest.duplicate_stage",
                    f"Quest {quest.id!r} has duplicate stage ids",
                    f"quests/{quest.id}.json",
                )
            )
        if quest.initial_stage not in stage_ids:
            issues.append(
                Issue(
                    "error",
                    "quest.missing_initial_stage",
                    f"Quest {quest.id!r} starts at missing stage {quest.initial_stage!r}",
                    f"quests/{quest.id}.json",
                )
            )

    for sprite in bundle.sprites:
        path = f"sprites/{sprite.id}.json"
        if sprite.character not in characters:
            issues.append(
                Issue(
                    "error",
                    "sprite.missing_character",
                    f"Sprite {sprite.id!r} uses missing character {sprite.character!r}",
                    path,
                )
            )
        if not sprite.base and not sprite.layers:
            issues.append(
                Issue(
                    "error",
                    "sprite.empty",
                    f"Sprite {sprite.id!r} has no base image or layers",
                    path,
                )
            )

    for relationship in bundle.relationships:
        if relationship.character not in characters:
            issues.append(
                Issue(
                    "error",
                    "relationship.missing_character",
                    f"Relationship {relationship.id!r} uses missing character "
                    f"{relationship.character!r}",
                    f"relationships/{relationship.id}.json",
                )
            )

    for location in bundle.locations:
        for target in location.connections:
            if target == location.id:
                issues.append(
                    Issue(
                        "error",
                        "location.self_connection",
                        f"Location {location.id!r} connects to itself",
                        f"locations/{location.id}.json",
                    )
                )
            elif target not in locations:
                issues.append(
                    Issue(
                        "error",
                        "location.missing_connection",
                        f"Location {location.id!r} connects to missing location {target!r}",
                        f"locations/{location.id}.json",
                    )
                )
    for location in bundle.locations:
        missing_backlinks = [
            other.id
            for other in bundle.locations
            if location.id in other.connections and other.id not in location.connections
        ]
        if missing_backlinks:
            issues.append(
                Issue(
                    "warning",
                    "location.non_reciprocal",
                    f"Location {location.id!r} is not connected back to {', '.join(missing_backlinks)}",
                    f"locations/{location.id}.json",
                )
            )

    for schedule in bundle.schedules:
        path = f"schedules/{schedule.id}.json"
        if schedule.character not in characters:
            issues.append(
                Issue(
                    "error",
                    "schedule.missing_character",
                    f"Schedule {schedule.id!r} uses missing character {schedule.character!r}",
                    path,
                )
            )
        if schedule.location not in locations:
            issues.append(
                Issue(
                    "error",
                    "schedule.missing_location",
                    f"Schedule {schedule.id!r} uses missing location {schedule.location!r}",
                    path,
                )
            )
        _check_conditions(
            schedule.conditions,
            path,
            f"Schedule {schedule.id!r}",
            context,
            issues,
        )
    for index, first in enumerate(bundle.schedules):
        for second in bundle.schedules[index + 1 :]:
            if first.character != second.character:
                continue
            if first.priority != second.priority:
                continue
            if first.conditions or second.conditions:
                continue
            if _shared_weekday(first, second) and _schedules_overlap(first, second):
                issues.append(
                    Issue(
                        "warning",
                        "schedule.overlap",
                        f"Schedules {first.id!r} and {second.id!r} overlap for "
                        f"{first.character!r} at equal priority",
                        f"schedules/{first.id}.json",
                    )
                )

    for encounter in bundle.encounters:
        path = f"encounters/{encounter.id}.json"
        if encounter.location not in locations:
            issues.append(
                Issue(
                    "error",
                    "encounter.missing_location",
                    f"Encounter {encounter.id!r} uses missing location {encounter.location!r}",
                    path,
                )
            )
        if encounter.character is not None and encounter.character not in characters:
            issues.append(
                Issue(
                    "error",
                    "encounter.missing_character",
                    f"Encounter {encounter.id!r} uses missing character {encounter.character!r}",
                    path,
                )
            )
        if encounter.dialogue not in dialogues:
            issues.append(
                Issue(
                    "error",
                    "encounter.missing_dialogue",
                    f"Encounter {encounter.id!r} uses missing dialogue {encounter.dialogue!r}",
                    path,
                )
            )
        _check_conditions(
            encounter.conditions,
            path,
            f"Encounter {encounter.id!r}",
            context,
            issues,
        )
        _check_effects(
            encounter.effects,
            path,
            f"Encounter {encounter.id!r}",
            context,
            issues,
        )

    for action in bundle.actions:
        path = f"actions/{action.id}.json"
        if action.dialogue is not None and action.dialogue not in dialogues:
            issues.append(
                Issue(
                    "error",
                    "action.missing_dialogue",
                    f"Action {action.id!r} uses missing dialogue {action.dialogue!r}",
                    path,
                )
            )
        for location in action.locations:
            if location not in locations:
                issues.append(
                    Issue(
                        "error",
                        "action.missing_location",
                        f"Action {action.id!r} uses missing location {location!r}",
                        path,
                    )
                )
        for cost in action.cost.variables:
            variable = variables.get(cost.variable)
            if variable is None:
                issues.append(
                    Issue(
                        "error",
                        "action.missing_cost_variable",
                        f"Action {action.id!r} costs missing variable {cost.variable!r}",
                        path,
                    )
                )
            elif variable.var_type not in {"int", "float"}:
                issues.append(
                    Issue(
                        "error",
                        "action.cost_variable_type",
                        f"Action {action.id!r} cannot subtract from {variable.var_type} "
                        f"variable {variable.id!r}",
                        path,
                    )
                )
            elif variable.var_type == "int" and (
                not isinstance(cost.amount, int) or isinstance(cost.amount, bool)
            ):
                issues.append(
                    Issue(
                        "error",
                        "action.cost_variable_type",
                        f"Action {action.id!r} needs an integer cost for variable "
                        f"{variable.id!r}",
                        path,
                    )
                )
        for cost in action.cost.items:
            if cost.item not in items:
                issues.append(
                    Issue(
                        "error",
                        "action.missing_cost_item",
                        f"Action {action.id!r} costs missing item {cost.item!r}",
                        path,
                    )
                )
        _check_conditions(
            action.conditions,
            path,
            f"Action {action.id!r}",
            context,
            issues,
        )
        _check_effects(
            action.effects,
            path,
            f"Action {action.id!r}",
            context,
            issues,
        )

    for clue in bundle.clues:
        if clue.hidden and clue.initial:
            issues.append(
                Issue(
                    "warning",
                    "clue.hidden_initial",
                    f"Clue {clue.id!r} starts discovered but is hidden from the journal",
                    f"clues/{clue.id}.json",
                )
            )

    day_cycle = project.settings.day_cycle
    day_path = "project.json.settings.dayCycle"
    if day_cycle.max_day is not None and day_cycle.max_day < project.settings.clock.start_day:
        issues.append(
            Issue(
                "error",
                "day_cycle.max_day_before_start",
                f"Day-cycle max day {day_cycle.max_day} is before start day "
                f"{project.settings.clock.start_day}",
                day_path,
            )
        )
    if day_cycle.enabled and day_cycle.max_day == project.settings.clock.start_day:
        issues.append(
            Issue(
                "warning",
                "day_cycle.already_final_day",
                "The day cycle starts on its final day; sleeping will always be unavailable",
                day_path,
            )
        )
    if not day_cycle.enabled and (
        day_cycle.conditions is not None
        or day_cycle.daily_effects
        or day_cycle.sleep_effects
        or day_cycle.max_day is not None
    ):
        issues.append(
            Issue(
                "warning",
                "day_cycle.disabled_config",
                "Day-cycle options are configured but the day cycle is disabled",
                day_path,
            )
        )
    _check_conditions(
        day_cycle.conditions,
        day_path,
        "Day cycle",
        context,
        issues,
    )
    for label, effects in (
        ("Daily effects", day_cycle.daily_effects),
        ("Sleep effects", day_cycle.sleep_effects),
    ):
        if any(effect.type == "advance_time" for effect in effects):
            issues.append(
                Issue(
                    "error",
                    "day_cycle.recursive_time",
                    f"{label} may not advance the clock",
                    day_path,
                )
            )
        _check_effects(effects, day_path, label, context, issues)

    if project.start_location is not None:
        reachable = _reachable_locations(bundle, project.start_location)
        for location in bundle.locations:
            if location.id not in reachable:
                issues.append(
                    Issue(
                        "warning",
                        "location.unreachable",
                        f"Location {location.id!r} is not reachable from start location "
                        f"{project.start_location!r}",
                        f"locations/{location.id}.json",
                    )
                )

    for dialogue in bundle.dialogues:
        path = f"dialogues/{dialogue.id}.json"
        reachable = _reachable_nodes(dialogue)
        for node in dialogue.nodes:
            if node.id not in reachable:
                issues.append(
                    Issue(
                        "warning",
                        "dialogue.unreachable_node",
                        f"Node {node.id!r} is not reachable from entry {dialogue.entry!r}",
                        f"{path}#{node.id}",
                    )
                )
            if node.speaker and node.speaker not in characters:
                issues.append(
                    Issue(
                        "error",
                        "dialogue.missing_speaker",
                        f"Node {node.id!r} uses missing character {node.speaker!r}",
                        f"{path}#{node.id}",
                    )
                )
            if node.sprite:
                cue = node.sprite
                sprite = sprites.get(cue.sprite)
                if sprite is None:
                    issues.append(
                        Issue(
                            "error",
                            "dialogue.missing_sprite",
                            f"Node {node.id!r} uses missing sprite {cue.sprite!r}",
                            f"{path}#{node.id}",
                        )
                    )
                else:
                    known_attributes = {
                        attribute.id
                        for layer in sprite.layers
                        for attribute in layer.attributes
                    }
                    for attribute in cue.attributes:
                        if attribute not in known_attributes:
                            issues.append(
                                Issue(
                                    "error",
                                    "dialogue.missing_sprite_attribute",
                                    f"Node {node.id!r} uses missing sprite attribute {attribute!r}",
                                    f"{path}#{node.id}",
                                )
                            )
            _check_effects(
                node.effects,
                f"{path}#{node.id}",
                f"Node {node.id!r}",
                context,
                issues,
            )
            if node.type == "choice":
                captions = [choice.text for choice in node.choices]
                if len(captions) != len(set(captions)):
                    issues.append(
                        Issue(
                            "warning",
                            "dialogue.duplicate_choice",
                            f"Node {node.id!r} has duplicate choice captions",
                            f"{path}#{node.id}",
                        )
                    )
                if node.choices and all(choice.conditions for choice in node.choices):
                    issues.append(
                        Issue(
                            "warning",
                            "dialogue.all_choices_conditional",
                            f"Node {node.id!r} can present an empty menu; add an unconditional choice",
                            f"{path}#{node.id}",
                        )
                    )
                for index, choice in enumerate(node.choices, start=1):
                    _check_conditions(
                        choice.conditions,
                        f"{path}#{node.id}",
                        f"Choice {choice.id or index!r}",
                        context,
                        issues,
                    )
        if not any(node.type == "end" for node in dialogue.nodes):
            issues.append(
                Issue(
                    "warning",
                    "dialogue.no_end",
                    "Dialogue has no end node; every path should terminate",
                    path,
                )
            )
        if not any(node.type == "say" for node in dialogue.nodes):
            issues.append(
                Issue(
                    "warning",
                    "dialogue.no_dialogue",
                    "Dialogue has no spoken or narrated lines",
                    path,
                )
            )

    for event in bundle.events:
        path = f"events/{event.id}.json"
        _check_conditions(
            event.conditions,
            path,
            f"Event {event.id!r}",
            context,
            issues,
        )
        _check_effects(
            event.effects,
            path,
            f"Event {event.id!r}",
            context,
            issues,
        )

    for scene in bundle.scenes:
        path = f"scenes/{scene.id}.json"
        if scene.location and scene.location not in locations:
            issues.append(
                Issue(
                    "error",
                    "scene.missing_location",
                    f"Scene {scene.id!r} uses missing location {scene.location!r}",
                    path,
                )
            )
        for step in scene.steps:
            step_path = f"{path}#{step.id}"
            if step.dialogue not in dialogues:
                issues.append(
                    Issue(
                        "error",
                        "scene.missing_dialogue",
                        f"Step {step.id!r} uses missing dialogue {step.dialogue!r}",
                        step_path,
                    )
                )
            _check_conditions(
                step.conditions,
                step_path,
                f"Scene step {step.id!r}",
                context,
                issues,
            )
            _check_effects(
                step.effects,
                step_path,
                f"Scene step {step.id!r}",
                context,
                issues,
            )
            terminal = False
            for outcome_index, outcome in enumerate(step.outcomes):
                outcome_path = f"{step_path}/outcomes/{outcome_index}"
                if terminal:
                    issues.append(
                        Issue(
                            "warning",
                            "scene.outcome.unreachable",
                            f"Outcome {outcome_index + 1} in step {step.id!r} is unreachable "
                            "because an earlier outcome is unconditional",
                            outcome_path,
                        )
                    )
                _check_conditions(
                    outcome.conditions,
                    outcome_path,
                    f"Outcome {outcome_index + 1} in scene step {step.id!r}",
                    context,
                    issues,
                )
                terminal = terminal or outcome.conditions is None
        for step_id in unreachable_scene_steps(scene.steps):
            issues.append(
                Issue(
                    "warning",
                    "scene.step.unreachable",
                    f"Step {step_id!r} cannot be reached from the first step",
                    f"{path}#{step_id}",
                )
            )

    for ending in bundle.endings:
        path = f"endings/{ending.id}.json"
        _check_conditions(
            ending.conditions,
            path,
            f"Ending {ending.id!r}",
            context,
            issues,
        )
        _check_effects(
            ending.effects,
            path,
            f"Ending {ending.id!r}",
            context,
            issues,
        )

    if root is not None and theme is not None:
        registry = assets or AssetRegistry()
        registered = {asset.path: asset for asset in registry.assets}
        by_lower = {asset.path.lower(): asset for asset in registry.assets}
        for asset in registry.assets:
            target = _asset_file(root, asset.path)
            if not target.is_file():
                issues.append(
                    Issue(
                        "error",
                        "asset.registry_missing_file",
                        f"Asset {asset.id!r} points at missing file {asset.path!r}",
                        f"assets/registry.json#{asset.id}",
                    )
                )
        for reference, label, where in asset_references(project, bundle, theme):
            normalized = reference.replace("\\", "/").removeprefix("assets/")
            if normalized not in registered and normalized.lower() in by_lower:
                issues.append(
                    Issue(
                        "error",
                        "asset.case_mismatch",
                        f"{label} references {reference!r} with different case from "
                        f"registered path {by_lower[normalized.lower()].path!r}",
                        where,
                    )
                )
                continue
            target = _asset_file(root, normalized)
            if target.is_file():
                continue
            severity = "error" if normalized in registered else "warning"
            issues.append(
                Issue(
                    severity,
                    "asset.missing",
                    f"{label} references missing file {reference!r}",
                    where,
                )
            )

    _validate_translations(bundle, issues)
    return issues


def _validate_translations(bundle: ContentBundle, issues: list[Issue]) -> None:
    current: dict[str, str] = {}
    for dialogue in bundle.dialogues:
        for node in dialogue.nodes:
            if node.type == "say":
                current[dialogue.line_id_for(node)] = node.text or ""
            elif node.type == "choice":
                for index, choice in enumerate(node.choices):
                    current[dialogue.line_id_for(node, index)] = choice.text
    for language, catalog in sorted(bundle.translations.items()):
        relative = f"localization/{language}.json"
        translated = {
            line.line_id: line for line in catalog.lines if line.translation.strip()
        }
        for line_id, translation in translated.items():
            if line_id not in current:
                issues.append(
                    Issue(
                        "warning",
                        "localization.extra_line",
                        f"Translation {line_id!r} has no matching authored line",
                        f"{relative}#{line_id}",
                    )
                )
            elif translation.source != current[line_id]:
                issues.append(
                    Issue(
                        "warning",
                        "localization.source_changed",
                        f"Source text for {line_id!r} changed since this translation was imported",
                        f"{relative}#{line_id}",
                    )
                )
        missing = [line_id for line_id in current if line_id not in translated]
        if missing:
            issues.append(
                Issue(
                    "warning",
                    "localization.missing_lines",
                    f"{len(missing)} line(s) have no {language!r} translation",
                    relative,
                )
            )


def raise_for_errors(issues: list[Issue]) -> None:
    if any(issue.severity == "error" for issue in issues):
        raise ValidationFailure(issues)

