"""Differential testing of two integration versions through the Agent Lab.

    python tools/lab_diff.py --a <worktree-or-ref> --b <worktree-or-ref>
        [--corpus] [--seeds 0:200] [--faults] [--recordings DIR]
        [--lab auto|invoker] [--minimize] [--budget 200] [--out report.json]

Each side runs in its own Python process (``sys.executable``) whose working
directory is that side's checkout. A git ref is materialized with ``git archive``
into a temporary directory that is removed afterwards; nothing is checked out or
added to the repository's worktree list.

Which lab drives a side (``--lab``):

* ``auto`` (default): the side's own ``tests/lab`` if it has one, else the lab of
  the checkout this script lives in (the "invoker").
* ``invoker``: always the invoker's lab, with the side's ``custom_components``
  imported first. Use it to compare integrations under one and the same lab.

How the invoker's lab is combined with another checkout's integration: the worker
puts the side's checkout first on ``sys.path``, imports
``custom_components.ikea_bilresa`` (a regular package, so every later submodule
import resolves inside it), then replaces that path entry with the invoker's root
and imports ``tests.lab``. The worker verifies both locations and refuses to run
otherwise. Limits: the lab may use integration internals that changed between the
versions (an import or attribute error is reported as a side error, not as a
behavioural difference), and the lab's own ``code_identity`` names the invoker's
integration, so the report carries the side's integration hash computed here.

Each recording gives a canonical trace per side: decoded actions, service intents
and target states with their ticks, final target states, the verdict and every
expectation (``EXTENDED_INVARIANTS`` where the lab has them). Floats are rounded to
``PRECISION`` decimal places; ``t``/``t_s`` (derived from the tick) are dropped.
When the two labs differ (``lab_sha256``) a difference may come from the lab, not
the integration, and the report says so.

``--minimize`` shrinks the smallest differing recording with the lab's shrinker,
under the predicate "A and B still differ, first in the same layer".

Every run is a simulation: ``hardware_claim`` is ``none``. A difference says the
two versions behave differently in the lab model, not which one is right.
Exit codes: 0 no difference, 1 differences or side errors, 2 invalid input,
3 a side cannot run the lab at all (for example an older integration without the
constants the lab imports; use ``--lab auto`` with a side that has its own lab, or
unit tests), 4 internal error. Side errors (a recording refused, over budget,
a safety stop or
a crash on one side) are listed with their text in the console and the report.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterator
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from typing import Any, TextIO

SCHEMA = "bilresa-lab-diff/1"
PRECISION = 3  # decimal places kept of every float in a trace
TOOLS = Path(__file__).resolve().parent
LAB_MARKER = Path("tests/lab/agentlab/session.py")
PACKAGE = Path("custom_components/ikea_bilresa")
TIMELINE_LAYERS = ("decoded", "service_intent", "target_state")
LAYER_ORDER = ("error", *TIMELINE_LAYERS, "final_states", "verdict", "expectations")
DECODED_FIELDS = (
    "node_id",
    "channel",
    "endpoint_id",
    "type",
    "direction",
    "notches",
    "presses",
    "observed_duration_ms",
)
Trace = dict[str, Any]
SIDE_ERRORS_SHOWN = 10


class LabUnavailable(Exception):
    """A side's worker could not import the integration or the lab."""


# -- the canonical trace (pure; used by the worker and by the tests) -----------


def _rounded(value: Any, precision: int = PRECISION) -> Any:
    if isinstance(value, float):
        return round(value, precision)
    if isinstance(value, dict):
        return {k: _rounded(v, precision) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_rounded(v, precision) for v in value]
    return value


