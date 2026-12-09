from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Sequence

from . import (
    __version__,
    ai as ai_support,
    codeintel as code_support,
    paths,
    scenario as scenario_support,
    search as search_support,
)
from .compiler import build_summary, compile_project, generated_suites
from .doctor import run_doctor
from .errors import OWVNError, ValidationFailure
from .localization import export_localization
from .models import Dialogue
from .protocol import catalog
from .schema_export import export_schemas
from .sdk import detect_sdk, find_sdk, launch_game, run_lint, run_test
from .store import ProjectStore


def _print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True))


def _print_warnings(store: ProjectStore) -> None:
    for issue in store.issues:
        if issue.severity == "warning":
            print(issue.format())


def _require_custom_code_trust(store: ProjectStore, args: argparse.Namespace) -> None:
    files = store.custom_code_files()
    if files and not getattr(args, "trust_custom_code", False):
        listing = ", ".join(files[:5])
        more = f" (+{len(files) - 5} more)" if len(files) > 5 else ""
        raise OWVNError(
            "This project contains custom executable code: " + listing + more + ". "
            "Review it, then re-run with --trust-custom-code."
        )


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.path)
    name = args.name or target.name
    store = ProjectStore.create(target, name=name)
    summary = store.summary()
    if args.json:
        _print_json(summary)
    else:
        print(f"Created {summary['name']} at {store.root}")
        print(f"Project id: {summary['id']}")
        print(f"Next: owvn validate \"{store.root}\"")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    summary = store.summary()
    if args.json:
        _print_json(summary)
    else:
        _print_warnings(store)
        counts = summary["counts"]
        print(
            f"OK {summary['name']} | {counts['characters']} characters, "
            f"{counts['locations']} locations, {counts['variables']} variables, "
            f"{counts['dialogues']} dialogues, {counts['events']} events, "
            f"{counts['scenes']} scenes, {counts['endings']} endings, "
            f"{counts['schedules']} schedules, {counts['encounters']} encounters, "
            f"{counts['actions']} actions, {counts['clues']} clues, "
            f"{counts['quests']} quests, {counts['items']} items, "
            f"{counts['relationships']} relationships, {counts['sprites']} sprites | "
            f"theme {summary['themeName']} | {summary['assets']['total']} assets"
        )
    return 0


