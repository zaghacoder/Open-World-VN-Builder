"""Stage 12 code intelligence for hand-authored project sources.

This module owns everything the Studio needs to present authored and
generated files as code rather than opaque text:

* a project file index with an owner distinction (authored, generated, custom),
* project-wide code search with grouping, limits, and binary skipping,
* local syntax diagnostics that do not require the external SDK,
* derived Ren'Py label and ``define`` definitions with references,
* revision-checked writes that refuse to clobber a file changed on disk,
* reviewed multi-file change sets with backup, rollback, and one-step undo.

The module is deliberately SDK-free so diagnostics stay fast and offline.
Ren'Py lint remains the authoritative check and is merged by ``rpc.py``.
"""

from __future__ import annotations

import ast
import builtins
import difflib
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .errors import ProjectError
from .store import CUSTOM_SUFFIXES, ProjectStore, atomic_write_json, atomic_write_text

# --- boundaries -----------------------------------------------------------

OWNER_ROOTS: dict[str, str] = {
    "build": "generated",
    "content": "authored",
    "custom": "custom",
}
EDITABLE_ROOTS = frozenset({"custom"})
FILE_MAX_BYTES = 512_000
FILE_LIST_LIMIT = 5000
SEARCH_MAX_QUERY = 200
SEARCH_MAX_RESULTS = 500
SEARCH_SCAN_BYTES = 8 * 1024 * 1024
SEARCH_SCAN_FILES = 4000
CHANGE_SET_FILE_LIMIT = 40
CHANGE_SET_TTL = 1800.0
BOM = "\ufeff"

LANGUAGE_BY_SUFFIX = {
    ".rpy": "renpy",
    ".py": "python",
    ".json": "json",
    ".md": "markdown",
    ".txt": "plaintext",
}


def sha256_text(text: str) -> str:
    """Hash editor text by its normalized line endings.

    Reads and previews normalize CRLF/CR to LF, so every revision must use the
    same representation. Otherwise a save of CRLF content reports a hash that
    no later read or preview can match.
    """

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def language_for(path: str) -> str:
    dot = Path(path).suffix.lower()
    return LANGUAGE_BY_SUFFIX.get(dot, "plaintext")


def split_lines(text: str) -> list[str]:
    """Split text into editor lines without materializing a trailing blank."""

    if not text:
        return []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if lines and lines[-1] == "" and normalized.endswith("\n"):
        lines.pop()
    return lines


def _read_text(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) > SEARCH_SCAN_BYTES:
        return None
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        return None


def index_files(store: ProjectStore) -> list[dict[str, Any]]:
    """Return a stable index of editable and read-only project code files."""
    root = store.root.resolve()

    entries: list[dict[str, Any]] = []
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
                relative = path.resolve().relative_to(root)
            except (OSError, ValueError):
                continue
            if not _inside_plain_chain(path, root):
                continue
            size = path.stat().st_size
            text = _read_text(path) if size <= FILE_MAX_BYTES else None
            entries.append(
                {
                    "path": relative.as_posix(),
                    "size": size,
                    "kind": base,
                    "owner": owner_of(relative.as_posix()),
                    "editable": is_editable(relative.as_posix()),
                    "language": language_for(relative.name),
                    "revision": sha256_text(text) if text is not None else "",
                    "tooLarge": size > FILE_MAX_BYTES,
                    "record": _record_identity(relative.as_posix()),
                }
            )
            if len(entries) >= FILE_LIST_LIMIT:
                break
        if len(entries) >= FILE_LIST_LIMIT:
            break
    return entries


def _record_identity(relative: str) -> dict[str, str] | None:
    parts = relative.split("/")
    if len(parts) != 3 or parts[0] != "content":
        return None
    stem = parts[2][:-5] if parts[2].endswith(".json") else parts[2]
    return {"kind": parts[1], "id": stem}


def _inside_plain_chain(path: Path, root: Path) -> bool:
    cursor = path
    while cursor != root and root in cursor.parents:
        if cursor.is_symlink() or cursor.is_junction():
            return False
        cursor = cursor.parent
    return True


def read_file(store: ProjectStore, relative: str) -> dict[str, Any]:
    path, normalized = resolve_file(store, relative)
    if not path.is_file():
        raise ProjectError(f"File does not exist: {relative}")
    size = path.stat().st_size
    if size > FILE_MAX_BYTES:
        raise ProjectError("File is larger than the 512 KB editor limit")
    text = _read_text(path)
    if text is None:
        raise ProjectError("File is not UTF-8 text")
    owner = owner_of(normalized)
    return {
        "path": normalized,
        "text": text,
        "size": size,
        "owner": owner,
        "editable": owner == "custom",
        "language": language_for(normalized),
        "revision": sha256_text(text),
    }


def _search_pattern(
    query: str, *, case_sensitive: bool, whole_word: bool, regex: bool
) -> re.Pattern[str]:
    if not query or not query.strip():
        raise ProjectError("A search query is required")
    if len(query) > SEARCH_MAX_QUERY:
        raise ProjectError(f"Search queries are limited to {SEARCH_MAX_QUERY} characters")
    if regex:
        pattern = query
    else:
        pattern = re.escape(query)
    if whole_word:
        pattern = r"(?<![\w.])" + pattern + r"(?![\w.])"
    try:
        return re.compile(pattern, 0 if case_sensitive else re.IGNORECASE)
    except re.error as exc:
        raise ProjectError(f"Invalid regular expression: {exc}") from exc


