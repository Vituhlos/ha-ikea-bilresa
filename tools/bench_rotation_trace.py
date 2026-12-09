"""Measure what the rotation trace costs, switched off and on.

    python tools/bench_rotation_trace.py [--notches 2000] [--repeat 5]

The same synthetic rotation is replayed through a real ``LightBinding`` with the
trace off and then on (``tests/replay.py``), so the only difference between the
two runs is the recording. It reports the wall time per notch, the number of
rows and a rough peak of Python allocations (a separate pass). It is a
relative yardstick for this machine, not an absolute figure for a Home Assistant
host; run it twice and compare the best of several runs, not single runs.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time
import timeit
import tracemalloc

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.replay import replay  # noqa: E402

from custom_components.ikea_bilresa.trace import (  # noqa: E402
    TRACE_LIMIT,
    RotationTrace,
)

KEY = "7:channel:1"
CONFIG = {"mode": "brightness", "target": "light.bench", "step": 3, "transition": 0.4}


def capture(notches: int) -> dict:
    """Bursts of notches in alternating directions, 0.25 s apart."""
    rows = [
        {
            "seq": 1,
            "t": 0.0,
            "kind": "raw",
            "binding": KEY,
            "endpoint": 2,
            "role": "scroll_up",
            "event_type": "initial_press",
        }
    ]
    t, seq = 0.0, 1
    for index in range(notches):
        t += 0.25
        seq += 1
        direction = "up" if (index // 20) % 2 == 0 else "down"
        rows.append(
            {
                "seq": seq,
                "t": round(t, 4),
                "kind": "rotate",
                "binding": KEY,
                "notches": 1 + index % 3,
                "direction": direction,
            }
        )
    return {"capture_version": 1, "bindings": {KEY: CONFIG}, "rows": rows}


def run(data: dict, *, trace: bool, memory: bool = False) -> tuple[float, int, int]:
    """One replay; allocation tracking slows it, so it is a separate pass."""
    with pytest.MonkeyPatch.context() as patch:
        if memory:
            tracemalloc.start()
        started = time.perf_counter()
        result = replay(data, patch, initial_value=128, trace_enabled=trace)
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1] if memory else 0
        if memory:
            tracemalloc.stop()
    return elapsed, len(result.rows), peak


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--notches", type=int, default=2000)
    parser.add_argument("--repeat", type=int, default=5)
    args = parser.parse_args()
    data = capture(args.notches)
    for label, trace in (("off", False), ("on", True)):
        times, rows = [], 0
        for _ in range(args.repeat):
            elapsed, rows, _ = run(data, trace=trace)
            times.append(elapsed)
        peak = run(data, trace=trace, memory=True)[2]
        median = min(times)  # the least-disturbed run; the host is noisy
        print(
            f"trace {label:>3}: {median / args.notches * 1e6:8.1f} us/notch"
            f"  rows={rows:5d}  peak alloc={peak / 1024:8.0f} KiB"
        )
    # The call a hot path makes when tracing is off: the keyword arguments are
    # still built before ``record`` can say no.
    idle = RotationTrace()
    loops = 200_000
    cost = (
        min(
            timeit.repeat(
                lambda: idle.record(
                    "echo_ignored",
                    node_id=7,
                    channel=1,
                    endpoint=None,
                    reported=3,
                    tracked=None,
                ),
                number=loops,
                repeat=5,
            )
        )
        / loops
    )
    guarded = min(timeit.repeat(lambda: idle.enabled, number=loops, repeat=5)) / loops
    print(
        f"disabled record() call: {cost * 1e9:6.0f} ns;"
        f" `if trace.enabled` guard: {guarded * 1e9:6.0f} ns"
    )
    recorder = RotationTrace()
    recorder.set_enabled(True)
    for index in range(TRACE_LIMIT * 2):
        recorder.record(
            "rotate",
            binding=KEY,
            node_id=7,
            notches=1,
            direction="up",
            reported=index,
            tracked=index,
        )
    recorder.describe_binding(KEY, CONFIG)
    started = time.perf_counter()
    recorder.shareable_capture()
    print(
        f"full buffer ({TRACE_LIMIT} rows) export: "
        f"{(time.perf_counter() - started) * 1e3:.1f} ms"
    )


if __name__ == "__main__":
    main()
