from __future__ import annotations

import argparse
import base64
import json
import secrets
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from . import __version__
from . import ai as ai_support
from . import codeintel as code_support
from . import scenario as scenario_support
from . import search as search_support
from .compiler import build_summary, compile_project, generated_suites
from .errors import CompileError, ProjectError, SDKError, ValidationFailure
from .localization import export_localization
from .models import Theme, dump
from .protocol import METHODS, RPC_PROTOCOL_VERSION, catalog
from .sdk import detect_sdk, find_sdk, launch_game, run_lint, run_test
from .store import CONTENT_KINDS, CUSTOM_SUFFIXES, ProjectStore, atomic_write_text
from .validation import issues_from_pydantic, validate_bundle


ADVANCED_ROOTS = {"build", "content", "custom"}
ADVANCED_MAX_BYTES = 512_000
ADVANCED_OWNER = {"build": "generated", "content": "authored", "custom": "custom"}
AI_PROPOSAL_TTL = 900.0
AI_PROPOSAL_LIMIT = 12
REFACTOR_PREVIEW_TTL = 900.0
REFACTOR_PREVIEW_LIMIT = 8
CODE_CHANGE_TTL = 1800.0
CODE_CHANGE_LIMIT = 8


class RpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def _rpc_error(code: int, message: str, data: Any = None) -> RpcError:
    return RpcError(code, message, data)


def _issue_payload(issues) -> list[dict[str, Any]]:
    return [
        {
            "severity": issue.severity,
            "code": issue.code,
            "message": issue.message,
            "path": issue.path,
        }
        for issue in issues
    ]


def _is_positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _trace_target(store: ProjectStore, reference: str) -> Path:
    candidate = Path(reference)
    if not candidate.is_absolute():
        candidate = store.root / candidate
    try:
        return scenario_support.resolve_trace_path(store.root, candidate)
    except ProjectError as exc:
        raise _rpc_error(-32014, str(exc)) from exc


def _exception_data(exc: BaseException) -> Any:
    if isinstance(exc, ValidationFailure):
        return {"issues": _issue_payload(exc.issues)}
    return None


def _advanced_target(
    store: ProjectStore,
    relative: str,
    *,
    writable: bool = False,
) -> tuple[Path, str]:
    """Resolve an Advanced Mode path and enforce its read/write boundary."""

    if not relative or "\x00" in relative:
        raise _rpc_error(-32602, "A file path is required")
    root = store.root.resolve()
    candidate = root / relative
    cursor = candidate
    while cursor != root and root in cursor.parents:
        if cursor.is_symlink() or cursor.is_junction():
            raise _rpc_error(-32005, "Symlinked or junction paths are not available in Advanced Mode")
        cursor = cursor.parent
    path = candidate.resolve()
    if path == root or root not in path.parents:
        raise _rpc_error(-32602, "Path is outside the project")
    parts = path.relative_to(root).parts
    if len(parts) < 2 or parts[0] not in ADVANCED_ROOTS:
        raise _rpc_error(-32006, "Only build/, content/, and custom/ files are available")
    if path.suffix.lower() not in CUSTOM_SUFFIXES:
        raise _rpc_error(-32005, "Only .rpy, .py, .json, .md, and .txt files are supported")
    if writable and (parts[0] != "custom" or path.suffix.lower() not in CUSTOM_SUFFIXES):
        raise _rpc_error(-32006, "Only source files under custom/ can be written")
    return path, Path(*parts).as_posix()


