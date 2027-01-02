"""Branch coverage of the production integration under an Agent Lab campaign.

    python tools/lab_coverage.py [--v1 0:200] [--v2 0:300] [--faults]
        [--corpus] [--experiments] [--probe-faults 0:50]
        [--baseline old.json] [--out coverage.json] [--top 10]

The campaign runs in this process under coverage.py (branch coverage, source
``custom_components/ikea_bilresa``): fuzz v1 and v2 seed ranges (``first:count``,
run against ``EXTENDED_INVARIANTS``), the corpus replay and the experiment pack
(each experiment swept). It prints a per-file table, the functions with uncovered
lines or branches, their uncovered line ranges and the largest uncovered regions
with a classification hint; ``--out`` writes the same as JSON
(``bilresa-lab-coverage/1``), and ``--baseline`` (an earlier ``--out``) shows
what this campaign covers that the baseline did not, and what it lost.

Hints are heuristics, except one: ``--probe-faults`` runs fuzz v1 and v2 with lab
delivery faults under a separate measurement, and a region the campaign misses but
the probe executes is labelled ``fault probe (observed)``: the probe ran it, which
does not show that a fault is the cause (its seeds and generator versions differ
from the campaign's). Every other hint is read from
the source text of the region (what it names) and from whether its function ran:

* ``function never called``: no line of the function ran; the lab drives no caller.
* ``error path``: a ``raise``/``except``/log line; needs malformed input or a fault.
* ``faults (keyword)``: names a link, outage, duplicate or stale-state concept.
* ``kind/mode (keyword)``: names a target kind, mode or option the generator may
  not draw.
* ``timing (keyword)``: names a timer, delay or hold-off; may be unreachable under
  the modelled timing.
* ``branch never taken``: none of the above; a value or order the campaign never
  produced, or a branch unreachable under the model.

Coverage says which code ran, not that any oracle checked it; see
``tools/lab_mutate.py`` for that. Every run is a simulation: ``hardware_claim`` is
``none``. More: ``docs/AGENT_LAB_COVERAGE_MUTATION.md``.
Exit codes: 0 done, 2 invalid input, 4 internal error.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

SCHEMA = "bilresa-lab-coverage/1"
ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path("custom_components/ikea_bilresa")
# Modules whose behaviour the lab's oracles observe directly; a gap there weighs more.
CORE = {
    "engine.py",
    "binding.py",
    "coordinator.py",
    "gesture_verbs.py",
    "gesture_actions.py",
    "channel_controls.py",
    "binding_config.py",
    "matter_core.py",
}
# What tests/lab/agentlab/capabilities.py says the lab never reaches or blocks on
# purpose (None: the whole module). Such regions are labelled, not ranked.
BY_DESIGN: dict[str, set[str] | None] = {
    "matter_core.py": None,
    "matter_ws.py": None,
    "event.py": None,
    "trigger.py": None,
    "config_flow.py": None,
    "panel.py": None,
    "panel_api.py": None,
    "binding.py": {
        "LightBinding._async_run_sequence",
        "LightBinding._sequence_entities",
    },
    "coordinator.py": {
        "BilresaCoordinator.async_start",
        "BilresaCoordinator._async_fallback_to_websocket",
    },
}
KEYWORDS = {
    "faults (keyword)": (
        "disconnect",
        "reconnect",
        "outage",
        "unavailable",
        "duplicate",
        "event_number",
        "resubscribe",
        "stale",
        "node_removed",
        "offline",
    ),
    "kind/mode (keyword)": (
        "scene",
        "script",
        "lock",
        "area",
        "label",
        "device_id",
        "climate",
        "cover",
        "fan",
        "media",
        "volume",
        "number",
        "kelvin",
        "mired",
        "hs_color",
        "rgb",
        "temperature",
        "percentage",
        "position",
        "members",
        "group",
    ),
    "timing (keyword)": (
        "timer",
        "delay",
        "hold_off",
        "holdoff",
        "pending",
        "elapsed",
        "timeout",
        "deadline",
        "late",
        "cancel",
        "monotonic",
    ),
}
ERROR_WORDS = ("raise ", "except", "_LOGGER.", "error")


# -- the campaign ----------------------------------------------------------------


@dataclass(frozen=True)
class Campaign:
    v1: tuple[int, int] | None = None  # (first seed, count)
    v2: tuple[int, int] | None = None
    faults: bool = False
    corpus: bool = False
    experiments: bool = False

    def describe(self) -> dict[str, Any]:
        return {
            k: (list(v) if isinstance(v, tuple) else v) for k, v in vars(self).items()
        }


def run_campaign(campaign: Campaign) -> dict[str, Any]:
    """Run the campaign in this process; return what each part found."""
    from tests.lab.agentlab import corpus, experiments
    from tests.lab.agentlab.fuzz import Options, evaluate, generate

    found: dict[str, Any] = {}
    for version, seeds in ((1, campaign.v1), (2, campaign.v2)):
        if seeds is None:
            continue
        options = Options(version=version, faults=campaign.faults)
        kinds: dict[str, int] = {}
        for seed in range(seeds[0], seeds[0] + seeds[1]):
            result = evaluate(generate(seed, options))
            kind = "clean" if result is None else result["kind"]
            kinds[kind] = kinds.get(kind, 0) + 1
        found[f"fuzz_v{version}"] = kinds
    if campaign.corpus:
        found["corpus"] = [row["state"] for row in corpus.replay()]
    if campaign.experiments:
        found["experiments"] = {
            e.id: experiments.run_experiment(e)["all_predictions_met"]
            for e in experiments.EXPERIMENTS.values()
        }
    return found


def measure(campaign: Campaign, root: Path = ROOT) -> tuple[dict[str, Any], Any]:
    """coverage.py's JSON data of the package under the campaign, and the findings.

    Call it before anything imports the integration, or module-level lines show as
    missing (function bodies are measured either way).
    """
    import coverage

    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    cov = coverage.Coverage(
        branch=True,
        data_file=None,
        config_file=False,
        include=[str(root / PACKAGE / "*")],
    )
    cov.start()
    try:
        found = run_campaign(campaign)
    finally:
        cov.stop()
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / "coverage.json"
        cov.json_report(outfile=str(out))
        data = json.loads(out.read_text(encoding="utf-8"))
    return data, found


# -- the summary (pure: used by the CLI and by the tests) -------------------------


def _ranges(lines: list[int], statements: list[int]) -> list[tuple[int, int]]:
    """Missing lines as runs of consecutive statements (blank lines don't split)."""
    missing, runs = set(lines), []
    start = last = None
    for line in sorted(statements):
        if line in missing:
            start = line if start is None else start
            last = line
        elif start is not None:
            runs.append((start, last))
            start = None
    if start is not None:
        runs.append((start, last))
    return runs


def _fmt(runs: list[tuple[int, int]]) -> str:
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


def by_design(key: str, function: str) -> bool:
    names = BY_DESIGN.get(key, set())
    return names is None or function in names


def hint(
    text: str, function_ran: bool, lines: set[int], probe_lines: set[int] | None
) -> str:
    if probe_lines is not None and lines and lines <= probe_lines:
        return "fault probe (observed)"
    if not function_ran:
        return "function never called"
    low = text.lower()
    if any(w.lower() in low for w in ERROR_WORDS):
        return "error path"
    for name, words in KEYWORDS.items():
        if any(w in low for w in words):
            return name
    return "branch never taken"


def _file_key(name: str) -> str:
    path = Path(name).as_posix()
    marker = PACKAGE.as_posix() + "/"
    return path.split(marker, 1)[1] if marker in path else Path(path).name


def summarize(
    data: dict[str, Any],
    sources: dict[str, list[str]] | None = None,
    probe: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Files, functions and uncovered regions out of coverage.py's JSON data.

    ``sources`` maps a file key to its lines (read from the package if omitted);
    ``probe`` is the JSON data of the fault probe.
    """
    probe_lines = {
        _file_key(k): set(v["executed_lines"])
        for k, v in (probe or {}).get("files", {}).items()
    }
    files: dict[str, Any] = {}
    regions: list[dict[str, Any]] = []
    for name, entry in sorted(data["files"].items()):
        key = _file_key(name)
        if sources is not None and key in sources:
            text = sources[key]
        else:
            path = Path(name) if Path(name).is_file() else ROOT / PACKAGE / key
            text = path.read_text(encoding="utf-8").splitlines()
        functions = {}
        reached = False
        for qualname, fn in entry.get("functions", {}).items():
            if not qualname:  # module level
                continue
            ran = bool(fn["executed_lines"])
            reached |= ran
            s = fn["summary"]
            runs = _ranges(
                fn["missing_lines"], fn["executed_lines"] + fn["missing_lines"]
            )
            functions[qualname] = {
                "start_line": fn["start_line"],
                "ran": ran,
                "statements": s["num_statements"],
                "missing_lines": s["missing_lines"],
                "branches": s["num_branches"],
                "missing_branches": s["missing_branches"],
                "missing_ranges": _fmt(runs),
                "missing_arcs": fn["missing_branches"],
            }
            for a, b in runs:
                lines = set(range(a, b + 1)) & set(fn["missing_lines"])
                body = "\n".join(text[a - 1 : b])
                regions.append(
                    {
                        "file": key,
                        "function": qualname,
                        "lines": f"{a}-{b}" if a != b else str(a),
                        "size": len(lines),
                        "hint": "outside the lab by design"
                        if by_design(key, qualname)
                        else hint(
                            body,
                            ran,
                            lines,
                            probe_lines.get(key, set()) if probe is not None else None,
                        ),
                        "first_line": text[a - 1].strip()[:90]
                        if a <= len(text)
                        else "",
                    }
                )
        s = entry["summary"]
        files[key] = {
            "reached": reached,
            "statements": s["num_statements"],
            "missing_lines": s["missing_lines"],
            "branches": s["num_branches"],
            "missing_branches": s["missing_branches"],
            "partial_branches": s["num_partial_branches"],
            "percent": round(s["percent_covered"], 1),
            "executed": entry["executed_lines"],
            "missing": entry["missing_lines"],
            "missing_arcs": entry["missing_branches"],
            "functions": functions,
        }
    reached_files = {k for k, f in files.items() if f["reached"]}
    for region in regions:
        weight = 2 if region["file"] in CORE else 1
        region["score"] = region["size"] * weight
    ranked = sorted(
        (
            r
            for r in regions
            if r["file"] in reached_files and r["hint"] != "outside the lab by design"
        ),
        key=lambda r: (-r["score"], r["file"], r["lines"]),
    )
    totals = data["totals"]
    return {
        "totals": {
            "statements": totals["num_statements"],
            "missing_lines": totals["missing_lines"],
            "branches": totals["num_branches"],
            "missing_branches": totals["missing_branches"],
            "percent": round(totals["percent_covered"], 1),
        },
        "reached_totals": _totals(files, reached_files),
        # reached files the lab is meant to drive (BY_DESIGN whole modules left out)
        "in_scope_totals": _totals(
            files, {k for k in reached_files if BY_DESIGN.get(k, set()) is not None}
        ),
        "not_reached_files": sorted(set(files) - reached_files),
        "files": files,
        "regions": ranked,
    }


def _totals(files: dict[str, Any], keys: set[str]) -> dict[str, Any]:
    n = {
        k: sum(files[f][k] for f in keys)
        for k in ("statements", "missing_lines", "branches", "missing_branches")
    }
    covered = (
        n["statements"] - n["missing_lines"] + n["branches"] - n["missing_branches"]
    )
    whole = n["statements"] + n["branches"]
    n["percent"] = round(100 * covered / whole, 1) if whole else 100.0
    return n


def compare(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """What ``new`` covers that ``old`` did not, and what it lost, per file."""
    rows = {}
    for key in sorted(set(new["files"]) | set(old["files"])):
        a = old["files"].get(key, {"missing": [], "missing_arcs": [], "executed": []})
        b = new["files"].get(key, {"missing": [], "missing_arcs": [], "executed": []})
        gained = sorted((set(a["missing"]) - set(b["missing"])) & set(b["executed"]))
        lost = sorted((set(b["missing"]) - set(a["missing"])) & set(a["executed"]))
        arcs_a = {tuple(x) for x in a["missing_arcs"]}
        arcs_b = {tuple(x) for x in b["missing_arcs"]}
        if gained or lost or arcs_a != arcs_b:
            rows[key] = {
                "lines_gained": _fmt(_ranges(gained, b["executed"] + b["missing"])),
                "lines_lost": _fmt(_ranges(lost, a["executed"] + a["missing"])),
                "branches_gained": len(arcs_a - arcs_b),
                "branches_lost": len(arcs_b - arcs_a),
            }
    return {
        "totals_old": old["reached_totals"],
        "totals_new": new["reached_totals"],
        "files": rows,
    }


def table(summary: dict[str, Any], top: int = 10, functions: int = 8) -> str:
    out = []
    out.append(
        f"{'file':<22}{'stmts':>6}{'miss':>6}{'branch':>7}{'brmiss':>7}"
        f"{'part':>5}{'cover':>7}"
    )
    for key, f in summary["files"].items():
        if not f["reached"]:
            continue
        out.append(
            f"{key:<22}{f['statements']:>6}{f['missing_lines']:>6}{f['branches']:>7}"
            f"{f['missing_branches']:>7}{f['partial_branches']:>5}{f['percent']:>6}%"
        )
    t = summary["reached_totals"]
    out.append(
        f"{'reached total':<22}{t['statements']:>6}{t['missing_lines']:>6}"
        f"{t['branches']:>7}{t['missing_branches']:>7}{'':>5}{t['percent']:>6}%"
    )
    t = summary["in_scope_totals"]
    out.append(
        f"{'in lab scope':<22}{t['statements']:>6}{t['missing_lines']:>6}"
        f"{t['branches']:>7}{t['missing_branches']:>7}{'':>5}{t['percent']:>6}%"
    )
    out.append("not reached at all: " + ", ".join(summary["not_reached_files"]))
    out.append("")
    for key, f in summary["files"].items():
        gaps = [
            (q, fn)
            for q, fn in f["functions"].items()
            if fn["missing_lines"] or fn["missing_branches"]
        ]
        if not f["reached"] or not gaps:
            continue
        gaps.sort(key=lambda g: -(g[1]["missing_lines"] + g[1]["missing_branches"]))
        out.append(f"{key}: {len(gaps)} functions with gaps (largest {functions})")
        for q, fn in gaps[:functions]:
            state = "" if fn["ran"] else " [never called]"
            out.append(
                f"  {q}{state}: lines {fn['missing_lines']}/{fn['statements']},"
                f" branches {fn['missing_branches']}/{fn['branches']}"
                f" missing {fn['missing_ranges'] or '-'}"
            )
    out.append("")
    out.append(f"largest uncovered regions (size x weight, top {top}):")
    for r in summary["regions"][:top]:
        out.append(
            f"  {r['file']}:{r['lines']} {r['function']} ({r['size']} lines)"
            f" [{r['hint']}] {r['first_line']}"
        )
    return "\n".join(out)


def compare_table(diff: dict[str, Any]) -> str:
    a, b = diff["totals_old"], diff["totals_new"]
    out = [
        f"baseline {a['percent']}% -> {b['percent']}% (missing lines"
        f" {a['missing_lines']} -> {b['missing_lines']}, missing branches"
        f" {a['missing_branches']} -> {b['missing_branches']})"
    ]
    for key, row in diff["files"].items():
        out.append(
            f"  {key}: +lines {row['lines_gained'] or '-'}"
            f" -lines {row['lines_lost'] or '-'}"
            f" +branches {row['branches_gained']} -branches {row['branches_lost']}"
        )
    return "\n".join(out)


# -- the command line -----------------------------------------------------------


def _seeds(text: str | None) -> tuple[int, int] | None:
    if not text:
        return None
    first, _, count = text.partition(":")
    seeds = (int(first), int(count or 1))
    if seeds[1] < 1:
        raise ValueError(f"empty seed range {text!r}")
    return seeds


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="python tools/lab_coverage.py",
        description="Branch coverage of the integration under a lab campaign "
        "(docs/AGENT_LAB_COVERAGE_MUTATION.md).",
    )
    cli.add_argument("--v1", help="fuzz v1 seeds first:count, e.g. 0:200")
    cli.add_argument("--v2", help="fuzz v2 seeds first:count, e.g. 0:300")
    cli.add_argument("--faults", action="store_true", help="fuzz with lab faults")
    cli.add_argument("--corpus", action="store_true", help="replay the corpus")
    cli.add_argument("--experiments", action="store_true", help="the experiment pack")
    cli.add_argument(
        "--probe-faults",
        help="first:count: fuzz v1+v2 WITH faults, measured apart, to label regions"
        " only that probe reaches (its seeds differ: not proof a fault is the cause)",
    )
    cli.add_argument("--baseline", help="an earlier --out to compare with")
    cli.add_argument("--out", help="write the JSON report here")
    cli.add_argument("--top", type=int, default=10, help="regions to list")
    cli.add_argument("--functions", type=int, default=8, help="functions per file")
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        campaign = Campaign(
            v1=_seeds(args.v1),
            v2=_seeds(args.v2),
            faults=args.faults,
            corpus=args.corpus,
            experiments=args.experiments,
        )
        if campaign == Campaign(faults=args.faults):
            raise ValueError(
                "an empty campaign: give --v1, --v2, --corpus or --experiments"
            )
        probe_seeds = _seeds(args.probe_faults)
        baseline = (
            json.loads(Path(args.baseline).read_text(encoding="utf-8"))
            if args.baseline
            else None
        )
        if baseline is not None and not (
            isinstance(baseline, dict)
            and baseline.get("schema") == SCHEMA
            and isinstance(baseline.get("files"), dict)
            and isinstance(baseline.get("reached_totals"), dict)
        ):
            raise ValueError(f"{args.baseline} is not a {SCHEMA} report (--out)")
    except (ValueError, OSError) as err:
        sys.stderr.write(json.dumps({"error": "invalid", "detail": str(err)}) + "\n")
        return 2
    try:
        started = time.monotonic()
        data, found = measure(campaign)
        probe = None
        if probe_seeds:
            probe, _ = measure(Campaign(v1=probe_seeds, v2=probe_seeds, faults=True))
        summary = summarize(data, probe=probe)
        result = {
            "schema": SCHEMA,
            "hardware_claim": "none",
            "campaign": campaign.describe(),
            "probe_faults": list(probe_seeds) if probe_seeds else None,
            "seconds": round(time.monotonic() - started, 1),
            "found": found,
            **summary,
        }
        print(table(result, args.top, args.functions))
        if baseline is not None:
            result["compared_with"] = compare(result, baseline)
            print()
            print(compare_table(result["compared_with"]))
        print(f"\n{result['seconds']} s; hardware_claim: none (a lab simulation)")
        if args.out:
            Path(args.out).write_text(
                json.dumps(result, indent=1) + "\n", encoding="utf-8"
            )
    except Exception as err:  # noqa: BLE001
        sys.stderr.write(json.dumps({"error": "internal", "detail": repr(err)}) + "\n")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