def cmd_asset_import(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    with store.lock():
        asset = store.import_asset(
            args.source,
            name=args.name,
            kind=args.kind,
            tags=args.tags,
            description=args.description,
        )
    if args.json:
        _print_json({"asset": asset.model_dump(by_alias=True, mode="json")})
    else:
        print(f"Imported {asset.name} ({asset.kind}) -> {asset.path}")
        print(f"Asset id: {asset.id}")
    return 0


def cmd_asset_remove(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    with store.lock():
        asset = store.delete_asset(args.id)
    if args.json:
        _print_json({"deleted": asset.model_dump(by_alias=True, mode="json")})
    else:
        print(f"Removed {asset.name} ({asset.path})")
    return 0


def cmd_asset_list(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    assets = [asset.model_dump(by_alias=True, mode="json") for asset in store.assets.assets]
    if args.json:
        _print_json({"assets": assets})
    else:
        if not assets:
            print("No assets registered.")
        for asset in assets:
            print(f"{asset['id']}  {asset['kind']:<5}  {asset['path']}  {asset['name']}")
    return 0


def cmd_backup_list(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    backups = store.list_backups()
    if args.json:
        _print_json({"backups": backups})
    else:
        if not backups:
            print("No backups yet.")
        for item in backups:
            print(
                f"{item['name']}  {item['reason']}  "
                f"{item['created']}  {len(item['files'])} files  {item['size']} bytes"
            )
    return 0


def cmd_backup_restore(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    with store.lock():
        result = store.restore_backup(args.name, files=args.file or None)
    if args.json:
        _print_json(result)
    else:
        print(f"Restored {len(result['restored'])} file(s) from {result['backup']}")
        print(f"Recovery snapshot: {result['recoverySnapshot']}")
    return 0


def cmd_backup_preview(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = store.preview_backup(args.name, files=args.file or None)
    if args.json:
        _print_json(result)
    else:
        print(f"Backup {result['backup']}: {len(result['files'])} file(s)")
        for item in result["files"]:
            print(f"  {item['action']:<9}  {item['path']}  ({item['size']} bytes)")
        print(
            f"Creates {result['creates']} | updates {result['updates']} | "
            f"unchanged {result['unchanged']}"
        )
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = store.audit()
    if args.json:
        _print_json(result)
    else:
        for issue in result["issues"]:
            location = f" [{issue['path']}]" if issue["path"] else ""
            print(f"{issue['severity'].upper()} {issue['code']}{location}: {issue['message']}")
        counts = result["counts"]
        print(
            f"Audit: {'OK' if result['ok'] else 'FAIL'} | "
            f"{counts['errors']} error(s), {counts['warnings']} warning(s) | "
            f"{result['assets']['referenced']}/{result['assets']['registered']} assets referenced"
        )
    return 0 if result["ok"] else 1


def cmd_protocol(args: argparse.Namespace) -> int:
    payload = catalog()
    if args.json:
        _print_json(payload)
    else:
        print(
            f"RPC protocol {payload['protocolVersion']} | "
            f"project schema {payload['schemaVersions']['project']} | "
            f"{len(payload['methods'])} methods"
        )
        print("Capabilities: " + ", ".join(payload["capabilities"]))
        for item in payload["methods"]:
            params = ", ".join(f"{name}: {kind}" for name, kind in item["params"].items())
            print(f"  {item['name']}({params}) -> {item['result']}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    result = run_doctor(root=Path(args.root) if args.root else None, sdk=args.sdk, project=args.project)
    if args.json:
        _print_json(result)
    else:
        for check in result["checks"]:
            print(f"{check['status'].upper():4}  {check['label']}: {check['detail']}")
        counts = result["counts"]
        print(f"Doctor: {'OK' if result['ok'] else 'FAIL'} | {counts['pass']} passed, {counts['warn']} warning(s), {counts['fail']} failed")
    return 0 if result["ok"] else 1


def cmd_compile(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    with store.lock():
        result = compile_project(
            store,
            output=args.output,
            include_tests=not args.release,
            force=args.force,
        )
    summary = build_summary(result)
    if args.json:
        _print_json(summary)
    else:
        _print_warnings(store)
        print(f"Built {result.output}")
        print(f"Content hash: {result.content_hash}")
        print(f"Files: {summary['files']} | tests: {'included' if result.include_tests else 'excluded'}")
    return 0


def cmd_localization_export(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = export_localization(store.bundle, args.output, language=args.language)
    if args.json:
        _print_json(result)
    else:
        _print_warnings(store)
        print(f"Exported {result['lineCount']} lines to {result['csv']}")
        print(f"JSON: {result['json']}")
    return 0


def cmd_localization_preview(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = store.preview_localization(args.file, language=args.language or None)
    if args.json:
        _print_json(result)
    else:
        print(
            f"{result['translatedCount']}/{result['lineCount']} translated, "
            f"{result['missingCount']} missing, {result['extraCount']} extra, "
            f"{result['duplicateCount']} duplicate, {result['changedCount']} changed"
        )
        for item in result["invalid"]:
            print(f"invalid row {item['index']}: {item['message']}")
        for line_id in result["duplicate"]:
            print(f"duplicate lineId: {line_id}")
    return 0 if result["ok"] else 1


def cmd_localization_import(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = store.import_localization(args.file, language=args.language or None)
    if args.json:
        _print_json(result)
    else:
        _print_warnings(store)
        print(
            f"Imported {result['preview']['translatedCount']} {result['language']} lines "
            f"into {result['path']}"
        )
        if result["backup"]:
            print(f"Backup: {result['backup']}")
    return 0


def _search_request(args: argparse.Namespace, *, replacement: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "query": args.query,
        "caseSensitive": bool(args.case_sensitive),
        "wholeWord": bool(args.whole_word),
        "regex": bool(args.regex),
        "kinds": list(args.kind or []),
    }
    if replacement:
        payload["replacement"] = args.replacement
    return payload


def _print_match(item: dict[str, Any]) -> None:
    snippet = (
        item["before"].replace("\n", " ")
        + item["match"]
        + item["after"].replace("\n", " ")
    )
    line = f"line {item['lineId']} " if item["lineId"] else ""
    marker = "" if item["replaceable"] else f" [{item['reason']}]"
    print(f"  {line}{item['path']}{marker}")
    print(f"    ...{snippet}...")


def cmd_search(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    options = search_support.options_from_payload(_search_request(args, replacement=False))
    result = search_support.search(store, options, limit=args.limit)
    if args.json:
        _print_json(result)
        return 0
    _print_warnings(store)
    print(
        f"{result['matchCount']} match(es) in {result['documentCount']} document(s)"
        + (" (truncated)" if result["truncated"] else "")
    )
    for document in result["documents"]:
        print(f"\n{document['kindLabel']}: {document['name']} ({document['document']})")
        for item in document["matches"]:
            _print_match(item)
    return 0


def cmd_refactor(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    options = search_support.options_from_payload(_search_request(args, replacement=True))
    if args.apply:
        plan = search_support.plan_refactor(store, options)
        result = search_support.apply_plan(store, plan)
        if args.json:
            _print_json(result)
            return 0
        _print_warnings(store)
        print(
            f"Applied {result['contentVersion']} revision with "
            f"{len(result['files'])} file(s); backup: {result['backupName']}"
        )
        return 0
    preview = search_support.preview_refactor(store, options)
    if args.json:
        _print_json(preview)
        return 0
    _print_warnings(store)
    print(
        f"{preview['replacementCount']} replacement(s) in "
        f"{preview['changedDocumentCount']} document(s)"
        + (" (truncated)" if preview["truncated"] else "")
    )
    for change in preview["changes"]:
        print(f"\n{change['kindLabel']}: {change['name']} ({change['document']})")
        print(f"  {change['path']} x{change['count']}")
        print(f"    - {change['before']}")
        print(f"    + {change['after']}")
    for issue in preview["issues"]:
        print(issue["severity"].upper() + " " + issue["code"] + ": " + issue["message"])
    print("Preview only. Re-run with --apply to write it." if preview["applicable"] else "No applicable changes.")
    return 0


def cmd_code_files(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    files = code_support.index_files(store)
    if args.json:
        _print_json({"files": files})
        return 0
    print(f"{len(files)} code file(s)")
    for item in files:
        flag = "editable" if item["editable"] else "read-only"
        print(f" {item['path']}  [{item['owner']}/{item['language']}] {flag}")
    return 0


def cmd_code_search(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.search_code(
        store,
        args.query,
        case_sensitive=bool(args.case_sensitive),
        whole_word=bool(args.whole_word),
        regex=bool(args.regex),
        owners=list(args.owner or []) or None,
        limit=args.limit,
    )
    if args.json:
        _print_json(result)
        return 0
    print(
        f"{result['totalMatchCount']} match(es) in {result['fileCount']} file(s)"
        + (" (truncated)" if result["truncated"] else "")
    )
    for item in result["files"]:
        for match in item["matches"]:
            print(f" {item['path']}:{match['line']}:{match['column']}  {match['preview'].strip()}")
    return 0


def cmd_code_diagnostics(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.project_diagnostics(store, paths=list(args.path or []) or None)
    if args.json:
        _print_json(result)
        return 0 if result["summary"]["blocking"] == 0 else 1
    summary = result["summary"]
    print(
        f"{summary['diagnostics']} diagnostic(s): "
        f"{summary['errors']} error(s), {summary['warnings']} warning(s), {summary['infos']} info"
    )
    for issue in result["diagnostics"]:
        print(f"{issue['severity'].upper():7} {issue['path']}:{issue['line']}:{issue['column']} "
              f"{issue['code']} {issue['message']}")
    return 0 if summary["blocking"] == 0 else 1


def _code_position(args: argparse.Namespace) -> tuple[int, int]:
    return int(args.line), int(args.column)


def cmd_code_defs(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    line, column = _code_position(args)
    result = code_support.definitions(store, args.path, line, column)
    if args.json:
        _print_json(result)
        return 0 if result["locations"] else 1
    print(f"symbol: {result['symbol'] or '(none)'}")
    for item in result["locations"]:
        print(f" {item['path']}:{item['line']}:{item['column']}  {item['lineText'].strip()}")
    return 0 if result["locations"] else 1


def cmd_code_refs(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    line, column = _code_position(args)
    result = code_support.references(store, args.path, line, column)
    if args.json:
        _print_json(result)
        return 0
    print(f"symbol: {result['symbol'] or '(none)'} -> {len(result['locations'])} reference(s)")
    for item in result["locations"]:
        print(f" {item['path']}:{item['line']}:{item['column']}  {item['lineText'].strip()}")
    return 0


def cmd_code_map(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.relationship_map(store)
    if args.json:
        _print_json(result)
        return 0
    for item in result["records"]:
        print(
            f" {item['kind']:14} {item['recordId']:20} {item['source']}"
            f" -> {item['generatedData'] or '-'} | {item['generatedScript'] or '-'}"
        )
    return 0


def cmd_code_read(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.read_file(store, args.path)
    if args.json:
        _print_json(result)
        return 0
    print(result["text"], end="" if result["text"].endswith("\n") else "\n")
    return 0

def cmd_code_changes_list(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    records = code_support.list_change_sets(store)
    if args.json:
        _print_json({"changeSets": records})
        return 0
    print(f"{len(records)} change set(s)")
    for item in records:
        summary = item["summary"]
        print(
            f" {item['name']} {item['createdAt']} "
            f"{summary['created']} create / {summary['updated']} update / "
            f"{summary['deleted']} delete"
        )
    return 0

def cmd_code_changes_show(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.show_change_set(store, args.change_set)
    if args.json:
        _print_json(result)
        return 0
    print(f"change set: {result['name']}")
    for file in result["files"]:
        print(f"\n{file['action']} {file['path']} [{file['owner']}]")
        print(file["diff"] or "(no textual diff)")
    return 0

def _load_change_spec(path: str) -> Any:
    source = Path(path)
    if not source.is_file():
        raise OWVNError(f"Change specification does not exist: {path}")
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise OWVNError(f"Invalid change specification JSON: {exc}") from exc
    entries = payload.get("files") if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        raise OWVNError("Change specification must be a list or an object with a files list")
    return entries

def cmd_code_changes_preview(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    preview = code_support.preview_change_set(store, _load_change_spec(args.changes))
    if args.json:
        _print_json(preview)
        return 0 if preview["applicable"] else 1
    print(
        f"{preview['summary']['fileCount']} file(s) · "
        f"{preview['summary']['created']} create · {preview['summary']['updated']} update · "
        f"{preview['summary']['deleted']} delete · {preview['summary']['conflictCount']} conflict"
    )
    for file in preview["files"]:
        print(f"\n{file['action']} {file['path']} [{file['owner']}]")
        print(file["diff"] or "(no textual diff)")
    for conflict in preview["conflicts"]:
        print(f"{conflict['path']}: {conflict['message']}", file=sys.stderr)
    return 0 if preview["applicable"] else 1

def cmd_code_changes_apply(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    preview = code_support.preview_change_set(store, _load_change_spec(args.changes))
    if not preview["applicable"]:
        for conflict in preview["conflicts"]:
            print(f"{conflict['path']}: {conflict['message']}", file=sys.stderr)
        print("Change set has conflicts or no changes", file=sys.stderr)
        return 1
    applied = code_support.apply_change_set(store, preview)
    if args.json:
        _print_json(applied)
        return 0
    print(f"applied {len(applied['files'])} file(s); backup: {applied['backup'] or '(none)'}")
    return 0

def cmd_code_changes_undo(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    result = code_support.revert_change_set(
        store, args.change_set, files=list(args.file or []) or None, apply=bool(args.apply)
    )
    if args.json:
        _print_json(result)
        return 0 if result["applicable"] else 1
    if result["applicable"]:
        print("Revert is applicable" if not args.apply else "Reverted selected files")
    for conflict in result["conflicts"]:
        print(f"{conflict['path']}: {conflict['message']}", file=sys.stderr)
    return 0 if result["applicable"] else 1

def cmd_lint(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    _require_custom_code_trust(store, args)
    with store.lock():
        result = compile_project(store, output=args.output, include_tests=True)
    sdk = find_sdk(args.sdk)
    lint = run_lint(result.output, sdk, timeout=args.timeout)
    if args.json:
        _print_json({"build": build_summary(result), "sdk": sdk.summary(), "lint": lint.summary()})
    else:
        print(f"Ren'Py {sdk.version}")
        print(f"Lint: {'PASS' if lint.ok else 'FAIL'} ({lint.report_path})")
        if lint.report:
            print(lint.report.rstrip())
        if lint.diagnostics:
            print("Diagnostics:")
            for item in lint.diagnostics:
                print("  " + item.format())
    if not lint.ok:
        if lint.stdout.strip():
            print(lint.stdout, file=sys.stderr)
        if lint.stderr.strip():
            print(lint.stderr, file=sys.stderr)
        return 1
    return 0


def _scenario_root(args: argparse.Namespace) -> Path:
    """Use a project when one is given, so names resolve inside scenarios/."""

    reference = args.scenario_file
    if args.project:
        reference = scenario_support.resolve_scenario_path(args.project, reference)
    return Path(reference)


def cmd_scenario_list(args: argparse.Namespace) -> int:
    root = Path(args.project or ".")
    entries = scenario_support.list_scenarios(root)
    if args.json:
        _print_json({"project": str(root.resolve()), "scenarios": entries})
        return 0
    if not entries:
        print(f"No scenarios in {scenario_support.scenario_directory(root)}")
        return 0
    for entry in entries:
        status = "valid" if entry["valid"] else "invalid"
        baseline = "baseline" if entry["baseline"] else "-"
        print(f"{entry['name']}: {entry['steps']} steps, {status}, {baseline}")
        if entry["error"]:
            print("  " + entry["error"])
    return 0


def cmd_scenario_validate(args: argparse.Namespace) -> int:
    scenario = scenario_support.load_scenario(_scenario_root(args))
    if args.json:
        _print_json(scenario.summary())
    else:
        print(f"Scenario: {scenario.name}")
        print(f"Steps: {len(scenario.steps)}")
        print(f"File: {scenario.path}")
    return 0


def cmd_scenario_run(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    _require_custom_code_trust(store, args)
    scenario = scenario_support.load_scenario(_scenario_root(args))
    sdk = find_sdk(args.sdk)
    baseline = scenario_support.trace_path(store.root, scenario.name)
    if args.save_baseline and args.trace:
        raise OWVNError("--save-baseline and --trace cannot be combined")
    target = args.trace or (str(baseline) if args.save_baseline else None)
    previous = baseline if not args.save_baseline and baseline.is_file() else None
    run = scenario_support.run_scenario(
        store,
        sdk,
        scenario,
        output=args.output,
        trace_path=target,
        timeout=args.timeout,
    )
    comparison = None
    if previous is not None and run.trace is not None:
        comparison = scenario_support.compare_traces(
            scenario_support.load_trace(previous), run.trace
        )
    if args.json:
        _print_json(
            {
                **run.summary(),
                "savedBaseline": args.save_baseline,
                "comparison": comparison,
            }
        )
    else:
        print(f"Ren'Py {sdk.version}")
        print(f"Scenario: {scenario.name} ({len(scenario.steps)} steps)")
        print(f"Lint: {'PASS' if run.lint.ok else 'FAIL'}")
        print(f"Trace: {'PASS' if run.ok else 'FAIL'} ({run.trace_path})")
        if run.trace:
            trace = run.trace
            print(
                f"Steps: {len(trace.get('steps') or [])} "
                f"Assertions: {len(trace.get('assertions') or [])} "
                f"Checkpoints: {len(trace.get('checkpoints') or [])} "
                f"(planned {len(scenario.steps)})"
            )
        for error in run.errors:
            print("  " + error)
        if args.save_baseline:
            print(f"Baseline saved: {run.trace_path}")
        elif previous is not None and comparison is not None:
            if comparison["equal"]:
                print(f"Baseline: match ({previous})")
            else:
                print(
                    f"Baseline: {len(comparison['differences'])} difference(s) "
                    f"({previous})"
                )
                for item in comparison["differences"][:20]:
                    print(
                        f"  {item['path']}: expected {item['expected']!r}, "
                        f"actual {item['actual']!r}"
                    )
        if not run.ok and run.test.stdout.strip():
            print(run.test.stdout.rstrip(), file=sys.stderr)
        if not run.ok and run.test.stderr.strip():
            print(run.test.stderr.rstrip(), file=sys.stderr)
    return 0 if run.ok else 1


def cmd_scenario_compare(args: argparse.Namespace) -> int:
    expected = scenario_support.load_trace(args.expected)
    actual = scenario_support.load_trace(args.actual)
    comparison = scenario_support.compare_traces(expected, actual)
    if args.json:
        _print_json(
            {
                "expected": str(Path(args.expected).resolve()),
                "actual": str(Path(args.actual).resolve()),
                **comparison,
            }
        )
    elif comparison["equal"]:
        print("Traces match")
    else:
        print(f"Traces differ in {len(comparison['differences'])} field(s)")
        for item in comparison["differences"]:
            print(f"  {item['path']}: expected {item['expected']!r}, actual {item['actual']!r}")
    return 0 if comparison["equal"] else 1


def _scenario_edited_text(args: argparse.Namespace) -> str:
    """Read replacement scenario text from a file, or stdin with -."""

    if args.file == "-":
        return sys.stdin.read()
    path = Path(args.file)
    if not path.is_file():
        raise OWVNError(f"Scenario text file does not exist: {path}")
    return path.read_text(encoding="utf-8-sig")


def cmd_scenario_preview(args: argparse.Namespace) -> int:
    root = Path(args.project)
    reference = args.scenario_file or args.save_as
    preview = scenario_support.preview_scenario(
        root,
        _scenario_edited_text(args),
        reference=reference,
    )
    if args.json:
        _print_json(preview.payload())
        return 0 if preview.valid else 1
    if not preview.valid:
        print(f"Invalid scenario: {preview.error}")
        return 1
    kinds = ", ".join(f"{kind} {count}" for kind, count in sorted(preview.kinds.items()))
    print(f"Valid: {preview.steps} step(s) ({kinds})")
    if preview.rename:
        print(f"Renaming from {preview.rename!r} would move its saved baseline")
    if not preview.changed and reference:
        print("No changes")
    elif reference:
        edited = sum(1 for flag in preview.changes if flag)
        print(f"{edited} step(s) added or changed")
    return 0


def cmd_scenario_save(args: argparse.Namespace) -> int:
    root = Path(args.project)
    store = ProjectStore(root)
    store.load()
    reference = args.scenario_file or args.save_as
    saved = scenario_support.save_scenario(
        store,
        _scenario_edited_text(args),
        reference=reference if args.scenario_file else None,
        new_name=None if args.scenario_file else args.save_as,
    )
    relative = saved.path.relative_to(store.root).as_posix()
    if args.json:
        _print_json({**saved.payload(), "path": relative})
    else:
        verb = "Created" if saved.created else "Saved"
        print(f"{verb} {relative}: {len(saved.scenario.steps)} step(s)")
        if saved.renamed_from:
            print(f"  renamed from {saved.renamed_from!r}")
        if saved.baseline:
            print(f"  baseline: {saved.baseline.relative_to(store.root).as_posix()}")
        if saved.backup:
            print(f"  backup: {saved.backup.relative_to(store.root).as_posix()}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    _require_custom_code_trust(store, args)
    with store.lock():
        result = compile_project(store, output=args.output, include_tests=True)
    sdk = find_sdk(args.sdk)
    suites = generated_suites(result.output) if args.suite == "all" else [args.suite]
    if not suites:
        suites = ["owvn_foundation", "owvn_ui"]
    tests = [run_test(result.output, sdk, suite, timeout=args.timeout) for suite in suites]
    ok = all(test.ok for test in tests)
    if args.json:
        _print_json({
            "build": build_summary(result),
            "sdk": sdk.summary(),
            "tests": [{"suite": suite, **test.summary()} for suite, test in zip(suites, tests)],
        })
    else:
        print(f"Ren'Py {sdk.version}")
        for suite, test in zip(suites, tests):
            print(f"Tests: {'PASS' if test.ok else 'FAIL'} ({suite})")
            if test.stdout.strip():
                print(test.stdout.rstrip())
            if test.stderr.strip():
                print(test.stderr.rstrip(), file=sys.stderr)
            if test.diagnostics:
                print("Diagnostics:")
                for item in test.diagnostics:
                    print("  " + item.format())
    return 0 if ok else 1


def cmd_serve(args: argparse.Namespace) -> int:
    from .rpc import serve

    return serve(sdk=args.sdk)


def cmd_launch(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    _require_custom_code_trust(store, args)
    with store.lock():
        result = compile_project(store, output=args.output, include_tests=False)
    sdk = find_sdk(args.sdk)
    process = launch_game(result.output, sdk)
    if args.json:
        _print_json({"pid": process.pid, "output": str(result.output), "sdk": sdk.summary()})
    else:
        print(f"Launched Ren'Py {sdk.version} (pid {process.pid}) from {result.output}")
    if args.wait:
        return process.wait()
    return 0


def cmd_sdk_detect(args: argparse.Namespace) -> int:
    info = detect_sdk(args.sdk)
    if args.json:
        _print_json(info.summary())
    else:
        print(f"Ren'Py {info.version}")
        print(f"SDK: {info.root}")
        print(f"Python: {info.python}")
    return 0


def cmd_schema_export(args: argparse.Namespace) -> int:
    written = export_schemas(args.output)
    if args.json:
        _print_json({"written": [str(path) for path in written]})
    else:
        print(f"Wrote {len(written)} schema files to {Path(args.output).resolve()}")
    return 0


def _ai_provider_from_args(args: argparse.Namespace):
    api_key = ""
    env_name = getattr(args, "api_key_env", None)
    if env_name:
        api_key = os.environ.get(env_name, "")
        if not api_key:
            raise ai_support.AIInputError(f"Environment variable {env_name} is not set")
    return ai_support.provider_from_params(
        {
            "baseUrl": args.base_url or os.environ.get("OWVN_AI_BASE_URL") or ai_support.DEFAULT_AI_BASE_URL,
            "model": args.model or os.environ.get("OWVN_AI_MODEL") or "",
            "apiKey": api_key,
            "temperature": args.temperature,
            "maxTokens": args.max_tokens,
            "timeout": args.timeout,
        }
    )


def cmd_ai_status(args: argparse.Namespace) -> int:
    provider = _ai_provider_from_args(args)
    result = ai_support.status_payload(provider)
    if args.json:
        _print_json(result)
    elif result["ok"]:
        print(f"AI endpoint ready at {result['baseUrl']} ({result['latencyMs']} ms)")
        print(f"Selected model: {result['model'] or '(none loaded)'}")
        for model in result["models"]:
            print(f"  {model}")
    else:
        print(f"AI endpoint unavailable: {result.get('error', 'unknown error')}", file=sys.stderr)
    return 0 if result["ok"] else 1


def cmd_ai_draft(args: argparse.Namespace) -> int:
    provider = _ai_provider_from_args(args)
    store = ProjectStore.open(args.project)
    before = store.project.content_version
    draft = ai_support.draft_dialogue(
        store,
        prompt=args.prompt,
        title=args.title,
        provider=provider,
    )
    if store.project.content_version != before:
        raise ai_support.AIUnavailable("The project changed while the AI was drafting; try again")
    applied = False
    if args.apply:
        record = Dialogue.model_validate(draft["record"])
        with store.lock():
            if store.project.content_version != before:
                raise ai_support.AIUnavailable("The project changed while the AI was drafting; try again")
            if any(item.id == record.id for item in store.bundle.dialogues):
                raise ai_support.AIUnavailable(f"Dialogue already exists: {record.id}")
            store.save_record("dialogues", record)
        applied = True
    result = {**draft, "applied": applied}
    if args.json:
        _print_json(result)
    else:
        print(f"{draft['action'].title()} {draft['kind']}/{draft['targetId']}: {draft['record']['name']}")
        print(draft["summary"])
        for warning in draft["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
        for node in draft["record"]["nodes"]:
            if node.get("type") == "say":
                print(f"  {node.get('speaker') or 'narrator'}: {node.get('text', '')}")
        if applied:
            print(f"Created dialogue {draft['targetId']}.")
        else:
            print("Preview only. Re-run with --apply to write this dialogue.")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    store = ProjectStore.open(args.project)
    _print_json(store.summary())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="owvn",
        description="Open World Visual Novel Builder headless CLI",
    )
    parser.add_argument("--version", action="version", version=f"owvn {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="Create a starter project")
    init.add_argument("path")
    init.add_argument("--name")
    init.add_argument("--json", action="store_true")
    init.set_defaults(func=cmd_init)

    validate = subparsers.add_parser("validate", help="Validate authored content")
    validate.add_argument("project", nargs="?", default=".")
    validate.add_argument("--json", action="store_true")
    validate.set_defaults(func=cmd_validate)

    audit = subparsers.add_parser("audit", help="Report project warnings and asset integrity")
    audit.add_argument("project", nargs="?", default=".")
    audit.add_argument("--json", action="store_true")
    audit.set_defaults(func=cmd_audit)

    asset = subparsers.add_parser("asset", help="Import, list, or remove presentation assets")
    asset_sub = asset.add_subparsers(dest="asset_command", required=True)
    asset_import = asset_sub.add_parser("import", help="Copy a file into assets/ and register it")
    asset_import.add_argument("project", nargs="?", default=".")
    asset_import.add_argument("source")
    asset_import.add_argument("--name")
    asset_import.add_argument("--kind", choices=["image", "audio", "font", "other"])
    asset_import.add_argument("--tags", nargs="*", default=[])
    asset_import.add_argument("--description", default="")
    asset_import.add_argument("--json", action="store_true")
    asset_import.set_defaults(func=cmd_asset_import)
    asset_remove = asset_sub.add_parser("remove", help="Remove a registered asset and its file")
    asset_remove.add_argument("project", nargs="?", default=".")
    asset_remove.add_argument("id")
    asset_remove.add_argument("--json", action="store_true")
    asset_remove.set_defaults(func=cmd_asset_remove)
    asset_list = asset_sub.add_parser("list", help="List registered assets")
    asset_list.add_argument("project", nargs="?", default=".")
    asset_list.add_argument("--json", action="store_true")
    asset_list.set_defaults(func=cmd_asset_list)

    backup = subparsers.add_parser("backup", help="List, preview, or restore authored-file backups")
    backup_sub = backup.add_subparsers(dest="backup_command", required=True)
    backup_list = backup_sub.add_parser("list", help="List recoverable backups")
    backup_list.add_argument("project", nargs="?", default=".")
    backup_list.add_argument("--json", action="store_true")
    backup_list.set_defaults(func=cmd_backup_list)
    backup_restore = backup_sub.add_parser(
        "restore", help="Restore selected files from a backup: restore NAME [--project PATH]"
    )
    backup_restore.add_argument("name")
    backup_restore.add_argument("--project", default=".", help="Project directory (default: current directory)")
    backup_restore.add_argument(
        "--file",
        action="append",
        help="Backup-relative file to restore; repeat for several. Defaults to all.",
    )
    backup_restore.add_argument("--json", action="store_true")
    backup_restore.set_defaults(func=cmd_backup_restore)
    backup_preview = backup_sub.add_parser(
        "preview", help="Compare a backup with the current project without restoring"
    )
    backup_preview.add_argument("name")
    backup_preview.add_argument("--project", default=".", help="Project directory (default: current directory)")
    backup_preview.add_argument(
        "--file",
        action="append",
        help="Backup-relative file to compare; repeat for several. Defaults to all.",
    )
    backup_preview.add_argument("--json", action="store_true")
    backup_preview.set_defaults(func=cmd_backup_preview)

    compile_parser = subparsers.add_parser("compile", help="Generate a Ren'Py build")
    compile_parser.add_argument("project", nargs="?", default=".")
    compile_parser.add_argument("--output")
    compile_parser.add_argument("--release", action="store_true", help="Exclude generated testcases")
    compile_parser.add_argument("--force", action="store_true", help="Replace hand-edited build output")
    compile_parser.add_argument("--json", action="store_true")
    compile_parser.set_defaults(func=cmd_compile)

    lint = subparsers.add_parser("lint", help="Build and run Ren'Py lint")
    lint.add_argument("project", nargs="?", default=".")
    lint.add_argument("--output")
    lint.add_argument("--sdk")
    lint.add_argument("--timeout", type=float, default=180.0)
    lint.add_argument(
        "--trust-custom-code",
        action="store_true",
        help="Allow lint to execute .py/.rpy files under custom/",
    )
    lint.add_argument("--json", action="store_true")
    lint.set_defaults(func=cmd_lint)

    test = subparsers.add_parser("test", help="Build and run Ren'Py testcases")
    test.add_argument("project", nargs="?", default=".")
    test.add_argument("--output")
    test.add_argument("--sdk")
    test.add_argument(
        "--suite",
        default="all",
        help="Suite name, or 'all' for every generated suite",
    )
    test.add_argument("--timeout", type=float, default=120.0)
    test.add_argument(
        "--trust-custom-code",
        action="store_true",
        help="Allow tests to execute .py/.rpy files under custom/",
    )
    test.add_argument("--json", action="store_true")
    test.set_defaults(func=cmd_test)


    scenario_parser = subparsers.add_parser(
        "scenario", help="Validate, run, or compare reproducible scenario traces"
    )
    scenario_sub = scenario_parser.add_subparsers(dest="scenario_command", required=True)

    scenario_list = scenario_sub.add_parser("list", help="List project scenarios and baselines")
    scenario_list.add_argument("project", nargs="?", default=".")
    scenario_list.add_argument("--json", action="store_true")
    scenario_list.set_defaults(func=cmd_scenario_list)

    scenario_validate = scenario_sub.add_parser("validate", help="Validate a scenario file")
    scenario_validate.add_argument("scenario_file")
    scenario_validate.add_argument(
        "project", nargs="?", help="Project root used to resolve relative names"
    )
    scenario_validate.add_argument("--json", action="store_true")
    scenario_validate.set_defaults(func=cmd_scenario_validate)

    scenario_run = scenario_sub.add_parser("run", help="Run a scenario against the real SDK")
    scenario_run.add_argument("project", nargs="?", default=".")
    scenario_run.add_argument("scenario_file")
    scenario_run.add_argument("--output")
    scenario_run.add_argument("--sdk")
    scenario_run.add_argument("--trace")
    scenario_run.add_argument("--timeout", type=float, default=180.0)
    scenario_run.add_argument(
        "--save-baseline",
        action="store_true",
        help="Store this trace as scenarios/traces/<name>.json",
    )
    scenario_run.add_argument(
        "--trust-custom-code",
        action="store_true",
        help="Allow the scenario to execute .py/.rpy files under custom/",
    )
    scenario_run.add_argument("--json", action="store_true")
    scenario_run.set_defaults(func=cmd_scenario_run)

    scenario_preview = scenario_sub.add_parser(
        "preview", help="Validate replacement scenario text without saving it"
    )
    scenario_preview.add_argument("project")
    scenario_preview.add_argument("scenario_file", nargs="?")
    scenario_preview.add_argument("--file", required=True, help="Replacement JSON, or - for stdin")
    scenario_preview.add_argument("--save-as", help="Name for a new scenario")
    scenario_preview.add_argument("--json", action="store_true")
    scenario_preview.set_defaults(func=cmd_scenario_preview)

    scenario_save = scenario_sub.add_parser("save", help="Validate, back up, and write a scenario")
    scenario_save.add_argument("project")
    scenario_save.add_argument("scenario_file", nargs="?")
    scenario_save.add_argument("--file", required=True, help="Replacement JSON, or - for stdin")
    scenario_save.add_argument("--save-as", help="Name for a new scenario")
    scenario_save.add_argument("--json", action="store_true")
    scenario_save.set_defaults(func=cmd_scenario_save)
    scenario_compare = scenario_sub.add_parser("compare", help="Compare two trace files")
    scenario_compare.add_argument("expected")
    scenario_compare.add_argument("actual")
    scenario_compare.add_argument("--json", action="store_true")
    scenario_compare.set_defaults(func=cmd_scenario_compare)
    protocol_parser = subparsers.add_parser("protocol", help="Print the stable JSON-RPC catalog")
    protocol_parser.add_argument("--json", action="store_true")
    protocol_parser.set_defaults(func=cmd_protocol)

    doctor_parser = subparsers.add_parser("doctor", help="Check the toolchain and optional project")
    doctor_parser.add_argument("--root", help="Source checkout to inspect (default: detect from cwd)")
    doctor_parser.add_argument("--sdk", help="Ren'Py SDK root (default: RENPY_SDK)")
    doctor_parser.add_argument("--project", help="Project to validate and audit")
    doctor_parser.add_argument("--json", action="store_true")
    doctor_parser.set_defaults(func=cmd_doctor)

    serve_parser = subparsers.add_parser("serve", help="Run the JSON-RPC sidecar over stdio")
    serve_parser.add_argument("--sdk")
    serve_parser.set_defaults(func=cmd_serve)

    launch = subparsers.add_parser("launch", help="Build and launch the game")
    launch.add_argument("project", nargs="?", default=".")
    launch.add_argument("--output")
    launch.add_argument("--sdk")
    launch.add_argument("--wait", action="store_true")
    launch.add_argument(
        "--trust-custom-code",
        action="store_true",
        help="Allow launch to execute .py/.rpy files under custom/",
    )
    launch.add_argument("--json", action="store_true")
    launch.set_defaults(func=cmd_launch)

    sdk_parser = subparsers.add_parser("sdk", help="Inspect the external Ren'Py SDK")
    sdk_sub = sdk_parser.add_subparsers(dest="sdk_command", required=True)
    detect = sdk_sub.add_parser("detect", help="Detect and verify Ren'Py 8.5.3")
    detect.add_argument("--sdk", required=True)
    detect.add_argument("--json", action="store_true")
    detect.set_defaults(func=cmd_sdk_detect)

    schema_parser = subparsers.add_parser("schema", help="Export JSON Schemas")
    schema_sub = schema_parser.add_subparsers(dest="schema_command", required=True)
    export = schema_sub.add_parser("export", help="Write schemas to a directory")
    export.add_argument("--output", default=str(paths.schema_output_dir()))
    export.add_argument("--json", action="store_true")
    export.set_defaults(func=cmd_schema_export)

    localization = subparsers.add_parser(
        "localization", help="Export localizable dialogue, choice, action, and clue prose"
    )
    localization_sub = localization.add_subparsers(dest="localization_command", required=True)
    localization_export = localization_sub.add_parser(
        "export", help="Write CSV and JSON translation catalogs"
    )
    localization_export.add_argument("project", nargs="?", default=".")
    localization_export.add_argument("--output", default="localization")
    localization_export.add_argument("--language", default="en")
    localization_export.add_argument("--json", action="store_true")
    localization_export.set_defaults(func=cmd_localization_export)
    localization_preview = localization_sub.add_parser(
        "preview", help="Compare a translated CSV or JSON file without writing"
    )
    localization_preview.add_argument("project", nargs="?", default=".")
    localization_preview.add_argument("file")
    localization_preview.add_argument("--language")
    localization_preview.add_argument("--json", action="store_true")
    localization_preview.set_defaults(func=cmd_localization_preview)
    localization_import = localization_sub.add_parser(
    "import", help="Validate, back up, and apply a translated catalog"
    )
    localization_import.add_argument("project", nargs="?", default=".")
    localization_import.add_argument("file")
    localization_import.add_argument("--language")
    localization_import.add_argument("--json", action="store_true")
    localization_import.set_defaults(func=cmd_localization_import)

    search_parser = subparsers.add_parser(
        "search", help="Search authored content across the project"
    )
    search_parser.add_argument("query")
    search_parser.add_argument("project", nargs="?", default=".")
    search_parser.add_argument("--case-sensitive", action="store_true")
    search_parser.add_argument("--whole-word", action="store_true")
    search_parser.add_argument("--regex", action="store_true")
    search_parser.add_argument(
        "--kind",
        action="append",
        choices=sorted(search_support.DOCUMENT_LABELS),
        help="Restrict to a content kind (repeatable)",
    )
    search_parser.add_argument(
        "--limit",
        type=int,
        default=search_support.MAX_MATCHES,
    )
    search_parser.add_argument("--json", action="store_true")
    search_parser.set_defaults(func=cmd_search)

    refactor_parser = subparsers.add_parser(
        "refactor", help="Preview or apply a project-wide replacement"
    )
    refactor_parser.add_argument("query")
    refactor_parser.add_argument("replacement")
    refactor_parser.add_argument("project", nargs="?", default=".")
    refactor_parser.add_argument("--case-sensitive", action="store_true")
    refactor_parser.add_argument("--whole-word", action="store_true")
    refactor_parser.add_argument("--regex", action="store_true")
    refactor_parser.add_argument(
        "--kind",
        action="append",
        choices=sorted(search_support.DOCUMENT_LABELS),
        help="Restrict to a content kind (repeatable)",
    )
    refactor_parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the previewed replacement with a backup",
    )
    refactor_parser.add_argument("--json", action="store_true")
    refactor_parser.set_defaults(func=cmd_refactor)

    code_parser = subparsers.add_parser("code", help="Read-only code intelligence for project sources")
    code_sub = code_parser.add_subparsers(dest="code_command", required=True)
    code_files = code_sub.add_parser("files", help="List project code files")
    code_files.add_argument("project", nargs="?", default=".")
    code_files.add_argument("--json", action="store_true")
    code_files.set_defaults(func=cmd_code_files)
    code_search = code_sub.add_parser("search", help="Search project code")
    code_search.add_argument("query")
    code_search.add_argument("project", nargs="?", default=".")
    code_search.add_argument("--case-sensitive", action="store_true")
    code_search.add_argument("--whole-word", action="store_true")
    code_search.add_argument("--regex", action="store_true")
    code_search.add_argument("--owner", action="append", choices=["custom", "generated", "authored"])
    code_search.add_argument("--limit", type=int, default=code_support.SEARCH_MAX_RESULTS)
    code_search.add_argument("--json", action="store_true")
    code_search.set_defaults(func=cmd_code_search)
    code_diagnostics = code_sub.add_parser("diagnostics", help="Report syntax and validation diagnostics")
    code_diagnostics.add_argument("project", nargs="?", default=".")
    code_diagnostics.add_argument("--path", action="append")
    code_diagnostics.add_argument("--json", action="store_true")
    code_diagnostics.set_defaults(func=cmd_code_diagnostics)
    code_defs = code_sub.add_parser("defs", help="Find definitions for the symbol at a position")
    code_defs.add_argument("path")
    code_defs.add_argument("line", type=int)
    code_defs.add_argument("column", type=int)
    code_defs.add_argument("project", nargs="?", default=".")
    code_defs.add_argument("--json", action="store_true")
    code_defs.set_defaults(func=cmd_code_defs)
    code_refs = code_sub.add_parser("refs", help="Find references to the symbol at a position")
    code_refs.add_argument("path")
    code_refs.add_argument("line", type=int)
    code_refs.add_argument("column", type=int)
    code_refs.add_argument("project", nargs="?", default=".")
    code_refs.add_argument("--json", action="store_true")
    code_refs.set_defaults(func=cmd_code_refs)
    code_map = code_sub.add_parser("map", help="Map authored records to generated files")
    code_map.add_argument("project", nargs="?", default=".")
    code_map.add_argument("--json", action="store_true")
    code_map.set_defaults(func=cmd_code_map)
    code_read = code_sub.add_parser("read", help="Read one project code file")
    code_read.add_argument("path")
    code_read.add_argument("project", nargs="?", default=".")
    code_read.add_argument("--json", action="store_true")
    code_read.set_defaults(func=cmd_code_read)
    code_changes = code_sub.add_parser("changes", help="Review, apply, and revert custom source change sets")
    code_changes_sub = code_changes.add_subparsers(dest="code_changes_command", required=True)
    code_changes_list = code_changes_sub.add_parser("list", help="List applied change sets")
    code_changes_list.add_argument("project", nargs="?", default=".")
    code_changes_list.add_argument("--json", action="store_true")
    code_changes_list.set_defaults(func=cmd_code_changes_list)
    code_changes_show = code_changes_sub.add_parser("show", help="Show one applied change set")
    code_changes_show.add_argument("change_set")
    code_changes_show.add_argument("project", nargs="?", default=".")
    code_changes_show.add_argument("--json", action="store_true")
    code_changes_show.set_defaults(func=cmd_code_changes_show)
    code_changes_preview = code_changes_sub.add_parser("preview", help="Validate and diff a change specification")
    code_changes_preview.add_argument("changes", help="JSON list of {path, text, baseHash, delete} entries")
    code_changes_preview.add_argument("project", nargs="?", default=".")
    code_changes_preview.add_argument("--json", action="store_true")
    code_changes_preview.set_defaults(func=cmd_code_changes_preview)
    code_changes_apply = code_changes_sub.add_parser("apply", help="Apply a reviewed change specification with a backup")
    code_changes_apply.add_argument("changes", help="JSON list of {path, text, baseHash, delete} entries")
    code_changes_apply.add_argument("project", nargs="?", default=".")
    code_changes_apply.add_argument("--json", action="store_true")
    code_changes_apply.set_defaults(func=cmd_code_changes_apply)
    code_changes_undo = code_changes_sub.add_parser("undo", help="Preview or revert files from an applied change set")
    code_changes_undo.add_argument("change_set")
    code_changes_undo.add_argument("project", nargs="?", default=".")
    code_changes_undo.add_argument("--file", action="append")
    code_changes_undo.add_argument("--apply", action="store_true")
    code_changes_undo.add_argument("--json", action="store_true")
    code_changes_undo.set_defaults(func=cmd_code_changes_undo)

    ai_parser = subparsers.add_parser("ai", help="Draft with a local OpenAI-compatible model")
    ai_sub = ai_parser.add_subparsers(dest="ai_command", required=True)

    def add_provider_options(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--base-url", help="OpenAI-compatible /v1 endpoint")
        parser.add_argument("--model", help="Model id; defaults to the endpoint model")
        parser.add_argument("--api-key-env", help="Environment variable holding an API key")
        parser.add_argument("--temperature", type=float, default=0.7)
        parser.add_argument("--max-tokens", type=int, default=800)
        parser.add_argument("--timeout", type=float, default=120.0)
        parser.add_argument("--json", action="store_true")

    ai_status = ai_sub.add_parser("status", help="Probe the endpoint and list models")
    add_provider_options(ai_status)
    ai_status.set_defaults(func=cmd_ai_status)

    ai_draft = ai_sub.add_parser("draft", help="Draft a dialogue, optionally writing it")
    ai_draft.add_argument("project", nargs="?", default=".")
    ai_draft.add_argument("--prompt", required=True, help="What the scene should do")
    ai_draft.add_argument("--title", help="Requested dialogue title")
    ai_draft.add_argument("--apply", action="store_true", help="Write the validated draft")
    add_provider_options(ai_draft)
    ai_draft.set_defaults(func=cmd_ai_draft)
    info = subparsers.add_parser("info", help="Show a machine-readable project summary")
    info.add_argument("project", nargs="?", default=".")
    info.set_defaults(func=cmd_info)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ValidationFailure as exc:
        for issue in exc.issues:
            print(issue.format(), file=sys.stderr)
        return 1
    except (OWVNError, ai_support.AIError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
