from __future__ import annotations

import importlib.util
from pathlib import Path


def load_benchmark():
    path = Path(__file__).resolve().parents[1] / "scripts" / "benchmark.py"
    spec = importlib.util.spec_from_file_location("owvn_benchmark", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_performance_budgets_accept_a_normal_result() -> None:
    benchmark = load_benchmark()
    result = {key: 1.0 for key in benchmark.BUDGETS_MS}
    result["generatedFiles"] = 12
    assert benchmark.check_budgets(result) == []


def test_performance_budgets_report_slow_phases_and_empty_builds() -> None:
    benchmark = load_benchmark()
    result = {key: 1.0 for key in benchmark.BUDGETS_MS}
    result["compileMs"] = benchmark.BUDGETS_MS["compileMs"] + 1
    result["generatedFiles"] = 0
    failures = benchmark.check_budgets(result)
    assert any("compileMs" in failure for failure in failures)
    assert any("generatedFiles" in failure for failure in failures)
