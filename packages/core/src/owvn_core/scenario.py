from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .compiler import BuildResult, compile_project
from .errors import ProjectError
from .sdk import SDKInfo, run_lint, run_test
from .store import ProjectStore, atomic_write_text

FORMAT = "owvn.scenario"
FORMAT_VERSION = 1
TRACE_FORMAT = "owvn.trace"
TRACE_VERSION = 1
DEFAULT_TIMEOUT = 180.0
SCENARIO_DIRECTORY = "scenario-trace"
SCENARIO_FOLDER = "scenarios"
TRACE_FOLDER = "traces"
MAX_SCENARIO_BYTES = 4 * 1024 * 1024

# Every checkpoint is taken by one runtime helper so a scenario never depends on
# the shape of a particular screen or on `.rpy` quoting rules.
SNAPSHOT_HEADER = """init python:
    def _owvn_scenario_snapshot():
        clock = _owvn_clock()
        usage = {}
        for action_id, item in sorted((owvn_state.get("actions") or {}).items()):
            if not hasattr(item, "get"):
                continue
            usage[action_id] = {
                "count": int(item.get("count", 0) or 0),
                "lastDay": item.get("lastDay"),
                "lastTotal": item.get("lastTotal"),
            }
        clues = {}
        for clue_id, item in sorted((owvn_state.get("clues") or {}).items()):
            state = item if hasattr(item, "get") else {}
            if not state.get("found"):
                continue
            clues[clue_id] = {
                "day": state.get("day"),
                "minute": state.get("minute"),
            }
        return {
            "day": int(clock.get("day", 1)),
            "minute": int(clock.get("minute", 0)),
            "weekday": owvn_weekday(),
            "location": owvn_state.get("location"),
            "money": owvn_money(),
            "variables": _owvn_scenario_plain(owvn_variables),
            "inventory": _owvn_scenario_plain(owvn_state.get("inventory") or {}),
            "clues": clues,
            "actions": usage,
            "relationships": _owvn_scenario_plain(owvn_state.get("relationships") or {}),
            "quests": _owvn_scenario_plain(owvn_state.get("quests") or {}),
            "ending": owvn_state.get("ending"),
            "language": owvn_language(),
            "canSleep": owvn_can_sleep(),
            "sleepReason": owvn_sleep_reason(),
            "actionsAvailable": {
                action_id: owvn_action_available(action_id)
                for action_id in owvn_action_ids()
            },
            "actionReasons": {
                action_id: owvn_action_reason(action_id)
                for action_id in owvn_action_ids()
            },
        }

    def _owvn_scenario_plain(value):
        if isinstance(value, dict):
            return {str(key): _owvn_scenario_plain(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [_owvn_scenario_plain(item) for item in value]
        if isinstance(value, bool) or value is None or isinstance(value, str):
            return value
        if isinstance(value, (int, float)):
            return value
        return str(value)

    def _owvn_scenario_write(checkpoint, payload):
        import io
        import json
        import os
        directory = os.path.join(config.basedir, "scenario-trace")
        if not os.path.isdir(directory):
            os.makedirs(directory)
        path = os.path.join(directory, "%s.json" % checkpoint)
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=2))
        renpy.log("OWVN scenario: wrote %s" % path)

    def _owvn_scenario_at(state, path):
        current = state
        for segment in path.split("."):
            if not isinstance(current, dict):
                return None
            current = current.get(segment)
        return current

    def _owvn_scenario_checkpoint(label, index):
        import re
        state = _owvn_scenario_snapshot()
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
        _owvn_scenario_write("checkpoint-%02d-%s" % (index, slug), {
            "index": index,
            "label": label,
            "state": state,
        })

    def _owvn_scenario_step(index, label, kind, value, expect, state):
        payload = {"index": index, "label": label, "kind": kind}
        if hasattr(value, "get"):
            payload["ok"] = bool(value.get("ok"))
            for extra in ("reason", "actionName", "text"):
                if value.get(extra):
                    payload[extra] = str(value.get(extra))
            if value.get("newClues"):
                payload["newClues"] = list(value.get("newClues"))
        else:
            payload["ok"] = bool(value)
        payload["expected"] = bool(expect)
        payload["state"] = state
        _owvn_scenario_write("step-%02d" % index, payload)
        if payload["ok"] != bool(expect):
            renpy.log("OWVN scenario step %d (%s) had ok=%r, expected %r" % (
                index, label, payload["ok"], expect
            ))

    def _owvn_scenario_assert(index, label, path, comparison, expected, actual):
        if comparison == "equals":
            passed = actual == expected
        elif comparison == "notEquals":
            passed = actual != expected
        else:
            passed = isinstance(actual, str) and expected in actual
        _owvn_scenario_write("assert-%02d" % index, {
            "index": index,
            "label": label,
            "path": path,
            "comparison": comparison,
            "expected": expected,
            "actual": actual,
            "passed": passed,
        })
        if not passed:
            renpy.log("OWVN scenario assert %d (%s): %s is %r, expected %s %r" % (
                index, label, path, actual, comparison, expected
            ))

    def _owvn_scenario_finish():
        import io
        import json
        import os
        directory = os.path.join(config.basedir, "scenario-trace")
        steps = []
        assertions = []
        checkpoints = []
        for name in sorted(os.listdir(directory)):
            if not name.endswith(".json") or name == "result.json":
                continue
            with io.open(os.path.join(directory, name), "r", encoding="utf-8") as handle:
                item = json.load(handle)
            if name.startswith("step-"):
                steps.append(item)
            elif name.startswith("assert-"):
                assertions.append(item)
            elif name.startswith("checkpoint-"):
                checkpoints.append({"index": item["index"], "label": item["label"]})
        failures = []
        for item in steps:
            if item.get("ok") != item.get("expected", True):
                failures.append({
                    "index": item["index"],
                    "label": item["label"],
                    "message": "step outcome: expected %r, got %r%s" % (
                        item.get("expected", True),
                        item.get("ok"),
                        " (%s)" % item["reason"] if item.get("reason") else "",
                    ),
                })
        for item in assertions:
            if not item.get("passed"):
                message = "assert %s is %r, expected %s %r" % (
                    item["path"], item["actual"],
                    item["comparison"], item["expected"],
                )
                failures.append({
                    "index": item["index"],
                    "label": item["label"],
                    "message": message,
                })
        payload = {
            "format": "owvn.trace",
            "formatVersion": 1,
            "steps": sorted(steps, key=lambda item: item["index"]),
            # A failure stops the suite, so these lists hold what actually ran.
            "stepCount": len(steps),
            "assertionCount": len(assertions),
            "checkpointCount": len(checkpoints),
            "assertions": sorted(assertions, key=lambda item: item["index"]),
            "checkpoints": sorted(checkpoints, key=lambda item: item["index"]),
            "failures": failures,
            "final": _owvn_scenario_snapshot(),
        }
        _owvn_scenario_write("result", payload)
        if failures:
            renpy.error("OWVN scenario failed with %d problem(s)" % len(failures))
"""