def search_code(
    store: ProjectStore,
    query: str,
    *,
    case_sensitive: bool = False,
    whole_word: bool = False,
    regex: bool = False,
    owners: Iterable[str] | None = None,
    limit: int = SEARCH_MAX_RESULTS,
) -> dict[str, Any]:
    """Search every project code file by line and column."""
    root = store.root.resolve()

    pattern = _search_pattern(
        query,
        case_sensitive=case_sensitive,
        whole_word=whole_word,
        regex=regex,
    )
    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or not 1 <= limit <= SEARCH_MAX_RESULTS
    ):
        raise ProjectError(f"Search limit must be between 1 and {SEARCH_MAX_RESULTS}")
    selected = set(owners or ())
    allowed_owners = {"custom", "authored", "generated"}
    if selected - allowed_owners:
        raise ProjectError("Search owners must be custom, authored, or generated")
    files: list[dict[str, Any]] = []
    total = 0
    scanned = 0
    scanned_bytes = 0
    truncated = False
    for base in ("custom", "content", "build"):
        directory = root / base
        if not directory.is_dir():
            continue
        owner = owner_of(base + "/x")
        if selected and owner not in selected:
            continue
        for path in sorted(directory.rglob("*")):
            if (
                not path.is_file()
                or path.is_symlink()
                or path.suffix.lower() not in CUSTOM_SUFFIXES
                or not _inside_plain_chain(path, root)
            ):
                continue
            if scanned >= SEARCH_SCAN_FILES:
                truncated = True
                break
            size = path.stat().st_size
            if size > SEARCH_SCAN_BYTES:
                continue
            text = _read_text(path)
            if text is None:
                continue
            scanned += 1
            scanned_bytes += size
            if scanned_bytes > 32 * 1024 * 1024:
                truncated = True
                break
            matches: list[dict[str, Any]] = []
            for number, line in enumerate(split_lines(text), start=1):
                for found in pattern.finditer(line):
                    if found.start() == found.end():
                        continue
                    total += 1
                    matches.append(
                        {
                            "line": number,
                            "column": found.start() + 1,
                            "endColumn": found.end() + 1,
                            "text": line[:400],
                            "match": found.group(0)[:400],
                        }
                    )
                    if len(matches) >= 200:
                        truncated = True
                        break
                if len(matches) >= 200:
                    break
            if matches:
                relative = path.resolve().relative_to(root).as_posix()
                files.append(
                    {
                        "path": relative,
                        "owner": owner,
                        "editable": is_editable(relative),
                        "language": language_for(relative),
                        "matchCount": len(matches),
                        "matches": matches,
                    }
                )
            if sum(item["matchCount"] for item in files) >= limit:
                truncated = True
                break
        if truncated:
            break
    if total > limit:
        truncated = True
    remaining = limit
    payload_files: list[dict[str, Any]] = []
    returned = 0
    for item in files:
        if remaining <= 0:
            truncated = True
            break
        kept = item["matches"][:remaining]
        returned += len(kept)
        remaining -= len(kept)
        payload_files.append({**item, "matchCount": len(kept), "matches": kept})
    return {
        "query": query,
        "totalMatchCount": returned,
        "fileCount": len(payload_files),
        "truncated": truncated,
        "files": payload_files,
    }


# --- syntax diagnostics ----------------------------------------------------

RENPY_KEYWORDS = (
    "if",
    "elif",
    "else",
    "while",
    "pass",
    "return",
    "menu",
    "jump",
    "call",
    "show",
    "scene",
    "hide",
    "with",
    "pause",
    "play",
    "stop",
    "queue",
    "define",
    "default",
    "init",
    "python",
    "image",
    "transform",
    "label",
    "screen",
    "style",
    "translate",
    "voice",
    "window",
    "nvl",
    "layer",
    "camera",
    "contains",
    "at",
    "behind",
    "onlayer",
    "as",
    "in",
    "not",
    "and",
    "or",
    "early",
    "expression",
    "for",
    "text",
    "add",
    "use",
    "frame",
)
RENPY_HEADER_INDENT = 2


def _column(line: str, needle: str) -> int:
    position = line.find(needle)
    return (position if position >= 0 else 0) + 1


def _diagnostic(
    severity: str, code: str, message: str, path: str, line: int, column: int, source: str
) -> dict[str, Any]:
    return {
        "severity": severity,
        "code": code,
        "message": message,
        "path": path,
        "line": line,
        "column": column,
        "source": source,
    }


def _renpy_hint(stripped: str) -> str | None:
    """Return a precise hint for statements Ren'Py is known to misread."""

    if re.match(r"^[A-Za-z_][A-Za-z0-9_.]*\s*=(?!=)", stripped):
        return "Use $ before a Python assignment, or define/default for persistent state"
    if re.match(r"^(?:show|scene|hide|play|stop|queue|jump|call|pause|voice|window)\s*$", stripped):
        return "This statement is missing its argument"
    return None


