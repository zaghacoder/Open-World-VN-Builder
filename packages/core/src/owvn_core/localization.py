from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from .bundle import ContentBundle
from .errors import ProjectError
from .models import LINE_ID_PATTERN, TranslationCatalog, TranslationLine
from .store import atomic_write_json, atomic_write_text

LANGUAGE_PATTERN = r"^[a-z]{2}(-[A-Z]{2})?$"
MAX_TRANSLATION_LENGTH = 8000


def gameplay_line_id(record_kind: str, record_id: str, field: str) -> str:
    """Return the stable localization key for gameplay prose."""

    return f"owvn_{record_kind}_{record_id}_{field}"


def _add_entry(
    entries: list[dict[str, Any]],
    seen: set[str],
    entry: dict[str, Any],
) -> None:
    line_id = entry["lineId"]
    if line_id in seen:
        raise ProjectError(f"Duplicate localization line id: {line_id}")
    seen.add(line_id)
    entries.append(entry)


def line_entries(bundle: ContentBundle, *, language: str = "en") -> list[dict[str, Any]]:
    """Return every authored dialogue, choice, action, and clue line with its stable key."""

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    catalog = bundle.translation(language)
    translations = {
        line.line_id: line.translation for line in (catalog.lines if catalog else [])
    }
    characters = {item.id: item for item in bundle.characters}
    for dialogue in sorted(bundle.dialogues, key=lambda item: item.id):
        for node in dialogue.nodes:
            if node.type == "say":
                speaker = characters.get(node.speaker or "")
                _add_entry(
                    entries,
                    seen,
                    {
                        "lineId": dialogue.line_id_for(node),
                        "dialogueId": dialogue.id,
                        "nodeId": node.id,
                        "choiceId": None,
                        "kind": "say",
                        "field": "text",
                        "recordId": None,
                        "speaker": node.speaker,
                        "speakerName": speaker.name if speaker else None,
                        "source": node.text or "",
                        "language": language,
                        "translation": translations.get(dialogue.line_id_for(node), ""),
                    },
                )
            if node.type == "choice":
                for index, choice in enumerate(node.choices):
                    _add_entry(
                        entries,
                        seen,
                        {
                            "lineId": dialogue.line_id_for(node, index),
                            "dialogueId": dialogue.id,
                            "nodeId": node.id,
                            "choiceId": choice.id,
                            "kind": "choice",
                            "field": "text",
                            "recordId": None,
                            "speaker": None,
                            "speakerName": None,
                            "source": choice.text,
                            "language": language,
                            "translation": translations.get(
                                dialogue.line_id_for(node, index), ""
                            ),
                        },
                    )
    for action in sorted(bundle.actions, key=lambda item: item.id):
        for field in ("name", "description", "locked_text", "result_text"):
            source = getattr(action, field)
            if not source:
                continue
            line_id = gameplay_line_id("action", action.id, field)
            _add_entry(
                entries,
                seen,
                {
                    "lineId": line_id,
                    "dialogueId": None,
                    "nodeId": None,
                    "choiceId": None,
                    "kind": "action",
                    "field": field,
                    "recordId": action.id,
                    "speaker": None,
                    "speakerName": None,
                    "source": source,
                    "language": language,
                    "translation": translations.get(line_id, ""),
                },
            )
    for clue in sorted(bundle.clues, key=lambda item: item.id):
        for field in ("name", "description"):
            source = getattr(clue, field)
            if not source:
                continue
            line_id = gameplay_line_id("clue", clue.id, field)
            _add_entry(
                entries,
                seen,
                {
                    "lineId": line_id,
                    "dialogueId": None,
                    "nodeId": None,
                    "choiceId": None,
                    "kind": "clue",
                    "field": field,
                    "recordId": clue.id,
                    "speaker": None,
                    "speakerName": None,
                    "source": source,
                    "language": language,
                    "translation": translations.get(line_id, ""),
                },
            )
    return entries