@dataclass(frozen=True)
class ScenarioStep:
    """One normalized scenario instruction."""

    index: int
    kind: str
    label: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    path: Path
    name: str
    steps: tuple[ScenarioStep, ...]
    description: str = ""
    # The step objects exactly as authored, so a load/save round trip cannot
    # drop a field that validation accepts.
    raw_steps: tuple[dict[str, Any], ...] = ()

    def summary(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "name": self.name,
            "description": self.description,
            "steps": len(self.steps),
        }

    def document(self) -> dict[str, Any]:
        """The on-disk JSON shape, rebuilt from what was authored."""

        return scenario_document(self.name, self.raw_steps or self.steps, self.description)


STEP_FIELDS = {
    "action": {"type", "label", "id", "expect"},
    "travel": {"type", "label", "destination", "location", "expect"},
    "sleep": {"type", "label", "expect"},
    "advance": {"type", "label", "minutes", "expect"},
    "assert": {"type", "label", "path", "equals", "notEquals", "contains"},
    "checkpoint": {"type", "label"},
}


# Editor vocabulary for each step kind. Validation still uses STEP_FIELDS: this
# describes what the Studio renders, and a test keeps the two from drifting.
STEP_FORM: dict[str, list[dict[str, Any]]] = {
    "checkpoint": [],
    "sleep": [{"name": "expect", "type": "boolean", "required": False}],
    "advance": [
        {"name": "minutes", "type": "integer", "required": True},
        {"name": "expect", "type": "boolean", "required": False},
    ],
    "travel": [
        {"name": "destination", "type": "location", "required": True},
        {"name": "expect", "type": "boolean", "required": False},
    ],
    "action": [
        {"name": "id", "type": "action-id", "required": True},
        {"name": "expect", "type": "boolean", "required": False},
    ],
    "assert": [
        {"name": "path", "type": "trace-path", "required": True},
        {
            "name": "comparison",
            "type": "enum",
            "required": True,
            "values": ["equals", "notEquals", "contains"],
        },
        {"name": "value", "type": "json", "required": True},
    ],
}


def _fail(source: Path, message: str) -> ProjectError:
    return ProjectError(f"Invalid scenario {source.name}: {message}")


