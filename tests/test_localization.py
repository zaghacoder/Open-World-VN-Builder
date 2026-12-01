from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from owvn_core.errors import ProjectError
from owvn_core.localization import export_localization, line_entries
from owvn_core.store import ProjectStore


def test_line_entries_are_stable_and_unique(store) -> None:
    entries = line_entries(store.bundle)
    ids = [entry["lineId"] for entry in entries]
    assert len(ids) == len(set(ids))
    assert "line_morning_m2" in ids
    assert "line_arrival_choice_stay" in ids
    assert all(entry["language"] == "en" for entry in entries)
    assert all(entry["translation"] == "" for entry in entries)


def test_export_writes_matching_csv_and_json(store, tmp_path: Path) -> None:
    destination = tmp_path / "translations"
    result = export_localization(store.bundle, destination, language="en")
    payload = json.loads(Path(result["json"]).read_text(encoding="utf-8"))
    with Path(result["csv"]).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert result["lineCount"] == len(payload["lines"]) == len(rows)
    assert payload["format"] == "owvn.localization"
    assert rows[0]["lineId"] == payload["lines"][0]["lineId"]
    assert rows[0]["source"] == payload["lines"][0]["source"]
    assert payload["lines"][0]["translation"] == ""


def test_export_accepts_a_direct_json_path(store, tmp_path: Path) -> None:
    target = tmp_path / "strings.json"
    result = export_localization(store.bundle, target, language="fr")
    assert result["json"] == str(target)
    assert result["csv"] == str(target.with_suffix(".csv"))
    assert target.with_suffix(".csv").is_file()
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["language"] == "fr"
    assert all(entry["language"] == "fr" for entry in payload["lines"])


def _translated_catalog(store, tmp_path: Path, language: str = "es") -> Path:
    result = export_localization(store.bundle, tmp_path / f"{language}.json", language=language)
    path = Path(result["json"])
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["lines"][0]["translation"] = "Hola, viajero."
    payload["lines"][1]["translation"] = "La niebla se cierra."
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_translation_import_round_trip_and_backup(store, tmp_path: Path) -> None:
    path = _translated_catalog(store, tmp_path)
    preview = store.preview_localization(path)
    assert preview["ok"] is True
    assert preview["language"] == "es"
    assert preview["translatedCount"] == 2
    assert preview["missingCount"] == preview["lineCount"] - 2

    applied = store.import_localization(path)
    assert applied["language"] == "es"
    assert applied["backup"] is None
    target = store.root / "localization" / "es.json"
    assert target.is_file()
    catalog = json.loads(target.read_text(encoding="utf-8"))
    assert catalog["format"] == "owvn.localization"
    assert len(catalog["lines"]) == 2
    assert catalog["lines"][0]["translation"] == "Hola, viajero."

    reopened = ProjectStore.open(store.root)
    assert reopened.translations["es"].lines[0].translation == "Hola, viajero."
    exported = export_localization(reopened.bundle, tmp_path / "roundtrip", language="es")
    payload = json.loads(Path(exported["json"]).read_text(encoding="utf-8"))
    translated = {line["lineId"]: line["translation"] for line in payload["lines"]}
    assert translated[catalog["lines"][0]["lineId"]] == "Hola, viajero."

    payload["lines"][0]["translation"] = "Hola de nuevo."
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    second = store.import_localization(path)
    assert second["backup"] is not None
    assert Path(second["backup"]).is_file()


def test_translation_preview_reports_duplicates_extra_and_changed(store, tmp_path: Path) -> None:
    path = _translated_catalog(store, tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    first = payload["lines"][0]
    first["source"] = "An old source"
    payload["lines"].append(
        {"lineId": "line_not_authored", "source": "x", "translation": "y"}
    )
    payload["lines"].append(dict(first))
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    preview = store.preview_localization(path)
    assert preview["ok"] is False
    assert preview["duplicateCount"] == 1
    assert preview["extraCount"] == 1
    assert preview["changedCount"] >= 1
    with pytest.raises(ProjectError):
        store.import_localization(path)
    assert not (store.root / "localization" / "es.json").exists()


def test_translation_import_rejects_a_mismatched_language(store, tmp_path: Path) -> None:
    path = _translated_catalog(store, tmp_path)
    preview = store.preview_localization(path, language="fr")
    assert preview["ok"] is False
    assert any("declares language" in item["message"] for item in preview["invalid"])