def renpy_diagnostics(path: str, text: str) -> list[dict[str, Any]]:
    """Local, SDK-free syntax checks for a Ren'Py script."""

    lines = split_lines(text)
    found: list[dict[str, Any]] = []
    block: str | None = None
    block_line = 0
    block_indent = 0
    for number, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        indent = len(raw) - len(raw.lstrip(" "))
        if "\t" in raw[: indent + 1]:
            found.append(
                _diagnostic(
                    "warning",
                    "renpy-tab-indent",
                    "Tab characters in indentation are unreliable in Ren'Py; use spaces",
                    path,
                    number,
                    indent + 1,
                    "local",
                )
            )
        if stripped.startswith("#") or not stripped:
            continue
        if stripped.count("(") != stripped.count(")"):
            found.append(
                _diagnostic(
                    "error",
                    "renpy-unbalanced-parentheses",
                    "Unbalanced parentheses on this line",
                    path,
                    number,
                    _column(raw, "("),
                    "local",
                )
            )
        if block is not None:
            if indent <= block_indent:
                block = None
            elif stripped == "}":
                block = None
                continue
            else:
                hint = _renpy_hint(stripped)
                if hint:
                    found.append(
                        _diagnostic(
                            "warning", "renpy-python-block", hint, path, number, indent + 1, "local"
                        )
                    )
        match = re.match(
            r"^(?:init(?:\s+-?\d+)?\s+)?((?:style|screen|image|transform)\s+[^:]+):", stripped
        )
        if match:
            block = "statement"
            block_line = number
            block_indent = indent
            continue
        if stripped.startswith("init python") or stripped.startswith("python"):
            header = indent + RENPY_HEADER_INDENT
            following = _next_content(lines, number)
            if following is not None:
                value, at = following
                value_indent = len(value) - len(value.lstrip(" "))
                if value_indent <= indent and value != "}":
                    found.append(
                        _diagnostic(
                            "error",
                            "renpy-block-header",
                            "A python block needs an indented body",
                            path,
                            number,
                            _column(raw, "python"),
                            "local",
                        )
                    )
            block = "python"
            block_line = number
            block_indent = indent + RENPY_HEADER_INDENT - 1
            del header
            continue
        if stripped.startswith("$"):
            source = stripped[1:].strip()
            try:
                ast.parse(source)
            except SyntaxError as exc:
                found.append(
                    _diagnostic(
                        "error",
                        "renpy-python-line",
                        f"Python syntax error in $ statement: {exc.msg}",
                        path,
                        number,
                        indent + 2,
                        "local",
                    )
                )
            continue
        if stripped.startswith("label "):
            if not re.match(r"^label\s+[A-Za-z_][A-Za-z0-9_.]*\s*(?:\([^)]*\))?\s*:", stripped):
                found.append(
                    _diagnostic(
                        "error",
                        "renpy-label-syntax",
                        "Labels must look like: label name:",
                        path,
                        number,
                        1,
                        "local",
                    )
                )
            continue
        if stripped.startswith("menu"):
            if not (
                stripped.rstrip().endswith(":")
                or re.match(r"^menu\s+[A-Za-z_][A-Za-z0-9_]*\s*:", stripped)
            ):
                found.append(
                    _diagnostic(
                        "error",
                        "renpy-menu-syntax",
                        "Menus must look like: menu: or menu name:",
                        path,
                        number,
                        1,
                        "local",
                    )
                )
            continue
        hint = _renpy_hint(stripped)
        if hint and not stripped.startswith("$"):
            found.append(
                _diagnostic(
                    "warning", "renpy-unknown-statement", hint, path, number, indent + 1, "local"
                )
            )
    if block is not None:
        found.append(
            _diagnostic(
                "warning",
                "renpy-empty-block",
                "Block has no indented body before the end of the file",
                path,
                block_line,
                block_indent + 1,
                "local",
            )
        )
    return found


def _next_content(lines: list[str], number: int) -> tuple[str, int] | None:
    for index in range(number, len(lines)):
        stripped = lines[index].strip()
        if stripped and not stripped.startswith("#"):
            return lines[index], index + 1
    return None


