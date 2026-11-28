"""AL-02a: fuzzer, minimizer, corpus and the extended invariants."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.lab.agentlab import __main__ as cli
from tests.lab.agentlab import corpus
from tests.lab.agentlab.experiments import EXPERIMENTS
from tests.lab.agentlab.fuzz import Options, evaluate, fuzz, generate
from tests.lab.agentlab.minimize import minimize, units
from tests.lab.agentlab.recording import canonical, validate

# group switch inside an open batch ("C-open"): credit left on the old endpoint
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
def test_the_known_group_switch_defect_is_found_without_faults() -> None:
    found = fuzz(0, 40)["findings"]
    assert C_OPEN in found
    for seed in found[C_OPEN]["seeds"][:2]:
        assert evaluate(generate(seed))["kind"] == "violated"


@pytest.mark.slow
def test_the_minimizer_keeps_the_violation_and_drops_the_rest() -> None:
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
def test_the_corpus_stores_and_replays_a_finding(tmp_path: Path) -> None:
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


def test_a_finding_the_corpus_knows_does_not_fail_the_cli_unless_strict(
    tmp_path: Path, capsys
) -> None:
    # v1 seed 18 violates no_stale_engine_state, a stored corpus finding
    assert cli.main(["fuzz", "--seeds", "18:1"]) == 0
    found = json.loads(capsys.readouterr().out)["findings"]
    assert found["no_stale_engine_state"]["status"] == "known"
    assert cli.main(["fuzz", "--seeds", "18:1", "--strict"]) == 1
    capsys.readouterr()
    marked = corpus.mark_known({"x": {}, "no_stale_engine_state": {}}, tmp_path)
    assert {k: v["status"] for k, v in marked.items()} == {
        "x": "new",
        "no_stale_engine_state": "new",  # an empty corpus knows nothing
    }


@pytest.mark.slow
def test_the_cli_fuzzes_minimizes_and_lists(tmp_path: Path, capsys) -> None:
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
