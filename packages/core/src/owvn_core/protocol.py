"""Stable JSON-RPC protocol metadata for the headless core.

The catalog is descriptive, not a runtime validator. It is the contract that
Studio, CLI, and future extension clients can inspect before calling methods.
"""

from __future__ import annotations

from typing import Any

from . import __version__
from .migrations import PROJECT_FORMAT_VERSION, RECORD_SCHEMA_VERSION

RPC_PROTOCOL_VERSION = 1

CAPABILITIES = (
    "projects",
    "structured-authoring",
    "compile",
    "lint",
    "renpy-tests",
    "localization-export",
    "localization-import",
    "backup-restore",
    "advanced-custom-edit",
    "project-audit",
    "ai-assisted-authoring",
    "project-search-refactor",
    "recursive-logic",
    "code-intelligence",
    "code-change-sets",
    "editor-navigation",
    "project-diagnostics",
    "gameplay-kernel",
    "scenario-traces",
)

# ``params`` uses descriptive type names rather than a schema language. Each
# call is still validated by the models or explicit checks in the handler.
METHODS: dict[str, dict[str, Any]] = {
    "app.info": {
        "summary": "Application, protocol, schema, and capability information",
        "params": {},
        "result": "AppInfo",
    },
    "rpc.catalog": {
        "summary": "Machine-readable RPC catalog",
        "params": {},
        "result": "RpcCatalog",
    },
    "sdk.detect": {
        "summary": "Detect and validate the external Ren'Py 8.5.3 SDK",
        "params": {"path": "string"},
        "result": "SdkInfo",
    },
    "project.create": {
        "summary": "Create a starter project",
        "params": {"path": "string", "name": "string"},
        "result": "ProjectSnapshot",
    },
    "project.open": {
        "summary": "Open an existing project",
        "params": {"path": "string"},
        "result": "ProjectSnapshot",
    },
    "project.close": {
        "summary": "Close the current project",
        "params": {},
        "result": "null",
    },
    "project.snapshot": {
        "summary": "Return the current project snapshot",
        "params": {},
        "result": "ProjectSnapshot",
    },
    "project.update": {
        "summary": "Update project metadata",
        "params": {"project": "ProjectUpdate"},
        "result": "ProjectSnapshot",
    },
    "project.validate": {
        "summary": "Re-read and validate authored content",
        "params": {},
        "result": "ProjectSnapshot",
    },
    "project.audit": {
        "summary": "Report validation, asset, and recovery warnings without writing",
        "params": {},
        "result": "ProjectAudit",
    },
    "project.search": {
        "summary": "Search authored records, dialogue, conditions, and localization",
        "params": {
            "query": "string",
            "caseSensitive": "boolean?",
            "wholeWord": "boolean?",
            "regex": "boolean?",
            "kinds": "array?",
            "limit": "integer?",
        },
        "result": "SearchResult",
    },
    "project.refactor.preview": {
        "summary": "Preview a validated project-wide replacement without writing",
        "params": {
            "query": "string",
            "replacement": "string",
            "caseSensitive": "boolean?",
            "wholeWord": "boolean?",
            "regex": "boolean?",
            "kinds": "array?",
        },
        "result": "RefactorPreview",
    },
    "project.refactor.apply": {
        "summary": "Apply an approved refactor with one backup and one undoable batch",
        "params": {"token": "string"},
        "result": "RefactorApply",
    },
    "project.refactor.discard": {
        "summary": "Discard a staged refactor preview",
        "params": {"token": "string"},
        "result": "RefactorDiscard",
    },
    "theme.save": {
        "summary": "Persist presentation theme tokens",
        "params": {"theme": "Theme"},
        "result": "ProjectSnapshot",
    },
    "asset.import": {
        "summary": "Copy and register a presentation asset",
        "params": {"source": "string", "name": "string?", "kind": "string?", "tags": "array?", "description": "string?"},
        "result": "ProjectSnapshot",
    },
    "asset.preview": {
        "summary": "Read an imported image or audio asset for preview",
        "params": {"id": "string"},
        "result": "AssetPreview",
    },
    "asset.delete": {
        "summary": "Remove an asset and its file",
        "params": {"id": "string"},
        "result": "ProjectSnapshot",
    },
    "project.compile": {
        "summary": "Generate a Ren'Py build",
        "params": {"output": "string?", "includeTests": "boolean?", "release": "boolean?", "force": "boolean?"},
        "result": "BuildSummary",
    },
    "project.lint": {
        "summary": "Compile and run Ren'Py lint",
        "params": {"sdk": "string?", "output": "string?", "force": "boolean?", "acknowledgeCustomCode": "boolean?"},
        "result": "LintResult",
    },
    "project.test": {
        "summary": "Compile and run generated Ren'Py test suites",
        "params": {"sdk": "string?", "output": "string?", "suite": "string?", "force": "boolean?", "acknowledgeCustomCode": "boolean?"},
        "result": "TestResult",
    },
    "project.launch": {
        "summary": "Compile and launch the game",
        "params": {"sdk": "string?", "output": "string?", "force": "boolean?", "acknowledgeCustomCode": "boolean?"},
        "result": "LaunchResult",
    },
    "project.reveal": {
        "summary": "Reveal a project-relative path in the desktop file manager",
        "params": {"path": "string?"},
        "result": "RevealResult",
    },
    "localization.export": {
        "summary": "Export CSV and JSON localization catalogs",
        "params": {"language": "string?", "output": "string?"},
        "result": "LocalizationExport",
    },
    "localization.preview": {
        "summary": "Compare a translated CSV/JSON file without writing",
        "params": {"path": "string", "language": "string?"},
        "result": "LocalizationPreview",
    },
    "localization.import": {
        "summary": "Back up, validate, and apply a translated catalog",
        "params": {"path": "string", "language": "string?"},
        "result": "LocalizationImport",
    },
    "entity.create": {
        "summary": "Create a structured content record",
        "params": {"kind": "string", "record": "object"},
        "result": "ProjectSnapshot",
    },
    "entity.save": {
        "summary": "Create or replace a structured content record",
        "params": {"kind": "string", "record": "object"},
        "result": "ProjectSnapshot",
    },
    "entity.delete": {
        "summary": "Delete a structured content record",
        "params": {"kind": "string", "id": "string"},
        "result": "ProjectSnapshot",
    },
    "backup.list": {
        "summary": "List recoverable backups, newest first",
        "params": {},
        "result": "BackupList",
    },
    "backup.preview": {
        "summary": "Compare a backup with the current project before restoring",
        "params": {"name": "string", "files": "array?"},
        "result": "BackupPreview",
    },
    "backup.restore": {
        "summary": "Restore selected backup files with rollback",
        "params": {"name": "string", "files": "array?"},
        "result": "BackupRestore",
    },
    "code.files": {
        "summary": "List project code files with owner, language, and revision",
        "params": {},
        "result": "CodeFiles",
    },
    "code.read": {
        "summary": "Read a project code file with its revision",
        "params": {"path": "string"},
        "result": "CodeFile",
    },
    "code.search": {
        "summary": "Search project code by line and column across owners",
        "params": {
            "query": "string",
            "caseSensitive": "boolean?",
            "wholeWord": "boolean?",
            "regex": "boolean?",
            "owners": "array?",
            "limit": "integer?",
        },
        "result": "CodeSearch",
    },
    "code.diagnostics": {
        "summary": "Return local syntax, label, validation, and asset diagnostics",
        "params": {"paths": "array?", "texts": "object?"},
        "result": "CodeDiagnostics",
    },
    "code.definitions": {
        "summary": "Find label, define, image, function, and class definitions",
        "params": {"path": "string", "line": "integer", "column": "integer"},
        "result": "CodeLocations",
    },
    "code.references": {
        "summary": "Find references to the symbol at a source location",
        "params": {"path": "string", "line": "integer", "column": "integer"},
        "result": "CodeLocations",
    },
    "code.relationships": {
        "summary": "Map authored records to generated data and Ren'Py scripts",
        "params": {},
        "result": "CodeRelationships",
    },
    "code.changes.preview": {
        "summary": "Preview a revision-checked multi-file custom source change",
        "params": {"files": "array"},
        "result": "CodeChangePreview",
    },
    "code.changes.apply": {
        "summary": "Apply a previewed code change set with backup and rollback",
        "params": {"token": "string"},
        "result": "CodeChangeApply",
    },
    "code.changes.undo": {
        "summary": "Preview or revert a reviewed code change set",
        "params": {"changeSet": "string", "files": "array?", "apply": "boolean?"},
        "result": "CodeChangeUndo",
    },
    "code.changes.list": {
        "summary": "List reviewed code change sets available for undo",
        "params": {},
        "result": "CodeChangeSets",
    },
    "code.changes.show": {
        "summary": "Show one change set with per-file diffs",
        "params": {"changeSet": "string"},
        "result": "CodeChangeSet",
    },
    "code.changes.discard": {
        "summary": "Discard a staged code change set",
        "params": {"token": "string"},
        "result": "CodeChangeDiscard",
    },
    "advanced.files": {
        "summary": "List generated, authored, and custom text files",
        "params": {},
        "result": "AdvancedFiles",
    },
    "advanced.read": {
        "summary": "Read a text file inside the Advanced Mode boundary",
        "params": {"path": "string"},
        "result": "AdvancedFile",
    },
    "advanced.write": {
        "summary": "Write a custom source file with backup",
        "params": {"path": "string", "text": "string"},
        "result": "AdvancedWrite",
    },
    "advanced.delete": {
        "summary": "Delete a custom source file with backup",
        "params": {"path": "string"},
        "result": "AdvancedDelete",
    },
    "scenario.steps": {
        "summary": "Read a scenario as structured steps plus the editor vocabulary",
        "params": {"name": "string"},
        "result": "ScenarioSteps",
    },
    "scenario.source": {
        "summary": "Read one scenario file as editor text with its revision",
        "params": {"name": "string"},
        "result": "ScenarioSource",
    },
    "scenario.preview": {
        "summary": "Validate scenario text and describe what saving it would change",
        "params": {"name": "string?", "text": "object|string", "baseHash": "string?"},
        "result": "ScenarioPreview",
    },
    "scenario.save": {
        "summary": "Validate, back up, and write a scenario file",
        "params": {"name": "string?", "text": "object|string", "newName": "string?", "baseHash": "string?"},
        "result": "ScenarioSave",
    },
    "scenario.create": {
        "summary": "Create a starter scenario the author can extend",
        "params": {"name": "string"},
        "result": "ScenarioSave",
    },
    "scenario.list": {
        "summary": "List project scenarios with their saved baseline traces",
        "params": {},
        "result": "ScenarioList",
    },
    "scenario.validate": {
        "summary": "Validate one scenario file without running it",
        "params": {"name": "string"},
        "result": "ScenarioSummary",
    },
    "scenario.run": {
        "summary": "Run a scenario against the real SDK and summarise its trace",
        "params": {"name": "string", "sdk": "string?", "trace": "string?", "timeout": "number?", "acknowledgeCustomCode": "boolean?"},
        "result": "ScenarioRun",
    },
    "scenario.compare": {
        "summary": "Compare two traces, or a scenario's run with its saved baseline",
        "params": {"expected": "string?", "actual": "string?", "name": "string?"},
        "result": "TraceComparison",
    },
    "ai.status": {
        "summary": "Probe an OpenAI-compatible AI endpoint and list loaded models",
        "params": {"provider": "AIProvider"},
        "result": "AIStatus",
    },
    "ai.propose": {
        "summary": "Draft a validated content change without writing the project",
        "params": {"operation": "string", "prompt": "string", "title": "string?", "provider": "AIProvider"},
        "result": "AIProposal",
    },
    "ai.apply": {
        "summary": "Apply an explicitly approved AI proposal",
        "params": {"token": "string"},
        "result": "AIApply",
    },
    "ai.discard": {
        "summary": "Discard a staged AI proposal",
        "params": {"token": "string"},
        "result": "AIDiscard",
    },
}


def catalog() -> dict[str, Any]:
    """Return the canonical, JSON-serializable protocol catalog."""

    methods = []
    for name in sorted(METHODS):
        descriptor = METHODS[name]
        methods.append({"name": name, **descriptor})
    return {
        "name": "Open World VN Builder",
        "version": __version__,
        "protocolVersion": RPC_PROTOCOL_VERSION,
        "schemaVersions": {
            "project": PROJECT_FORMAT_VERSION,
            "record": RECORD_SCHEMA_VERSION,
        },
        "capabilities": list(CAPABILITIES),
        "methods": methods,
    }