def python_diagnostics(path: str, text: str) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [
            _diagnostic(
                "error",
                "python-syntax",
                f"Python syntax error: {exc.msg}",
                path,
                int(exc.lineno or 1),
                int(exc.offset or 1),
                "local",
            )
        ]
    except (ValueError, RecursionError) as exc:
        return [
            _diagnostic(
                "error",
                "python-syntax",
                f"Python cannot parse this file: {exc}",
                path,
                1,
                1,
                "local",
            )
        ]
    found: list[dict[str, Any]] = []
    defined: set[str] = set(dir(builtins))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        elif isinstance(node, ast.arg):
            defined.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                defined.add((alias.asname or alias.name).split(".")[0])
    if not path.endswith("__init__.py"):
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if ast.get_docstring(node) is None:
                    found.append(
                        _diagnostic(
                            "warning",
                            "python-missing-docstring",
                            f"{node.name} has no docstring",
                            path,
                            node.lineno,
                            node.col_offset + 1,
                            "local",
                        )
                    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in defined:
                found.append(
                    _diagnostic(
                        "warning",
                        "python-undefined-name",
                        f"Name {node.id!r} is not defined in this file",
                        path,
                        node.lineno,
                        node.col_offset + 1,
                        "local",
                    )
                )
    return found


def json_diagnostics(path: str, text: str) -> list[dict[str, Any]]:
    if not text.strip():
        return [
            _diagnostic(
                "error",
                "json-empty",
                "The file is empty; expected a JSON value",
                path,
                1,
                1,
                "local",
            )
        ]
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        return [
            _diagnostic(
                "error",
                "json-syntax",
                f"Invalid JSON: {exc.msg}",
                path,
                exc.lineno,
                exc.colno,
                "local",
            )
        ]
    return []


def markdown_diagnostics(path: str, text: str) -> list[dict[str, Any]]:
    lines = split_lines(text)
    found: list[dict[str, Any]] = []
    for number, raw in enumerate(lines, start=1):
        indent = len(raw) - len(raw.lstrip(" "))
        if indent % 2 == 1 and raw.strip():
            found.append(
                _diagnostic(
                    "warning",
                    "markdown-indent",
                    "Odd indentation is ambiguous in Markdown lists",
                    path,
                    number,
                    indent + 1,
                    "local",
                )
            )
    fences = sum(1 for raw in lines if raw.strip().startswith("```"))
    if fences % 2 == 1:
        found.append(
            _diagnostic(
                "error",
                "markdown-fence",
                "Unclosed fenced code block",
                path,
                len(lines) or 1,
                1,
                "local",
            )
        )
    return found


def diagnostics_for(path: str, text: str) -> list[dict[str, Any]]:
    language = language_for(path)
    if language == "renpy":
        return renpy_diagnostics(path, text)
    if language == "python":
        return python_diagnostics(path, text)
    if language == "json":
        return json_diagnostics(path, text)
    if language == "markdown":
        return markdown_diagnostics(path, text)
    return []


def project_diagnostics(
    store: ProjectStore,
    paths: Iterable[str] | None = None,
    overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Collect local diagnostics and cross-file labels for project sources."""
    root = store.root.resolve()

    wanted = {check_relative(item) for item in paths} if paths is not None else None
    overrides = {check_relative(key): value for key, value in (overrides or {}).items()}
    contents: dict[str, str] = {}
    for base in ("custom", "content", "build"):
        directory = root / base
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if (
                not path.is_file()
                or path.is_symlink()
                or path.suffix.lower() not in CUSTOM_SUFFIXES
                or not _inside_plain_chain(path, root)
            ):
                continue
            relative = path.resolve().relative_to(root).as_posix()
            if wanted is not None and relative not in wanted:
                continue
            if path.stat().st_size > FILE_MAX_BYTES:
                continue
            text = _read_text(path)
            if text is not None:
                contents[relative] = text
    contents.update(overrides)
    findings: list[dict[str, Any]] = []
    labels: dict[str, list[dict[str, Any]]] = {}
    for relative, text in contents.items():
        if language_for(relative) == "renpy":
            for number, raw in enumerate(split_lines(text), start=1):
                match = re.match(r"^\s*label\s+([A-Za-z_][A-Za-z0-9_.]*)\s*(?:\([^)]*\))?\s*:", raw)
                if match:
                    labels.setdefault(match.group(1), []).append(
                        {
                            "path": relative,
                            "line": number,
                            "column": len(raw) - len(raw.lstrip(" ")) + 1,
                        }
                    )
    for name, occurrences in labels.items():
        if len(occurrences) > 1:
            for occurrence in occurrences[1:]:
                findings.append(
                    _diagnostic(
                        "error",
                        "renpy-duplicate-label",
                        f"Duplicate label {name!r}; the first definition is at {occurrences[0]['path']}:{occurrences[0]['line']}",
                        occurrence["path"],
                        occurrence["line"],
                        occurrence["column"],
                        "local",
                    )
                )
    for relative, text in contents.items():
        findings.extend(diagnostics_for(relative, text))
        if language_for(relative) != "renpy":
            continue
        for number, raw in enumerate(split_lines(text), start=1):
            statement = raw.split("#", 1)[0]
            for match in re.finditer(r"\b(?:jump|call)\s+([A-Za-z_][A-Za-z0-9_.]*)", statement):
                target = match.group(1)
                if target in {"expression", "screen"} or target.startswith(".") or target in labels:
                    continue
                findings.append(
                    _diagnostic(
                        "warning",
                        "renpy-unresolved-label",
                        f"{target!r} is not defined in project sources; Ren'Py SDK or custom build files may provide it",
                        relative,
                        number,
                        match.start(1) + 1,
                        "local",
                    )
                )
    if paths is None:
        try:
            from .validation import validate_bundle

            issues = validate_bundle(
                store.project,
                store.bundle,
                root=store.root,
                theme=store.theme,
                assets=store.assets,
            )
            for issue in issues:
                findings.append(
                    {
                        "severity": issue.severity,
                        "code": issue.code,
                        "message": issue.message,
                        "path": issue.path,
                        "line": 1,
                        "column": 1,
                        "source": "project-validation",
                    }
                )
        except Exception:
            # A broken project is reported by project.validate; source
            # diagnostics must still be available while fixing it.
            pass
    findings.sort(
        key=lambda item: (item["severity"] != "error", item["path"], item["line"], item["column"])
    )
    errors = sum(1 for item in findings if item["severity"] == "error")
    warnings = sum(1 for item in findings if item["severity"] == "warning")
    return {
        "diagnostics": findings,
        "summary": {
            "files": len(contents),
            "errors": errors,
            "warnings": warnings,
            "blocking": errors,
            "source": "local+project-validation" if paths is None else "local",
        },
    }


def check_relative(relative: str) -> str:
    if not relative or "\x00" in relative:
        raise ProjectError("A file path is required")
    cleaned = relative.replace("\\", "/").strip()
    if cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
        raise ProjectError("Paths must be relative to the project root")
    parts = [part for part in cleaned.split("/") if part not in {"", "."}]
    if any(part == ".." for part in parts):
        raise ProjectError("Paths cannot leave the project root")
    if not parts:
        raise ProjectError("A file path is required")
    return "/".join(parts)


def resolve_file(store: ProjectStore, relative: str, *, editable: bool = False) -> tuple[Path, str]:
    """Resolve a project file, enforcing the advanced editing boundary."""

    root = store.root.resolve()
    normalized = check_relative(relative)
    parts = normalized.split("/")
    if len(parts) < 2 or parts[0] not in OWNER_ROOTS:
        raise ProjectError("Only build/, content/, and custom/ files are available")
    candidate = root / normalized
    cursor = candidate
    while cursor != root and root in cursor.parents:
        if cursor.is_symlink() or cursor.is_junction():
            raise ProjectError("Symlinked or junction paths are not available")
        cursor = cursor.parent
    path = candidate.resolve()
    if path == root or root not in path.parents:
        raise ProjectError("Path is outside the project")
    if path.suffix.lower() not in CUSTOM_SUFFIXES:
        raise ProjectError("Only .rpy, .py, .json, .md, and .txt files are supported")
    if editable and parts[0] not in EDITABLE_ROOTS:
        raise ProjectError("Only source files under custom/ can be written")
    return path, normalized


def owner_of(relative: str) -> str:
    return OWNER_ROOTS.get(relative.split("/", 1)[0], "custom")


def is_editable(relative: str) -> bool:
    return relative.split("/", 1)[0] in EDITABLE_ROOTS


# --- definitions and references ------------------------------------------

WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


def _location(path: str, line: int, column: int, text: str, kind: str) -> dict[str, Any]:
    return {
        "path": path,
        "line": line,
        "column": column,
        "endColumn": column + max(1, len(text)),
        "lineText": text,
        "kind": kind,
        "owner": owner_of(path),
        "editable": is_editable(path),
    }


def symbol_at(text: str, line: int, column: int) -> tuple[str, int, str] | None:
    """Return ``(symbol, start_column, line_text)`` at a 1-based location."""

    lines = split_lines(text)
    if not 1 <= line <= len(lines):
        return None
    raw = lines[line - 1]
    position = max(0, min(len(raw) - 1, column - 1))
    for match in WORD_RE.finditer(raw):
        if match.start() <= position <= match.end():
            return match.group(0), match.start() + 1, raw
    return None


def _python_definitions(relative: str, text: str) -> list[dict[str, Any]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    found: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(
                _location(relative, node.lineno, node.col_offset + 1, node.name, "definition")
            )
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    found.append(
                        _location(
                            relative, target.lineno, target.col_offset + 1, target.id, "definition"
                        )
                    )
    return found


RENPY_DEFINITION_RE = re.compile(
    r"^\s*(label|define|default|image|transform|screen|style)\s+([A-Za-z_][A-Za-z0-9_.]*)"
)


def _renpy_definitions(relative: str, text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for number, raw in enumerate(split_lines(text), start=1):
        match = RENPY_DEFINITION_RE.match(raw)
        if match:
            start = raw.find(match.group(2), raw.find(match.group(1)) + len(match.group(1)))
            found.append(_location(relative, number, start + 1, match.group(2), match.group(1)))
    return found


def _code_entries(store: ProjectStore, extensions: set[str]) -> Iterable[tuple[str, str]]:
    root = store.root.resolve()
    for base in ("custom", "content", "build"):
        directory = root / base
        if not directory.is_dir():
            continue
        for candidate in sorted(directory.rglob("*")):
            if (
                not candidate.is_file()
                or candidate.is_symlink()
                or candidate.suffix.lower() not in extensions
                or not _inside_plain_chain(candidate, root)
            ):
                continue
            if candidate.stat().st_size > FILE_MAX_BYTES:
                continue
            body = _read_text(candidate)
            if body is None:
                continue
            relative = candidate.resolve().relative_to(root).as_posix()
            yield relative, body


def definitions(store: ProjectStore, path: str, line: int, column: int) -> dict[str, Any]:
    """Find label, image, define, function, and class definitions for a symbol."""

    source_path, normalized = resolve_file(store, path)
    body = _read_text(source_path) if source_path.is_file() else None
    if body is None:
        raise ProjectError(f"File does not exist or is not UTF-8: {path}")
    selected = symbol_at(body, line, column)
    if selected is None:
        return {"symbol": "", "locations": []}
    symbol = selected[0]
    found: list[dict[str, Any]] = []
    for relative, text in _code_entries(store, {".rpy", ".py"}):
        candidates = (
            _python_definitions(relative, text)
            if language_for(relative) == "python"
            else _renpy_definitions(relative, text)
        )
        found.extend(item for item in candidates if item["lineText"] == symbol)
    found.sort(key=lambda item: (item["path"], item["line"], item["column"]))
    return {"symbol": symbol, "locations": found[:200]}


def references(store: ProjectStore, path: str, line: int, column: int) -> dict[str, Any]:
    """Find textual references to the symbol at a location across code files."""

    source_path, _ = resolve_file(store, path)
    body = _read_text(source_path) if source_path.is_file() else None
    if body is None:
        raise ProjectError(f"File does not exist or is not UTF-8: {path}")
    selected = symbol_at(body, line, column)
    if selected is None:
        return {"symbol": "", "locations": [], "truncated": False}
    symbol = selected[0]
    pattern = re.compile(r"(?<![A-Za-z0-9_.])" + re.escape(symbol) + r"(?![A-Za-z0-9_.])")
    found: list[dict[str, Any]] = []
    truncated = False
    for relative, text in _code_entries(store, CUSTOM_SUFFIXES):
        for number, raw in enumerate(split_lines(text), start=1):
            for match in pattern.finditer(raw):
                found.append(_location(relative, number, match.start() + 1, raw, "reference"))
                if len(found) >= 500:
                    truncated = True
                    break
            if truncated:
                break
        if truncated:
            break
    return {"symbol": symbol, "locations": found, "truncated": truncated}


GENERATED_FOR_KIND = {
    "characters": "10_characters.rpy",
    "dialogues": "30_dialogue.rpy",
    "scenes": "35_scenes.rpy",
    "encounters": "40_encounters.rpy",
    "sprites": "05_assets.rpy",
    "locations": "05_assets.rpy",
    "variables": "20_state.rpy",
    "quests": "20_state.rpy",
    "items": "20_state.rpy",
    "relationships": "20_state.rpy",
    "events": "20_state.rpy",
    "endings": "20_state.rpy",
    "schedules": "20_state.rpy",
    "actions": "20_state.rpy",
    "clues": "20_state.rpy",
}


def relationship_map(store: ProjectStore) -> dict[str, Any]:
    """Map authored records to generated data and Ren'Py script candidates."""

    root = store.root.resolve()
    records: list[dict[str, Any]] = []
    for base, items in (
        ("characters", store.bundle.characters),
        ("locations", store.bundle.locations),
        ("variables", store.bundle.variables),
        ("dialogues", store.bundle.dialogues),
        ("scenes", store.bundle.scenes),
        ("events", store.bundle.events),
        ("endings", store.bundle.endings),
        ("schedules", store.bundle.schedules),
        ("encounters", store.bundle.encounters),
        ("actions", store.bundle.actions),
        ("clues", store.bundle.clues),
        ("quests", store.bundle.quests),
        ("items", store.bundle.items),
        ("relationships", store.bundle.relationships),
        ("sprites", store.bundle.sprites),
    ):
        for item in items:
            data = f"build/game/owvn_content/{base}.json"
            script = GENERATED_FOR_KIND.get(base)
            generated_script = f"build/game/owvn_generated/{script}" if script else None
            records.append(
                {
                    "kind": base,
                    "id": item.id,
                    "name": item.name,
                    "source": f"content/{base}/{item.id}.json",
                    "generatedData": data if (root / data).is_file() else None,
                    "generatedScript": generated_script
                    if generated_script and (root / generated_script).is_file()
                    else None,
                }
            )
    return {"records": records}


# --- reviewed multi-file change sets -------------------------------------

CHANGE_SET_MAX_BYTES = 4_000_000


def _normalize_changes(files: Any) -> list[dict[str, Any]]:
    if not isinstance(files, list) or not files:
        raise ProjectError("A code change set needs a non-empty files list")
    if len(files) > CHANGE_SET_FILE_LIMIT:
        raise ProjectError(f"A code change set is limited to {CHANGE_SET_FILE_LIMIT} files")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in files:
        if not isinstance(raw, dict):
            raise ProjectError("Each code change must be an object")
        path = check_relative(str(raw.get("path") or ""))
        if path in seen:
            raise ProjectError(f"Duplicate code change for {path}")
        seen.add(path)
        deleting = bool(raw.get("delete", False))
        text_value = raw.get("text", "")
        if not deleting and not isinstance(text_value, str):
            raise ProjectError(f"Code change text for {path} must be a string")
        base_hash = raw.get("baseHash")
        if base_hash is not None and not isinstance(base_hash, str):
            raise ProjectError(f"Code change baseHash for {path} must be a string")
        normalized.append(
            {
                "path": path,
                "text": "" if deleting else text_value,
                "baseHash": base_hash or "",
                "delete": deleting,
            }
        )
    return normalized


def preview_change_set(store: ProjectStore, files: Any) -> dict[str, Any]:
    """Validate and diff a reviewed multi-file custom source change."""

    entries = _normalize_changes(files)
    previews: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    total_bytes = 0
    for entry in entries:
        path, normalized = resolve_file(store, entry["path"], editable=True)
        current_text = _read_text(path) if path.is_file() else None
        current_hash = sha256_text(current_text) if current_text is not None else ""
        deleting = entry["delete"]
        incoming = "" if deleting else entry["text"]
        if path.is_file() and not entry["baseHash"]:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "revision-required",
                    "message": "The file exists; include the revision you opened before saving",
                    "currentRevision": current_hash,
                }
            )
        elif path.is_file() and entry["baseHash"] != current_hash:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "stale-revision",
                    "message": "The file changed on disk after it was opened",
                    "currentRevision": current_hash,
                }
            )
        elif not path.is_file() and entry["baseHash"]:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "missing-base",
                    "message": "The file no longer exists on disk",
                    "currentRevision": "",
                }
            )
        elif deleting and not path.is_file():
            conflicts.append(
                {
                    "path": normalized,
                    "code": "missing-file",
                    "message": "The file no longer exists on disk",
                    "currentRevision": "",
                }
            )
        data = incoming.encode("utf-8")
        total_bytes += len(data)
        if len(data) > FILE_MAX_BYTES:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "too-large",
                    "message": "File is larger than the 512 KB editor limit",
                    "currentRevision": current_hash,
                }
            )
        if "\x00" in incoming:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "binary-text",
                    "message": "Binary content is not accepted",
                    "currentRevision": current_hash,
                }
            )
        old_text = current_text or ""
        new_text = "" if deleting else incoming
        diff_lines = list(
            difflib.unified_diff(
                split_lines(old_text),
                split_lines(new_text),
                fromfile=f"a/{normalized}" if path.is_file() else "/dev/null",
                tofile="/dev/null" if deleting else f"b/{normalized}",
                lineterm="",
            )
        )
        action = "delete" if deleting else ("create" if not path.is_file() else "update")
        previews.append(
            {
                "path": normalized,
                "action": action,
                "owner": "custom",
                "editable": True,
                "beforeBytes": len(old_text.encode("utf-8")),
                "afterBytes": len(new_text.encode("utf-8")),
                "beforeRevision": current_hash,
                "afterRevision": "" if deleting else sha256_text(new_text),
                "diff": "\n".join(diff_lines)[:200_000],
                "text": new_text,
            }
        )
    if total_bytes > CHANGE_SET_MAX_BYTES:
        conflicts.append(
            {
                "path": "",
                "code": "change-set-too-large",
                "message": "This change set is larger than the 4 MB preview limit",
                "currentRevision": "",
            }
        )
    return {
        "applicable": not conflicts and bool(previews),
        "files": previews,
        "conflicts": conflicts,
        "summary": {
            "fileCount": len(previews),
            "created": sum(1 for item in previews if item["action"] == "create"),
            "updated": sum(1 for item in previews if item["action"] == "update"),
            "deleted": sum(1 for item in previews if item["action"] == "delete"),
            "conflictCount": len(conflicts),
        },
    }


