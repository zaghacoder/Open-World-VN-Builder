from __future__ import annotations

import csv
import json
from pathlib import Path

from owvn_core.localization import export_localization, line_entries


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