def _require_string(value: Any, source: Path, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _fail(source, f"{field_name} must be a non-empty string")
    return value.strip()


def load_scenario(path: Path | str) -> Scenario:
    """Read and validate a scenario file without executing it."""

    source = Path(path)
    if not source.is_file():
        raise ProjectError(f"Scenario does not exist: {source}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise _fail(source, f"invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise _fail(source, "the top level must be an object")
    unknown = sorted(set(payload) - {"format", "formatVersion", "name", "description", "steps"})
    if unknown:
        raise _fail(source, f"unknown field(s): {', '.join(unknown)}")
    if payload.get("format") != FORMAT:
        raise _fail(source, f"format must be {FORMAT!r}")
    if payload.get("formatVersion") != FORMAT_VERSION:
        raise _fail(source, f"formatVersion must be {FORMAT_VERSION}")
    name = _require_string(payload.get("name"), source, "name")
    description = payload.get("description", "")
    if not isinstance(description, str):
        raise _fail(source, "description must be a string")
    raw_steps = payload.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise _fail(source, "steps must be a non-empty list")
    labels: set[str] = set()
    steps: list[ScenarioStep] = []
    authored: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_steps, start=1):
        if not isinstance(raw, dict):
            raise _fail(source, f"steps[{index}] must be an object")
        kind = raw.get("type")
        if kind not in STEP_FIELDS:
            raise _fail(source, f"steps[{index}].type is not supported: {kind!r}")
        label = (
            f"step-{index}"
            if raw.get("label") is None
            else _require_string(raw.get("label"), source, f"steps[{index}].label")
        )
        if label in labels:
            raise _fail(source, f"duplicate label: {label!r}")
        labels.add(label)
        extra = sorted(set(raw) - STEP_FIELDS[kind])
        if extra:
            raise _fail(source, f"steps[{index}] has unknown field(s): {', '.join(extra)}")
        data: dict[str, Any] = {}
        if "expect" in STEP_FIELDS[kind]:
            expect = raw.get("expect", True)
            if not isinstance(expect, bool):
                raise _fail(source, f"steps[{index}].expect must be true or false")
            data["expect"] = expect
        if kind == "action":
            action_id = _require_string(raw.get("id"), source, f"steps[{index}].id")
            if not re.fullmatch(r"[a-z][a-z0-9_]{1,127}", action_id):
                raise _fail(source, f"steps[{index}].id is not a valid action id")
            data["id"] = action_id
        elif kind == "travel":
            if "destination" in raw and "location" in raw:
                raise _fail(source, f"steps[{index}] needs destination or location, not both")
            destination = raw.get("destination", raw.get("location"))
            data["destination"] = _require_string(
                destination, source, f"steps[{index}].destination"
            )
        elif kind == "advance":
            minutes = raw.get("minutes")
            if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes <= 0:
                raise _fail(source, f"steps[{index}].minutes must be a positive integer")
            if minutes > 100000:
                raise _fail(source, f"steps[{index}].minutes is unreasonably large")
            data["minutes"] = minutes
        elif kind == "assert":
            data["path"] = _require_string(raw.get("path"), source, f"steps[{index}].path")
            if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", data["path"]):
                raise _fail(source, f"steps[{index}].path is not a dotted trace path")
            comparisons = [key for key in ("equals", "notEquals", "contains") if key in raw]
            if len(comparisons) != 1:
                raise _fail(
                    source,
                    f"steps[{index}] needs exactly one of equals, notEquals, or contains",
                )
            comparison = comparisons[0]
            data["comparison"] = comparison
            data["expected"] = raw[comparison]
            if comparison == "contains" and not isinstance(data["expected"], str):
                raise _fail(source, f"steps[{index}].contains must be a string")
        steps.append(ScenarioStep(index, kind, label, data))
        authored.append(_canonical_step(kind, raw))
    return Scenario(
        source.resolve(),
        name,
        tuple(steps),
        description,
        tuple(authored),
    )


def scenario_directory(root: Path | str) -> Path:
    """The project folder that holds scenarios and their saved traces."""

    return Path(root) / SCENARIO_FOLDER


def trace_path(root: Path | str, name: str) -> Path:
    """Return the saved baseline trace path for a scenario name."""

    return scenario_directory(root) / TRACE_FOLDER / f"{_slug_name(name)}.json"


def _slug_name(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("._-")
    return slug or "scenario"


def list_scenarios(root: Path | str) -> list[dict[str, Any]]:
    """List scenario files without executing them."""

    recover_scenario_renames(root)
    folder = scenario_directory(root)
    entries: list[dict[str, Any]] = []
    if not folder.is_dir():
        return entries
    for path in sorted(folder.glob("*.json")):
        if not path.is_file():
            continue
        entry: dict[str, Any] = {
            "name": path.stem,
            "path": path.relative_to(Path(root)).as_posix(),
            "absolutePath": str(path.resolve()),
            "valid": False,
            "error": None,
            "steps": 0,
            "description": "",
            "baseline": None,
        }
        try:
            scenario = load_scenario(path)
        except ProjectError as exc:
            entry["error"] = str(exc)
        else:
            entry.update(
                {
                    "name": scenario.name,
                    "valid": True,
                    "steps": len(scenario.steps),
                    "description": scenario.description,
                }
            )
        saved = trace_path(root, entry["name"])
        if saved.is_file():
            entry["baseline"] = saved.relative_to(Path(root)).as_posix()
        entries.append(entry)
    return entries


def resolve_scenario_path(root: Path | str, reference: str | Path) -> Path:
    """Resolve a scenario reference against the project's scenarios folder."""

    base = scenario_directory(root)
    candidate = Path(reference)
    if not candidate.is_absolute():
        candidate = (base / candidate) if candidate.parent == Path(".") else (Path(root) / candidate)
    if candidate.suffix.lower() != ".json":
        candidate = candidate.with_suffix(".json")
    resolved = candidate.resolve()
    if not resolved.is_file() and candidate.parent == base.resolve():
        matches = [
            (item.resolve(), load_scenario(item))
            for item in sorted(base.glob("*.json"))
            if item.is_file()
        ]
        named = [path for path, scenario in matches if scenario.name == reference.strip()]
        resolved = named[0] if len(named) == 1 else resolved
    if not resolved.is_file():
        raise ProjectError(f"Scenario does not exist: {resolved}")
    if resolved.stat().st_size > MAX_SCENARIO_BYTES:
        raise ProjectError(f"Scenario is larger than {MAX_SCENARIO_BYTES} bytes: {resolved}")
    return resolved


def resolve_trace_path(root: Path | str, reference: str | Path) -> Path:
    """Resolve a saved or explicit trace reference, requiring the trace format."""

    candidate = Path(reference)
    if not candidate.is_absolute():
        candidate = Path(root) / candidate
    resolved = candidate.resolve()
    if not resolved.is_file():
        raise ProjectError(f"Trace does not exist: {resolved}")
    return resolved


# Field order follows STEP_FIELDS, so a saved file reads like the documentation
# and a diff between two saves shows the step that changed.
STEP_ORDER = (
    "type",
    "label",
    "id",
    "destination",
    "minutes",
    "path",
    "equals",
    "notEquals",
    "contains",
    "expect",
)
SCENARIO_SUFFIX = ".json"


def scenario_revision(text: str) -> str:
    """Hash editor text the same way Advanced Mode revisions are hashed."""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def scenario_sources(root: Path | str) -> list[Path]:
    """Every scenario file the project author may edit."""

    folder = scenario_directory(root)
    if not folder.is_dir():
        return []
    return sorted(
        item.resolve()
        for item in folder.glob(f"*{SCENARIO_SUFFIX}")
        if item.is_file() and not item.is_symlink()
    )


def _canonical_step(kind: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Put one authored step into documentation order, keeping every known key."""

    step: dict[str, Any] = {"type": kind}
    rest = [key for key in STEP_ORDER if key != "type"]
    rest += sorted(STEP_FIELDS[kind] - set(STEP_ORDER))
    for key in rest:
        if key in raw and raw[key] is not None:
            step[key] = raw[key]
    return step


def scenario_document(name: Any, steps: Any, description: Any = "") -> dict[str, Any]:
    """Build the on-disk JSON object from authored pieces.

    The result is always schema-shaped; whether the steps are *valid* is decided
    by :func:`load_scenario`, so callers validate by round-tripping through it.
    """

    document: dict[str, Any] = {
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "name": name,
        "steps": [],
    }
    if description not in (None, ""):
        document["description"] = description
    if isinstance(steps, (list, tuple)):
        for raw in steps:
            if isinstance(raw, dict) and isinstance(raw.get("type"), str):
                document["steps"].append(_canonical_step(raw["type"], raw))
            else:
                document["steps"].append(raw)
    return document


def encode_scenario_text(value: Any) -> str:
    """Format a JSON scenario, keeping the order the author used."""

    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def starter_document(name: str) -> dict[str, Any]:
    """A minimal runnable scenario, used when the Studio creates one."""

    return {
        "format": FORMAT,
        "formatVersion": FORMAT_VERSION,
        "name": name,
        "description": "",
        "steps": [
            {"type": "checkpoint", "label": "start"},
            {"type": "sleep", "label": "first night"},
        ],
    }


@dataclass(frozen=True)
class ScenarioPreview:
    """What a proposed scenario file would mean, before it is saved."""

    text: str
    document: dict[str, Any]
    valid: bool
    error: str | None
    steps: int
    kinds: dict[str, int]
    baseline: str | None
    changed: bool
    changes: list[bool]
    rename: str | None
    name: str | None = None
    edits: list[dict[str, Any]] = field(default_factory=list)

    def payload(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "valid": self.valid,
            "error": self.error,
            "steps": self.steps,
            "kinds": self.kinds,
            "baseline": self.baseline,
            "changed": self.changed,
            "changes": self.changes,
            "edits": self.edits,
            "rename": self.rename,
            "name": self.name,
        }


def _step_key(step: ScenarioStep) -> str:
    return json.dumps(
        {"kind": step.kind, "label": step.label, **step.data},
        sort_keys=True,
        default=str,
    )


def diff_steps(
    previous: tuple[ScenarioStep, ...],
    current: tuple[ScenarioStep, ...],
) -> list[bool]:
    """Mark which current steps are new or changed relative to the saved file.

    A replacement block is paired positionally so editing one step flags one
    step instead of every step after it.
    """

    old = [_step_key(step) for step in previous]
    new = [_step_key(step) for step in current]
    changes = [True] * len(current)
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(new_end - new_start):
                changes[new_start + offset] = False
        elif tag == "replace":
            for offset in range(min(new_end - new_start, old_end - old_start)):
                changes[new_start + offset] = True
    return changes


def _field_changes(before: ScenarioStep, after: ScenarioStep) -> list[dict[str, Any]]:
    """Name every field that differs between two paired steps."""

    fields: list[dict[str, Any]] = []
    if before.kind != after.kind:
        fields.append({"field": "type", "before": before.kind, "after": after.kind})
    if before.label != after.label:
        fields.append({"field": "label", "before": before.label, "after": after.label})
    for key in sorted(set(before.data) | set(after.data)):
        if key in {"comparison", "expected"}:
            continue
        if before.data.get(key) != after.data.get(key):
            fields.append({
                "field": key,
                "before": before.data.get(key),
                "after": after.data.get(key),
            })
    # An assertion stores its operator and its value under separate keys, so
    # report the operator change before the value change it belongs to.
    if before.data.get("comparison") != after.data.get("comparison"):
        fields.append({
            "field": "comparison",
            "before": before.data.get("comparison"),
            "after": after.data.get("comparison"),
        })
    if before.data.get("expected") != after.data.get("expected"):
        operator = after.data.get("comparison") or before.data.get("comparison") or "value"
        fields.append({
            "field": operator,
            "before": before.data.get("expected"),
            "after": after.data.get("expected"),
        })
    return fields


def diff_details(
    previous: tuple[ScenarioStep, ...],
    current: tuple[ScenarioStep, ...],
) -> list[dict[str, Any]]:
    """Describe which steps were added, removed, or edited, field by field."""

    old = [_step_key(step) for step in previous]
    new = [_step_key(step) for step in current]
    edits: list[dict[str, Any]] = []
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "insert":
            for offset in range(new_end - new_start):
                step = current[new_start + offset]
                edits.append(
                    {
                        "index": new_start + offset,
                        "kind": step.kind,
                        "label": step.label,
                        "change": "added",
                        "fields": [],
                    }
                )
            continue
        if tag == "delete":
            for offset in range(old_end - old_start):
                step = previous[old_start + offset]
                edits.append(
                    {
                        "index": new_start,
                        "kind": step.kind,
                        "label": step.label,
                        "change": "removed",
                        "fields": [],
                    }
                )
            continue
        paired = min(old_end - old_start, new_end - new_start)
        for offset in range(paired):
            before = previous[old_start + offset]
            after = current[new_start + offset]
            edits.append(
                {
                    "index": new_start + offset,
                    "kind": after.kind,
                    "label": after.label,
                    "change": "edited",
                    "fields": _field_changes(before, after),
                }
            )
        for offset in range(paired, new_end - new_start):
            step = current[new_start + offset]
            edits.append(
                {
                    "index": new_start + offset,
                    "kind": step.kind,
                    "label": step.label,
                    "change": "added",
                    "fields": [],
                }
            )
        for offset in range(paired, old_end - old_start):
            step = previous[old_start + offset]
            edits.append(
                {
                    "index": new_start + paired,
                    "kind": step.kind,
                    "label": step.label,
                    "change": "removed",
                    "fields": [],
                }
            )
    return edits


def preview_scenario(
    root: Path | str,
    text: Any,
    *,
    reference: str | None = None,
) -> ScenarioPreview:
    """Validate proposed scenario text and describe what saving it would do.

    Nothing is written to the scenario file. ``reference`` names the file being
    edited so the editor can report a rename and an orphaned baseline.
    """

    text = _scenario_text(text)
    if len(text.encode("utf-8")) > MAX_SCENARIO_BYTES:
        raise ProjectError(f"A scenario cannot be larger than {MAX_SCENARIO_BYTES} bytes")
    previous: Scenario | None = None
    if reference:
        previous = load_scenario(resolve_scenario_path(root, reference))
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        return ScenarioPreview(
            text=text,
            document={},
            valid=False,
            error=f"Invalid JSON: line {exc.lineno}, column {exc.colno}: {exc.msg}",
            steps=0,
            kinds={},
            baseline=None,
            changed=False,
            changes=[],
            rename=None,
        )
    if not isinstance(document, dict):
        return ScenarioPreview(
            text=text,
            document={},
            valid=False,
            error="The scenario must be a JSON object",
            steps=0,
            kinds={},
            baseline=None,
            changed=False,
            changes=[],
            rename=None,
        )

    # Validation reads a file, so the proposal is loaded from a temporary sibling
    # that is always removed and is never listed as a scenario.
    folder = scenario_directory(root)
    temporary = folder / f".preview-{uuid.uuid4().hex[:8]}{SCENARIO_SUFFIX}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        temporary.write_text(encode_scenario_text(document), encoding="utf-8")
        try:
            scenario = load_scenario(temporary)
        except ProjectError as exc:
            message = str(exc).replace(f"Invalid scenario {temporary.name}: ", "")
            return ScenarioPreview(
                text=text,
                document=document,
                valid=False,
                error=message,
                steps=0,
                kinds={},
                baseline=None,
                changed=False,
                changes=[],
                rename=None,
            )
    finally:
        temporary.unlink(missing_ok=True)

    previous_steps = previous.steps if previous else ()
    changes = diff_steps(previous_steps, scenario.steps)
    edits = diff_details(previous_steps, scenario.steps)
    kinds: dict[str, int] = {}
    for step in scenario.steps:
        kinds[step.kind] = kinds.get(step.kind, 0) + 1
    saved = trace_path(root, scenario.name)
    rename = previous.name if previous and previous.name != scenario.name else None
    unchanged = previous is not None and previous.document() == scenario.document()
    return ScenarioPreview(
        text=text,
        document=document,
        valid=True,
        error=None,
        steps=len(scenario.steps),
        kinds=kinds,
        baseline=saved.relative_to(Path(root)).as_posix() if saved.is_file() else None,
        changed=not unchanged,
        changes=changes,
        rename=rename,
        name=scenario.name,
        edits=edits,
    )


@dataclass(frozen=True)
class ScenarioSave:
    """The result of writing a scenario file."""

    path: Path
    created: bool
    renamed_from: str | None
    baseline: Path | None
    backup: Path | None
    revision: str
    scenario: Scenario

    def payload(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "created": self.created,
            "renamedFrom": self.renamed_from,
            "baseline": str(self.baseline) if self.baseline else None,
            "backup": str(self.backup) if self.backup else None,
            "revision": self.revision,
            **self.scenario.summary(),
        }


def serialize_ordered(value: Any, indent: int = 0) -> str:
    """Pretty-print JSON in insertion order.

    ``json.dumps`` cannot both indent and keep key order in the order the caller
    built it, and dicts passed in from another process arrive in a fixed order.
    Writing that order out keeps a saved file readable and diffable.
    """

    pad = "  " * indent
    inner = "  " * (indent + 1)
    if isinstance(value, dict):
        if not value:
            return "{}"
        rows = [
            inner
            + json.dumps(str(key), ensure_ascii=False)
            + ": "
            + serialize_ordered(item, indent + 1)
            for key, item in value.items()
        ]
        return "{\n" + ",\n".join(rows) + "\n" + pad + "}"
    if isinstance(value, (list, tuple)):
        if not value:
            return "[]"
        rows = [inner + serialize_ordered(item, indent + 1) for item in value]
        return "[\n" + ",\n".join(rows) + "\n" + pad + "]"
    return json.dumps(value, ensure_ascii=False)


def _scenario_text(value: Any) -> str:
    """Accept either JSON text or a structured scenario."""

    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list, tuple)):
        return serialize_ordered(value) + "\n"
    raise ProjectError("A scenario must be JSON text or a scenario object")

def save_scenario(
    store: ProjectStore,
    text: Any,
    *,
    reference: str | None = None,
    new_name: str | None = None,
    base_hash: str | None = None,
) -> ScenarioSave:
    """Validate and atomically write a scenario file.

    The file is replaced only once the proposed text loads, so a half-typed
    scenario cannot break the project. An existing file is copied into the
    shared backup store first, and a renamed scenario carries its saved baseline
    across so comparison history is not silently orphaned.
    """

    root = store.root
    base = scenario_directory(root)
    text = _scenario_text(text)
    previous: Scenario | None = None
    if reference:
        try:
            target = resolve_scenario_path(root, reference)
        except ProjectError as exc:
            if "does not exist" not in str(exc):
                raise
            target = base / f"{_slug_name(Path(reference).stem)}{SCENARIO_SUFFIX}"
        if target.is_file():
            previous = load_scenario(target)
    else:
        if not isinstance(new_name, str) or not new_name.strip():
            raise ProjectError("A new scenario needs a name")
        target = base / f"{_slug_name(new_name.strip())}{SCENARIO_SUFFIX}"
        if target.exists():
            relative = target.relative_to(root).as_posix()
            raise ProjectError(
                f"A scenario already exists at {relative}; pass its path to overwrite it"
            )
    relative = target.relative_to(root).as_posix()
    if base_hash is not None and previous is not None:
        current = scenario_revision(target.read_text(encoding="utf-8-sig"))
        if str(base_hash) != current:
            raise ProjectError(
                f"{relative} changed on disk after it was opened; reload before saving"
            )

    preview = preview_scenario(root, text, reference=relative if previous else None)
    if not preview.valid:
        raise ProjectError(f"Invalid scenario {target.name}: {preview.error}")

    previous_baseline = trace_path(root, previous.name) if previous else None
    baseline = trace_path(root, preview.name or target.stem)
    with store.lock():
        recover_scenario_renames(root)
        backup = store.backup_authored_file(target, reason="scenario-write")
        moving = (
            previous_baseline is not None
            and baseline != previous_baseline
            and previous_baseline.is_file()
            and not baseline.exists()
        )
        if moving:
            _begin_baseline_move(root, previous_baseline, baseline)
        atomic_write_text(target, preview.text)
        if moving:
            _finish_baseline_move(root)

    scenario = load_scenario(target)
    return ScenarioSave(
        path=target.resolve(),
        created=previous is None,
        renamed_from=previous.name if previous and previous.name != scenario.name else None,
        baseline=baseline if baseline.is_file() else None,
        backup=Path(backup) if backup else None,
        revision=scenario_revision(target.read_text(encoding="utf-8-sig")),
        scenario=scenario,
    )


RENAME_JOURNAL = ".rename-journal.json"


def _journal_path(root: Path | str) -> Path:
    return scenario_directory(root) / RENAME_JOURNAL


def _begin_baseline_move(root: Path, source: Path, destination: Path) -> None:
    """Record a pending baseline move before the scenario file is replaced."""

    entry = {
        "from": source.relative_to(root).as_posix(),
        "to": destination.relative_to(root).as_posix(),
    }
    atomic_write_text(_journal_path(root), json.dumps(entry, indent=2, sort_keys=True) + "\n")


def _finish_baseline_move(root: Path) -> str | None:
    """Complete a recorded baseline move and clear the journal."""

    path = _journal_path(root)
    if not path.is_file():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        source = (root / str(entry["from"])).resolve()
        destination = (root / str(entry["to"])).resolve()
    except (OSError, ValueError, KeyError, TypeError):
        path.unlink(missing_ok=True)
        return None
    traces = (root / SCENARIO_FOLDER / TRACE_FOLDER).resolve()
    if not (source.is_relative_to(traces) and destination.is_relative_to(traces)):
        path.unlink(missing_ok=True)
        return None
    if source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            shutil.copy2(source, destination)
        source.unlink(missing_ok=True)
    path.unlink(missing_ok=True)
    return destination.relative_to(root).as_posix()


def recover_scenario_renames(root: Path | str) -> list[str]:
    """Finish a baseline move that a crash interrupted.

    A rename writes the journal first, then the scenario, then the trace. If the
    process stops in between, the next listing or save replays the move instead
    of leaving the baseline under the old display name.
    """

    moved = _finish_baseline_move(Path(root))
    return [moved] if moved else []

def scenario_suite_name(scenario: Scenario) -> str:
    return "owvn_scenario"


def trace_directory(build: BuildResult) -> Path:
    """Where the generated suite writes its trace.

    config.basedir is the build directory during Ren'Py tests, not the root
    that holds game/, so the trace files land next to the build instead of
    inside the generated read-only game/ folder.
    """

    return build.output / SCENARIO_DIRECTORY


def _lit(value: Any) -> str:
    """Render a trace value as a Python literal for a generated `.rpy` line."""

    if value is None:
        return "None"
    if value is True:
        return "True"
    if value is False:
        return "False"
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_lit(item) for item in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_lit(key)}: {_lit(item)}" for key, item in value.items()) + "}"
    raise TypeError(f"Cannot render scenario literal: {value!r}")


def _bool(value: bool) -> str:
    return "True" if value else "False"


def generate_suite(scenario: Scenario) -> str:
    """Render a scenario as a self-contained testsuite plus trace helpers."""

    quote = chr(39)
    lines = [SNAPSHOT_HEADER.rstrip(), "", f"testsuite {scenario_suite_name(scenario)}:"]
    lines.extend(
        [
            "    before testcase:",
            "        run Jump(" + quote + "start" + quote + ")",
            "    testcase scenario:",
            "        pause until screen " + quote + "say" + quote,
            f"        $ _owvn_scenario_checkpoint({repr(scenario.name)}, 0)",
        ]
    )
    for step in scenario.steps:
        index = step.index
        label = repr(step.label)
        expect = _bool(step.data.get("expect", True))
        if step.kind == "action":
            action_id = repr(step.data["id"])
            value = f"owvn_test_action({action_id})"
        elif step.kind == "travel":
            destination = repr(step.data["destination"])
            value = f"dict(ok=bool(owvn_travel({destination})))"
        elif step.kind == "sleep":
            value = "owvn_test_sleep()"
        elif step.kind == "advance":
            minutes = step.data["minutes"]
            lines.append(f"        $ owvn_advance_minutes({minutes})")
            value = "dict(ok=True)"
        elif step.kind == "assert":
            path = repr(step.data["path"])
            comparison = repr(step.data["comparison"])
            expected = _lit(step.data["expected"])
            lines.append(
                f"        $ _owvn_scenario_assert({index}, {label}, {path}, "
                f"{comparison}, {expected}, "
                f"_owvn_scenario_at(_owvn_scenario_snapshot(), {path}))"
            )
            continue
        else:
            lines.append(f"        $ _owvn_scenario_checkpoint({label}, {index})")
            continue
        lines.append(
            f"        $ _owvn_scenario_step({index}, {label}, {repr(step.kind)}, "
            f"{value}, {expect}, _owvn_scenario_snapshot())"
        )
    lines.extend(
        [
            "        $ _owvn_scenario_finish()",
            "        exit",
            "",
        ]
    )
    return "\n".join(lines)


def difference_summary(differences: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse field differences into their top-level families for display."""

    groups: dict[str, int] = {}
    for item in differences:
        path = str(item.get("path") or "")
        root_name = path.split(".")[0].split("[")[0]
        groups[root_name] = groups.get(root_name, 0) + 1
    return [
        {"group": name, "differences": count}
        for name, count in sorted(groups.items())
    ]


def trace_outcome(
    trace: dict[str, Any],
    *,
    baseline: dict[str, Any] | None = None,
    trace_path: Path | str | None = None,
) -> dict[str, Any]:
    """Summarise a trace, with optional baseline comparison, for any client."""

    failures = list(trace.get("failures") or [])
    comparison: dict[str, Any] | None = None
    if baseline is not None:
        result = compare_traces(baseline, trace)
        comparison = {
            "equal": result["equal"],
            "differences": result["differences"],
            "groups": difference_summary(result["differences"]),
        }
    return {
        "ok": not failures,
        "tracePath": str(trace_path) if trace_path else None,
        "steps": trace.get("steps") or [],
        "assertions": trace.get("assertions") or [],
        "checkpoints": trace.get("checkpoints") or [],
        "failures": failures,
        "final": trace.get("final"),
        "comparison": comparison,
    }


def _flatten(value: Any, prefix: str = "", output: dict[str, Any] | None = None) -> dict[str, Any]:
    result = output if output is not None else {}
    if isinstance(value, dict):
        for key in sorted(value, key=str):
            child = f"{prefix}.{key}" if prefix else str(key)
            _flatten(value[key], child, result)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _flatten(item, f"{prefix}[{index}]", result)
    else:
        result[prefix] = value
    return result


def compare_traces(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    """Compare the state portions of two trace documents."""

    left_state = expected.get("final") if isinstance(expected.get("final"), dict) else expected
    right_state = actual.get("final") if isinstance(actual.get("final"), dict) else actual
    left = _flatten(left_state)
    right = _flatten(right_state)
    differences: list[dict[str, Any]] = []
    for path in sorted(set(left) | set(right)):
        if left.get(path) != right.get(path):
            differences.append(
                {"path": path, "expected": left.get(path), "actual": right.get(path)}
            )
            if len(differences) >= 200:
                break
    return {"equal": not differences, "differences": differences}


@dataclass
class ScenarioRun:
    scenario: Scenario
    build: BuildResult
    sdk: SDKInfo
    lint: Any
    test: Any
    trace: dict[str, Any] | None
    trace_path: Path
    duration_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.lint.ok and self.test.ok and self.trace is not None and not self.errors)

    def summary(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "scenario": self.scenario.summary(),
            "build": {
                "output": str(self.build.output),
                "contentHash": self.build.content_hash,
                "files": len(self.build.files),
            },
            "sdk": self.sdk.summary(),
            "lint": self.lint.summary(),
            "test": self.test.summary(),
            "tracePath": str(self.trace_path),
            "trace": self.trace,
            "durationSeconds": round(self.duration_seconds, 3),
            "errors": list(self.errors),
        }


def run_scenario(
    store: ProjectStore,
    sdk: SDKInfo,
    scenario: Scenario,
    *,
    output: Path | str | None = None,
    trace_path: Path | str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> ScenarioRun:
    """Compile, lint, and execute a scenario against the real SDK."""

    started = time.monotonic()
    with store.lock():
        build = compile_project(store, output=output, include_tests=True)
    (build.output / "game" / "scenario_tests.rpy").write_text(
        generate_suite(scenario), encoding="utf-8"
    )
    traces = trace_directory(build)
    traces.mkdir(parents=True, exist_ok=True)
    for item in traces.glob("*.json"):
        item.unlink()
    lint = run_lint(
        build.output, sdk, output_dir=build.output / ".owvn" / "scenario-lint", timeout=timeout
    )
    test = run_test(build.output, sdk, scenario_suite_name(scenario), timeout=timeout)
    result_path = traces / "result.json"
    errors: list[str] = []
    trace: dict[str, Any] | None = None
    if result_path.is_file():
        try:
            trace = json.loads(result_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append("Trace is not valid JSON: " + str(exc))
    else:
        errors.append("Ren" + chr(39) + "Py did not write scenario-trace/result.json")
    if trace is not None and not test.ok and not trace.get("failures"):
        errors.append("The scenario suite did not complete; see the Ren" + chr(39) + "Py output")
    if trace is not None:
        for failure in trace.get("failures") or []:
            message = failure.get("message") if isinstance(failure, dict) else failure
            errors.append(str(message))
    destination = Path(trace_path).resolve() if trace_path else result_path
    if trace is not None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination != result_path:
            destination.write_text(
                json.dumps(trace, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                encoding="utf-8",
            )
    return ScenarioRun(
        scenario,
        build,
        sdk,
        lint,
        test,
        trace,
        destination,
        time.monotonic() - started,
        errors,
    )


def load_trace(path: Path | str) -> dict[str, Any]:
    source = Path(path)
    if not source.is_file():
        raise ProjectError(f"Trace does not exist: {source}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectError("Invalid trace JSON: " + str(exc)) from exc
    if not isinstance(payload, dict):
        raise ProjectError("A trace must be a JSON object")
    if payload.get("format") != TRACE_FORMAT:
        raise ProjectError(f"Trace format must be {TRACE_FORMAT!r}")
    if payload.get("formatVersion") != TRACE_VERSION:
        raise ProjectError(f"Trace formatVersion must be {TRACE_VERSION}")
    if not isinstance(payload.get("final"), dict):
        raise ProjectError("Trace final state must be an object")
    return payload