def apply_change_set(store: ProjectStore, preview: dict[str, Any]) -> dict[str, Any]:
    """Apply a previewed custom source change set with one backup and rollback."""

    root = store.root.resolve()
    if not preview.get("applicable"):
        raise ProjectError("This code change set has conflicts or no changes")
    entries: list[tuple[Path, str, str, bool]] = []
    for item in preview["files"]:
        path, normalized = resolve_file(store, item["path"], editable=True)
        current_text = _read_text(path) if path.is_file() else None
        current_hash = sha256_text(current_text) if current_text is not None else ""
        expected = item.get("beforeRevision") or ""
        if current_hash != expected:
            raise ProjectError(f"File changed on disk; reload before saving: {normalized}")
        if item["action"] == "delete":
            entries.append((path, normalized, "", True))
        else:
            entries.append((path, normalized, item.get("text", ""), False))
    backup = store.backup_custom_files(
        [path for path, _, _, _ in entries], reason="custom-change-set"
    )
    change_set_id = _change_set_name()
    records: list[dict[str, Any]] = []
    for item in preview["files"]:
        path = (root / item["path"]).resolve()
        before_text = _read_text(path) if path.is_file() else None
        records.append(
            {
                "path": item["path"],
                "action": item["action"],
                "beforeRevision": item["beforeRevision"],
                "afterRevision": item["afterRevision"],
                "beforeText": before_text,
                "afterText": item.get("text", "") if item["action"] != "delete" else None,
            }
        )
    journal = {
        "format": "owvn.code-change-set",
        "formatVersion": 1,
        "id": change_set_id,
        "createdAt": _iso(_utc_now()),
        "projectId": store.project.id,
        "backup": str(backup) if backup else None,
        "files": records,
    }
    journal_path = _change_set_path(store, change_set_id)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(journal_path, journal)
    backups: list[tuple[Path, bytes | None]] = []
    try:
        for path, normalized, text, deleting in entries:
            backups.append((path, path.read_bytes() if path.is_file() else None))
            if deleting:
                path.unlink(missing_ok=True)
            else:
                atomic_write_text(path, text)
    except BaseException:
        for path, data in reversed(backups):
            if data is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        journal_path.unlink(missing_ok=True)
        raise
    return {
        "applied": True,
        "files": [item["path"] for item in preview["files"]],
        "backup": str(backup) if backup else None,
        "changeSet": change_set_id,
        "summary": preview["summary"],
    }


