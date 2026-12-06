from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Iterator

from pydantic import ValidationError as PydanticValidationError

from .bundle import ContentBundle
from .errors import Issue, ProjectError, ValidationFailure
from .models import Project, Theme, TranslationCatalog, dump
from .store import CONTENT_KINDS, ProjectStore
from .validation import issues_from_pydantic, validate_bundle


MAX_QUERY_LENGTH = 500
MAX_REPLACEMENT_LENGTH = 8_000
MAX_MATCHES = 2_000

DOCUMENT_LABELS = {
    "project": "Project",
    "theme": "Theme",
    "localization": "Localization",
    "characters": "Character",
    "locations": "Location",
    "variables": "Variable",
    "dialogues": "Dialogue",
    "events": "Event",
    "quests": "Quest",
    "items": "Item",
    "relationships": "Relationship",
    "scenes": "Scene",
    "endings": "Ending",
    "schedules": "Schedule",
    "encounters": "Encounter",
    "actions": "Action",
    "clues": "Clue",
    "sprites": "Sprite",
}

# Only these leaves are authored prose a refactor may rewrite. Stable ids,
# cross-record references, asset paths, and enum values are deliberately absent.
TEXT_KEYS = frozenset({
    "name",
    "description",
    "title",
    "epilogue",
    "activity",
    "note",
    "text",
    "label",
    "tooltip",
    "region",
    "source",
    "translation",
    "contentNotes",
    "resultText",
    "lockedText",
})

IDENTIFIER_KEYS = frozenset({"id", "lineId", "line_id"})


@dataclass(frozen=True, slots=True)
class SearchOptions:
    query: str
    replacement: str | None = None
    case_sensitive: bool = False
    whole_word: bool = False
    regex: bool = False
    kinds: tuple[str, ...] = ()

    def normalized_kinds(self) -> tuple[str, ...]:
        if not self.kinds:
            return tuple(DOCUMENT_LABELS)
        unknown = sorted(set(self.kinds) - set(DOCUMENT_LABELS))
        if unknown:
            raise ProjectError("Unknown search scope: " + ", ".join(unknown))
        return tuple(kind for kind in DOCUMENT_LABELS if kind in self.kinds)

    def summary(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "replacement": self.replacement,
            "caseSensitive": self.case_sensitive,
            "wholeWord": self.whole_word,
            "regex": self.regex,
            "kinds": list(self.normalized_kinds()),
        }


@dataclass(slots=True)
class Document:
    kind: str
    id: str
    name: str
    relative: str
    payload: dict[str, Any]


@dataclass(slots=True)
class RefactorPlan:
    options: SearchOptions
    project: Project
    bundle: ContentBundle
    theme: Theme
    translations: dict[str, TranslationCatalog]
    preview: dict[str, Any]
    document_payloads: dict[str, dict[str, Any]] = field(default_factory=dict)


def options_from_payload(payload: dict[str, Any]) -> SearchOptions:
    """Validate a JSON-RPC or CLI-shaped search request."""

    query = payload.get("query", "")
    replacement = payload.get("replacement")
    if not isinstance(query, str):
        raise ProjectError("Search query must be a string")
    if not query.strip():
        raise ProjectError("Search query may not be empty")
    if len(query) > MAX_QUERY_LENGTH:
        raise ProjectError(f"Search query is limited to {MAX_QUERY_LENGTH} characters")
    if replacement is not None:
        if not isinstance(replacement, str):
            raise ProjectError("Replacement must be a string")
        if len(replacement) > MAX_REPLACEMENT_LENGTH:
            raise ProjectError(
                f"Replacement is limited to {MAX_REPLACEMENT_LENGTH} characters"
            )
    raw_kinds = payload.get("kinds") or []
    if isinstance(raw_kinds, str):
        raw_kinds = [raw_kinds]
    if not isinstance(raw_kinds, list) or any(
        not isinstance(kind, str) for kind in raw_kinds
    ):
        raise ProjectError("Search scope must be a list of content kinds")
    options = SearchOptions(
        query=query,
        replacement=replacement,
        case_sensitive=bool(payload.get("caseSensitive", False)),
        whole_word=bool(payload.get("wholeWord", False)),
        regex=bool(payload.get("regex", False)),
        kinds=tuple(dict.fromkeys(raw_kinds)),
    )
    options.normalized_kinds()
    pattern(options)
    return options


