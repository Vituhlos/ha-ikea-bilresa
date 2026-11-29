# Agent Lab: coverage and mutation testing

Two optional developer tools measure how much of the integration the Agent Lab
(`tests/lab/agentlab/`) exercises and how much of that its oracles check. They are
not part of CI or `tools/check.py`. Both are simulations (`hardware_claim: none`)
and neither changes `custom_components/`. Each tool's docstring is its full
reference.

## Coverage: `tools/lab_coverage.py`

Needs `coverage` (coverage.py). `requirements-test.txt` already brings it through
`pytest-cov`; in another environment run `pip install coverage`.

```text
python tools/lab_coverage.py --v1 0:200 --v2 0:300 --corpus --experiments --probe-faults 0:50 --out coverage.json
python tools/lab_coverage.py --v1 0:200 --v2 0:300 --corpus --experiments --baseline coverage.json
```

One process under branch coverage of `custom_components/ikea_bilresa`: fuzz v1 and
v2 seed ranges, the corpus replay and the experiment pack. It prints a per-file
table, the functions with gaps and the largest uncovered regions with a hint each
(only `fault probe (observed)`, from `--probe-faults`, is measured, and it says the
probe ran the region, not that a fault caused it: the probe's seeds and generator
versions are not the campaign's; the other hints are
read from the source). Regions outside the lab by design are not ranked.
`--baseline` lists the lines and branches gained or lost against an earlier `--out`.

## Mutation: `tools/lab_mutate.py`

```text
python tools/lab_mutate.py --sample 120 --seed 0 --jobs 6 --also-unit-tests --out mutants.json
python tools/lab_mutate.py --list --modules engine.py
```

Mutants (comparison flips, operator swaps, off-by-one constants, negated
conditions, changed returns, removed calls) of `engine.py`, `binding.py` and
`coordinator.py` are written one at a time into temporary copies; the checkout is
never written. Each meets a fixed check set (corpus, fuzz seeds with and without
faults and effects, metamorphic relations, the experiments) and, with
`--also-unit-tests`, `tests/test_<module>.py`. Status: `killed` (a trace or
expectation changed, or a crash), `timeout` (counted as killed), `not_reached`,
`survived`, `equivalent-suspect` and `invalid` (not scored).

## Headline numbers (measured 2026-11-28)

Coverage, v1 `0:200` + v2 `0:300` + corpus + experiments: 75.8 % of statements
and branches reached, 80.5 % in lab scope (engine 85.2 %, binding 84.6 %,
coordinator 68.1 %).

Mutation, `--sample 120 --seed 0 --jobs 6 --also-unit-tests` (1436 s): lab score
0.492 overall (0.634 of the mutants whose line ran); engine 0.600, binding 0.400,
coordinator 0.475; unit tests alone 0.642. Of the 34 survivors, 18 die under the
unit tests. Never reached by design: the Matter source layers, the panel, the
config flow, per-wheel settings, node removal, scenes and sequences.
