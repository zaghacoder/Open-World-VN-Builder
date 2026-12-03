from __future__ import annotations

from pathlib import Path

import pytest

from owvn_core.rpc import RpcError, RpcServer


def call(server: RpcServer, method: str, params: dict | None = None):
    return server.handle(method, params)


@pytest.fixture()
def server(tmp_path: Path) -> RpcServer:
    instance = RpcServer()
    call(instance, "project.create", {"path": str(tmp_path / "world"), "name": "Harbor World"})
    return instance


def test_search_reports_matches_and_rejects_bad_options(server: RpcServer) -> None:
    result = call(server, "project.search", {"query": "Harbor", "kinds": ["locations"]})
    assert result["documentCount"] == 2
    assert result["matchCount"] > 0
    assert result["replaceableCount"] > 0
    with pytest.raises(RpcError):
        call(server, "project.search", {"query": "   "})
    with pytest.raises(RpcError):
        call(server, "project.search", {"query": "(", "regex": True})
    with pytest.raises(RpcError):
        call(server, "project.search", {"query": "x", "limit": 0})
    with pytest.raises(RpcError):
        call(server, "project.search", {"query": "x", "kinds": ["not-a-kind"]})


def test_refactor_preview_apply_and_snapshot_are_consistent(server: RpcServer) -> None:
    preview = call(
        server,
        "project.refactor.preview",
        {"query": "Harbor", "replacement": "Cove", "caseSensitive": True},
    )
    assert preview["applicable"] is True
    assert preview["token"]
    assert preview["replacementCount"] > 0
    assert preview["changedDocumentCount"] > 1
    assert preview["changes"]
    before = call(server, "project.snapshot")["project"]["contentVersion"]
    applied = call(server, "project.refactor.apply", {"token": preview["token"]})
    assert applied["contentVersion"] == before + 1
    assert applied["backupName"]
    assert applied["snapshot"]["project"]["contentVersion"] == before + 1
    assert applied["snapshot"]["project"]["name"] == "Cove World"
    with pytest.raises(RpcError):
        call(server, "project.refactor.apply", {"token": preview["token"]})


def test_refactor_token_is_stale_after_an_edit(server: RpcServer) -> None:
    preview = call(
        server,
        "project.refactor.preview",
        {"query": "Harbor", "replacement": "Cove"},
    )
    snapshot = call(server, "project.snapshot")
    location = next(item for item in snapshot["entities"]["locations"] if item["id"] == "harbor")
    location["name"] = "Changed In Between"
    call(server, "entity.save", {"kind": "locations", "record": location})
    with pytest.raises(RpcError) as caught:
        call(server, "project.refactor.apply", {"token": preview["token"]})
    assert caught.value.code == -32012


def test_refactor_discard_and_noop_preview(server: RpcServer) -> None:
    noop = call(
        server,
        "project.refactor.preview",
        {"query": "harbor_night", "replacement": "renamed"},
    )
    assert noop["applicable"] is False
    assert noop["token"] is None

    preview = call(
        server,
        "project.refactor.preview",
        {"query": "Harbor", "replacement": "Cove"},
    )
    discarded = call(server, "project.refactor.discard", {"token": preview["token"]})
    assert discarded == {"discarded": True}
    with pytest.raises(RpcError):
        call(server, "project.refactor.apply", {"token": preview["token"]})