def canonical_trace(report: dict[str, Any], precision: int = PRECISION) -> Trace:
    """The comparable part of a ``bilresa-lab-report/1``."""
    layers: dict[str, list[dict[str, Any]]] = {name: [] for name in TIMELINE_LAYERS}
    final: dict[str, Any] = {}
    for row in report["timeline"]:
        layer, data = row["layer"], row["data"]
        if layer == "decoded":
            entry = {k: data.get(k) for k in DECODED_FIELDS}
        elif layer == "service_intent":
            entry = {
                "service": f"{data.get('domain')}.{data.get('service')}",
                "entity_id": data.get("entity_id"),
                "data": data.get("data"),
                "status": data.get("status"),
            }
        elif layer == "target_state":
            entry = {k: v for k, v in data.items() if k != "t"}
            final[str(data.get("entity_id"))] = _rounded(
                {k: v for k, v in entry.items() if k != "event"}, precision
            )
        else:
            continue
        layers[layer].append(_rounded({"tick": row["tick"], **entry}, precision))
    return {
        **layers,
        "final_states": final,
        "verdict": report["verdict"],
        "expectations": {e["name"]: bool(e["held"]) for e in report["expectations"]},
    }


def _first_index(a: list[Any], b: list[Any]) -> int:
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return i
    return min(len(a), len(b))


def _notches(trace: Trace) -> dict[str, int]:
    totals: dict[str, int] = {}
    for row in trace.get("decoded", []):
        if row.get("type") == "rotate":
            key = f"{row['node_id']}/ch{row['channel']}/{row['direction']}"
            totals[key] = totals.get(key, 0) + int(row.get("notches") or 0)
    return totals


def diff_traces(a: Trace, b: Trace) -> dict[str, Any] | None:
    """None if equal; else where the traces part and a small summary."""
    if a == b:
        return None
    layers: dict[str, Any] = {}
    if "error" in a or "error" in b:
        layers["error"] = {"a": a.get("error"), "b": b.get("error")}
    for name in TIMELINE_LAYERS:
        xs, ys = a.get(name, []), b.get(name, [])
        if xs == ys:
            continue
        i = _first_index(xs, ys)
        x, y = (xs[i] if i < len(xs) else None), (ys[i] if i < len(ys) else None)
        layers[name] = {
            "a_count": len(xs),
            "b_count": len(ys),
            "first_index": i,
            "first_tick": min(r["tick"] for r in (x, y) if r is not None),
            "positions_differing": sum(
                1 for p, q in zip(xs, ys, strict=False) if p != q
            )
            + abs(len(xs) - len(ys)),
            "a": x,
            "b": y,
        }
    for name in ("final_states", "expectations"):
        xa, xb = a.get(name, {}), b.get(name, {})
        keys = sorted(k for k in set(xa) | set(xb) if xa.get(k) != xb.get(k))
        if keys:
            layers[name] = {k: {"a": xa.get(k), "b": xb.get(k)} for k in keys}
    if a.get("verdict") != b.get("verdict"):
        layers["verdict"] = {"a": a.get("verdict"), "b": b.get("verdict")}
    # Anything else a trace carries (diagnostics, relation outcomes) counts too.
    known = {*TIMELINE_LAYERS, "final_states", "expectations", "verdict", "error"}
    extra = [n for n in sorted(set(a) | set(b)) if n not in known]
    for name in extra:
        if a.get(name) != b.get(name):
            layers[name] = {"a": a.get(name), "b": b.get(name)}
    timed = [n for n in TIMELINE_LAYERS if n in layers]
    if "error" in layers:
        first, tick = "error", None
    elif timed:  # the earliest tick; on a tie, the layer nearest the device
        first = min(timed, key=lambda n: (layers[n]["first_tick"], timed.index(n)))
        tick = layers[first]["first_tick"]
    else:
        ordered = [n for n in LAYER_ORDER if n in layers]
        first, tick = (ordered or sorted(layers))[0], None
    na, nb = _notches(a), _notches(b)
    notches = {
        k: [na.get(k, 0), nb.get(k, 0)]
        for k in sorted(set(na) | set(nb))
        if na.get(k, 0) != nb.get(k, 0)
    }
    return {
        "first_layer": first,
        "first_tick": tick,
        "layers": layers,
        "summary": {
            "notches_a_b": notches,
            "intents_a_b": [
                len(a.get("service_intent", [])),
                len(b.get("service_intent", [])),
            ],
            "verdict_a_b": [a.get("verdict"), b.get("verdict")],
        },
    }


# -- running one recording (inside a worker, or in-process in the tests) -------


