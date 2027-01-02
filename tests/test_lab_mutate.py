"""tools/lab_mutate.py: mutants, their application and the kill/survive verdict.

Everything runs in this process on a toy module or on the source text of the
production modules; nothing here starts a worker or writes into the package.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import lab_mutate  # noqa: E402

PACKAGE = ROOT / "custom_components" / "ikea_bilresa"
TOY = '''"""A toy module."""
import logging

_LOGGER = logging.getLogger(__name__)
LIMIT = 3


def clamp(x):
    """Clamp to 0..10."""
    _LOGGER.debug("clamp %s", x)
    if x > 10:
        return 10
    if x < 0:
        return 0
    return x


def total(values):
    result = 0
    for value in values:
        result += value
    return f"{result}"
'''
INPUTS = ("-5", "0", "5", "10", "15")


def _site(sites: list[lab_mutate.Site], line: int, op: str) -> lab_mutate.Site:
    return next(s for s in sites if s.line == line and s.op == op)


def _run(source: str) -> dict[str, Any]:
    namespace: dict[str, Any] = {"__name__": "toy"}
    exec(compile(source, "toy", "exec"), namespace)  # noqa: S102
    return namespace


def _traces(source: str) -> dict[str, Any]:
    clamp = _run(source)["clamp"]
    return {n: {"final_states": {"clamp": clamp(int(n))}} for n in INPUTS}


def test_mutants_are_a_pure_function_of_the_source() -> None:
    first = lab_mutate.enumerate_sites(TOY, "toy.py")
    assert first == lab_mutate.enumerate_sites(TOY, "toy.py")
    assert [s.index for s in first] == list(range(len(first)))
    lines = {s.line for s in first}
    # Module level, docstrings, logging calls and f-strings are never mutated.
    assert not lines & {1, 4, 5, 9, 10}
    assert {s.op for s in first if s.line == 22} == {"return_value"}
    assert {s.op for s in first} >= {
        "compare_flip",
        "negate_condition",
        "return_value",
        "constant",
        "remove_statement",
        "arith_swap",
    }
    engine = (PACKAGE / "engine.py").read_text(encoding="utf-8")
    sites = {"engine.py": lab_mutate.enumerate_sites(engine, "engine.py")}
    a = lab_mutate.sample_sites(sites, 10, seed=3)
    assert a == lab_mutate.sample_sites(sites, 10, seed=3)
    assert a != lab_mutate.sample_sites(sites, 10, seed=4)
    assert len(a) == 10 and a == sorted(a, key=lambda s: s.index)


def test_the_sample_is_spread_evenly_over_the_modules() -> None:
    sites = {
        m: lab_mutate.enumerate_sites((PACKAGE / m).read_text(encoding="utf-8"), m)
        for m in lab_mutate.DEFAULT_MODULES
    }
    picked = lab_mutate.sample_sites(sites, 10, seed=0)
    counts = [sum(s.module == m for s in picked) for m in lab_mutate.DEFAULT_MODULES]
    assert counts == [4, 3, 3]
    ranges = lab_mutate._ranges(["engine.py:100-130"])
    expected = {s.id for s in sites["engine.py"] if 100 <= s.line <= 130}
    assert expected
    assert {
        s.id for s in sites["engine.py"] if lab_mutate.in_ranges(s, ranges)
    } == expected


def test_a_mutant_changes_one_span_and_keeps_every_line_where_it_was() -> None:
    sites = lab_mutate.enumerate_sites(TOY, "toy.py")
    for site in sites:
        mutated = lab_mutate.apply(TOY, site)
        compile(mutated, "toy", "exec")
        assert mutated != TOY
        assert len(mutated.splitlines()) == len(TOY.splitlines())
        changed = [
            i
            for i, (a, b) in enumerate(
                zip(TOY.splitlines(), mutated.splitlines(), strict=True), start=1
            )
            if a != b
        ]
        assert changed == [site.start[0]]
    flip = lab_mutate.apply(TOY, _site(sites, 11, "compare_flip"))
    assert "if (x >= 10):" in flip.splitlines()[10]
    removed = lab_mutate.apply(TOY, _site(sites, 21, "remove_statement"))
    assert removed.splitlines()[20].strip() == "pass"
    # Every mutant of the real engine still compiles.
    engine = (PACKAGE / "engine.py").read_text(encoding="utf-8")
    for site in lab_mutate.enumerate_sites(engine, "engine.py"):
        compile(lab_mutate.apply(engine, site), "engine.py", "exec")


def test_an_easy_mutant_is_killed_and_an_equivalent_one_survives() -> None:
    sites = lab_mutate.enumerate_sites(TOY, "toy.py")
    baseline = _traces(TOY)
    easy = lab_mutate.apply(TOY, _site(sites, 11, "negate_condition"))
    killed = lab_mutate.first_difference(
        list(INPUTS), baseline, lambda n: _traces(easy)[n]
    )
    assert killed["lab"] == "killed"
    assert (killed["check"], killed["kind"]) == ("-5", "trace")
    assert killed["first_layer"] == "final_states"
    # x < 0 -> x <= 0: at 0 both branches return 0, so no input can tell them apart.
    equivalent = lab_mutate.apply(TOY, _site(sites, 13, "compare_flip"))
    survived = lab_mutate.first_difference(
        list(INPUTS), baseline, lambda n: _traces(equivalent)[n]
    )
    assert survived == {"lab": "survived", "checks_run": len(INPUTS)}


def test_a_crash_and_a_new_violation_are_named() -> None:
    held = {"x": {"verdict": "held", "expectations": {"no_leak": True}}}
    crash = lab_mutate.first_difference(["x"], held, lambda n: {"error": "exception"})
    assert crash["kind"] == "crash" and crash["first_layer"] == "error"
    broken = {"verdict": "violated", "expectations": {"no_leak": False}}
    newly = lab_mutate.first_difference(["x"], held, lambda n: broken)
    assert newly["kind"] == "invariant"


def test_trivial_compiler_equivalence() -> None:
    assert lab_mutate.same_bytecode(TOY, TOY)
    assert lab_mutate.same_bytecode(TOY, TOY.replace("x > 10", "(x > 10)"))
    assert not lab_mutate.same_bytecode(TOY, TOY.replace("x > 10", "x >= 10"))


def test_scores_count_lab_and_unit_tests_side_by_side() -> None:
    def row(i: int, status: str, unit: str) -> dict[str, Any]:
        return {"id": str(i), "module": "m.py", "status": status, "unit": unit}

    rows = [
        row(1, "killed", "killed"),
        row(2, "killed", "survived"),
        row(3, "survived", "killed"),
        row(4, "survived", "survived"),
        row(5, "not_reached", "killed"),
        {"id": "6", "module": "m.py", "status": "equivalent-suspect"},
    ]
    score = lab_mutate.scores(rows)["m.py"]
    assert score["scored"] == 5 and score["equivalent-suspect"] == 1
    assert score["lab_score"] == 0.4 and score["lab_score_reached"] == 0.5
    assert score["unit_score"] == 0.6
    assert (score["unit_only"], score["lab_only"], score["neither"]) == (2, 1, 1)


def test_the_check_set_holds_fault_effect_and_metamorphic_seeds() -> None:
    plan = {"corpus": False, "experiments": False, "v1": (0, 1), "v1f": (2, 2)}
    plan |= {"v2e": (0, 1), "meta": (5, 1)}
    names = lab_mutate.check_names(plan, ROOT)
    assert names == ["v1:0", "v1f:2", "v1f:3", "v2e:0", "meta:5"]
    assert lab_mutate.FUZZ_KINDS["v2f"] == {"version": 2, "faults": True}


@pytest.mark.parametrize("name", ["../engine.py", "{absolute}"])
def test_a_module_outside_the_package_is_refused(name: str) -> None:
    root = Path(__file__).parents[1]
    outside = str(root / "tools" / "lab_mutate.py")
    args = argparse.Namespace(
        modules=[name.format(absolute=outside)], lines=None, sample=None, seed=0
    )
    with pytest.raises(ValueError, match="no module"):
        lab_mutate.selected_sites(args, root)


def test_a_logging_call_inside_an_expression_is_not_mutated() -> None:
    source = 'def f():\n    result = _LOGGER.debug("step %s", 3)\n    return 1\n'
    sites = lab_mutate.enumerate_sites(source, "toy.py")
    assert [s.op for s in sites if s.start[0] == 2] == []  # not the 3 either
    assert {s.start[0] for s in sites} == {3}


def test_a_slot_that_cannot_be_restored_stops_the_campaign(
    tmp_path: Path, monkeypatch
) -> None:
    import queue

    slot = tmp_path / "slot0"
    (slot / lab_mutate.PACKAGE).mkdir(parents=True)
    (slot / lab_mutate.PACKAGE / "toy.py").write_text(TOY, encoding="utf-8")
    slots: queue.Queue[Path | None] = queue.Queue()
    slots.put(slot)
    write = Path.write_bytes

    def restore_fails(self: Path, data: bytes) -> int:
        if data == TOY.encode("utf-8"):
            raise OSError("locked")
        return write(self, data)

    monkeypatch.setattr(Path, "write_bytes", restore_fails)
    site = _site(lab_mutate.enumerate_sites(TOY, "toy.py"), 11, "negate_condition")
    context = {"executed": {}, "unit": {}}
    with pytest.raises(OSError, match="locked"):
        lab_mutate.evaluate_mutant(site, {"toy.py": TOY}, slots, context)
    # the mutated slot is never handed out again, and a waiter is not left blocked
    assert slots.get_nowait() is None
    slots.put(None)
    with pytest.raises(RuntimeError, match="could not be restored"):
        lab_mutate.evaluate_mutant(site, {"toy.py": TOY}, slots, context)
    assert slots.get_nowait() is None


@pytest.mark.parametrize(
    "units", [lab_mutate.REFERENCE_UNITS, lab_mutate.REFERENCE_UNITS_V2]
)
def test_every_reference_test_exists_in_this_checkout(units) -> None:
    assert lab_mutate.missing_reference_tests(units, units, ROOT) == []


def test_a_reference_with_a_missing_test_stops_before_the_baseline(
    monkeypatch, capsys
) -> None:
    monkeypatch.setitem(
        lab_mutate.REFERENCE_UNITS, "engine.py", ("test_that_does_not_exist",)
    )

    def no_work(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("the campaign started")

    monkeypatch.setattr(lab_mutate, "make_slot", no_work)
    argv = ["--sample", "1", "--reference", "behavioral/1", "--jobs", "1"]
    assert lab_mutate.main(argv) == 2
    assert "tests/test_engine.py::test_that_does_not_exist" in capsys.readouterr().err
