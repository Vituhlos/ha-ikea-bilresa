"""AL-02a: fuzzer, minimizer, corpus and the extended invariants."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.ikea_bilresa import engine as engine_module
from custom_components.ikea_bilresa.engine import GestureEngine
from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab import corpus
from tests.lab.agentlab.experiments import EXPERIMENTS
from tests.lab.agentlab.fuzz import Options, evaluate, fuzz, generate
from tests.lab.agentlab.minimize import minimize, units
from tests.lab.agentlab.recording import canonical, validate

# group switch inside an open batch ("C-open"), with the engine's fix switched off
# (``group_change_ignored``): credit left on the old endpoint
C_OPEN = "no_stale_engine_state+notch_conservation+notch_conservation_by_channel"


def test_a_seed_gives_the_same_valid_recording() -> None:
    first, second = generate(5), generate(5)
    assert canonical(first) == canonical(second)
    validate(first)
    assert canonical(generate(6)) != canonical(first)
    assert first["fuzz"] == {"seed": 5, "faults": False}


def test_faults_are_only_generated_when_asked() -> None:
    assert generate(3)["assumptions"]["faults"] == []
    faulty = [generate(s, Options(faults=True)) for s in range(10)]
    assert all(r["assumptions"]["faults"] for r in faulty)
    for rec in faulty:
        validate(rec)


@pytest.mark.slow
def test_a_fuzz_range_is_deterministic_and_never_a_lab_failure() -> None:
    first, second = fuzz(0, 12), fuzz(0, 12)
    assert first == second
    assert first["hardware_claim"] == "none"
    assert first["not_a_finding"] == {"refused": 0, "budget": 0, "unsettled": 0}


@pytest.mark.slow
def test_a_group_switch_inside_a_batch_is_no_finding() -> None:
    assert C_OPEN not in fuzz(0, 40)["findings"]


@pytest.mark.slow
def test_an_ignored_group_switch_is_found_without_faults(group_change_ignored) -> None:
    found = fuzz(0, 40)["findings"]
    assert C_OPEN in found
    for seed in found[C_OPEN]["seeds"][:2]:
        assert evaluate(generate(seed))["kind"] == "violated"


@pytest.mark.slow
def test_the_minimizer_keeps_the_violation_and_drops_the_rest(
    group_change_ignored,
) -> None:
    seed = fuzz(0, 40)["findings"][C_OPEN]["seeds"][0]
    big = generate(seed)
    small = minimize(big)
    result = evaluate(small)
    assert result and result["violated"] == C_OPEN.split("+")
    assert len(small["ops"]) < len(big["ops"]) // 2
    assert small["bindings"] == [] and len(small["devices"]) == 1
    assert minimize(small)["ops"] == small["ops"]  # a minimal recording stays put
    assert canonical(minimize(big)) == canonical(
        small
    )  # and the result is deterministic


def test_the_minimizer_refuses_a_recording_that_does_not_fail() -> None:
    clean = next(generate(s) for s in range(40) if evaluate(generate(s)) is None)
    with pytest.raises(ValueError):
        minimize(clean)


def test_a_known_experiment_minimizes_to_its_cause() -> None:
    recording = EXPERIMENTS["duplicate_initial_press"].build()
    small = minimize(recording, ["notch_conservation"])
    assert len(small["ops"]) <= len(recording["ops"])
    assert small["assumptions"]["faults"]  # the duplicate is what the defect needs
    assert evaluate(small)["violated"][0] == "notch_conservation"


def test_units_group_macros() -> None:
    rec = generate(12)
    groups = units(rec["ops"])
    assert sum(len(g) for g in groups) == len(rec["ops"])
    assert all(len({rec["ops"][i].get("group") for i in g}) == 1 for g in groups)


@pytest.mark.slow
def test_the_corpus_stores_and_replays_a_finding(
    tmp_path: Path, group_change_ignored
) -> None:
    seed = fuzz(0, 40)["findings"][C_OPEN]["seeds"][0]
    entry = corpus.add(generate(seed), tmp_path)
    assert entry["hardware_claim"] == "none" and not entry["needs_lab_fault"]
    assert (tmp_path / f"{entry['signature']}.json").exists()
    assert corpus.replay(tmp_path) == [
        {"signature": entry["signature"], "state": "same"}
    ]
    broken = json.loads((tmp_path / f"{entry['signature']}.json").read_text("utf-8"))
    broken["digest"] = "0" * 64
    (tmp_path / f"{entry['signature']}.json").write_text(json.dumps(broken), "utf-8")
    assert corpus.replay(tmp_path)[0]["state"] == "changed"


def test_every_stored_finding_still_replays_the_same() -> None:
    rows = corpus.replay()
    assert rows, "the corpus is empty"
    assert all(r["state"] == "same" for r in rows), rows


def _fuzz_cli(capsys, *args: str) -> tuple[int, dict]:
    code = cli.main(["fuzz", "--seeds", "112:2", *args])
    return code, json.loads(capsys.readouterr().out)


def test_a_run_equal_to_its_baseline_passes_unless_strict(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(corpus, "BASELINES", tmp_path)
    # no baseline for the campaign: nothing is known, whatever the corpus holds
    code, out = _fuzz_cli(capsys)
    assert code == 1
    assert out["findings"]["no_stale_engine_state"]["status"] == "new"
    assert out["baseline"]["file"] is None and list(out["baseline"]["new"]) == ["112"]
    assert _fuzz_cli(capsys, "--update-baseline")[0] == 0
    code, out = _fuzz_cli(capsys)
    assert code == 0 and out["findings"]["no_stale_engine_state"]["status"] == "known"
    assert _fuzz_cli(capsys, "--strict")[0] == 1


def test_a_new_defect_behind_a_known_violated_set_is_reported(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """The masking case: matching findings by violated set alone called this known.

    Seed 112 already violates no_stale_engine_state (a corpus finding). An injected,
    different defect (counts never cleared at a completion) violates the same set on
    seed 112 and on seed 113, which was clean.
    """
    monkeypatch.setattr(corpus, "BASELINES", tmp_path)
    assert _fuzz_cli(capsys, "--update-baseline")[0] == 0
    engine = GestureEngine._rotate

    def leaves_counts(self, wheel, decoded, role):
        action = engine(self, wheel, decoded, role)
        if decoded["event_type"] == engine_module._COMPLETE:
            self._counts[(wheel.node_id, decoded["endpoint_id"])] = 99
        return action

    monkeypatch.setattr(GestureEngine, "_rotate", leaves_counts)
    code, out = _fuzz_cli(capsys)
    assert code == 1
    assert out["findings"]["no_stale_engine_state"]["status"] == "new"
    diff = out["baseline"]
    assert list(diff["new"]) == ["113"] and list(diff["changed"]) == ["112"]
    changed = diff["changed"]["112"]
    assert changed["was"]["violated"] == changed["now"]["violated"]
    assert changed["now"]["details"]["no_stale_engine_state"]["counts"]


def test_every_option_and_seed_range_has_its_own_baseline(tmp_path: Path) -> None:
    def result(first: int = 0, **options) -> dict:
        opts = {**Options().__dict__, **options}
        return {"options": opts, "first_seed": first, "count": 5}

    paths = {
        corpus.baseline_path(r, tmp_path)
        for r in (
            result(),
            result(1),
            result(faults=True),
            result(version=2),
            result(version=2, effects=True),
            result(version=2, extras=False),
        )
    }
    assert len(paths) == 6


@pytest.mark.slow
def test_the_cli_fuzzes_minimizes_and_lists(
    tmp_path: Path, capsys, group_change_ignored
) -> None:
    assert cli.main(["fuzz", "--seeds", "0:6"]) in (0, 1)
    assert json.loads(capsys.readouterr().out)["count"] == 6
    rec = tmp_path / "r.json"
    rec.write_text(json.dumps(generate(12)), "utf-8")
    out = tmp_path / "m.json"
    assert cli.main(["minimize", str(rec), "--out", str(out)]) == 0
    assert len(json.loads(out.read_text("utf-8"))["ops"]) < 10
    assert cli.main(["corpus", "list"]) == 0
    assert cli.main(["minimize", str(tmp_path / "nope.json")]) == cli.EXIT["invalid"]
    capsys.readouterr()