def trace_of(
    recording: dict[str, Any],
    precision: int = PRECISION,
    *,
    invariants: tuple[str, ...] | None = None,
    diagnostics: bool = False,
) -> Trace:
    """Run a recording with the lab importable as ``tests.lab``; return its trace.

    ``invariants`` replaces the extended set; ``diagnostics`` adds the report's
    ``diagnostics`` (counters and activity feed) to the trace."""
    from tests.lab.agentlab import invariants as lab_invariants
    from tests.lab.agentlab.recording import InvalidRecording
    from tests.lab.agentlab.session import BudgetExceeded, run
    from tests.lab.firmware.contracts import FirmwareProfileError
    from tests.lab.service_spy import LabSafetyViolation

    names = invariants or getattr(
        lab_invariants, "EXTENDED_INVARIANTS", lab_invariants.DEFAULT_INVARIANTS
    )
    try:
        report = run(copy.deepcopy(recording), invariants=names)
    except (InvalidRecording, FirmwareProfileError) as err:
        return {"error": "refused", "detail": str(err)}
    except BudgetExceeded as err:
        return {"error": "budget", "detail": str(err)}
    except LabSafetyViolation as err:
        return {"error": "safety", "detail": str(err)}
    trace = canonical_trace(report.data, precision)
    if diagnostics:
        trace["diagnostics"] = _rounded(report.data.get("diagnostics"), precision)
    return trace


def integration_sha256(package: Path) -> str:
    """The same hash as the lab's ``code_identity()['integration_sha256']``."""
    digest = hashlib.sha256()
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def _inside(path: str | None, root: Path) -> bool:
    return path is not None and Path(path).resolve().is_relative_to(root)


def worker(code: Path, lab: Path) -> int:
    """Serve recordings (JSON lines on stdin) with ``code``'s integration."""
    out: TextIO = sys.stdout
    sys.stdout = sys.stderr  # nothing but the protocol on the real stdout
    sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != TOOLS]
    sys.path.insert(0, str(code))
    try:
        import custom_components.ikea_bilresa as package

        if lab != code:
            sys.path[0] = str(lab)  # the package is bound; ``tests`` comes from lab
        import tests.lab.agentlab.identity as identity
        import tests.lab.agentlab.session  # noqa: F401 (what every run imports)
    except Exception as err:  # noqa: BLE001
        out.write(json.dumps({"lab_unavailable": repr(err)}) + "\n")
        return 3
    if not _inside(package.__file__, code) or not _inside(identity.__file__, lab):
        raise SystemExit(
            f"wrong import: integration {package.__file__}, lab {identity.__file__}"
        )
    hello = {
        "integration_file": str(Path(package.__file__).resolve()),
        "integration_sha256": integration_sha256(Path(package.__file__).parent),
        "lab_sha256": identity.code_identity()["lab_sha256"],
    }
    out.write(json.dumps(hello) + "\n")
    out.flush()
    for line in sys.stdin:
        try:
            result = trace_of(json.loads(line))
        except Exception as err:  # noqa: BLE001
            result = {"error": "internal", "detail": repr(err)}
        out.write(json.dumps(result, default=str) + "\n")
        out.flush()
    return 0


# -- the two sides --------------------------------------------------------------


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True
    ).stdout


def repo_root() -> Path:
    return Path(_git(TOOLS, "rev-parse", "--show-toplevel").decode().strip())


# Seconds a worker may take for its start or one recording (runs take seconds).
RESPONSE_TIMEOUT = 600


