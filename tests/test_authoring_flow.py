from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from owvn_core.rpc import RpcServer


KINDS = [
    "characters",
    "locations",
    "variables",
    "dialogues",
    "events",
    "quests",
    "items",
    "relationships",
    "scenes",
    "endings",
    "schedules",
    "encounters",
]


def call(server: RpcServer, method: str, params: dict | None = None):
    return server.handle(method, params)


def test_every_entity_kind_round_trips_and_compiles(tmp_path: Path) -> None:
    root = tmp_path / "flow"
    server = RpcServer()
    snapshot = call(server, "project.create", {"path": str(root), "name": "Flow Harbor"})

    saved_ids: dict[str, str] = {}
    for kind in KINDS:
        record = deepcopy(snapshot["entities"][kind][0])
        record["description"] = f"Stage 5.5 round trip for {kind}"
        if kind == "dialogues":
            node = next(item for item in record["nodes"] if item["id"] == "n1")
            node["lineId"] = "tests_arrival_opening"
        call(server, "entity.save", {"kind": kind, "record": record})
        saved_ids[kind] = record["id"]

    sprite = {
        "id": "mara_wave",
        "name": "Mara Wave",
        "description": "A new sprite saved through the authoring API.",
        "tags": ["stage5_5"],
        "character": "mara",
        "base": "images/mara_wave.png",
        "position": "center",
        "zoom": 1.0,
    }
    call(server, "entity.save", {"kind": "sprites", "record": sprite})
    saved_ids["sprites"] = "mara_wave"

    reopened = RpcServer()
    reopened_snapshot = call(reopened, "project.open", {"path": str(root)})
    assert set(saved_ids) == set(KINDS) | {"sprites"}
    for kind, record_id in saved_ids.items():
        records = reopened_snapshot["entities"][kind]
        record = next(item for item in records if item["id"] == record_id)
        if kind != "sprites":
            assert record["description"] == f"Stage 5.5 round trip for {kind}"
    dialogue = next(item for item in reopened_snapshot["entities"]["dialogues"] if item["id"] == "arrival")
    node = next(item for item in dialogue["nodes"] if item["id"] == "n1")
    assert node["lineId"] == "tests_arrival_opening"
    assert "line_id" not in node

    issues = call(reopened, "project.validate")["issues"]
    assert [item for item in issues if item["severity"] == "error"] == []

    build = call(reopened, "project.compile", {"includeTests": False})
    output = Path(build["output"])
    assert output.is_dir()
    generated = "\n".join(
        path.read_text(encoding="utf-8") for path in output.rglob("*.rpy")
    )
    assert "tests_arrival_opening" in generated
    assert "mara_wave" in generated