def pattern(options: SearchOptions) -> re.Pattern[str]:
    if not options.query.strip():
        raise ProjectError("Search query may not be empty")
    if len(options.query) > MAX_QUERY_LENGTH:
        raise ProjectError(f"Search query is limited to {MAX_QUERY_LENGTH} characters")
    if (
        options.replacement is not None
        and len(options.replacement) > MAX_REPLACEMENT_LENGTH
    ):
        raise ProjectError(
            f"Replacement is limited to {MAX_REPLACEMENT_LENGTH} characters"
        )
    flags = 0 if options.case_sensitive else re.IGNORECASE
    source = options.query if options.regex else re.escape(options.query)
    if options.whole_word:
        source = "(?<![A-Za-z0-9_])(?:" + source + ")(?![A-Za-z0-9_])"
    try:
        compiled = re.compile(source, flags)
    except re.error as exc:
        raise ProjectError(f"Invalid regular expression: {exc}") from exc
    if compiled.search("") is not None:
        raise ProjectError("Search pattern may not match empty text")
    return compiled


def _iter_leaves(
    value: Any,
    path: str = "",
    key: str = "",
    line_id: str | None = None,
) -> Iterator[tuple[str, str, str, str | None]]:
    if isinstance(value, dict):
        current_line = line_id
        explicit = value.get("lineId") or value.get("line_id")
        if isinstance(explicit, str):
            current_line = explicit
        for child_key, child in value.items():
            child_path = f"{path}.{child_key}" if path else str(child_key)
            yield from _iter_leaves(child, child_path, str(child_key), current_line)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _iter_leaves(child, f"{path}[{index}]", key, line_id)
    elif isinstance(value, str):
        yield path, key, value, line_id


def _documents_from_models(
    project: Project,
    bundle: ContentBundle,
    theme: Theme,
    translations: dict[str, TranslationCatalog],
) -> list[Document]:
    documents = [
        Document("project", project.id, project.name, "project.json", dump(project)),
        Document("theme", "theme", theme.name, "theme.json", dump(theme)),
    ]
    for kind in CONTENT_KINDS:
        for record in getattr(bundle, kind):
            documents.append(
                Document(
                    kind,
                    record.id,
                    record.name,
                    f"content/{kind}/{record.id}.json",
                    dump(record),
                )
            )
    for language, catalog in sorted(translations.items()):
        documents.append(
            Document(
                "localization",
                language,
                f"{language} catalog",
                f"localization/{language}.json",
                dump(catalog),
            )
        )
    return documents


def _documents(store: ProjectStore) -> list[Document]:
    if store.project is None:
        raise ProjectError("Project is not loaded")
    return _documents_from_models(
        store.project, store.bundle, store.theme, store.translations
    )


def _is_replaceable(key: str) -> bool:
    return key in TEXT_KEYS


def _protected_reason(key: str) -> str:
    if key in IDENTIFIER_KEYS:
        return "Stable identifier"
    return "Reference or non-text field"


def _context(text: str, start: int, end: int) -> tuple[str, str]:
    return text[max(0, start - 48) : start], text[end : min(len(text), end + 48)]


def _collect_matches(
    documents: list[Document],
    options: SearchOptions,
    *,
    limit: int = MAX_MATCHES,
) -> tuple[list[dict[str, Any]], bool, int]:
    compiled = pattern(options)
    selected = set(options.normalized_kinds())
    results: list[dict[str, Any]] = []
    total = 0
    truncated = False
    for document in documents:
        if document.kind not in selected:
            continue
        matches: list[dict[str, Any]] = []
        for path, key, text, line_id in _iter_leaves(document.payload):
            for found in compiled.finditer(text):
                if found.start() == found.end():
                    raise ProjectError("Search pattern may not match empty text")
                total += 1
                if len(results) >= limit:
                    truncated = True
                    continue
                before, after = _context(text, found.start(), found.end())
                replaceable = _is_replaceable(key)
                matches.append(
                    {
                        "path": path,
                        "field": key,
                        "value": text,
                        "match": found.group(0),
                        "start": found.start(),
                        "end": found.end(),
                        "before": before,
                        "after": after,
                        "lineId": line_id,
                        "replaceable": replaceable,
                        "reason": "" if replaceable else _protected_reason(key),
                    }
                )
        if matches:
            results.append(
                {
                    "document": document.relative,
                    "kind": document.kind,
                    "kindLabel": DOCUMENT_LABELS[document.kind],
                    "id": document.id,
                    "name": document.name,
                    "matches": matches,
                }
            )
    return results, truncated, total


