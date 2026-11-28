# Safety rules

## The lab stays offline and fail-closed

- A `LabSession` installs its own network guard and patch-drift check, inside or
  outside pytest. Never disable, bypass or widen them, and never add a code path
  that opens a socket, a real event loop timer, a thread or a subprocess inside
  `tests/lab/` (`tests/lab/test_audit.py` enforces part of this statically). Tools
  that spawn processes live under `tools/`.
- The integration gets a `hass` double with four attributes; anything else it
  touches is refused and recorded. A run that triggers a refusal must acknowledge
  it (`acknowledge_safety()`) only when the refusal was the point of the run.
- Never point the lab, a test or a tool at a real Home Assistant, Matter Server,
  device, cloud or network address. No credentials, tokens or household data
  (names, entity ids, addresses) in recordings, reports or documents; use
  placeholders such as `light.example`.

## Decisions stay with the owner

- A lab finding is a suspected defect or a lead. It goes into `PROJECT_STATUS.md`
  and, where useful, a strict expected failure in `tests/lab/known_issues.py` that
  names its evidence class; it is never presented as a confirmed defect.
- Changes under `custom_components/` need the owner's decision, also when the lab
  shows a "clear" improvement; a candidate fix lives on its own branch and says
  CANDIDATE and its evidence class in the code and the changelog.
- No push, pull request, merge, tag, release or GitHub comment without the owner's
  explicit request (`AGENTS.md`).
- Never claim hardware validation; never edit `docs/HARDWARE_TEST.md` results
  that the owner did not observe.

## ARM emulation runs

- Only through the external lab's orchestrator (`arm_compare.py` under
  `BILRESA_ARM_LAB`), which runs the original firmware images in an emulator inside
  a sandbox: no network, read-only access to the harness, images and scenarios,
  write access to one fresh empty folder per run, one run at a time.
- Do not run the harness or the images outside that sandbox, do not loosen the
  sandbox, and do not copy firmware images, instruction traces, RAM dumps or
  harness logs into the repository. Fixtures hold results copied from the harness
  logs by the extract scripts (requests, packets, indicator calls, hashes). One
  exception, `e2490_f5_decoder.json`, holds the model's decoder state read from
  the emulation's RAM write records; do not add more internal state without the
  owner's decision.
- If the external lab is not available, say that the comparison was not run.

## Hygiene

- Temporary checkouts, recordings and reports go to a temporary or scratch
  directory, not into the repository, unless they are a reviewed corpus entry.
- Do not commit a seeded regression or an experimental change to production code
  made only to test the tooling.
