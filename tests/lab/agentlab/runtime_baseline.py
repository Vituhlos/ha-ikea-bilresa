"""Measure the fixed four-seed Virtual Lab workload on the current checkout."""

from __future__ import annotations

import argparse
import cProfile
import json
from pathlib import Path
import pstats
from statistics import median
from time import perf_counter, process_time
import tracemalloc

from .fuzz import Options, generate
from .identity import code_identity
from .oracles import FUZZ_INVARIANTS
from .session import run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    seeds = range(4)
    cases = [generate(seed, Options(version=2, effects=True)) for seed in seeds]

    def batch() -> list[str]:
        return [run(case, invariants=FUZZ_INVARIANTS).digest for case in cases]

    wall, cpu, digests = [], [], []
    for _ in range(3):
        start, process = perf_counter(), process_time()
        digests.append(batch())
        wall.append(perf_counter() - start)
        cpu.append(process_time() - process)

    start = perf_counter()
    identities = [code_identity() for _ in range(30)]
    identity_wall = perf_counter() - start
    if not all(digest == digests[0] for digest in digests):
        raise RuntimeError("repeated runs diverged")
    if not all(identity == identities[0] for identity in identities):
        raise RuntimeError("checkout changed during measurement")

    tracemalloc.start()
    try:
        batch()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if args.profile:
        profile = cProfile.Profile()
        profile.runcall(batch)
        with args.profile.open("w", encoding="utf-8") as report:
            pstats.Stats(profile, stream=report).strip_dirs().sort_stats(
                "cumtime"
            ).print_stats(30)

    report = {
        "schema": "bilresa-lab-runtime/1",
        "hardware_claim": "none",
        "seeds": list(seeds),
        "code": identities[0],
        "digests": digests[0],
        "wall_s": wall,
        "cpu_s": cpu,
        "median_wall_s": median(wall),
        "median_cpu_s": median(cpu),
        "peak_python_bytes": peak,
        "identity_30_wall_s": identity_wall,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