def _change_set_name() -> str:
    stamp = _utc_now().strftime("%Y%m%dT%H%M%S%fZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def _change_set_path(store: ProjectStore, name: str) -> Path:
    if not name or Path(name).name != name or "/" in name or "\\" in name:
        raise ProjectError("Invalid code change set name")
    folder = (store.root / ".owvn" / "change-sets").resolve()
    return folder / f"{name}.json"


def list_change_sets(store: ProjectStore) -> list[dict[str, Any]]:
    folder = (store.root / ".owvn" / "change-sets").resolve()
    if not folder.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if raw.get("format") != "owvn.code-change-set" or raw.get("projectId") != store.project.id:
            continue
        entries.append(
            {
                "name": path.stem,
                "createdAt": raw.get("createdAt", ""),
                "files": [item.get("path", "") for item in raw.get("files", [])],
                "summary": {
                    "fileCount": len(raw.get("files", [])),
                    "created": sum(
                        1 for item in raw.get("files", []) if item.get("action") == "create"
                    ),
                    "updated": sum(
                        1 for item in raw.get("files", []) if item.get("action") == "update"
                    ),
                    "deleted": sum(
                        1 for item in raw.get("files", []) if item.get("action") == "delete"
                    ),
                },
            }
        )
    entries.sort(key=lambda item: item["createdAt"], reverse=True)
    return entries


def _diff_text(relative: str, before_text: Any, after_text: Any) -> str:
    before = "" if before_text is None else str(before_text)
    after = "" if after_text is None else str(after_text)
    if before == after:
        return ""
    lines = list(
        difflib.unified_diff(
            split_lines(before),
            split_lines(after),
            fromfile=f"a/{relative}",
            tofile=f"b/{relative}",
            lineterm="",
        )
    )
    return "\n".join(lines)


def show_change_set(store: ProjectStore, name: str) -> dict[str, Any]:
    """Return a reviewed change set with per-file diffs and stored source."""

    path = _change_set_path(store, name)
    if not path.is_file():
        raise ProjectError(f"Unknown code change set: {name}")
    try:
        journal = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Invalid code change set: {name}") from exc
    if (
        journal.get("projectId") != store.project.id
        or journal.get("format") != "owvn.code-change-set"
    ):
        raise ProjectError("Code change set belongs to another project")
    files: list[dict[str, Any]] = []
    for record in journal.get("files", []):
        before_text = record.get("beforeText")
        after_text = record.get("afterText")
        files.append(
            {
                "path": record.get("path", ""),
                "action": record.get("action", "update"),
                "beforeRevision": record.get("beforeRevision", ""),
                "afterRevision": record.get("afterRevision", ""),
                "beforeText": before_text,
                "afterText": after_text,
                "diff": _diff_text(str(record.get("path") or ""), before_text, after_text),
            }
        )
    return {
        "name": name,
        "createdAt": journal.get("createdAt", ""),
        "projectId": journal.get("projectId", ""),
        "backup": journal.get("backup"),
        "files": files,
        "summary": {
            "fileCount": len(files),
            "created": sum(1 for item in files if item["action"] == "create"),
            "updated": sum(1 for item in files if item["action"] == "update"),
            "deleted": sum(1 for item in files if item["action"] == "delete"),
            "conflictCount": 0,
        },
    }


def revert_change_set(
    store: ProjectStore,
    name: str,
    *,
    files: Iterable[str] | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Preview then revert one reviewed code change set, optionally per file."""

    path = _change_set_path(store, name)
    if not path.is_file():
        raise ProjectError(f"Unknown code change set: {name}")
    try:
        journal = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Invalid code change set: {name}") from exc
    if (
        journal.get("projectId") != store.project.id
        or journal.get("format") != "owvn.code-change-set"
    ):
        raise ProjectError("Code change set belongs to another project")
    selected = {check_relative(item) for item in files} if files is not None else None
    records = [
        item
        for item in journal.get("files", [])
        if selected is None or item.get("path") in selected
    ]
    if not records:
        raise ProjectError("No files in this code change set match the request")
    conflicts: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    for record in records:
        target, normalized = resolve_file(store, str(record.get("path") or ""), editable=True)
        current = _read_text(target) if target.is_file() else None
        current_hash = sha256_text(current) if current is not None else ""
        expected = str(record.get("afterRevision") or "")
        if record.get("action") == "delete":
            if target.exists():
                conflicts.append(
                    {
                        "path": normalized,
                        "code": "changed-after-apply",
                        "message": "The file was recreated after the change set was applied",
                    }
                )
                continue
        elif current_hash != expected:
            conflicts.append(
                {
                    "path": normalized,
                    "code": "changed-after-apply",
                    "message": "The file changed after the change set was applied",
                }
            )
            continue
        targets.append({**record, "path": normalized, "target": target})
    preview = {
        "name": name,
        "applicable": not conflicts and bool(targets),
        "files": [
            {
                "path": item["path"],
                "action": item["action"],
                "beforeRevision": item.get("afterRevision", ""),
                "afterRevision": item.get("beforeRevision", ""),
            }
            for item in targets
        ],
        "conflicts": conflicts,
    }
    if not apply:
        return preview
    if conflicts:
        raise ProjectError("Code change set cannot be reverted without conflicts")
    backup = store.backup_custom_files(
        [item["target"] for item in targets if item["target"].is_file()],
        reason="custom-change-set-undo",
    )
    snapshots: list[tuple[Path, bytes | None]] = []
    try:
        for item in targets:
            target = item["target"]
            snapshots.append((target, target.read_bytes() if target.is_file() else None))
            before_text = item.get("beforeText")
            if before_text is None:
                target.unlink(missing_ok=True)
            else:
                atomic_write_text(target, str(before_text))
    except BaseException:
        for target, data in reversed(snapshots):
            if data is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        raise
    return {
        **preview,
        "reverted": True,
        "backup": str(backup) if backup else None,
    }
