"""Mutation testing of the production integration with the Agent Lab as the oracle.

    python tools/lab_mutate.py [--modules engine.py binding.py coordinator.py]
        [--lines engine.py:100-160 ...] [--sample 120 --seed 0]
        [--v1 0:8] [--v2 0:8] [--v1f 0:6] [--v2f 0:6] [--v2e 0:8] [--meta 0:4]
        [--no-corpus] [--no-experiments]
        [--also-unit-tests] [--jobs 4] [--timeout S] [--out report.json]
    python tools/lab_mutate.py --list [--modules ...]     # the mutants, nothing run

How it works. The mutants of each module are enumerated with ``ast`` (in source
order, so the list is a pure function of the source): comparison flips
(``< <= > >= == != is in``), ``+``/``-`` and ``*``/``/`` swaps (also in ``+=``),
numeric constants off by one (ints ±1, floats ×2 and ×0.5), negated ``if``/
``while``/ternary conditions, a removed ``not``, ``and``/``or`` swaps, ``return x``
-> ``return None`` (``True``/``False`` flipped), and a removed statement (a call
statement or an augmented assignment, replaced by ``pass``). Only function bodies
are mutated; docstrings, annotations, decorators, f-strings, ``raise``, ``assert``
and logging calls never are. ``--sample N --seed S`` takes N mutants spread evenly
over the modules, deterministically; ``--lines`` restricts a module to line ranges.

The checkout is never touched: each job slot is a temporary copy of
``custom_components/ikea_bilresa`` (plus ``tests/`` and ``pyproject.toml`` with
``--also-unit-tests``), one mutant at a time is written into the slot and the
original restored afterwards. A worker process (``sys.executable``) imports the
slot's integration and this checkout's lab, the way ``tools/lab_diff.py`` combines
them, and runs a FIXED list of checks against ``FUZZ_INVARIANTS`` (extended and
effect oracles): the corpus replay, fuzz v1 and v2 seeds, v1 and v2 seeds with lab
delivery faults, v2 ``--effects`` seeds, the metamorphic relations on v2
``--effects`` seeds, and each experiment's recording (one run, its own checks and
invariants plus those). A trace also carries the diagnostics counters and the
activity feed (``report.data["diagnostics"]``). The unmutated baseline is run once
(under coverage, to know which lines the checks execute). A mutant is

* ``killed`` as soon as one check's canonical trace (``lab_diff.canonical_trace``:
  decoded actions, service intents, target states, verdict, every expectation,
  diagnostics; for a relation check its outcome) differs from the baseline,
  including a newly violated invariant or a crash;
* ``timeout`` if the worker exceeds ``--timeout`` (counted as killed in the score);
* ``not_reached`` if no check executes the mutated line (it cannot be killed; the
  worker is not even started): a generator or target gap, not an oracle gap;
* ``survived`` if the line runs and every trace is identical: an oracle gap, or an
  equivalent mutant, or a site that never ran itself (coverage is per statement:
  the other arm of a conditional expression, a later operand of ``and``/``or``);
* ``equivalent-suspect`` if the mutant compiles to the same bytecode as the
  original (trivial compiler equivalence); left out of the score;
* ``invalid`` if the mutated source does not compile; left out of the score.

``--also-unit-tests`` runs the module's unit tests (``tests/test_<module>.py``,
``pytest -x``) against every mutant as well, reached or not, so the report shows
which survivors the unit tests catch and the lab does not, and the other way
round. That comparison is the honest measure of the lab's strength as an oracle.

Every run is a simulation: ``hardware_claim`` is ``none``; a survivor is a lead
about the lab's oracles, not a defect. More: ``docs/AGENT_LAB_COVERAGE_MUTATION.md``.
Exit codes: 0 done, 2 invalid input, 4 internal error.
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
import copy
from dataclasses import dataclass
import json
import os
from pathlib import Path
import queue
import random
import shutil
import subprocess
import sys
import tempfile
import time
from types import CodeType
from typing import Any

import lab_diff

SCHEMA = "bilresa-lab-mutate/1"
TOOLS = Path(__file__).resolve().parent
PACKAGE = lab_diff.PACKAGE
CORPUS = Path("tests/lab/agentlab/corpus")
DEFAULT_MODULES = ("engine.py", "binding.py", "coordinator.py")
LOG_NAMES = {"_LOGGER", "LOGGER", "logger", "log", "_log", "logging"}
SKIP_FIELDS = {"annotation", "returns", "decorator_list", "type_comment", "type_params"}
COMPARE_FLIP = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
ARITH_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
SCORED = ("killed", "timeout", "survived", "not_reached")


# -- mutants (pure: used by the CLI and by the tests) ----------------------------


@dataclass(frozen=True)
class Site:
    """One mutant: replace the source span ``start``..``end`` with ``text``."""

    module: str
    index: int  # position in the module's full list
    op: str
    line: int  # the enclosing statement's first line (what coverage reports)
    start: tuple[int, int]  # (line, utf-8 byte column), as ast gives it
    end: tuple[int, int]
    text: str
    function: str

    @property
    def id(self) -> str:
        return f"{self.module}:{self.line}:{self.op}#{self.index}"


def _is_log_call(node: ast.AST) -> bool:
    if isinstance(node, ast.Expr):
        node = node.value
    if isinstance(node, ast.Await):
        node = node.value
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    while isinstance(func, ast.Attribute):
        func = func.value
    return isinstance(func, ast.Name) and func.id in LOG_NAMES


def _stringish(node: ast.AST) -> bool:
    return isinstance(node, ast.JoinedStr) or (
        isinstance(node, ast.Constant) and isinstance(node.value, str | bytes)
    )


class _Finder:
    """Collects the mutation sites of one module, in source order."""

    def __init__(self, module: str) -> None:
        self.module = module
        self.sites: list[Site] = []
        self.scope: list[str] = []
        self.depth = 0  # how many function bodies we are in
        self.stmt: ast.stmt | None = None

    def add(
        self, node: ast.AST, new: ast.AST, op: str, statement: bool = False
    ) -> None:
        assert self.stmt is not None
        lines = node.end_lineno - node.lineno  # type: ignore[attr-defined]
        text = ast.unparse(ast.fix_missing_locations(new))
        # Keep every later line where it was: pad with the newlines the span had.
        text = text + "\n" * lines if statement else f"({text}{chr(10) * lines})"
        self.sites.append(
            Site(
                module=self.module,
                index=len(self.sites),
                op=op,
                line=self.stmt.lineno,
                start=(node.lineno, node.col_offset),  # type: ignore[attr-defined]
                end=(node.end_lineno, node.end_col_offset),  # type: ignore[attr-defined]
                text=text,
                function=".".join(self.scope),
            )
        )

    def visit(self, node: ast.AST) -> None:
        if isinstance(node, ast.JoinedStr):
            return
        if isinstance(node, ast.stmt):
            self.statement(node)
            return
        if isinstance(node, ast.Call) and _is_log_call(node):
            return  # nor its arguments, wherever the call stands
        if self.depth:
            self.expression(node)
        self.children(node)

    def children(self, node: ast.AST) -> None:
        for name, value in ast.iter_fields(node):
            if name in SKIP_FIELDS:
                continue
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, ast.AST):
                    self.visit(item)

    def statement(self, node: ast.stmt) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            function = not isinstance(node, ast.ClassDef)
            self.scope.append(node.name)
            self.depth += function
            for child in node.body:
                if function or isinstance(
                    child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
                ):
                    self.visit(child)
            self.depth -= function
            self.scope.pop()
            return
        if isinstance(node, ast.Module):
            return
        if not self.depth or _is_log_call(node):
            return
        if isinstance(node, ast.Expr) and _stringish(node.value):
            return  # a docstring
        if isinstance(
            node,
            ast.Raise
            | ast.Assert
            | ast.Pass
            | ast.Global
            | ast.Nonlocal
            | ast.Import
            | ast.ImportFrom,
        ):
            return
        saved, self.stmt = self.stmt, node
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call | ast.Await):
            self.add(node, ast.Pass(), "remove_statement", statement=True)
        if isinstance(node, ast.AugAssign):
            self.add(node, ast.Pass(), "remove_statement", statement=True)
            swap = ARITH_SWAP.get(type(node.op))
            if swap and not _stringish(node.value):
                new = copy.deepcopy(node)
                new.op = swap()
                self.add(node, new, "arith_swap", statement=True)
        if isinstance(node, ast.If | ast.While):
            self.add(node.test, ast.UnaryOp(ast.Not(), node.test), "negate_condition")
        if isinstance(node, ast.Return) and node.value is not None:
            value = node.value
            if isinstance(value, ast.Constant) and isinstance(value.value, bool):
                self.add(value, ast.Constant(not value.value), "return_value")
            elif not (isinstance(value, ast.Constant) and value.value is None):
                self.add(value, ast.Constant(None), "return_value")
        self.children(node)
        self.stmt = saved

    def expression(self, node: ast.AST) -> None:
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                new = copy.deepcopy(node)
                new.ops[i] = COMPARE_FLIP[type(op)]()
                self.add(node, new, "compare_flip")
        elif isinstance(node, ast.BinOp):
            swap = ARITH_SWAP.get(type(node.op))
            if swap and not (_stringish(node.left) or _stringish(node.right)):
                new = copy.deepcopy(node)
                new.op = swap()
                self.add(node, new, "arith_swap")
        elif isinstance(node, ast.BoolOp):
            new = copy.deepcopy(node)
            new.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            self.add(node, new, "and_or_swap")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            self.add(node, node.operand, "remove_not")
        elif isinstance(node, ast.IfExp):
            self.add(node.test, ast.UnaryOp(ast.Not(), node.test), "negate_condition")
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int | float)
            and not isinstance(node.value, bool)
        ):
            value = node.value
            if isinstance(value, int):
                tweaks = (value + 1, value - 1)
            else:
                tweaks = (value * 2, value / 2) if value else (1.0,)
            for tweak in tweaks:
                self.add(node, ast.Constant(tweak), "constant")


def enumerate_sites(source: str, module: str) -> list[Site]:
    """Every mutant of ``source``, in source order; deterministic."""
    finder = _Finder(module)
    for node in ast.parse(source).body:
        finder.visit(node)
    return finder.sites


def apply(source: str, site: Site) -> str:
    """``source`` with ``site`` applied; the line count does not change."""
    lines = source.splitlines(keepends=True)
    (l1, c1), (l2, c2) = site.start, site.end
    head = lines[l1 - 1].encode()[:c1].decode()
    tail = lines[l2 - 1].encode()[c2:].decode()
    return "".join(lines[: l1 - 1]) + head + site.text + tail + "".join(lines[l2:])


def _same_code(a: CodeType, b: CodeType) -> bool:
    if (a.co_code, a.co_names, a.co_varnames) != (b.co_code, b.co_names, b.co_varnames):
        return False
    if len(a.co_consts) != len(b.co_consts):
        return False
    for x, y in zip(a.co_consts, b.co_consts, strict=True):
        if isinstance(x, CodeType) and isinstance(y, CodeType):
            if not _same_code(x, y):
                return False
        elif type(x) is not type(y) or x != y:
            return False
    return True


def same_bytecode(original: str, mutated: str) -> bool:
    """Trivial compiler equivalence: both compile to the same code objects."""
    return _same_code(compile(original, "m", "exec"), compile(mutated, "m", "exec"))


def sample_sites(
    sites: dict[str, list[Site]], count: int | None, seed: int
) -> list[Site]:
    """``count`` sites spread evenly over the modules (all if None); deterministic."""
    if count is None:
        return [s for module in sites for s in sites[module]]
    picked: list[Site] = []
    share, extra = divmod(count, max(len(sites), 1))
    for i, (module, found) in enumerate(sites.items()):
        rng = random.Random(f"bilresa-mutate:{seed}:{module}")
        n = min(share + (i < extra), len(found))
        picked += sorted(rng.sample(found, n), key=lambda s: s.index)
    return picked


def in_ranges(site: Site, ranges: dict[str, list[tuple[int, int]]]) -> bool:
    spans = ranges.get(site.module)
    return spans is None or any(a <= site.line <= b for a, b in spans)


# -- running checks (the worker, and the tests with toy checks) ------------------


def first_difference(
    names: list[str], baseline: dict[str, Any], trace_of: Any
) -> dict[str, Any]:
    """Run checks in order; stop at the first whose trace differs from the baseline."""
    for done, name in enumerate(names, start=1):
        got = trace_of(name)
        found = lab_diff.diff_traces(baseline[name], got)
        if found is None:
            continue
        if "error" in got:
            kind = "crash"
        elif any(
            held and got.get("expectations", {}).get(e) is False
            for e, held in baseline[name].get("expectations", {}).items()
        ):
            kind = "invariant"
        else:
            kind = "trace"
        return {
            "lab": "killed",
            "check": name,
            "checks_run": done,
            "kind": kind,
            "first_layer": found["first_layer"],
            "detail": str(got.get("detail", ""))[:200] if kind == "crash" else "",
        }
    return {"lab": "survived", "checks_run": len(names)}


# Fuzz check kinds: generator options per kind. "f" adds lab delivery faults, "e"
# is ``--effects``; "meta" runs the metamorphic relations on an effects seed.
FUZZ_KINDS = {
    "v1": {"version": 1},
    "v2": {"version": 2},
    "v1f": {"version": 1, "faults": True},
    "v2f": {"version": 2, "faults": True},
    "v2e": {"version": 2, "effects": True},
    "meta": {"version": 2, "effects": True},
}


def _lab_trace(name: str, lab: Path) -> lab_diff.Trace:
    """The canonical trace of one named check; any exception is a crash trace.

    Every run is judged by ``FUZZ_INVARIANTS`` (extended and effect oracles) and
    its trace carries the diagnostics counters and the activity feed."""
    try:
        from tests.lab.agentlab.oracles import FUZZ_INVARIANTS

        def trace(recording: dict[str, Any]) -> lab_diff.Trace:
            return lab_diff.trace_of(
                recording, invariants=FUZZ_INVARIANTS, diagnostics=True
            )

        kind, _, rest = name.partition(":")
        if kind == "corpus":
            entries = {n: r for n, _, r in lab_diff._load_corpus(lab / CORPUS)}
            return trace(entries[rest])
        if kind in FUZZ_KINDS:
            from tests.lab.agentlab.fuzz import Options, generate

            recording = generate(int(rest), Options(**FUZZ_KINDS[kind]))
            if kind != "meta":
                return trace(recording)
            from tests.lab.agentlab.metamorphic import check

            outcome = check(recording)["relations"]
            return {n: lab_diff._rounded(o, 6) for n, o in sorted(outcome.items())}
        from tests.lab.agentlab.experiments import EXPERIMENTS
        from tests.lab.agentlab.session import run

        experiment = EXPERIMENTS[rest]
        names = tuple(dict.fromkeys((*FUZZ_INVARIANTS, *experiment.invariants)))
        report = run(experiment.build(), invariants=names, checks=experiment.checks)
        out = lab_diff.canonical_trace(report.data)
        out["diagnostics"] = lab_diff._rounded(report.data.get("diagnostics"))
        return out
    except Exception as err:  # noqa: BLE001
        return {"error": "exception", "detail": f"{type(err).__name__}: {err}"}


def check_names(plan: dict[str, Any], lab: Path) -> list[str]:
    names = [f"corpus:{n}" for n, _, _ in lab_diff._load_corpus(lab / CORPUS)]
    names = names if plan.get("corpus", True) else []
    for version in FUZZ_KINDS:
        first, count = plan.get(version) or (0, 0)
        names += [f"{version}:{s}" for s in range(first, first + count)]
    if plan.get("experiments", True):
        from tests.lab.agentlab.experiments import EXPERIMENTS

        names += [f"experiment:{e}" for e in EXPERIMENTS]
    return names


def worker(code: Path, lab: Path, plan_file: Path) -> int:
    """Run the plan with ``code``'s integration and ``lab``'s lab; one JSON line out."""
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    out = sys.stdout
    sys.stdout = sys.stderr
    sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != TOOLS]
    cov = None
    if plan.get("coverage"):
        import coverage

        cov = coverage.Coverage(
            data_file=None, config_file=False, include=[str(code / PACKAGE / "*")]
        )
        cov.start()
    started = time.monotonic()
    sys.path.insert(0, str(code))
    import custom_components.ikea_bilresa as package

    if lab != code:
        sys.path[0] = str(lab)
    import tests.lab.agentlab.identity as identity

    if not lab_diff._inside(package.__file__, code) or not lab_diff._inside(
        identity.__file__, lab
    ):
        raise SystemExit(f"wrong import: {package.__file__}, {identity.__file__}")
    names = plan.get("names") or check_names(plan, lab)
    if plan.get("baseline"):
        baseline = json.loads(Path(plan["baseline"]).read_text(encoding="utf-8"))
        result = first_difference(names, baseline, lambda n: _lab_trace(n, lab))
    else:
        result = {"traces": {n: _lab_trace(n, lab) for n in names}, "names": names}
    result["seconds"] = round(time.monotonic() - started, 2)
    if cov is not None:
        cov.stop()
        report = code / "coverage.json"
        cov.json_report(outfile=str(report))
        files = json.loads(report.read_text(encoding="utf-8"))["files"]
        result["executed"] = {
            Path(k).name: v["executed_lines"] for k, v in files.items()
        }
    out.write(json.dumps(result, default=str) + "\n")
    out.flush()
    return 0


# -- the parent: slots, baseline, mutants ---------------------------------------


def make_slot(root: Path, scratch: Path, index: int, unit_tests: bool) -> Path:
    slot = scratch / f"slot{index}"
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(root / PACKAGE, slot / PACKAGE, ignore=skip)
    if unit_tests:
        shutil.copytree(root / "tests", slot / "tests", ignore=skip)
        shutil.copy2(root / "pyproject.toml", slot / "pyproject.toml")
    return slot


def _env() -> dict[str, str]:
    return {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}


def run_worker(slot: Path, lab: Path, plan: dict[str, Any], timeout: float) -> dict:
    plan_file = slot / "plan.json"
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    command = [sys.executable, str(Path(__file__).resolve()), "--worker"]
    command += ["--code", str(slot), "--lab-root", str(lab), "--plan", str(plan_file)]
    try:
        done = subprocess.run(
            command,
            cwd=slot,
            env=_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"lab": "timeout"}
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        # The baseline imported cleanly, so a worker that died is the mutant's doing.
        tail = done.stderr.strip().splitlines()[-1:] or ["no output"]
        return {"lab": "killed", "kind": "crash", "check": "import", "detail": tail[0]}
    return json.loads(lines[-1])


REFERENCE_UNITS = {
    "binding.py": (
        "test_initial_state_read_grants_no_command_authority",
        "test_fractional_volume_ceiling_rebases_after_a_quantized_echo",
        "test_a_failed_cover_stop_retries_on_reconnect_without_state_change",
        "test_ramp_pauses_recurring_ticks_when_it_reaches_limit",
        "test_scroll_tracking_survives_overlapping_direction_boundaries",
        "test_a_rate_limited_value_waits_for_the_switch_off_to_finish",
    ),
    "coordinator.py": (
        "test_initial_core_failure_falls_back_and_records_reason",
        "test_settings_notification_exposes_new_channel_state",
        "test_current_position_is_forwarded_only_as_engine_safety_hint",
    ),
    "engine.py": (
        "test_stuck_button_release_duration_is_bounded",
        "test_current_position_release_invalidates_observed_duration",
        "test_eager_credits_are_isolated_by_direction_endpoint",
        "test_position_release_does_not_duplicate_eager_single_notch",
    ),
}


REFERENCE_UNITS_V2 = {
    **REFERENCE_UNITS,
    "coordinator.py": (
        *REFERENCE_UNITS["coordinator.py"],
        "test_reload_does_not_raise_disconnect_repair",
    ),
}


def unit_tests_for(module: str, root: Path) -> str | None:
    path = Path("tests") / f"test_{Path(module).stem}.py"
    return path.as_posix() if (root / path).is_file() else None


def missing_reference_tests(
    modules: Iterable[str], units: dict[str, tuple[str, ...]], root: Path
) -> list[str]:
    """Reference tests the checkout does not define (a score without them lies)."""
    missing = []
    for module in modules:
        path = Path("tests") / f"test_{Path(module).stem}.py"
        defined: set[str] = set()
        if units.get(module) and (root / path).is_file():
            tree = ast.parse((root / path).read_text(encoding="utf-8"))
            defined = {
                node.name
                for node in tree.body
                if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            }
        missing += [
            f"{path.as_posix()}::{name}"
            for name in units.get(module, ())
            if name not in defined
        ]
    return missing


def run_unit(slot: Path, test: str | tuple[str, ...], timeout: float) -> str:
    import check

    command = [
        *check._pytest_command(),
        "-x",
        "-q",
        *([test] if isinstance(test, str) else test),
    ]
    try:
        done = subprocess.run(
            command,
            cwd=slot,
            env=_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    return {0: "survived", 1: "killed"}.get(done.returncode, f"error {done.returncode}")


def _line(source: str, number: int) -> str:
    lines = source.splitlines()
    return lines[number - 1].strip() if 0 < number <= len(lines) else ""


def evaluate_mutant(
    site: Site,
    sources: dict[str, str],
    slots: queue.Queue[Path | None],
    context: dict[str, Any],
) -> dict[str, Any]:
    original = sources[site.module]
    mutated = apply(original, site)
    row: dict[str, Any] = {
        "id": site.id,
        "module": site.module,
        "line": site.line,
        "function": site.function,
        "op": site.op,
        "before": _line(original, site.start[0]),
        "after": _line(mutated, site.start[0]),
        "reached": site.line in context["executed"].get(site.module, set()),
    }
    try:
        compile(mutated, site.module, "exec")
    except SyntaxError as err:
        return {**row, "status": "invalid", "detail": str(err)}
    if same_bytecode(original, mutated):
        return {**row, "status": "equivalent-suspect", "detail": "same bytecode"}
    slot = slots.get()
    if slot is None:  # a slot could not be restored: the campaign is over
        slots.put(None)  # wake the next waiter too
        raise RuntimeError("a job slot could not be restored; campaign aborted")
    target = slot / PACKAGE / site.module
    started = time.monotonic()
    try:
        target.write_bytes(mutated.encode("utf-8"))
        if row["reached"]:
            plan = {"names": context["names"], "baseline": context["baseline_file"]}
            result = run_worker(slot, context["lab"], plan, context["timeout"])
        else:
            result = {"lab": "not_reached"}
        test = context["unit"].get(site.module)
        if test:
            result["unit"] = run_unit(slot, test, context["unit_timeout"])
    finally:
        try:
            target.write_bytes(original.encode("utf-8"))
        except OSError:
            slots.put(None)  # never reuse the mutated slot; stop every waiter
            raise
        slots.put(slot)
    result.pop("seconds", None)
    status = result.pop("lab")
    return {
        **row,
        "status": status,
        **result,
        "seconds": round(time.monotonic() - started, 1),
    }


def scores(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mutation score per module (and ``all``), lab and unit tests side by side."""
    out = {}
    for module in [*sorted({r["module"] for r in rows}), "all"]:
        mine = [r for r in rows if module in ("all", r["module"])]
        count = {
            s: sum(r["status"] == s for r in mine)
            for s in (*SCORED, "equivalent-suspect", "invalid")
        }
        scored = [r for r in mine if r["status"] in SCORED]
        caught = [r for r in scored if r["status"] in ("killed", "timeout")]
        reached = [r for r in scored if r["status"] != "not_reached"]
        entry = {
            **count,
            "scored": len(scored),
            "lab_score": _ratio(len(caught), len(scored)),
            "lab_score_reached": _ratio(len(caught), len(reached)),
        }
        unit = [r for r in scored if "unit" in r]
        if unit:
            by_unit = [r for r in unit if r["unit"] in ("killed", "timeout")]
            by_lab = {r["id"] for r in caught}
            entry.update(
                unit_mutants=len(unit),
                unit_score=_ratio(len(by_unit), len(unit)),
                unit_only=sum(r["id"] not in by_lab for r in by_unit),
                lab_only=sum(
                    r["id"] in by_lab and r["unit"] not in ("killed", "timeout")
                    for r in unit
                ),
                neither=sum(
                    r["id"] not in by_lab and r["unit"] not in ("killed", "timeout")
                    for r in unit
                ),
            )
        out[module] = entry
    return out


