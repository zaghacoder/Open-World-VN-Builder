from __future__ import annotations

from pathlib import Path

from owvn_core.sdk import parse_lint_diagnostics, parse_test_diagnostics


def test_lint_diagnostics_parse_direct_and_grouped_entries() -> None:
    report = "\n".join(
        [
            "D:\\World\\game\\script.rpy:12 Could not find label 'missing'",
            "D:\\World\\game\\owvn_generated\\40_world.rpy:",
            "    * line 88 Sprite cue uses missing attribute",
            "    * line 90 Another problem",
        ]
    )
    found = parse_lint_diagnostics(report, Path("D:/World"))
    assert [(d.path, d.line, d.message) for d in found] == [
        ("game/script.rpy", 12, "Could not find label 'missing'"),
        ("game/owvn_generated/40_world.rpy", 88, "Sprite cue uses missing attribute"),
        ("game/owvn_generated/40_world.rpy", 90, "Another problem"),
    ]
    assert all(d.severity == "error" and d.code == "renpy.lint" for d in found)


def test_test_diagnostics_keep_the_failing_frame_and_exception() -> None:
    output = "\n".join(
        [
            "While running testcase owvn_story:",
            'File "game/owvn_generated/50_dialogue.rpy", line 72, in owvn_dialogue_arrival',
            'File "game/testcases.rpy", line 19, in test_arrival',
            "Exception: Expected line tests.arrival.opening",
            "Testcase failed.",
        ]
    )
    found = parse_test_diagnostics(output, Path("D:/World"))
    assert len(found) == 1
    assert found[0].path == "game/testcases.rpy"
    assert found[0].line == 19
    assert found[0].message == "Exception: Expected line tests.arrival.opening"


def test_failed_output_without_a_frame_still_yields_a_diagnostic() -> None:
    found = parse_test_diagnostics("Status: failed\nNo traceback here", Path("D:/World"))
    assert found and found[0].path == ""
    assert "No traceback here" in found[0].message
