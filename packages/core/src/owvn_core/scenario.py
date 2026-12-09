from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .compiler import BuildResult, compile_project
from .errors import ProjectError
from .sdk import SDKInfo, run_lint, run_test
from .store import ProjectStore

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

    def summary(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "name": self.name,
            "description": self.description,
            "steps": len(self.steps),
        }


STEP_FIELDS = {
    "action": {"type", "label", "id", "expect"},
    "travel": {"type", "label", "destination", "location", "expect"},
    "sleep": {"type", "label", "expect"},
    "advance": {"type", "label", "minutes", "expect"},
    "assert": {"type", "label", "path", "equals", "notEquals", "contains"},
    "checkpoint": {"type", "label"},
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
    return Scenario(source.resolve(), name, tuple(steps), description)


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