def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _seeds(text: str | None) -> tuple[int, int] | None:
    if not text:
        return None
    first, _, count = text.partition(":")
    return int(first), int(count or 1)


def _ranges(specs: list[str]) -> dict[str, list[tuple[int, int]]]:
    found: dict[str, list[tuple[int, int]]] = {}
    for spec in specs:
        module, _, span = spec.partition(":")
        a, _, b = span.partition("-")
        if not module or not a:
            raise ValueError(f"--lines wants module.py:first-last, not {spec!r}")
        found.setdefault(module, []).append((int(a), int(b or a)))
    return found


def selected_sites(args: argparse.Namespace, root: Path) -> tuple[dict, list[Site]]:
    sources, by_module = {}, {}
    ranges = _ranges(args.lines or [])
    base = (root / PACKAGE).resolve()
    for given in args.modules:
        path = (base / given).resolve()
        # An absolute or "../" name would be joined onto the temporary slot as
        # itself and the mutant written into the checkout.
        if not path.is_relative_to(base) or not path.is_file():
            raise ValueError(f"no module {given} in {PACKAGE.as_posix()}")
        module = path.relative_to(base).as_posix()
        sources[module] = path.read_bytes().decode("utf-8")
        found = enumerate_sites(sources[module], module)
        by_module[module] = [s for s in found if in_ranges(s, ranges)]
    return sources, sample_sites(by_module, args.sample, args.seed)