def search(
    store: ProjectStore,
    options: SearchOptions,
    *,
    limit: int = MAX_MATCHES,
) -> dict[str, Any]:
    """Search authored JSON without writing or normalizing anything."""

    documents, truncated, total = _collect_matches(
        _documents(store), options, limit=limit
    )
    matches = [match for item in documents for match in item["matches"]]
    return {
        "query": options.query,
        "options": options.summary(),
        "documents": documents,
        "documentCount": len(documents),
        "matchCount": len(matches),
        "totalMatchCount": total,
        "replaceableCount": sum(1 for match in matches if match["replaceable"]),
        "truncated": truncated,
        "limit": limit,
    }


def _rewrite_tree(
    value: Any,
    compiled: re.Pattern[str],
    options: SearchOptions,
    document: Document,
    changes: list[dict[str, Any]],
    path: str = "",
    key: str = "",
    line_id: str | None = None,
) -> Any:
    if isinstance(value, dict):
        current_line = line_id
        explicit = value.get("lineId") or value.get("line_id")
        if isinstance(explicit, str):
            current_line = explicit
        return {
            child_key: _rewrite_tree(
                child,
                compiled,
                options,
                document,
                changes,
                f"{path}.{child_key}" if path else str(child_key),
                str(child_key),
                current_line,
            )
            for child_key, child in value.items()
        }
    if isinstance(value, list):
        return [
            _rewrite_tree(
                child,
                compiled,
                options,
                document,
                changes,
                f"{path}[{index}]",
                key,
                line_id,
            )
            for index, child in enumerate(value)
        ]
    if not isinstance(value, str) or not _is_replaceable(key):
        return value
    replacement = options.replacement or ""
    if options.regex:
        updated, count = compiled.subn(
            lambda found: found.expand(replacement), value
        )
    else:
        updated, count = compiled.subn(lambda _found: replacement, value)
    if count:
        changes.append(
            {
                "document": document.relative,
                "kind": document.kind,
                "kindLabel": DOCUMENT_LABELS[document.kind],
                "id": document.id,
                "name": document.name,
                "path": path,
                "field": key,
                "lineId": line_id,
                "before": value,
                "after": updated,
                "count": count,
            }
        )
    return updated


def _rebuild(document: Document, payload: dict[str, Any]) -> Any:
    if document.kind == "project":
        return Project.model_validate(payload)
    if document.kind == "theme":
        return Theme.model_validate(payload)
    if document.kind == "localization":
        return TranslationCatalog.model_validate(payload)
    return CONTENT_KINDS[document.kind].model_validate(payload)


