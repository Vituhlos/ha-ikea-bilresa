"""tools/lab_coverage.py: the coverage table, the hints and the baseline comparison."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import coverage
import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import lab_coverage  # noqa: E402

SOURCE = """def used(x):
    if x:
        return 1
    if x is None:
        raise ValueError("no")
    return 2


def unused():
    return 3


def faulty(link):
    if link:
        return 4
    return 5
""".splitlines()


def _summary(n_st: int, miss: int, br: int, brmiss: int) -> dict[str, Any]:
    return {
        "num_statements": n_st,
        "missing_lines": miss,
        "num_branches": br,
        "missing_branches": brmiss,
        "num_partial_branches": 1,
        "percent_covered": 50.0,
    }


def _data(executed: list[int], missing: list[int]) -> dict[str, Any]:
    functions = {
        "used": {
            "executed_lines": [i for i in (2, 3, 4) if i in executed],
            "missing_lines": [i for i in (2, 3, 4, 5, 6) if i in missing],
            "missing_branches": [[4, 5]],
            "start_line": 1,
            "summary": _summary(5, 2, 4, 2),
        },
        "unused": {
            "executed_lines": [],
            "missing_lines": [10],
            "missing_branches": [],
            "start_line": 9,
            "summary": _summary(1, 1, 0, 0),
        },
        "faulty": {
            "executed_lines": [i for i in (14, 16) if i in executed],
            "missing_lines": [i for i in (14, 15, 16) if i in missing],
            "missing_branches": [[14, 15]],
            "start_line": 13,
            "summary": _summary(3, 1, 2, 1),
        },
    }
    return {
        "files": {
            "custom_components/ikea_bilresa/engine.py": {
                "executed_lines": executed,
                "missing_lines": missing,
                "missing_branches": [[4, 5], [14, 15]],
                "summary": _summary(9, len(missing), 6, 3),
                "functions": functions,
            }
        },
        "totals": _summary(9, len(missing), 6, 3),
    }


def test_the_table_names_functions_ranges_and_hints() -> None:
    data = _data([1, 2, 3, 4, 9, 13, 14, 16], [5, 6, 10, 15])
    probe = {
        "files": {
            "x/custom_components/ikea_bilresa/engine.py": {"executed_lines": [15]}
        }
    }
    summary = lab_coverage.summarize(data, {"engine.py": SOURCE}, probe)
    engine = summary["files"]["engine.py"]
    assert engine["reached"] and engine["functions"]["used"]["missing_ranges"] == "5-6"
    hints = {r["function"]: r["hint"] for r in summary["regions"]}
    assert hints == {
        "used": "error path",
        "unused": "function never called",
        "faulty": "fault probe (observed)",
    }
    assert summary["regions"][0]["function"] == "used"  # largest first
    text = lab_coverage.table(summary)
    assert "engine.py" in text and "[function never called]" in text
    assert "unused [never called]" in text


def test_a_region_outside_the_lab_by_design_is_labelled_not_ranked() -> None:
    data = _data([1, 2, 3, 4, 9, 13, 14, 16], [5, 6, 10, 15])
    data["files"] = {
        "custom_components/ikea_bilresa/matter_core.py": data["files"].popitem()[1]
    }
    summary = lab_coverage.summarize(data, {"matter_core.py": SOURCE})
    assert summary["regions"] == []
    assert summary["in_scope_totals"]["statements"] == 0


def test_the_baseline_comparison_shows_what_was_added() -> None:
    old = lab_coverage.summarize(
        _data([1, 2, 3, 4, 9, 13, 14, 16], [5, 6, 10, 15]), {"engine.py": SOURCE}
    )
    new_data = _data([1, 2, 3, 4, 9, 10, 13, 14, 16], [5, 6, 15])
    new_data["files"]["custom_components/ikea_bilresa/engine.py"][
        "missing_branches"
    ] = [[4, 5]]
    new = lab_coverage.summarize(new_data, {"engine.py": SOURCE})
    diff = lab_coverage.compare(new, old)
    assert diff["files"]["engine.py"] == {
        "lines_gained": "10",
        "lines_lost": "",
        "branches_gained": 1,
        "branches_lost": 0,
    }
    assert "+lines 10" in lab_coverage.compare_table(diff)


@pytest.mark.parametrize("content", ["[]", '{"files": {}}', '{"schema": "x"}'])
def test_an_unsupported_baseline_is_invalid_input_before_any_run(
    content: str, tmp_path: Path, monkeypatch, capsys
) -> None:
    baseline = tmp_path / "old.json"
    baseline.write_text(content, encoding="utf-8")

    def measured(*_args: Any) -> Any:
        raise AssertionError("the campaign ran")

    monkeypatch.setattr(lab_coverage, "measure", measured)
    assert lab_coverage.main(["--corpus", "--baseline", str(baseline)]) == 2
    assert "not a bilresa-lab-coverage/1 report" in capsys.readouterr().err


@pytest.mark.skipif(
    coverage.Coverage.current() is not None,
    reason="this process is measured already (pytest-cov); one tracer at a time",
)
def test_a_tiny_campaign_is_measured_and_parsed() -> None:
    data, found = lab_coverage.measure(lab_coverage.Campaign(v1=(1, 1)))
    assert sum(found["fuzz_v1"].values()) == 1
    summary = lab_coverage.summarize(data)
    rotate = summary["files"]["engine.py"]["functions"]["GestureEngine._rotate"]
    assert rotate["ran"] and rotate["branches"] > 0
    assert "binding.py" in lab_coverage.table(summary)