class Side:
    """One version of the integration, served by a worker process."""

    waiting_for: str | None = None  # the recording last sent, for a timeout message

    def __init__(self, spec: str, invoker: Path, scratch: Path, lab_mode: str) -> None:
        self.spec = spec
        path = Path(spec)
        if path.is_dir():
            self.root, self.kind = path.resolve(), "checkout"
        else:
            try:
                sha = _git(invoker, "rev-parse", "--verify", f"{spec}^{{commit}}")
            except subprocess.CalledProcessError as err:
                raise ValueError(
                    f"{spec!r} is neither a directory nor a git ref"
                ) from err
            self.kind = f"git ref {sha.decode().strip()[:12]}"
            self.root = Path(tempfile.mkdtemp(prefix="ref-", dir=scratch))
            archive = _git(invoker, "archive", "--format=tar", sha.decode().strip())
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(self.root, filter="data")
        if not (self.root / PACKAGE / "__init__.py").is_file():
            raise ValueError(f"{spec!r} has no {PACKAGE.as_posix()}")
        own = (self.root / LAB_MARKER).is_file()
        self.lab = self.root if own and lab_mode == "auto" else invoker
        self.lab_source = "own" if self.lab == self.root else "invoker"
        env = {
            **os.environ,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        self.log = scratch / f"worker-{len(list(scratch.glob('worker-*')))}.log"
        with self.log.open("w", encoding="utf-8") as log:
            self.proc = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--worker",
                    "--code",
                    str(self.root),
                    "--lab-root",
                    str(self.lab),
                ],
                cwd=self.root,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                text=True,
                encoding="utf-8",
            )
        try:
            self.identity = self._read()
        except RuntimeError as err:
            self.close()
            raise LabUnavailable(str(err)) from err
        if "lab_unavailable" in self.identity:
            self.close()
            raise LabUnavailable(
                f"{spec!r} cannot run the lab ({self.lab_source} lab): "
                f"{self.identity['lab_unavailable']}"
            )

    def _read(self) -> dict[str, Any]:
        assert self.proc.stdout is not None
        # A worker that stays alive and silent would block readline() for good.
        stalled = threading.Event()

        def give_up() -> None:
            stalled.set()
            self.proc.kill()

        timer = threading.Timer(RESPONSE_TIMEOUT, give_up)
        timer.daemon = True
        timer.start()
        try:
            line = self.proc.stdout.readline()
        finally:
            timer.cancel()
        if not line:
            tail = self.log.read_text(encoding="utf-8", errors="replace")[-2000:]
            why = (
                f"gave no answer within {RESPONSE_TIMEOUT} s (recording "
                f"{self.waiting_for!r})"
                if stalled.is_set()
                else "stopped"
            )
            raise RuntimeError(f"the worker for {self.spec!r} {why}:\n{tail}")
        return json.loads(line)

    def send(self, recording: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.waiting_for = recording.get("id")
        self.proc.stdin.write(json.dumps(recording) + "\n")
        self.proc.stdin.flush()

    def trace(self, recording: dict[str, Any]) -> Trace:
        self.send(recording)
        return self._read()

    def describe(self) -> dict[str, Any]:
        return {
            "spec": self.spec,
            "kind": self.kind,
            "lab_source": self.lab_source,
            **{k: self.identity[k] for k in ("integration_sha256", "lab_sha256")},
        }

    def close(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            if self.proc.stdin:
                self.proc.stdin.close()
        try:
            self.proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


def both(a: Side, b: Side, recording: dict[str, Any]) -> tuple[Trace, Trace]:
    """Send first, read after: the two workers run the recording in parallel."""
    a.send(recording)
    b.send(recording)
    return a._read(), b._read()


# -- recordings -----------------------------------------------------------------


def _load_corpus(directory: Path) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path in sorted(directory.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if str(data.get("schema", "")).startswith("bilresa-lab-run/"):  # 1 or 2
            yield path.stem, f"file:{path.name}", data
        elif isinstance(data.get("recording"), dict):
            yield (
                data.get("signature", path.stem),
                f"file:{path.name}",
                data["recording"],
            )
        else:
            raise ValueError(f"{path} is neither a recording, a report nor an entry")


def recordings(args: argparse.Namespace, root: Path) -> list[tuple[str, str, dict]]:
    found: list[tuple[str, str, dict]] = []
    if args.corpus:
        found += [
            (name, "corpus", rec)
            for name, _, rec in _load_corpus(root / "tests/lab/agentlab/corpus")
        ]
    if args.recordings:
        found += list(_load_corpus(Path(args.recordings)))
    if args.seeds:
        from tests.lab.agentlab.fuzz import Options, generate

        first, _, count = args.seeds.partition(":")
        options = Options(faults=args.faults)
        found += [
            (f"seed-{s}", "fuzz", generate(s, options))
            for s in range(int(first), int(first) + int(count or 1))
        ]
    return found


# -- minimizing a difference ----------------------------------------------------


def minimize_difference(
    recording: dict[str, Any],
    run_a: Callable[[dict[str, Any]], Trace],
    run_b: Callable[[dict[str, Any]], Trace],
    budget: int = 200,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Shrink ``recording`` while A and B still differ, first in the same layer."""
    from tests.lab.agentlab.minimize import Shrinker
    from tests.lab.agentlab.recording import InvalidRecording, validate

    original = diff_traces(run_a(recording), run_b(recording))
    if original is None:
        raise ValueError("A and B do not differ on this recording")
    layer = original["first_layer"]

    def differ(candidate: dict[str, Any]) -> bool:
        found = diff_traces(run_a(candidate), run_b(candidate))
        return found is not None and found["first_layer"] == layer

    class DiffShrinker(Shrinker):
        def fails(self, candidate: dict[str, Any]) -> bool:
            if self.runs >= self.budget:
                return False
            self.runs += 1
            candidate.pop("end_tick", None)
            try:
                validate(candidate)
            except InvalidRecording:
                return False
            return differ(candidate)

    small = DiffShrinker(copy.deepcopy(recording), [], budget).run()
    small["minimized"]["target"] = [f"A and B differ, first in {layer}"]
    final = diff_traces(run_a(small), run_b(small))
    assert final is not None
    return small, final


# -- the command line -----------------------------------------------------------


def compare(
    items: list[tuple[str, str, dict]], a: Side, b: Side
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows, errors = [], []
    for name, source, recording in items:
        ta, tb = both(a, b, recording)
        errors += [
            {"id": name, "side": side, "error": t["error"], "detail": t.get("detail")}
            for side, t in (("A", ta), ("B", tb))
            if "error" in t
        ]
        found = diff_traces(ta, tb)
        if found is not None:
            rows.append(
                {"id": name, "source": source, "ops": len(recording["ops"]), **found}
            )
    return rows, errors


def identical(
    items: list[tuple[str, str, dict]],
    differing: list[dict[str, Any]],
    errors: list[dict[str, Any]],
) -> int:
    """Recordings both sides replayed to equal traces; a failed pair is not one."""
    out = {e["id"] for e in errors} | {d["id"] for d in differing}
    return sum(1 for name, _, _ in items if name not in out)


def run_cli(args: argparse.Namespace) -> int:
    root = repo_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))  # the invoker's lab: generator and shrinker
    items = recordings(args, root)
    if not items:
        raise ValueError("nothing to compare: give --corpus, --seeds or --recordings")
    scratch = Path(tempfile.mkdtemp(prefix="bilresa-lab-diff-"))
    sides: list[Side] = []
    try:
        sides.append(Side(args.a, root, scratch, args.lab))
        sides.append(Side(args.b, root, scratch, args.lab))
        a, b = sides
        differing, errors = compare(items, a, b)
        result: dict[str, Any] = {
            "schema": SCHEMA,
            "hardware_claim": "none",
            "precision_decimals": PRECISION,
            "a": a.describe(),
            "b": b.describe(),
            "labs_differ": a.identity["lab_sha256"] != b.identity["lab_sha256"],
            "integrations_differ": a.identity["integration_sha256"]
            != b.identity["integration_sha256"],
            "recordings": len(items),
            "identical": identical(items, differing, errors),
            "differing_count": len(differing),
            "side_errors": len(errors),
            "side_error_details": errors,
            "first_layers": {
                layer: sum(1 for d in differing if d["first_layer"] == layer)
                for layer in LAYER_ORDER
                if any(d["first_layer"] == layer for d in differing)
            },
            "differing": differing,
        }
        if args.minimize and differing:
            pick = min(differing, key=lambda d: d["ops"])
            recording = next(r for n, _, r in items if n == pick["id"])
            small, found = minimize_difference(recording, a.trace, b.trace, args.budget)
            result["minimized"] = {
                "id": pick["id"],
                "ops_before": pick["ops"],
                "ops_after": len(small["ops"]),
                "runs": small["minimized"]["runs"],
                "difference": found,
                "recording": small,
            }
    finally:
        for side in sides:
            side.close()
        shutil.rmtree(scratch, ignore_errors=True)
    text = json.dumps(result, indent=1, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    _print_summary(result)
    # Two sides failing alike produce equal traces; that is not agreement.
    return 1 if differing or errors else 0


def _print_summary(result: dict[str, Any]) -> None:
    for key in ("a", "b"):
        side = result[key]
        print(
            f"{key.upper()}: {side['spec']} ({side['kind']}, lab {side['lab_source']})"
            f" integration {side['integration_sha256'][:12]}"
            f" lab {side['lab_sha256'][:12]}"
        )
    if result["labs_differ"]:
        print("NOTE: the two labs differ; a difference may come from the lab itself")
    print(
        f"recordings {result['recordings']}, identical {result['identical']},"
        f" differing {result['differing_count']}, side errors {result['side_errors']}"
        f", first layers {result['first_layers']}"
    )
    for err in result["side_error_details"][:SIDE_ERRORS_SHOWN]:
        detail = str(err["detail"])
        print(
            f"  side error {err['side']} {err['id']}: {err['error']}:"
            f" {detail[:200]}{'...' if len(detail) > 200 else ''}"
        )
    if result["side_errors"] > SIDE_ERRORS_SHOWN:
        print(f"  ... {result['side_errors'] - SIDE_ERRORS_SHOWN} more in the report")
    for row in result["differing"][:20]:
        print(
            f"  {row['id']}: first {row['first_layer']} at tick {row['first_tick']};"
            f" notches A/B {row['summary']['notches_a_b']};"
            f" intents A/B {row['summary']['intents_a_b']};"
            f" verdict A/B {row['summary']['verdict_a_b']}"
        )
    if len(result["differing"]) > 20:
        print(f"  ... {len(result['differing']) - 20} more in the report")
    small = result.get("minimized")
    if small:
        diff = small["difference"]
        print(
            f"minimized {small['id']}: {small['ops_before']} -> {small['ops_after']}"
            f" ops in {small['runs']} runs; first {diff['first_layer']} at tick"
            f" {diff['first_tick']}; notches A/B {diff['summary']['notches_a_b']}"
        )
    print("hardware_claim: none (a lab simulation of both versions)")


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="python tools/lab_diff.py",
        description="Compare two integration versions in the Agent Lab.",
    )
    cli.add_argument("--a", help="a checkout directory or a git ref")
    cli.add_argument("--b", help="a checkout directory or a git ref")
    cli.add_argument("--corpus", action="store_true", help="the invoker's lab corpus")
    cli.add_argument("--seeds", help="fuzz seeds first:count, e.g. 0:200")
    cli.add_argument("--faults", action="store_true", help="fuzz with lab faults")
    cli.add_argument("--recordings", help="a directory of recordings/reports/entries")
    cli.add_argument(
        "--lab",
        choices=("auto", "invoker"),
        default="auto",
        help="auto: each side's own lab if it has one; invoker: this checkout's lab",
    )
    cli.add_argument("--minimize", action="store_true", help="shrink one difference")
    cli.add_argument("--budget", type=int, default=200, help="minimizer run budget")
    cli.add_argument("--out", help="write the JSON report here")
    cli.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--code", help=argparse.SUPPRESS)
    cli.add_argument("--lab-root", help=argparse.SUPPRESS)
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.worker:
        return worker(Path(args.code).resolve(), Path(args.lab_root).resolve())
    if not args.a or not args.b:
        parser().error("--a and --b are required")
    try:
        return run_cli(args)
    except LabUnavailable as err:
        sys.stderr.write(json.dumps({"error": "lab_unavailable", "detail": str(err)}))
        sys.stderr.write("\n")
        return 3
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.stderr.write(json.dumps({"error": "invalid", "detail": str(err)}) + "\n")
        return 2
    except Exception as err:  # noqa: BLE001
        sys.stderr.write(json.dumps({"error": "internal", "detail": repr(err)}) + "\n")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
