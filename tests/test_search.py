from __future__ import annotations

import json

import pytest

from owvn_core.errors import ProjectError, ValidationFailure
from owvn_core.models import Location, dump
from owvn_core.search import (
    SearchOptions,
    apply_plan,
    options_from_payload,
    plan_refactor,
    preview_refactor,
    search,
)
from owvn_core.store import ProjectStore


def test_search_groups_documents_and_marks_protected_fields(store: ProjectStore) -> None:
    result = search(store, SearchOptions("harbor", kinds=("locations",)))
    assert result["documentCount"] == 2
    assert result["matchCount"] >= 3
    ids = [
        match
        for document in result["documents"]
        for match in document["matches"]
        if match["path"] == "id"
    ]
    assert ids
    assert all(not item["replaceable"] for item in ids)
    assert all(item["reason"] for item in ids)
    text = [
        match
        for document in result["documents"]
        for match in document["matches"]
        if match["field"] == "description"
    ]
    assert text
    assert all(item["replaceable"] for item in text)


def test_search_honors_case_word_and_regex_options(store: ProjectStore) -> None:
    case_sensitive = search(store, SearchOptions("Harbor", case_sensitive=True))
    loose = search(store, SearchOptions("harbor", case_sensitive=False))
    assert case_sensitive["totalMatchCount"] < loose["totalMatchCount"]

    whole = search(store, SearchOptions("harbo", whole_word=True))
    assert whole["totalMatchCount"] == 0

    regex = search(store, SearchOptions(r"harbo[u]?r", regex=True))
    assert regex["totalMatchCount"] > 0


def test_search_rejects_empty_and_invalid_patterns(store: ProjectStore) -> None:
    with pytest.raises(ProjectError):
        search(store, SearchOptions("   "))
    with pytest.raises(ProjectError):
        search(store, SearchOptions("(", regex=True))
    with pytest.raises(ProjectError):
        options_from_payload({"query": "x", "kinds": ["not-a-kind"]})


def test_preview_does_not_write_and_apply_is_one_backup_batch(store: ProjectStore) -> None:
    build_sentinel = store.root / "build" / "sentinel.txt"
    build_sentinel.parent.mkdir(parents=True, exist_ok=True)
    build_sentinel.write_text("generated", encoding="utf-8")
    before = store.project.content_version
    options = SearchOptions("Harbor", "Cove", case_sensitive=True, whole_word=True)
    plan = plan_refactor(store, options)
    assert plan.preview["applicable"]
    assert plan.preview["replacementCount"] > 0
    assert store.project.content_version == before
    assert plan.preview["changedDocumentCount"] > 1

    result = apply_plan(store, plan)
    assert result["contentVersion"] == before + 1
    assert result["backupName"]
    assert store.project.content_version == before + 1
    assert build_sentinel.read_text(encoding="utf-8") == "generated"
    assert store.list_backups()[0]["reason"] == "refactor"

    project_payload = json.loads((store.root / "project.json").read_text(encoding="utf-8"))
    assert "Cove" in project_payload["name"] or "Harbor" not in project_payload["name"]
    assert (store.root / result["backup"] / "project.json").is_file()
    restored = store.restore_backup(result["backupName"])
    assert restored["restored"]
    assert store.project.content_version == before


def test_stable_ids_and_references_are_never_rewritten(store: ProjectStore) -> None:
    before = {
        path.name: path.read_text(encoding="utf-8")
        for path in store.content_dir.rglob("*.json")
    }
    plan = plan_refactor(store, SearchOptions("harbor_night", "other_scene"))
    assert plan.preview["replacementCount"] == 0
    assert not plan.preview["applicable"]
    with pytest.raises((ProjectError, ValidationFailure)):
        apply_plan(store, plan)
    after = {
        path.name: path.read_text(encoding="utf-8")
        for path in store.content_dir.rglob("*.json")
    }
    assert after == before


def test_stale_plan_cannot_overwrite_newer_content(store: ProjectStore) -> None:
    plan = plan_refactor(store, SearchOptions("Harbor", "Cove"))
    assert plan.preview["applicable"]
    location = Location.model_validate(dump(store.bundle.locations[0]))
    location.name = "Changed After Preview"
    store.save_record("locations", location)
    with pytest.raises(ProjectError):
        apply_plan(store, plan)


def test_preview_refactor_reports_issue_for_truncation(store: ProjectStore) -> None:
    preview = preview_refactor(store, SearchOptions("a", "b"))
    assert "truncated" in preview
    assert "issues" in preview
    if preview["truncated"]:
        assert not preview["applicable"]
