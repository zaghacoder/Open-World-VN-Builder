"""Repeatable coarse benchmark for project load, validation, and compilation.

This is intentionally a small, dependency-free harness. It measures core work,
not Electron rendering; use the numbers as a regression baseline rather than a
UI performance claim.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, TypeVar

from owvn_core.compiler import compile_project
from owvn_core.models import Character
from owvn_core.store import ProjectStore
from owvn_core.validation import validate_bundle

T = TypeVar("T")

# Deliberately generous ceilings for shared CI runners. These detect order-of-
# magnitude regressions, not small laptop-to-runner differences.
BUDGETS_MS = {
    "seedMs": 15_000.0,
    "loadMs": 10_000.0,
    "validateMs": 2_000.0,
    "compileMs": 10_000.0,
}


def timed(label: str, action: Callable[[], T]) -> tuple[T, float]:
    started = time.perf_counter()
    value = action()
    return value, round((time.perf_counter() - started) * 1000, 1)


def run(records: int) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="owvn-bench-") as temporary:
        root = Path(temporary) / "Bench"
        store = ProjectStore.create(root, name="Benchmark Harbor")

        def seed() -> None:
            for index in range(records):
                store.save_record(
                    "characters",
                    Character(id=f"actor_{index:04d}", name=f"Actor {index:04d}"),
                )

        _, seed_ms = timed("seed", seed)

        def reload() -> ProjectStore:
            reopened = ProjectStore(root)
            reopened.load()
            return reopened

        reopened, load_ms = timed("load", reload)
        issues, validate_ms = timed(
            "validate", lambda: validate_bundle(reopened.project, reopened.bundle)
        )
        build, compile_ms = timed(
            "compile", lambda: compile_project(reopened, include_tests=False)
        )
        generated = sum(1 for path in build.output.rglob("*") if path.is_file())
        return {
            "records": records,
            "seedMs": seed_ms,
            "loadMs": load_ms,
            "validateMs": validate_ms,
            "compileMs": compile_ms,
            "generatedFiles": generated,
            "validationErrors": sum(issue.severity == "error" for issue in issues),
        }


def check_budgets(result: dict[str, object]) -> list[str]:
    failures = []
    for key, ceiling in BUDGETS_MS.items():
        value = float(result[key])
        if value > ceiling:
            failures.append(f"{key}={value:.1f}ms exceeds budget {ceiling:.0f}ms")
    if int(result["generatedFiles"]) < 1:
        failures.append("generatedFiles must be greater than zero")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=250, help="extra character records (default: 250)")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero when a coarse performance budget is exceeded",
    )
    args = parser.parse_args()
    if not 1 <= args.records <= 5000:
        parser.error("--records must be between 1 and 5000")
    result = run(args.records)
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.check:
        failures = check_budgets(result)
        for failure in failures:
            print("PERFORMANCE BUDGET FAILED: " + failure, file=sys.stderr)
        return 1 if failures else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
