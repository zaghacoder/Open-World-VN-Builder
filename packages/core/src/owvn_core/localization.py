from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from .bundle import ContentBundle
from .store import atomic_write_json, atomic_write_text


def line_entries(bundle: ContentBundle, *, language: str = "en") -> list[dict[str, Any]]:
    """Return every authored dialogue and choice line with its stable key."""

    entries: list[dict[str, Any]] = []
    characters = {item.id: item for item in bundle.characters}
    for dialogue in sorted(bundle.dialogues, key=lambda item: item.id):
        for node in dialogue.nodes:
            if node.type == "say":
                speaker = characters.get(node.speaker or "")
                entries.append(
                    {
                        "lineId": dialogue.line_id_for(node),
                        "dialogueId": dialogue.id,
                        "nodeId": node.id,
                        "choiceId": None,
                        "kind": "say",
                        "speaker": node.speaker,
                        "speakerName": speaker.name if speaker else None,
                        "source": node.text or "",
                        "language": language,
                        "translation": "",
                    }
                )
            if node.type == "choice":
                for index, choice in enumerate(node.choices):
                    entries.append(
                        {
                            "lineId": dialogue.line_id_for(node, index),
                            "dialogueId": dialogue.id,
                            "nodeId": node.id,
                            "choiceId": choice.id,
                            "kind": "choice",
                            "speaker": None,
                            "speakerName": None,
                            "source": choice.text,
                            "language": language,
                            "translation": "",
                        }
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
