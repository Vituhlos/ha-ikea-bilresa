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

## Temporal-light continuity checks

`tests/lab/test_temporal_light.py` checks continuity at interruption and
separates stale report delivery from physical motion. Two directed mutations
change an interrupted fade to an instant jump or restart it from the reported
level. The continuity condition detects both. These target-model mutations
are independent of the sampled production-code mutation score above.

## Stage 6 behavioral mutation reference

`python tools/lab_mutate.py --sample 16 --seed 0 --reference behavioral/1
--jobs 3 --out mutation-behavioral.json` retains the 54 fast checks and the
original AST sample. It adds fixed, named existing unit scenarios for initial
command authority, fractional limits, overlapping direction boundaries,
ramp timers, failed cover stops, fallback telemetry, settings, and missing
release/position handling. Each unit module first runs on its clean slot.
Fast results and focused results remain separately queryable in the report.

In Stage 6 the unchanged fast score was 7/16. The focused set killed 10/16.
Eight focused kills were missed by the fast set and five fast kills were
missed by the focused set. The union is 15/16. The sole survivor was the
coordinator removal of the connectivity repair after the grace window.
An isolated Linux run of `test_reload_does_not_raise_disconnect_repair`
passed on the same baseline and failed when the exact mutant was mounted.
That test is outside `behavioral/1`, so the scored set stays at 15/16.
The Stage 5 wider sample of 15/24 used a separate sampling seed.

## Stage 7 behavioral references

```sh
python tools/lab_mutate.py --sample 16 --seed 0 --reference behavioral/2 --jobs 3 --out mutation-16.json
python tools/lab_mutate.py --sample 24 --seed 5 --reference behavioral/2 --jobs 3 --out mutation-24.json
```

The seeded 16-mutant sample remains at 7/16 with the 54 fast checks.
Adding the clean-slot reload test to the focused reference raised its
score from 10/16 to 11/16 and the union from 15/16 to 16/16. Removing
the delayed connectivity repair is reachable and changes the observable
repair registry during a reload. The same test distinguished it on the
pinned Linux setup in Stage 6. The widened seed-5 sample produced 15/24
fast, 9/24 focused and 16/24 union. Six reached mutants and two
unreached mutants survived the union. Those counts do not establish
equivalence. In-scope fast coverage remains 65.6% over 2,721 statements
and 912 branches. The Thread result measures two HA delivery paths,
two models, packet traversal, recovery, and actions separately from
these Python coverage figures.

### Recheck on macOS, 2026-12-29

The scores above belong to the 2026-12-09 working snapshot on `2d79009`. A copy
of that snapshot reproduced them on macOS: 7/16 fast, 11/16 focused, 16/16
union; 15/24 fast, 9/24 focused, 16/24 union. A seed samples the mutation sites
of the current source, so the same commands pick partly different mutants after
a product change. On `2adbccd` plus the uncommitted lab:

| Sample | Fast | Focused | Union |
| --- | --- | --- | --- |
| 16, seed 0 | 7/16 | 9/16 | 14/16 |
| 24, seed 5 | 14/24 | 8/24 | 15/24 |

Compare scores only between runs whose mutant lists match. The two union
survivors of the 16-mutant sample are the fourth rounding digit of the volume
ceiling and the exact boundary of the owed cover stop. Neither was established
as equivalent.

`--reference` stops with exit code 2 when the checkout lacks a listed test, and
fails when a focused baseline is not green. Before this change it recorded the
error and scored the mutants without those tests.