def _csv_text(entries: list[dict[str, Any]]) -> str:
    output = io.StringIO(newline="")
    fields = [
        "lineId",
        "dialogueId",
        "nodeId",
        "choiceId",
        "kind",
        "field",
        "recordId",
        "speaker",
        "speakerName",
        "source",
        "language",
        "translation",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for entry in entries:
        writer.writerow({field: entry.get(field) or "" for field in fields})
    return output.getvalue()


def export_localization(
    bundle: ContentBundle,
    destination: Path | str,
    *,
    language: str = "en",
) -> dict[str, Any]:
    """Write a CSV/JSON translation catalog and return a summary."""

    target = Path(destination)
    if target.suffix.lower() == ".csv":
        csv_path = target
        json_path = target.with_suffix(".json")
    elif target.suffix.lower() == ".json":
        json_path = target
        csv_path = target.with_suffix(".csv")
    else:
        csv_path = target / "strings.csv"
        json_path = target / "strings.json"
    entries = line_entries(bundle, language=language)
    payload = {
        "format": "owvn.localization",
        "formatVersion": 1,
        "language": language,
        "lineCount": len(entries),
        "lines": entries,
    }
    atomic_write_text(csv_path, _csv_text(entries))
    atomic_write_json(json_path, payload)
    return {
        "csv": str(csv_path),
        "json": str(json_path),
        "lineCount": len(entries),
        "language": language,
    }


def _declared_language(payload: Any) -> str | None:
    if isinstance(payload, dict):
        value = payload.get("language")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _read_rows(source: Path) -> tuple[str | None, list[Any]]:
    if not source.is_file():
        raise ProjectError(f"Localization file does not exist: {source}")
    text = source.read_text(encoding="utf-8-sig")
    if source.suffix.lower() == ".csv":
        reader = csv.DictReader(io.StringIO(text))
        fields = [field.strip() for field in (reader.fieldnames or [])]
        language = None
        rows: list[Any] = []
        for raw in reader:
            row = {str(key or "").strip(): value for key, value in raw.items()}
            if not language and isinstance(row.get("language"), str):
                language = row["language"].strip() or None
            rows.append(row)
        if "lineId" not in fields:
            raise ProjectError("Localization CSV needs a lineId column")
        return language, rows
    if source.suffix.lower() == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid localization JSON: {exc}") from exc
        if isinstance(payload, list):
            return None, payload
        if not isinstance(payload, dict):
            raise ProjectError("Localization JSON must contain an object or a list of lines")
        if payload.get("format") not in (None, "owvn.localization"):
            raise ProjectError(f"Unsupported localization format: {payload.get('format')!r}")
        version = payload.get("formatVersion", 1)
        if version != 1:
            raise ProjectError(f"Unsupported localization format version: {version!r}")
        lines = payload.get("lines")
        if not isinstance(lines, list):
            raise ProjectError("Localization JSON needs a lines list")
        return _declared_language(payload), lines
    raise ProjectError("Localization import needs a .csv or .json file")


def _row_value(row: Any, *names: str) -> str:
    if not isinstance(row, dict):
        return ""
    for name in names:
        value = row.get(name)
        if isinstance(value, str):
            return value
    return ""


def _row_line_id(row: Any) -> str:
    return _row_value(row, "lineId", "line_id").strip()


def _row_translation(row: Any) -> str:
    return _row_value(row, "translation", "text", "target")


def _row_source(row: Any) -> str:
    return _row_value(row, "source", "original")


def preview_localization(
    bundle: ContentBundle,
    source: Path | str,
    *,
    language: str | None = None,
) -> dict[str, Any]:
    """Compare a translated CSV/JSON file with the current authored lines."""

    path = Path(source)
    declared, rows = _read_rows(path)
    target_language = (language or declared or "").strip()
    entries = line_entries(bundle)
    current = {entry["lineId"]: entry["source"] for entry in entries}
    invalid: list[dict[str, Any]] = []
    duplicates: list[str] = []
    extra: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    translated: dict[str, str] = {}
    seen: set[str] = set()
    imported_sources: dict[str, str] = {}

    if not target_language or not re.fullmatch(LANGUAGE_PATTERN, target_language):
        invalid.append(
            {
                "index": 0,
                "lineId": None,
                "message": "Choose a language such as es, fr, or pt-BR",
            }
        )
    if declared and target_language and declared != target_language:
        invalid.append(
            {
                "index": 0,
                "lineId": None,
                "message": f"File declares language {declared!r}, not {target_language!r}",
            }
        )

    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            invalid.append({"index": index, "lineId": None, "message": "Row is not an object"})
            continue
        line_id = _row_line_id(row)
        translation = _row_translation(row)
        original = _row_source(row)
        if not line_id or not re.fullmatch(LINE_ID_PATTERN, line_id):
            invalid.append(
                {"index": index, "lineId": line_id or None, "message": "Invalid lineId"}
            )
            continue
        if len(translation) > MAX_TRANSLATION_LENGTH:
            invalid.append(
                {
                    "index": index,
                    "lineId": line_id,
                    "message": f"Translation exceeds {MAX_TRANSLATION_LENGTH} characters",
                }
            )
            continue
        if line_id in seen:
            duplicates.append(line_id)
            continue
        seen.add(line_id)
        if line_id not in current:
            extra.append({"lineId": line_id, "translation": translation})
            continue
        if translation.strip():
            translated[line_id] = translation
        if original:
            imported_sources[line_id] = original

    for entry in entries:
        line_id = entry["lineId"]
        if line_id in imported_sources and imported_sources[line_id] != current[line_id]:
            changed.append(
                {
                    "lineId": line_id,
                    "previousSource": imported_sources[line_id],
                    "currentSource": current[line_id],
                    "reason": "imported-source-changed",
                }
            )
        existing = bundle.translations.get(target_language) if target_language else None
        if existing:
            stored = next((line for line in existing.lines if line.line_id == line_id), None)
            if stored and stored.source and stored.source != current[line_id]:
                if not any(item["lineId"] == line_id for item in changed):
                    changed.append(
                        {
                            "lineId": line_id,
                            "previousSource": stored.source,
                            "currentSource": current[line_id],
                            "reason": "catalog-source-changed",
                        }
                    )

    missing = [
        {"lineId": entry["lineId"], "source": entry["source"]}
        for entry in entries
        if entry["lineId"] not in translated
    ]
    extra_ids = {item["lineId"] for item in extra}
    return {
        "ok": not invalid and not duplicates,
        "path": str(path),
        "language": target_language,
        "declaredLanguage": declared,
        "lineCount": len(entries),
        "translatedCount": len(translated),
        "missingCount": len(missing),
        "extraCount": len(extra),
        "duplicateCount": len(duplicates),
        "changedCount": len(changed),
        "missing": missing,
        "extra": extra,
        "duplicate": duplicates,
        "changed": changed,
        "invalid": invalid,
        "unknownCount": len(extra_ids),
    }


def catalog_from_file(
    bundle: ContentBundle,
    source: Path | str,
    *,
    language: str,
) -> TranslationCatalog:
    """Build a validated catalog from a translation file, keeping current sources."""

    path = Path(source)
    declared, rows = _read_rows(path)
    if declared and declared != language:
        raise ProjectError(f"File declares language {declared!r}, not {language!r}")
    if not re.fullmatch(LANGUAGE_PATTERN, language):
        raise ProjectError(f"Invalid language code: {language!r}")
    current = {entry["lineId"]: entry["source"] for entry in line_entries(bundle)}
    translations: dict[str, str] = {}
    for row in rows:
        line_id = _row_line_id(row)
        translation = _row_translation(row)
        if line_id in current and translation.strip():
            translations[line_id] = translation
    lines = [
        TranslationLine(
            line_id=entry["lineId"],
            source=entry["source"],
            translation=translations[entry["lineId"]],
        )
        for entry in line_entries(bundle)
        if entry["lineId"] in translations
    ]
    try:
        return TranslationCatalog(language=language, lines=lines)
    except PydanticValidationError as exc:
        raise ProjectError("Translation catalog is invalid") from exc


def ensure_catalog(bundle: ContentBundle, catalog: TranslationCatalog) -> None:
    """Raise when a stored catalog cannot be represented by the current schema."""

    try:
        TranslationCatalog.model_validate(catalog.model_dump(by_alias=True))
    except PydanticValidationError as exc:
        raise ProjectError("Translation catalog is invalid") from exc
