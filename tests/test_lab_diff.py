"""tools/lab_diff.py: differential testing of two integration versions in the lab.

Everything except the last test runs in this process: side A is the integration
as it is, side B the same code with a seeded regression patched in for the call.
The last test runs the command line once, because combining one checkout's
integration with another checkout's lab is done by the worker process itself.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import pytest

from custom_components.ikea_bilresa.engine import GestureEngine
from tests.lab.agentlab import corpus
from tests.lab.agentlab.fuzz import generate

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import lab_diff  # noqa: E402

CAP = 8  # the seeded regression: a scroll count above 8 is read as 8
REGRESSION_SEED = 1  # a fuzz recording with one 9-impulse batch (24 ops)


def _capped_rotate(original):
    def rotate(self, wheel, decoded, role):
        count = decoded.get("count")
        if type(count) is int and count > CAP:
            decoded = {**decoded, "count": CAP}
        return original(self, wheel, decoded, role)

    return rotate


def _regressed(recording: dict[str, Any]) -> lab_diff.Trace:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(GestureEngine, "_rotate", _capped_rotate(GestureEngine._rotate))
        return lab_diff.trace_of(recording)


def _report(timeline: list[dict[str, Any]], held: bool = True) -> dict[str, Any]:
    return {
        "verdict": "held" if held else "violated",
        "timeline": timeline,
        "expectations": [{"name": "notch_conservation", "held": held}],
    }


def _decoded(tick: int, notches: int) -> dict[str, Any]:
    return {
        "tick": tick,
        "layer": "decoded",
        "data": {
            "node_id": 14,
            "channel": 1,
            "endpoint_id": 1,
            "type": "rotate",
            "direction": "up",
            "notches": notches,
            "presses": 0,
            "observed_duration_ms": None,
        },
    }


def _intent(tick: int, brightness: float) -> dict[str, Any]:
    return {
        "tick": tick,
        "layer": "service_intent",
        "data": {
            "t": tick / 1024,
            "domain": "light",
            "service": "turn_on",
            "entity_id": "light.a",
            "data": {"brightness": brightness, "transition": 0.0},
            "status": "accepted",
        },
    }


def test_floats_count_only_to_the_stated_precision() -> None:
    a = lab_diff.canonical_trace(_report([_intent(5, 140.00001)]))
    b = lab_diff.canonical_trace(_report([_intent(5, 140.00004)]))
    assert lab_diff.diff_traces(a, b) is None
    c = lab_diff.canonical_trace(_report([_intent(5, 140.01)]))
    found = lab_diff.diff_traces(a, c)
    assert found is not None
    assert found["first_layer"] == "service_intent"
    assert found["first_tick"] == 5


def test_the_first_layer_is_the_earliest_tick_then_the_nearest_the_device() -> None:
    a = lab_diff.canonical_trace(
        _report([_decoded(10, 1), _intent(10, 140), _decoded(20, 2)])
    )
    b = lab_diff.canonical_trace(
        _report([_decoded(10, 1), _intent(10, 141), _decoded(20, 3)], held=False)
    )
    found = lab_diff.diff_traces(a, b)
    assert found["first_layer"] == "service_intent"
    assert found["first_tick"] == 10
    assert found["layers"]["decoded"]["first_tick"] == 20
    assert found["summary"]["notches_a_b"] == {"14/ch1/up": [3, 4]}
    assert found["layers"]["expectations"] == {
        "notch_conservation": {"a": True, "b": False}
    }
    same_tick = lab_diff.canonical_trace(
        _report([_decoded(10, 2), _intent(10, 141), _decoded(20, 2)])
    )
    assert lab_diff.diff_traces(a, same_tick)["first_layer"] == "decoded"


def test_an_error_on_one_side_is_a_difference_of_its_own() -> None:
    a = lab_diff.canonical_trace(_report([_decoded(10, 1)]))
    found = lab_diff.diff_traces(a, {"error": "refused", "detail": "x"})
    assert found["first_layer"] == "error"
    assert found["first_tick"] is None


@pytest.mark.slow
def test_the_same_code_gives_no_difference_on_the_corpus_and_fuzz_seeds() -> None:
    """A = B: two independent runs of every corpus entry and of 8 fuzz seeds."""
    recordings = [e["recording"] for e in corpus.load()]
    recordings += [generate(seed) for seed in range(8)]
    assert len(recordings) >= 11
    for recording in recordings:
        first, second = lab_diff.trace_of(recording), lab_diff.trace_of(recording)
        assert "error" not in first
        assert lab_diff.diff_traces(first, second) is None


@pytest.mark.slow
def test_a_seeded_regression_is_found_and_minimized() -> None:
    recording = generate(REGRESSION_SEED)
    found = lab_diff.diff_traces(lab_diff.trace_of(recording), _regressed(recording))
    assert found is not None
    assert found["first_layer"] == "decoded"
    assert found["summary"]["notches_a_b"] == {"14/ch1/down": [12, 8]}

    small, difference = lab_diff.minimize_difference(
        recording, lab_diff.trace_of, _regressed, budget=150
    )
    # one rotation of 9 impulses (18 encoder edges) is the smallest input that
    # reaches a count above 8; nothing else is left
    assert len(small["ops"]) == 18
    assert small["bindings"] == []
    assert [d["name"] for d in small["devices"]] == ["wheel"]
    assert difference["first_layer"] == "decoded"
    assert difference["summary"]["notches_a_b"] == {"14/ch1/down": [9, 8]}
    assert lab_diff.diff_traces(lab_diff.trace_of(small), _regressed(small))


@pytest.mark.slow
def test_the_command_line_drives_a_checkout_without_a_lab_with_this_lab(
    tmp_path: Path, capsys
) -> None:
    """Side B is a bare copy of the integration with the regression in its source:
    it has no lab, so this checkout's lab drives it (the worker checks where both
    were imported from). The corpus is the same on both sides; seed 1 differs."""
    package = tmp_path / "b" / "custom_components" / "ikea_bilresa"
    shutil.copytree(
        ROOT / "custom_components" / "ikea_bilresa",
        package,
        ignore=shutil.ignore_patterns("__pycache__", "frontend"),
    )
    engine = package / "engine.py"
    source = engine.read_text(encoding="utf-8")
    assert source.count("        counted = count\n") == 1
    engine.write_text(
        source.replace(
            "        counted = count\n", f"        counted = min(count, {CAP})\n"
        ),
        encoding="utf-8",
    )
    out = tmp_path / "report.json"

    code = lab_diff.main(
        [
            "--a",
            str(ROOT),
            "--b",
            str(tmp_path / "b"),
            "--corpus",
            "--seeds",
            f"{REGRESSION_SEED}:1",
            "--out",
            str(out),
        ]
    )

    report = json.loads(out.read_text(encoding="utf-8"))
    assert code == 1, capsys.readouterr()
    assert report["hardware_claim"] == "none"
    assert report["b"]["lab_source"] == "invoker"
    assert report["a"]["lab_source"] == "own"
    assert not report["labs_differ"]
    assert report["integrations_differ"]
    assert report["side_errors"] == 0
    assert [d["id"] for d in report["differing"]] == [f"seed-{REGRESSION_SEED}"]
    assert report["identical"] == report["recordings"] - 1
    assert "differing 1" in capsys.readouterr().out


class _InProcessSide:
    """Enough of ``lab_diff.Side`` for ``compare``: runs the recording here."""

    def send(self, recording: dict[str, Any]) -> None:
        self.recording = recording

    def _read(self) -> lab_diff.Trace:
        return lab_diff.trace_of(self.recording)


def test_a_side_error_is_shown_with_its_text_and_v2_recordings_are_read(
    tmp_path: Path, capsys
) -> None:
    from tests.lab.agentlab.session import LabSession

    with LabSession(id="bad-range") as lab:
        lab.add_e2490("wheel", node_id=14)
        lab.add_target("number", "number.lab", value=5, minimum=0, maximum=10, step=1)
        lab.add_binding(
            {"node_id": 14, "channel": 1, "target": "number.lab", "mode": "number"}
        )
        lab.settle()
        recording = lab.recording()
    recording["schema"] = "bilresa-lab-run/2"  # the v2 reader takes v1 content
    target = next(t for t in recording["targets"] if t["entity_id"] == "number.lab")
    target["maximum"] = 0  # a hand-made recording with an invalid range
    (tmp_path / "bad.json").write_text(json.dumps(recording), "utf-8")

    items = list(lab_diff._load_corpus(tmp_path))
    assert [name for name, _, _ in items] == ["bad"]
    _, errors = lab_diff.compare(items, _InProcessSide(), _InProcessSide())
    assert [(e["side"], e["error"]) for e in errors] == [
        ("A", "refused"),
        ("B", "refused"),
    ]
    assert "minimum < maximum" in errors[0]["detail"]
    side = {"spec": ".", "kind": "checkout", "lab_source": "own"}
    side |= {"integration_sha256": "0" * 64, "lab_sha256": "0" * 64}
    lab_diff._print_summary(
        {
            "a": side,
            "b": side,
            "labs_differ": False,
            "recordings": 1,
            "identical": 1,
            "differing_count": 0,
            "side_errors": 2,
            "side_error_details": errors,
            "first_layers": {},
            "differing": [],
        }
    )
    assert (
        "side error A bad: refused: bad target 'number.lab'" in capsys.readouterr().out
    )


@pytest.mark.slow
def test_a_side_that_cannot_import_the_lab_is_reported_with_its_own_exit_code(
    tmp_path: Path, capsys
) -> None:
    package = tmp_path / "old" / "custom_components" / "ikea_bilresa"
    shutil.copytree(
        ROOT / "custom_components" / "ikea_bilresa",
        package,
        ignore=shutil.ignore_patterns("__pycache__", "frontend"),
    )
    engine = package / "engine.py"  # stands for an older API the lab cannot use
    engine.write_text('raise ImportError("old API")\n', encoding="utf-8")

    code = lab_diff.main(
        ["--a", str(ROOT), "--b", str(tmp_path / "old"), "--seeds", "0:1"]
    )

    assert code == 3
    error = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert error["error"] == "lab_unavailable"
    assert "cannot run the lab" in error["detail"] and "old API" in error["detail"]


@pytest.mark.parametrize(
    ("a", "b", "layer"),
    [
        ({"diagnostics": {"n": 1}}, {"diagnostics": {"n": 2}}, "diagnostics"),
        (
            {"rename": {"status": "held"}},
            {"rename": {"status": "violated"}},
            "rename",
        ),
    ],
)
def test_a_difference_outside_the_canonical_layers_is_named(a, b, layer) -> None:
    assert lab_diff.diff_traces(a, b)["first_layer"] == layer


def test_a_silent_worker_is_given_up_on(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(lab_diff, "RESPONSE_TIMEOUT", 1)
    side = object.__new__(lab_diff.Side)
    side.spec, side.log = "stuck", tmp_path / "worker.log"
    side.log.write_text("", encoding="utf-8")
    side.proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        with pytest.raises(RuntimeError, match="gave no answer"):
            side.trace({"id": "r1"})
    finally:
        side.proc.kill()
        side.proc.wait()


def test_equal_side_errors_do_not_exit_clean(monkeypatch, capsys) -> None:
    class FakeSide:
        def __init__(self, spec: str, *_args: Any) -> None:
            self.spec = spec
            self.identity = {"integration_sha256": "0" * 64, "lab_sha256": "0" * 64}

        def describe(self) -> dict[str, Any]:
            return {
                "spec": self.spec,
                "kind": "checkout",
                "lab_source": "own",
                **self.identity,
            }

        def close(self) -> None:
            pass

    error = {"id": "r", "side": "A", "error": "internal", "detail": "boom"}
    monkeypatch.setattr(lab_diff, "Side", FakeSide)
    monkeypatch.setattr(lab_diff, "compare", lambda *_a: ([], [error]))
    monkeypatch.setattr(lab_diff, "recordings", lambda *_a: [("r", "file", {})])
    assert lab_diff.main(["--a", "x", "--b", "y", "--corpus"]) == 1
    capsys.readouterr()


def test_a_pair_that_failed_alike_is_not_identical() -> None:
    items = [("ok", "file", {}), ("both-refused", "file", {}), ("diff", "file", {})]
    errors = [
        {"id": "both-refused", "side": side, "error": "refused", "detail": "same"}
        for side in ("A", "B")
    ]
    assert lab_diff.identical(items, [{"id": "diff"}], errors) == 1


@pytest.mark.parametrize(
    ("field", "a", "b"), [("endpoint_id", 1, 2), ("observed_duration_ms", 400, 900)]
)
def test_the_endpoint_and_the_hold_duration_are_compared(
    field: str, a: int, b: int
) -> None:
    def report(value: int) -> dict[str, Any]:
        action = {"node_id": 9001, "channel": None, "type": "release", field: value}
        row = {"layer": "decoded", "tick": 5, "data": action}
        return {"timeline": [row], "verdict": "held", "expectations": []}

    found = lab_diff.diff_traces(
        lab_diff.canonical_trace(report(a)), lab_diff.canonical_trace(report(b))
    )
    assert found is not None and found["first_layer"] == "decoded"