def run_cli(args: argparse.Namespace) -> int:
    root = lab_diff.repo_root()
    reference_units = (
        REFERENCE_UNITS_V2 if args.reference == "behavioral/2" else REFERENCE_UNITS
    )
    sources, sites = selected_sites(args, root)
    if args.list:
        for site in sites:
            after = _line(apply(sources[site.module], site), site.start[0])
            print(f"{site.id} {site.function}: {after}")
        print(f"{len(sites)} mutants")
        return 0
    if args.reference and (
        missing := missing_reference_tests(args.modules, reference_units, root)
    ):
        raise ValueError(f"{args.reference} needs missing tests: {missing}")
    started = time.monotonic()
    scratch = Path(tempfile.mkdtemp(prefix="bilresa-lab-mutate-"))
    try:
        slots: queue.Queue[Path | None] = queue.Queue()
        for i in range(args.jobs):
            slots.put(
                make_slot(
                    root, scratch, i, args.also_unit_tests or bool(args.reference)
                )
            )
        first = slots.get()
        plan = {
            "coverage": True,
            "corpus": not args.no_corpus,
            "experiments": not args.no_experiments,
            **{kind: _seeds(getattr(args, kind)) for kind in FUZZ_KINDS},
        }
        base = run_worker(first, root, plan, timeout=3600)
        if "traces" not in base:
            raise RuntimeError(f"the baseline did not run: {base}")
        broken = [n for n, t in base["traces"].items() if "error" in t]
        if broken:
            raise RuntimeError(f"the unmutated baseline errs on {broken}")
        baseline_file = scratch / "baseline.json"
        baseline_file.write_text(json.dumps(base["traces"]), encoding="utf-8")
        unit: dict[str, str | tuple[str, ...]] = {}
        unit_baseline: dict[str, str] = {}
        if args.also_unit_tests or args.reference:
            for module in args.modules:
                test = unit_tests_for(module, root)
                if args.reference:
                    names_for_module = reference_units.get(module, ())
                    test = tuple(f"{test}::{name}" for name in names_for_module)
                verdict = run_unit(first, test, 1800) if test else "no unit tests"
                unit_baseline[module] = "green" if verdict == "survived" else verdict
                if args.reference and test and verdict != "survived":
                    raise RuntimeError(
                        f"the {args.reference} baseline of {module} is not green:"
                        f" {verdict}"
                    )
                if verdict == "survived":  # i.e. green on the unmutated code
                    unit[module] = test
        slots.put(first)
        context = {
            "names": base["names"],
            "baseline_file": str(baseline_file),
            "lab": root,
            "executed": {k: set(v) for k, v in base["executed"].items()},
            "timeout": args.timeout or max(60.0, 3 * base["seconds"] + 30),
            "unit": unit,
            "unit_timeout": args.unit_timeout,
        }
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(
                pool.map(lambda s: evaluate_mutant(s, sources, slots, context), sites)
            )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    result = {
        "schema": SCHEMA,
        "hardware_claim": "none",
        "modules": list(args.modules),
        "sample": args.sample,
        "seed": args.seed,
        "checks": base["names"],
        "baseline_seconds": base["seconds"],
        "timeout_seconds": context["timeout"],
        "unit_tests": unit_baseline or None,
        **(
            {"reference": args.reference, "reference_unit_cases": reference_units}
            if args.reference
            else {}
        ),
        "seconds": round(time.monotonic() - started, 1),
        "scores": scores(rows),
        "mutants": rows,
    }
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(text_report(result))
    return 0