class RpcServer:
    def __init__(self, *, sdk: str | None = None) -> None:
        self.store: ProjectStore | None = None
        self.sdk_path = sdk
        self._ai_proposals: dict[str, dict[str, Any]] = {}
        self._refactor_previews: dict[str, dict[str, Any]] = {}
        self._code_changes: dict[str, dict[str, Any]] = {}

    def close(self) -> None:
        self.store = None
        self._ai_proposals.clear()
        self._refactor_previews.clear()
        self._code_changes.clear()

    def _require_store(self) -> ProjectStore:
        if self.store is None:
            raise _rpc_error(-32002, "No project is open")
        return self.store

    def _snapshot(self) -> dict[str, Any]:
        store = self._require_store()
        project = store.project
        issues = validate_bundle(
            project,
            store.bundle,
            root=store.root,
            theme=store.theme,
            assets=store.assets,
        )
        return {
            "root": str(store.root),
            "project": dump(project),
            "theme": dump(store.theme),
            "assets": dump(store.assets),
            "summary": store.summary(),
            "issues": _issue_payload(issues),
            "entities": {
                kind: [dump(record) for record in getattr(store.bundle, kind)]
                for kind in CONTENT_KINDS
            },
        }

    @staticmethod
    def _require_custom_code_ack(store: ProjectStore, params: dict[str, Any]) -> None:
        files = store.custom_code_files()
        if files and params.get("acknowledgeCustomCode") is not True:
            raise _rpc_error(
                -32013,
                "This project contains custom executable code. Confirm that you trust it "
                "before running lint, tests, or the game.",
                {"count": len(files), "files": files[:20]},
            )

    def _scenario(self, store: ProjectStore, params: dict[str, Any]):
        reference = params.get("name")
        if not isinstance(reference, str) or not reference.strip():
            raise _rpc_error(-32602, "A scenario name or path is required")
        try:
            return scenario_support.load_scenario(
                scenario_support.resolve_scenario_path(store.root, reference.strip())
            )
        except ProjectError as exc:
            raise _rpc_error(-32014, str(exc)) from exc

    def _scenario_report(self, store: ProjectStore, scenario) -> dict[str, Any]:
        baseline = scenario_support.trace_path(store.root, scenario.name)
        kinds: dict[str, int] = {}
        for step in scenario.steps:
            kinds[step.kind] = kinds.get(step.kind, 0) + 1
        return {
            "kinds": dict(sorted(kinds.items())),
            "baseline": baseline.relative_to(store.root).as_posix() if baseline.is_file() else None,
        }

    def _sdk(self, explicit: str | None = None):
        return find_sdk(explicit or self.sdk_path)

    def _provider(self, raw: Any):
        try:
            return ai_support.provider_from_params(raw)
        except ai_support.AIInputError as exc:
            raise _rpc_error(-32602, str(exc)) from exc

    def _purge_ai_proposals(self) -> None:
        now = time.monotonic()
        for token, proposal in list(self._ai_proposals.items()):
            if now - proposal["created"] > AI_PROPOSAL_TTL:
                del self._ai_proposals[token]

    def _purge_refactor_previews(self) -> None:
        now = time.monotonic()
        for token, proposal in list(self._refactor_previews.items()):
            if now - proposal["created"] > REFACTOR_PREVIEW_TTL:
                del self._refactor_previews[token]

    def _purge_code_changes(self) -> None:
        now = time.monotonic()
        for token, proposal in list(self._code_changes.items()):
            if now - proposal["created"] > CODE_CHANGE_TTL:
                del self._code_changes[token]

    def _stage_code_changes(self, preview: dict[str, Any]) -> dict[str, Any]:
        self._purge_code_changes()
        while len(self._code_changes) >= CODE_CHANGE_LIMIT:
            oldest = min(self._code_changes, key=lambda item: self._code_changes[item]["created"])
            del self._code_changes[oldest]
        token = "cd_" + secrets.token_urlsafe(24)
        created = time.monotonic()
        self._code_changes[token] = {
            "preview": preview,
            "created": created,
            "projectRoot": str(self.store.root.resolve()) if self.store else "",
            "projectId": self.store.project.id if self.store else "",
        }
        return {**preview, "token": token}

    def _stage_refactor(
        self, store: ProjectStore, plan: search_support.RefactorPlan
    ) -> dict[str, Any]:
        self._purge_refactor_previews()
        while len(self._refactor_previews) >= REFACTOR_PREVIEW_LIMIT:
            oldest = min(
                self._refactor_previews,
                key=lambda item: self._refactor_previews[item]["created"],
            )
            del self._refactor_previews[oldest]
        token = "rf_" + secrets.token_urlsafe(24)
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        proposal = {
            "plan": plan,
            "created": time.monotonic(),
            "createdAt": created_at,
            "projectRoot": str(store.root.resolve()),
            "projectId": store.project.id,
            "contentVersion": store.project.content_version,
        }
        self._refactor_previews[token] = proposal
        return {
            **plan.preview,
            "token": token,
            "createdAt": created_at,
        }

    def _stage_ai(self, store: ProjectStore, draft: dict[str, Any]) -> dict[str, Any]:
        self._purge_ai_proposals()
        while len(self._ai_proposals) >= AI_PROPOSAL_LIMIT:
            oldest = min(self._ai_proposals, key=lambda item: self._ai_proposals[item]["created"])
            del self._ai_proposals[oldest]
        token = "ai_" + secrets.token_urlsafe(24)
        proposal = {
            **draft,
            "token": token,
            "created": time.monotonic(),
            "createdAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "projectRoot": str(store.root.resolve()),
            "projectId": store.project.id,
            "contentVersion": store.project.content_version,
        }
        self._ai_proposals[token] = proposal
        return self._public_ai_proposal(proposal)

    @staticmethod
    def _public_ai_proposal(proposal: dict[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in proposal.items() if key not in {"created", "projectRoot"}}

    def handle(self, method: str, params: dict[str, Any] | None) -> Any:
        params = params or {}
        if method == "app.info":
            return {
                "name": "Open World VN Builder",
                "version": __version__,
                "protocolVersion": RPC_PROTOCOL_VERSION,
                "schemaVersions": catalog()["schemaVersions"],
                "capabilities": catalog()["capabilities"],
                "python": sys.version.split()[0],
                "platform": sys.platform,
                "cwd": str(Path.cwd()),
                "methods": sorted(self.methods()),
            }
        if method == "rpc.catalog":
            return catalog()
        if method == "sdk.detect":
            info = detect_sdk(params.get("path", ""))
            return info.summary()
        if method == "project.create":
            name = str(params.get("name") or "").strip()
            path = str(params.get("path") or "").strip()
            if not name or not path:
                raise _rpc_error(-32602, "project.create needs path and name")
            self.store = ProjectStore.create(Path(path), name=name)
            self._ai_proposals.clear()
            return self._snapshot()
        if method == "project.open":
            path = str(params.get("path") or "").strip()
            if not path:
                raise _rpc_error(-32602, "project.open needs path")
            self.store = ProjectStore.open(Path(path))
            self._ai_proposals.clear()
            return self._snapshot()
        if method == "project.close":
            self.close()
            return {"ok": True}
        if method == "project.snapshot":
            return self._snapshot()
        if method == "project.update":
            store = self._require_store()
            updates = params.get("project") or {}
            payload = dump(store.project)
            payload.update(updates)
            try:
                expected = type(store.project).model_validate(payload)
            except PydanticValidationError as exc:
                raise ValidationFailure(issues_from_pydantic(exc, "project.json")) from exc
            with store.lock():
                store.save_project(expected)
            return self._snapshot()
        if method == "project.validate":
            store = self._require_store()
            issues = validate_bundle(
                store.project,
                store.bundle,
                root=store.root,
                theme=store.theme,
                assets=store.assets,
            )
            return {"issues": _issue_payload(issues), "summary": store.summary()}
        if method == "project.search":
            store = self._require_store()
            try:
                options = search_support.options_from_payload(
                    {**params, "replacement": None}
                )
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            limit = params.get("limit", search_support.MAX_MATCHES)
            if (
                not isinstance(limit, int)
                or isinstance(limit, bool)
                or limit < 1
                or limit > search_support.MAX_MATCHES
            ):
                raise _rpc_error(
                    -32602,
                    f"Search limit must be between 1 and {search_support.MAX_MATCHES}",
                )
            try:
                return search_support.search(store, options, limit=limit)
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
        if method == "project.refactor.preview":
            store = self._require_store()
            try:
                options = search_support.options_from_payload(params)
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            if options.replacement is None:
                raise _rpc_error(-32602, "project.refactor.preview needs a replacement")
            before = store.project.content_version
            try:
                plan = search_support.plan_refactor(store, options)
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            if store.project.content_version != before:
                raise _rpc_error(-32012, "The project changed while the refactor was previewed")
            if not plan.preview["applicable"]:
                return {**plan.preview, "token": None, "createdAt": None}
            return self._stage_refactor(store, plan)
        if method == "project.refactor.apply":
            store = self._require_store()
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "project.refactor.apply needs a preview token")
            self._purge_refactor_previews()
            proposal = self._refactor_previews.get(token)
            if proposal is None:
                raise _rpc_error(-32011, "Refactor preview is unknown or expired")
            if (
                proposal["projectRoot"] != str(store.root.resolve())
                or proposal["projectId"] != store.project.id
                or proposal["contentVersion"] != store.project.content_version
            ):
                del self._refactor_previews[token]
                raise _rpc_error(-32012, "Refactor preview is stale; preview it again")
            plan = proposal["plan"]
            with store.lock():
                if store.project.content_version != proposal["contentVersion"]:
                    del self._refactor_previews[token]
                    raise _rpc_error(-32012, "Refactor preview is stale; preview it again")
                try:
                    result = search_support.apply_plan(store, plan)
                except ProjectError as exc:
                    del self._refactor_previews[token]
                    raise _rpc_error(-32012, str(exc)) from exc
            del self._refactor_previews[token]
            return {
                **result,
                "changes": plan.preview["changes"],
                "summary": {
                    "matchCount": plan.preview["matchCount"],
                    "replacementCount": plan.preview["replacementCount"],
                    "changedFieldCount": plan.preview["changedFieldCount"],
                    "changedDocumentCount": plan.preview["changedDocumentCount"],
                },
                "snapshot": self._snapshot(),
            }
        if method == "project.refactor.discard":
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "project.refactor.discard needs a preview token")
            self._purge_refactor_previews()
            return {"discarded": self._refactor_previews.pop(token, None) is not None}
        if method == "project.audit":
            store = self._require_store()
            return store.audit()
        if method == "theme.save":
            store = self._require_store()
            payload = params.get("theme")
            if not isinstance(payload, dict):
                raise _rpc_error(-32602, "theme.save needs a theme object")
            try:
                theme = Theme.model_validate(payload)
            except PydanticValidationError as exc:
                raise ValidationFailure(issues_from_pydantic(exc, "theme.json")) from exc
            with store.lock():
                store.save_theme(theme)
            return self._snapshot()
        if method == "asset.import":
            store = self._require_store()
            source = str(params.get("source") or "").strip()
            if not source:
                raise _rpc_error(-32602, "asset.import needs source")
            tags = params.get("tags") or []
            if not isinstance(tags, list):
                raise _rpc_error(-32602, "asset.import tags must be a list")
            with store.lock():
                asset = store.import_asset(
                    Path(source),
                    name=params.get("name"),
                    kind=params.get("kind"),
                    tags=[str(tag) for tag in tags],
                    description=str(params.get("description") or ""),
                )
            return {"asset": dump(asset), "snapshot": self._snapshot()}
        if method == "asset.preview":
            store = self._require_store()
            asset_id = str(params.get("id") or "").strip()
            asset = store.assets.by_id(asset_id)
            if asset is None:
                raise _rpc_error(-32004, f"Unknown asset: {asset_id}")
            if asset.kind not in {"image", "audio"}:
                raise _rpc_error(-32005, "Only image and audio assets can be previewed")
            assets_root = (store.root / "assets").resolve()
            path = (assets_root / asset.path).resolve()
            if assets_root not in path.parents:
                raise _rpc_error(-32005, "Asset path escapes the assets folder")
            if not path.is_file():
                raise _rpc_error(-32004, f"Asset file is missing: {asset.path}")
            data = path.read_bytes()
            if len(data) > 12 * 1024 * 1024:
                raise _rpc_error(-32005, "Asset is larger than the 12 MB preview limit")
            encoded = base64.b64encode(data).decode("ascii")
            return {"id": asset.id, "mime": asset.mime, "dataUrl": f"data:{asset.mime};base64,{encoded}"}
        if method == "asset.delete":
            store = self._require_store()
            asset_id = str(params.get("id") or "").strip()
            if not asset_id:
                raise _rpc_error(-32602, "asset.delete needs id")
            with store.lock():
                asset = store.delete_asset(asset_id)
            return {"asset": dump(asset), "snapshot": self._snapshot()}
        if method == "project.compile":
            store = self._require_store()
            with store.lock():
                result = compile_project(
                    store,
                    include_tests=bool(params.get("includeTests", True)),
                    force=bool(params.get("force", False)),
                )
            return build_summary(result)
        if method == "project.lint":
            store = self._require_store()
            self._require_custom_code_ack(store, params)
            with store.lock():
                result = compile_project(store, include_tests=True, force=bool(params.get("force", False)))
                sdk = self._sdk(params.get("sdk"))
                lint = run_lint(result.output, sdk)
            return {"sdk": sdk.summary(), "build": build_summary(result), **lint.summary()}
        if method == "project.test":
            store = self._require_store()
            self._require_custom_code_ack(store, params)
            with store.lock():
                result = compile_project(store, include_tests=True, force=bool(params.get("force", False)))
                sdk = self._sdk(params.get("sdk"))
                suites = params.get("suites") or generated_suites(result.output) or [
                    "owvn_foundation",
                    "owvn_ui",
                ]
                tests = [
                    {"suite": suite, **run_test(result.output, sdk, suite).summary()}
                    for suite in suites
                ]
            return {
                "ok": all(test["ok"] for test in tests),
                "sdk": sdk.summary(),
                "build": build_summary(result),
                "tests": tests,
            }
        if method == "project.launch":
            store = self._require_store()
            self._require_custom_code_ack(store, params)
            with store.lock():
                result = compile_project(store, include_tests=False, force=bool(params.get("force", False)))
                sdk = self._sdk(params.get("sdk"))
                process = launch_game(result.output, sdk)
            return {"pid": process.pid, "output": str(result.output), "sdk": sdk.summary()}
        if method == "project.reveal":
            store = self._require_store()
            return {"root": str(store.root)}
        if method == "localization.export":
            store = self._require_store()
            output = params.get("output") or str(store.root / "localization")
            return export_localization(
                store.bundle,
                output,
                language=str(params.get("language") or "en"),
            )
        if method == "localization.preview":
            store = self._require_store()
            path = str(params.get("path") or "")
            if not path:
                raise _rpc_error(-32602, "localization.preview needs a path")
            return store.preview_localization(
                path, language=params.get("language") or None
            )
        if method == "localization.import":
            store = self._require_store()
            path = str(params.get("path") or "")
            if not path:
                raise _rpc_error(-32602, "localization.import needs a path")
            with store.lock():
                applied = store.import_localization(
                    path, language=params.get("language") or None
                )
            return {**applied, "snapshot": self._snapshot()}
        if method == "entity.create" or method == "entity.save":
            store = self._require_store()
            kind = str(params.get("kind") or "")
            if kind not in CONTENT_KINDS:
                raise _rpc_error(-32602, f"Unknown entity kind: {kind!r}")
            record = params.get("record")
            if not isinstance(record, dict):
                raise _rpc_error(-32602, "entity.save needs a record object")
            try:
                model = CONTENT_KINDS[kind].model_validate(record)
            except PydanticValidationError as exc:
                raise ValidationFailure(
                    issues_from_pydantic(exc, f"content/{kind}/{record.get('id', 'record')}.json")
                ) from exc
            with store.lock():
                store.save_record(kind, model)
            return self._snapshot()
        if method == "entity.delete":
            store = self._require_store()
            kind = str(params.get("kind") or "")
            if kind not in CONTENT_KINDS:
                raise _rpc_error(-32602, f"Unknown entity kind: {kind!r}")
            with store.lock():
                store.delete_record(kind, str(params.get("id") or ""))
            return self._snapshot()
        if method == "backup.list":
            store = self._require_store()
            return {"backups": store.list_backups()}
        if method == "backup.preview":
            store = self._require_store()
            name = str(params.get("name") or "").strip()
            if not name:
                raise _rpc_error(-32602, "backup.preview needs name")
            files = params.get("files")
            if files is not None and not isinstance(files, list):
                raise _rpc_error(-32602, "backup.preview files must be a list")
            return store.preview_backup(
                name,
                files=[str(item) for item in files] if files is not None else None,
            )
        if method == "backup.restore":
            store = self._require_store()
            name = str(params.get("name") or "").strip()
            if not name:
                raise _rpc_error(-32602, "backup.restore needs name")
            files = params.get("files")
            if files is not None and not isinstance(files, list):
                raise _rpc_error(-32602, "backup.restore files must be a list")
            with store.lock():
                result = store.restore_backup(
                    name,
                    files=[str(item) for item in files] if files is not None else None,
                )
            self._ai_proposals.clear()
            return {**result, "snapshot": self._snapshot()}
        if method == "scenario.steps":
            store = self._require_store()
            scenario = self._scenario(store, params)
            text = scenario.path.read_text(encoding="utf-8-sig")
            kinds: dict[str, int] = {}
            for step in scenario.steps:
                kinds[step.kind] = kinds.get(step.kind, 0) + 1
            return {
                "path": scenario.path.relative_to(store.root).as_posix(),
                "name": scenario.name,
                "description": scenario.description,
                "revision": scenario_support.scenario_revision(text),
                "steps": [dict(step) for step in scenario.raw_steps],
                "kinds": kinds,
                "form": scenario_support.STEP_FORM,
            }
        if method == "scenario.source":
            store = self._require_store()
            scenario = self._scenario(store, params)
            try:
                text = scenario.path.read_text(encoding="utf-8-sig")
            except OSError as exc:
                raise _rpc_error(-32004, f"Scenario cannot be read: {scenario.path.name}") from exc
            return {
                "path": scenario.path.relative_to(store.root).as_posix(),
                "text": text,
                "revision": scenario_support.scenario_revision(text),
                "name": scenario.name,
                "description": scenario.description,
                "steps": len(scenario.steps),
                "texture": scenario.document(),
            }
        if method == "scenario.preview":
            store = self._require_store()
            text = params.get("text")
            if text is None:
                raise _rpc_error(-32602, "scenario.preview needs text")
            reference = params.get("name")
            try:
                preview = scenario_support.preview_scenario(
                    store.root,
                    text,
                    reference=self._scenario(store, params).path.relative_to(store.root).as_posix()
                    if isinstance(reference, str) and reference.strip()
                    else None,
                )
            except ProjectError as exc:
                raise _rpc_error(-32014, str(exc)) from exc
            return preview.payload()
        if method == "scenario.save":
            store = self._require_store()
            text = params.get("text")
            if text is None:
                raise _rpc_error(-32602, "scenario.save needs text")
            reference = params.get("name")
            new_name = params.get("newName")
            if new_name is not None and not isinstance(new_name, str):
                raise _rpc_error(-32602, "scenario.save newName must be a string")
            base_hash = params.get("baseHash")
            if base_hash is not None and not isinstance(base_hash, str):
                raise _rpc_error(-32602, "scenario.save baseHash must be a string")
            if not (isinstance(reference, str) and reference.strip()) and not new_name:
                raise _rpc_error(-32602, "scenario.save needs a name or newName")
            try:
                saved = scenario_support.save_scenario(
                    store,
                    text,
                    reference=reference.strip() if isinstance(reference, str) and reference.strip() else None,
                    new_name=new_name,
                    base_hash=base_hash,
                )
            except ProjectError as exc:
                message = str(exc)
                if "changed on disk" in message:
                    raise _rpc_error(
                        -32013,
                        "The scenario changed on disk after it was opened; reload before saving",
                    ) from exc
                if "already exists" in message:
                    raise _rpc_error(-32013, message) from exc
                if message.startswith("Invalid scenario"):
                    raise _rpc_error(-32602, message) from exc
                raise _rpc_error(-32014, message) from exc
            return {
                **saved.payload(),
                "path": saved.path.relative_to(store.root).as_posix(),
                "report": self._scenario_report(store, saved.scenario),
            }
        if method == "scenario.create":
            store = self._require_store()
            new_name = params.get("name")
            if not isinstance(new_name, str) or not new_name.strip():
                raise _rpc_error(-32602, "scenario.create needs a name")
            try:
                saved = scenario_support.save_scenario(
                    store,
                    scenario_support.starter_document(new_name.strip()),
                    new_name=new_name.strip(),
                )
            except ProjectError as exc:
                if "already exists" in str(exc):
                    raise _rpc_error(-32013, str(exc)) from exc
                raise _rpc_error(-32014, str(exc)) from exc
            return {
                **saved.payload(),
                "path": saved.path.relative_to(store.root).as_posix(),
                "text": saved.path.read_text(encoding="utf-8-sig"),
                "report": self._scenario_report(store, saved.scenario),
            }
        if method == "scenario.list":
            store = self._require_store()
            return {"scenarios": scenario_support.list_scenarios(store.root)}
        if method == "scenario.validate":
            store = self._require_store()
            scenario = self._scenario(store, params)
            return {**scenario.summary(), "report": self._scenario_report(store, scenario)}
        if method == "scenario.run":
            store = self._require_store()
            self._require_custom_code_ack(store, params)
            scenario = self._scenario(store, params)
            timeout = params.get("timeout", scenario_support.DEFAULT_TIMEOUT)
            if not _is_positive_number(timeout):
                raise _rpc_error(-32602, "scenario.run timeout must be a positive number")
            save_baseline = params.get("saveBaseline", False)
            if not isinstance(save_baseline, bool):
                raise _rpc_error(-32602, "scenario.run saveBaseline must be true or false")
            baseline_file = scenario_support.trace_path(store.root, scenario.name)
            baseline_path = None
            if save_baseline or baseline_file.is_file():
                baseline_path = str(baseline_file)
            run = scenario_support.run_scenario(
                store,
                self._sdk(params.get("sdk")),
                scenario,
                trace_path=baseline_path,
                timeout=float(timeout),
            )
            baseline = None
            if not save_baseline and baseline_path:
                try:
                    baseline = scenario_support.load_trace(baseline_path)
                except ProjectError as exc:
                    raise _rpc_error(
                        -32014,
                        "The saved baseline for " + repr(scenario.name) + " is unusable: " + str(exc),
                    ) from exc
            outcome = scenario_support.trace_outcome(
                run.trace or {"failures": [{"message": error} for error in run.errors]},
                baseline=baseline,
                trace_path=run.trace_path,
            )
            return {**run.summary(), "savedBaseline": save_baseline, "outcome": outcome}
        if method == "scenario.compare":
            store = self._require_store()
            expected_reference = params.get("expected")
            actual_reference = params.get("actual")
            mode = "explicit"
            if expected_reference:
                if not actual_reference:
                    raise _rpc_error(-32602, "scenario.compare needs actual alongside expected")
                expected_path = _trace_target(store, str(expected_reference))
            else:
                mode = "baseline"
                scenario = self._scenario(store, params)
                expected_path = scenario_support.trace_path(store.root, scenario.name)
                if not expected_path.is_file():
                    raise _rpc_error(
                        -32014,
                        "No saved baseline for "
                        + repr(scenario.name)
                        + "; run the scenario with saveBaseline first",
                    )
            actual_path = _trace_target(store, str(actual_reference)) if actual_reference else expected_path
            comparison = scenario_support.compare_traces(
                scenario_support.load_trace(expected_path),
                scenario_support.load_trace(actual_path),
            )
            return {
                "mode": mode,
                "expected": str(expected_path),
                "actual": str(actual_path),
                **comparison,
                "groups": scenario_support.difference_summary(comparison["differences"]),
            }
        if method == "ai.status":
            provider = self._provider(params.get("provider"))
            return ai_support.status_payload(provider)
        if method == "ai.propose":
            store = self._require_store()
            operation = str(params.get("operation") or "").strip()
            if operation != "dialogue.draft":
                raise _rpc_error(-32602, f"Unknown AI operation: {operation!r}")
            prompt = str(params.get("prompt") or "")
            title_value = params.get("title")
            title = str(title_value) if title_value is not None else None
            provider = self._provider(params.get("provider"))
            before = store.project.content_version
            try:
                draft = ai_support.draft_dialogue(store, prompt=prompt, title=title, provider=provider)
            except ai_support.AIInputError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            except ai_support.AIError as exc:
                raise _rpc_error(-32010, str(exc)) from exc
            if store.project.content_version != before:
                raise _rpc_error(-32012, "The project changed while the AI was drafting")
            return self._stage_ai(store, {"operation": operation, **draft})
        if method == "ai.apply":
            store = self._require_store()
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "ai.apply needs a proposal token")
            self._purge_ai_proposals()
            proposal = self._ai_proposals.get(token)
            if proposal is None:
                raise _rpc_error(-32011, "AI proposal is unknown or expired")
            if (
                proposal["projectRoot"] != str(store.root.resolve())
                or proposal["projectId"] != store.project.id
                or proposal["contentVersion"] != store.project.content_version
            ):
                del self._ai_proposals[token]
                raise _rpc_error(-32012, "AI proposal is stale; draft it again")
            try:
                record = CONTENT_KINDS["dialogues"].model_validate(proposal["record"])
            except PydanticValidationError as exc:
                del self._ai_proposals[token]
                raise ValidationFailure(issues_from_pydantic(exc, "AI proposal")) from exc
            with store.lock():
                if store.project.content_version != proposal["contentVersion"]:
                    del self._ai_proposals[token]
                    raise _rpc_error(-32012, "AI proposal is stale; draft it again")
                if any(item.id == record.id for item in store.bundle.dialogues):
                    del self._ai_proposals[token]
                    raise _rpc_error(-32000, f"Dialogue already exists: {record.id}")
                store.save_record("dialogues", record)
            del self._ai_proposals[token]
            return {
                "ok": True,
                "kind": "dialogues",
                "targetId": record.id,
                "summary": proposal["summary"],
                "snapshot": self._snapshot(),
            }
        if method == "ai.discard":
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "ai.discard needs a proposal token")
            self._purge_ai_proposals()
            return {"discarded": self._ai_proposals.pop(token, None) is not None}
        if method == "advanced.files":
            store = self._require_store()
            root = store.root.resolve()
            files: list[dict[str, Any]] = []
            for base in ("build", "content", "custom"):
                directory = root / base
                if not directory.is_dir():
                    continue
                for path in sorted(directory.rglob("*")):
                    if (
                        not path.is_file()
                        or path.is_symlink()
                        or path.suffix.lower() not in CUSTOM_SUFFIXES
                    ):
                        continue
                    try:
                        resolved = path.resolve()
                        relative_path = resolved.relative_to(root)
                    except (OSError, ValueError):
                        continue
                    if root not in resolved.parents or relative_path.parts[0] != base:
                        continue
                    cursor = path
                    blocked = False
                    while cursor != root and root in cursor.parents:
                        if cursor.is_symlink() or cursor.is_junction():
                            blocked = True
                            break
                        cursor = cursor.parent
                    if blocked:
                        continue
                    owner = ADVANCED_OWNER[base]
                    files.append({
                        "path": relative_path.as_posix(),
                        "size": resolved.stat().st_size,
                        "kind": base,
                        "owner": owner,
                        "editable": owner == "custom",
                    })
            return {"files": files[:2000]}
        if method == "advanced.read":
            store = self._require_store()
            relative = str(params.get("path") or "")
            path, normalized = _advanced_target(store, relative)
            if not path.is_file():
                raise _rpc_error(-32004, f"File does not exist: {relative}")
            if path.stat().st_size > ADVANCED_MAX_BYTES:
                raise _rpc_error(-32005, "File is larger than the 512 KB editor limit")
            data = path.read_bytes()
            if len(data) > ADVANCED_MAX_BYTES:
                raise _rpc_error(-32005, "File is larger than the 512 KB editor limit")
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise _rpc_error(-32005, "File is not UTF-8 text") from exc
            owner = ADVANCED_OWNER[normalized.split("/", 1)[0]]
            return {
                "path": normalized,
                "text": text,
                "size": len(data),
                "owner": owner,
                "editable": owner == "custom",
            }
        if method == "advanced.write":
            store = self._require_store()
            relative = str(params.get("path") or "")
            text = params.get("text")
            if not isinstance(text, str):
                raise _rpc_error(-32602, "advanced.write needs text")
            if "\x00" in text:
                raise _rpc_error(-32602, "advanced.write does not accept binary text")
            try:
                path, normalized = code_support.resolve_file(store, relative, editable=True)
            except ProjectError as exc:
                code = -32005 if "supported" in str(exc) else -32006
                raise _rpc_error(code, str(exc)) from exc
            data = text.encode("utf-8")
            if len(data) > ADVANCED_MAX_BYTES:
                raise _rpc_error(-32005, "File is larger than the 512 KB editor limit")
            if path.exists() and not path.is_file():
                raise _rpc_error(-32602, f"Not a file: {normalized}")
            created = not path.exists()
            current = code_support._read_text(path) if path.is_file() else None
            current_revision = code_support.sha256_text(current) if current is not None else ""
            expected = params.get("baseHash")
            if expected is not None and str(expected) != current_revision:
                raise _rpc_error(
                    -32013,
                    "File changed on disk after it was opened; reload before saving",
                    {"path": normalized, "currentRevision": current_revision},
                )
            with store.lock():
                backup = store.backup_custom_file(path, reason="custom-write")
                atomic_write_text(path, text)
            return {
                "path": normalized,
                "written": True,
                "created": created,
                "size": len(data),
                "revision": code_support.sha256_text(text),
                "language": code_support.language_for(normalized),
                "backup": str(backup) if backup else None,
            }
        if method == "code.files":
            return {"files": code_support.index_files(self._require_store())}
        if method == "code.read":
            store = self._require_store()
            try:
                return code_support.read_file(store, str(params.get("path") or ""))
            except ProjectError as exc:
                message = str(exc)
                if "does not exist" in message:
                    raise _rpc_error(-32004, message) from exc
                if "UTF-8" in message or "512 KB" in message or "supported" in message:
                    raise _rpc_error(-32005, message) from exc
                raise _rpc_error(-32006, message) from exc
        if method == "code.search":
            store = self._require_store()
            owners = params.get("owners")
            if owners is not None and not isinstance(owners, list):
                raise _rpc_error(-32602, "code.search owners must be a list")
            try:
                return code_support.search_code(
                    store,
                    str(params.get("query") or ""),
                    case_sensitive=bool(params.get("caseSensitive", False)),
                    whole_word=bool(params.get("wholeWord", False)),
                    regex=bool(params.get("regex", False)),
                    owners=[str(item) for item in owners] if owners else None,
                    limit=params.get("limit", code_support.SEARCH_MAX_RESULTS),
                )
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
        if method == "code.diagnostics":
            store = self._require_store()
            paths = params.get("paths")
            overrides = params.get("texts") or params.get("overrides") or {}
            if paths is not None and not isinstance(paths, list):
                raise _rpc_error(-32602, "code.diagnostics paths must be a list")
            if not isinstance(overrides, dict):
                raise _rpc_error(-32602, "code.diagnostics overrides must be an object")
            try:
                with store.lock():
                    return code_support.project_diagnostics(
                        store,
                        paths=[str(item) for item in paths] if paths is not None else None,
                        overrides={str(key): str(value) for key, value in overrides.items()},
                    )
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
        if method == "code.definitions" or method == "code.references":
            store = self._require_store()
            line = params.get("line")
            column = params.get("column")
            if (
                not isinstance(line, int)
                or isinstance(line, bool)
                or not isinstance(column, int)
                or isinstance(column, bool)
                or line < 1
                or column < 1
            ):
                raise _rpc_error(-32602, f"{method} needs positive line and column numbers")
            lookup = code_support.definitions if method == "code.definitions" else code_support.references
            try:
                return lookup(store, str(params.get("path") or ""), line, column)
            except ProjectError as exc:
                raise _rpc_error(-32006, str(exc)) from exc
        if method == "code.relationships":
            return code_support.relationship_map(self._require_store())
        if method == "code.changes.preview":
            store = self._require_store()
            try:
                with store.lock():
                    preview = code_support.preview_change_set(store, params.get("files"))
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            if not preview["applicable"]:
                return {**preview, "token": None}
            return self._stage_code_changes(preview)
        if method == "code.changes.apply":
            store = self._require_store()
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "code.changes.apply needs a preview token")
            self._purge_code_changes()
            proposal = self._code_changes.get(token)
            if proposal is None:
                raise _rpc_error(-32011, "Code change preview is unknown or expired")
            if (
                proposal["projectRoot"] != str(store.root.resolve())
                or proposal["projectId"] != store.project.id
            ):
                del self._code_changes[token]
                raise _rpc_error(-32012, "Code change preview belongs to another project")
            with store.lock():
                try:
                    result = code_support.apply_change_set(store, proposal["preview"])
                except ProjectError as exc:
                    del self._code_changes[token]
                    raise _rpc_error(-32012, str(exc)) from exc
            del self._code_changes[token]
            return {**result, "summary": proposal["preview"]["summary"]}
        if method == "code.changes.discard":
            token = str(params.get("token") or "").strip()
            if not token:
                raise _rpc_error(-32602, "code.changes.discard needs a preview token")
            self._purge_code_changes()
            return {"discarded": self._code_changes.pop(token, None) is not None}
        if method == "code.changes.list":
            return {"changeSets": code_support.list_change_sets(self._require_store())}
        if method == "code.changes.show":
            name = str(params.get("changeSet") or "").strip()
            if not name:
                raise _rpc_error(-32602, "code.changes.show needs a changeSet")
            try:
                return code_support.show_change_set(self._require_store(), name)
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
        if method == "code.changes.undo":
            store = self._require_store()
            name = str(params.get("changeSet") or "").strip()
            if not name:
                raise _rpc_error(-32602, "code.changes.undo needs a changeSet")
            files = params.get("files")
            if files is not None and not isinstance(files, list):
                raise _rpc_error(-32602, "code.changes.undo files must be a list")
            apply = bool(params.get("apply", False))
            try:
                with store.lock():
                    result = code_support.revert_change_set(
                        store,
                        name,
                        files=[str(item) for item in files] if files is not None else None,
                        apply=apply,
                    )
            except ProjectError as exc:
                raise _rpc_error(-32602, str(exc)) from exc
            return result
        if method == "advanced.delete":
            store = self._require_store()
            relative = str(params.get("path") or "")
            path, normalized = _advanced_target(store, relative, writable=True)
            if not path.is_file():
                raise _rpc_error(-32004, f"File does not exist: {relative}")
            with store.lock():
                backup = store.backup_custom_file(path, reason="custom-delete")
                path.unlink()
            return {
                "path": normalized,
                "deleted": True,
                "backup": str(backup) if backup else None,
            }
        raise _rpc_error(-32601, f"Unknown method: {method}")

    def methods(self) -> list[str]:
        return sorted(METHODS)