def _apply_to_documents(
    project: Project,
    bundle: ContentBundle,
    theme: Theme,
    translations: dict[str, TranslationCatalog],
    options: SearchOptions,
) -> tuple[
    Project,
    ContentBundle,
    Theme,
    dict[str, TranslationCatalog],
    dict[str, dict[str, Any]],
    list[dict[str, Any]],
    list[Issue],
]:
    compiled = pattern(options)
    selected = set(options.normalized_kinds())
    payloads: dict[str, dict[str, Any]] = {}
    changes: list[dict[str, Any]] = []
    issues: list[Issue] = []
    original = _documents_from_models(project, bundle, theme, translations)
    for document in original:
        if document.kind not in selected:
            continue
        document_changes: list[dict[str, Any]] = []
        updated = _rewrite_tree(
            document.payload,
            compiled,
            options,
            document,
            document_changes,
        )
        if not document_changes:
            continue
        try:
            model = _rebuild(document, updated)
        except PydanticValidationError as exc:
            issues.extend(issues_from_pydantic(exc, document.relative))
            continue
        except (TypeError, ValueError) as exc:
            issues.append(
                Issue("error", "refactor.invalid", str(exc), document.relative)
            )
            continue
        changes.extend(document_changes)
        payloads[document.relative] = updated
        if document.kind == "project":
            project = model
        elif document.kind == "theme":
            theme = model
        elif document.kind == "localization":
            translations[document.id] = model
        else:
            records = getattr(bundle, document.kind)
            records[:] = [
                model if item.id == document.id else item for item in records
            ]
    bundle.translations = dict(translations)
    return (
        project,
        bundle,
        theme,
        translations,
        payloads,
        changes,
        issues,
    )


def plan_refactor(store: ProjectStore, options: SearchOptions) -> RefactorPlan:
    """Build and validate a replacement in memory; never touches the disk."""

    if options.replacement is None:
        raise ProjectError("A replacement is required for a refactor preview")
    if store.project is None:
        raise ProjectError("Project is not loaded")
    options.normalized_kinds()
    search_result = search(store, options)
    project = store.project.model_copy(deep=True)
    bundle = copy.deepcopy(store.bundle)
    theme = store.theme.model_copy(deep=True)
    translations = copy.deepcopy(store.translations)
    payloads: dict[str, dict[str, Any]] = {}
    changes: list[dict[str, Any]] = []
    issues: list[Issue] = []
    if search_result["truncated"]:
        issues.append(
            Issue(
                "error",
                "search.truncated",
                f"Refactor preview is limited to {MAX_MATCHES} matches. "
                "Narrow the query before applying.",
            )
        )
    else:
        (
            project,
            bundle,
            theme,
            translations,
            payloads,
            changes,
            issues,
        ) = _apply_to_documents(project, bundle, theme, translations, options)
        if changes:
            bundle.translations = dict(translations)
            issues.extend(
                validate_bundle(
                    project,
                    bundle,
                    root=store.root,
                    theme=theme,
                    assets=store.assets,
                )
            )
    errors = [issue for issue in issues if issue.severity == "error"]
    changed_documents = {change["document"] for change in changes}
    preview = {
        **search_result,
        "replacement": options.replacement,
        "changes": changes,
        "changedDocumentCount": len(changed_documents),
        "replacementCount": sum(change["count"] for change in changes),
        "changedFieldCount": len(changes),
        "applicable": bool(changes) and not errors,
        "issues": [
            {
                "severity": issue.severity,
                "code": issue.code,
                "message": issue.message,
                "path": issue.path,
            }
            for issue in issues
        ],
    }
    return RefactorPlan(
        options=options,
        project=project,
        bundle=bundle,
        theme=theme,
        translations=translations,
        preview=preview,
        document_payloads=payloads,
    )


def apply_plan(store: ProjectStore, plan: RefactorPlan) -> dict[str, Any]:
    """Apply a previewed plan through the store transaction."""

    if not plan.preview["applicable"]:
        errors = [item for item in plan.preview["issues"] if item["severity"] == "error"]
        if errors:
            raise ValidationFailure(
                [
                    Issue(item["severity"], item["code"], item["message"], item["path"])
                    for item in plan.preview["issues"]
                ]
            )
        raise ProjectError("This refactor has no applicable changes")
    return store.apply_refactor(
        plan.project,
        plan.bundle,
        plan.theme,
        plan.translations,
        expected_content_version=plan.project.content_version,
        reason="refactor",
    )


def preview_refactor(store: ProjectStore, options: SearchOptions) -> dict[str, Any]:
    return plan_refactor(store, options).preview


__all__ = [
    "DOCUMENT_LABELS",
    "Document",
    "MAX_MATCHES",
    "RefactorPlan",
    "SearchOptions",
    "TEXT_KEYS",
    "apply_plan",
    "options_from_payload",
    "pattern",
    "plan_refactor",
    "preview_refactor",
    "search",
]
