from __future__ import annotations

from pathlib import Path

from owvn_core.compiler import compile_project
from owvn_core.models import scene_step_edges
from owvn_core.store import ProjectStore


SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "branching"


def test_branching_sample_has_merges_and_three_endings() -> None:
    store = ProjectStore.open(SAMPLE)
    scene = store.bundle.scene("tidecross")
    assert scene is not None
    incoming: dict[str, int] = {step.id: 0 for step in scene.steps}
    for index, step in enumerate(scene.steps):
        following = scene.steps[index + 1].id if index + 1 < len(scene.steps) else None
        for target in scene_step_edges(step, following):
            if target is not None:
                incoming[target] += 1
    assert incoming["crossing"] == 2
    assert incoming["finale"] == 2
    assert {ending.id for ending in store.bundle.endings} == {
        "beacon",
        "long_watch",
        "drift",
    }
    issues = store.validate()
    assert not [issue for issue in issues if issue.severity == "error"]
    assert not [issue for issue in issues if issue.code == "scene.step.unreachable"]


def test_branching_sample_compiles_forward_merges(tmp_path: Path) -> None:
    store = ProjectStore.open(SAMPLE)
    result = compile_project(store, tmp_path / "build")
    scenes = (result.output / "game" / "owvn_generated" / "35_scenes.rpy").read_text(
        encoding="utf-8"
    )
    for label in (
        "owvn_scene_tidecross",
        "owvn_scene_tidecross__opening",
        "owvn_scene_tidecross__lantern_merge",
        "owvn_scene_tidecross__cliff_merge",
        "owvn_scene_tidecross__crossing",
        "owvn_scene_tidecross__beacon",
        "owvn_scene_tidecross__keep",
        "owvn_scene_tidecross__finale",
    ):
        assert f"label {label}:" in scenes
    assert scenes.count("jump owvn_scene_tidecross__crossing") == 2
    assert scenes.count("jump owvn_scene_tidecross__finale") == 2