def text_report(result: dict[str, Any], survivors: int = 40) -> str:
    out = [
        f"{len(result['mutants'])} mutants, {len(result['checks'])} checks,"
        f" {result['seconds']} s (baseline {result['baseline_seconds']} s,"
        f" timeout {result['timeout_seconds']} s)"
    ]
    for module, s in result["scores"].items():
        line = (
            f"  {module:<15} killed {s['killed']} timeout {s['timeout']}"
            f" survived {s['survived']} not_reached {s['not_reached']}"
            f" equivalent-suspect {s['equivalent-suspect']} invalid {s['invalid']}"
            f" | lab score {s['lab_score']} (reached {s['lab_score_reached']})"
        )
        if "unit_score" in s:
            line += (
                f" | unit score {s['unit_score']}; unit only {s['unit_only']},"
                f" lab only {s['lab_only']}, neither {s['neither']}"
            )
        out.append(line)
    rows = [r for r in result["mutants"] if r["status"] == "survived"]
    rows.sort(key=lambda r: (r.get("unit") != "killed", r["module"], r["line"]))
    out.append(f"survivors that the lab reached ({len(rows)}):")
    for r in rows[:survivors]:
        unit = f" [unit: {r['unit']}]" if "unit" in r else ""
        out.append(f"  {r['module']}:{r['line']} {r['function']} {r['op']}{unit}")
        out.append(f"      - {r['before']}")
        out.append(f"      + {r['after']}")
    missed = [r for r in result["mutants"] if r["status"] == "not_reached"]
    if missed:
        caught = sum(r.get("unit") == "killed" for r in missed)
        out.append(
            f"not reached by the lab checks: {len(missed)}"
            + (
                f" (unit tests kill {caught} of them)"
                if any("unit" in r for r in missed)
                else ""
            )
        )
    out.append("hardware_claim: none (mutants of the integration in a lab simulation)")
    return "\n".join(out)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="python tools/lab_mutate.py",
        description="Mutation testing of the integration with the lab as the oracle "
        "(docs/AGENT_LAB_COVERAGE_MUTATION.md).",
    )
    cli.add_argument("--modules", nargs="+", default=list(DEFAULT_MODULES))
    cli.add_argument("--lines", nargs="*", help="module.py:first-last, restricts it")
    cli.add_argument(
        "--sample", type=int, help="this many mutants, spread over modules"
    )
    cli.add_argument("--seed", type=int, default=0, help="the sample's seed")
    cli.add_argument("--v1", default="0:8", help="fuzz v1 check seeds first:count")
    cli.add_argument("--v2", default="0:8", help="fuzz v2 check seeds first:count")
    cli.add_argument("--v1f", default="0:6", help="fuzz v1 seeds with lab faults")
    cli.add_argument("--v2f", default="0:6", help="fuzz v2 seeds with lab faults")
    cli.add_argument("--v2e", default="0:8", help="fuzz v2 --effects seeds")
    cli.add_argument(
        "--meta", default="0:4", help="v2 --effects seeds through the relations"
    )
    cli.add_argument("--no-corpus", action="store_true", help="no corpus replay")
    cli.add_argument("--no-experiments", action="store_true", help="no experiments")
    cli.add_argument(
        "--also-unit-tests",
        action="store_true",
        help="also run tests/test_<module>.py (pytest -x) against every mutant",
    )
    cli.add_argument(
        "--reference",
        choices=("behavioral/1", "behavioral/2"),
        help="run the versioned behavioral unit subset beside the fast suite",
    )
    cli.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    cli.add_argument("--timeout", type=float, help="seconds per mutant's lab run")
    cli.add_argument("--unit-timeout", type=float, default=300.0)
    cli.add_argument("--list", action="store_true", help="list the mutants and stop")
    cli.add_argument("--out", help="write the JSON report here")
    cli.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--code", help=argparse.SUPPRESS)
    cli.add_argument("--lab-root", help=argparse.SUPPRESS)
    cli.add_argument("--plan", help=argparse.SUPPRESS)
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.worker:
        return worker(
            Path(args.code).resolve(), Path(args.lab_root).resolve(), Path(args.plan)
        )
    try:
        return run_cli(args)
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.stderr.write(json.dumps({"error": "invalid", "detail": str(err)}) + "\n")
        return 2
    except Exception as err:  # noqa: BLE001
        sys.stderr.write(json.dumps({"error": "internal", "detail": repr(err)}) + "\n")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