def _response(request_id: Any, result: Any = None, error: RpcError | None = None) -> dict[str, Any]:
    if error is not None:
        payload: dict[str, Any] = {"code": error.code, "message": error.message}
        if error.data is not None:
            payload["data"] = error.data
        return {"jsonrpc": "2.0", "id": request_id, "error": payload}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(stdin=None, stdout=None, *, sdk: str | None = None) -> int:
    source = stdin or sys.stdin
    sink = stdout or sys.stdout
    server = RpcServer(sdk=sdk)
    for line in source:
        if not line.strip():
            continue
        request_id = None
        try:
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                raise _rpc_error(-32700, f"Parse error: {exc.msg}") from exc
            if not isinstance(request, dict):
                raise _rpc_error(-32600, "Request must be an object")
            request_id = request.get("id")
            if request.get("jsonrpc") != "2.0":
                raise _rpc_error(-32600, "Only JSON-RPC 2.0 is supported")
            method = request.get("method")
            if not isinstance(method, str):
                raise _rpc_error(-32600, "Request needs a method")
            params = request.get("params")
            if params is not None and not isinstance(params, dict):
                raise _rpc_error(-32602, "Params must be an object or null")
            result = server.handle(method, params)
            response = _response(request_id, result=result)
        except RpcError as exc:
            response = _response(request_id, error=exc)
        except (ProjectError, CompileError, SDKError, ValidationFailure) as exc:
            response = _response(
                request_id,
                error=RpcError(-32000, str(exc), _exception_data(exc)),
            )
        except Exception as exc:  # pragma: no cover - defensive boundary
            traceback.print_exc(file=sys.stderr)
            response = _response(
                request_id,
                error=RpcError(-32603, f"{type(exc).__name__}: {exc}"),
            )
        sink.write(json.dumps(response, ensure_ascii=False) + "\n")
        sink.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="owvn-rpc", description="OWVN JSON-RPC sidecar")
    parser.add_argument("--sdk")
    args = parser.parse_args(argv)
    return serve(sdk=args.sdk)


if __name__ == "__main__":
    raise SystemExit(main())
