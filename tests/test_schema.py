from __future__ import annotations

import json
from pathlib import Path

from owvn_core.schema_export import EXPORTS, export_schemas, schema_documents


def test_exports_every_declared_schema(tmp_path: Path) -> None:
    written = export_schemas(tmp_path)
    names = {path.name for path in written}
    for name in EXPORTS:
        assert f"{name}.schema.json" in names
    index = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert index["format"] == "owvn.schema-index"
    assert index["schemas"]["project"] == "project.schema.json"


def test_schema_documents_are_json_serializable() -> None:
    documents = schema_documents()
    assert documents["project"]["type"] == "object"
    serialized = json.dumps(documents)
    assert "formatVersion" in serialized
    assert "lookahead" not in serialized
    condition_group = documents["scene"]["$defs"]["ConditionGroup"]
    mapping = condition_group["properties"]["children"]["items"]["discriminator"]["mapping"]
    assert mapping["all"] == "#/$defs/ConditionGroup"
    assert mapping["not"] == "#/$defs/ConditionGroup"
    assert mapping["variable"] == "#/$defs/Condition"


def test_checked_in_schemas_match_models() -> None:
    schema_root = Path(__file__).resolve().parents[1] / "packages" / "schema"
    documents = schema_documents()
    for name, expected in documents.items():
        path = schema_root / f"{name}.schema.json"
        assert path.is_file(), f"missing checked-in schema: {path.name}"
        assert json.loads(path.read_text(encoding="utf-8")) == expected, f"stale schema: {path.name}"
    index = json.loads((schema_root / "index.json").read_text(encoding="utf-8"))
    assert index["schemas"] == {name: f"{name}.schema.json" for name in documents}
