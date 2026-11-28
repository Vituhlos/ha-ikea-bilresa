# Agent Lab: entry point for agents

The offline Agent Lab (`tests/lab/`) runs virtual BILRESA E2490/E2489 devices
through the real integration code with simulated time and no network, Home
Assistant or device. Every result is a simulation (`hardware_claim: none`).

The method is maintained as a project skill. Agents that load skills use
`bilresa-agent-lab`; every other agent reads the same files directly:

1. [`.claude/skills/bilresa-agent-lab/SKILL.md`](../.claude/skills/bilresa-agent-lab/SKILL.md):
   when to use the lab, which tool answers which question (virtual lab, ARM
   emulation, or a physical experiment by the owner), the method and the rules.
2. [`references/workflows.md`](../.claude/skills/bilresa-agent-lab/references/workflows.md):
   the method for experiments, recordings, fuzz/minimize/corpus, sweeps, version
   diffs, ARM comparison and reading reports.
3. [`references/evidence.md`](../.claude/skills/bilresa-agent-lab/references/evidence.md):
   evidence classes and how to word a lab result.
4. [`references/safety.md`](../.claude/skills/bilresa-agent-lab/references/safety.md),
   [`references/limits.md`](../.claude/skills/bilresa-agent-lab/references/limits.md)
   and [`references/oracles.md`](../.claude/skills/bilresa-agent-lab/references/oracles.md).

The reference for every command, option, schema and exit code (including
`tools/lab_diff.py`) is `tests/lab/agentlab/README.md` (and `ARM.md` next to it);
the firmware models are described in `tests/lab/firmware/README.md`. The
environment is set up as in `docs/DEVELOPMENT.md`.
