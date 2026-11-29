# Development workflow

This workflow keeps changes reproducible across the owner, Claude Code, Codex,
and GitHub Actions. `PROJECT_STATUS.md` is the live source of truth.

## 1. Orient before editing

Read `AGENTS.md`, `PROJECT_STATUS.md` (every section except `## Done`, see
`AGENTS.md`), and `docs/ROADMAP.md`. For device-facing
work also read `docs/DEVICE_REFERENCE.md`, `docs/MATTERJS_COMPATIBILITY.md`,
`docs/SCROLL_PERFORMANCE.md`, and `docs/HARDWARE_TEST.md`, then inspect:

```powershell
git status --short
git branch --show-current
git log --oneline --decorate -12
git diff --stat
```

Select one backlog item. If the tree is already dirty, finish, verify, or
explicitly preserve that work before starting another feature.

## 2. Work in small, reviewable units

- Separate Matter/protocol changes from Home Assistant UI changes.
- Preserve the passive listener unless Matter-client reuse is the selected task.
- Keep runtime behavior, tests, translations, documentation, and changelog in
  the same coherent change.
- Treat English and Czech user-facing content as a pair.
- Record assumptions about BILRESA firmware or event shapes in code comments and
  `PROJECT_STATUS.md`.

For normal future work, prefer a short-lived feature branch. The current dirty
`main` working tree predates this workflow and should first be resolved without
losing changes. Do not commit or push unless the owner requests it.

## 3. Verification gates

### Gate A: static checks

`python tools/check.py` runs all of Gate A (JSON, compileall, `node --check`,
`git diff --check`, format, lint, mypy, the frontend tests; not the optional
preview) and, unless `--fast`, the pytest run of Gate B, in parallel, and prints
one line each. That pytest run leaves out the tests marked `slow` (over about
5 s each: fuzz campaigns, minimizers, `lab_diff`, the lab's child-pytest safety
checks); `python tools/check.py --full` includes them and is required before a
pull request. CI always runs the full suite. `python tools/pr_watch.py <number>` waits for a pull request's
checks and review bots and prints the open review threads; it exits 0 only when
the checks passed, no thread is open and Codex and CodeRabbit have both
reviewed (Devin is no longer required; its comments still count). The commands below are what they run.

Run for every code change:

```powershell
python -m json.tool custom_components/ikea_bilresa/strings.json > $null
python -m json.tool custom_components/ikea_bilresa/translations/en.json > $null
python -m json.tool custom_components/ikea_bilresa/translations/cs.json > $null
python -m compileall -q custom_components tests
ruff format --check custom_components tests
ruff check custom_components tests
mypy custom_components/ikea_bilresa
node --check custom_components/ikea_bilresa/frontend/ikea_bilresa_panel.js
node --test tests/panel_frontend.test.mjs tests/iconset_frontend.test.mjs
# Optional: look at the panel without a Home Assistant instance.
# See the docstring of tools/panel_preview/build.py for what it cannot show.
python tools/panel_preview/build.py
git diff --check
```

### Gate B: automated tests

```powershell
python -m pytest -q
```

Run coverage through the repository CI command and keep integration-module
coverage above 95% before closing work package `0.5.3`. A missing local
dependency or incompatible interpreter is a recorded limitation, not a pass.

#### Running the suite on Windows

Home Assistant does not import on Windows as shipped: `homeassistant.runner`
needs the POSIX-only `fcntl` and `resource` modules, and the test helper blocks
the localhost socket pair a Windows event loop is built from. The suite does
run with three small files placed in the **ignored** virtualenv, never in the
repository:

```powershell
uv pip install --system-certs --python .venv\Scripts\python.exe -r requirements-test.txt
```

- `.venv/Lib/site-packages/fcntl.py`: `LOCK_EX = 2`, `LOCK_NB = 4`,
  `LOCK_UN = 8`, and no-op `flock(fd, operation)` and `fcntl(fd, cmd, arg=0)`;
- `.venv/Lib/site-packages/resource.py`: `RLIMIT_NOFILE = 7`, a
  `getrlimit()` returning `(4096, 4096)` and a no-op `setrlimit()`;
- `.venv/Lib/site-packages/bilresa_windows_local.py`: a pytest plugin whose
  only statement replaces `pytest_socket.disable_socket` with a no-op. The
  helper's localhost-only host restriction stays in force.

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -p bilresa_windows_local
```

Record such a run as **Unit (local, Windows stand-ins)**. It is evidence, not
the gate: Linux CI stays canonical, and nothing here may be copied into the
repository or into CI.

### Gate C: Home Assistant validation

GitHub Actions is the canonical Linux environment for:

- hassfest manifest/string validation;
- HACS structural validation (even while store publication is deferred);
- Ruff, mypy, and pytest.
- the dependency-free panel syntax and frontend lifecycle tests on Node 22.

CI success means only **CI**, not **Hardware**.

CI runs on pull requests to any base branch, not only `main`. A pull request
from a fork by a first-time contributor does not start CI until a maintainer
approves the workflow run (Actions tab, "Approve and run workflows"); until
then its checks are missing, not passing. The approval executes the
contributor's code on a GitHub runner, so read the diff first. `.coderabbit.yaml`
makes CodeRabbit review every base branch; a "Review skipped" status is not a
review. Where CI or a review did not run, run the gates locally, request the
review by comment (`@coderabbitai review`, `@codex review`) and say so in the
pull request.

### Gate D: BILRESA hardware

Any change to event decoding, bindings, timing, reconnect behavior, or supported
targets requires the relevant checks in `docs/HARDWARE_TEST.md`. Record exact
versions and observations. A feature is release-ready only after applicable
hardware checks pass.

## 4. Review the final diff

Before handoff:

```powershell
git status --short
git diff --stat
git diff --check
git diff
```

Confirm that no unrelated files, secrets, Home Assistant configuration, node
IDs, serials, or private URLs were added.

## 5. Commit and release policy

- One coherent behavior change per commit.
- Use imperative conventional subjects, for example:
  `feat: add scene cycling and hold-to-ramp`.
- Do not combine a hardware-unverified feature with a stable release tag.
- **Stable release tags** represent owner-tested snapshots. Record the hardware
  matrix and results in `PROJECT_STATUS.md` before tagging a stable release.
- **Pre-release tags** may deliberately be unverified test candidates when the
  purpose is to validate a change on real hardware after installation. Clearly
  label the GitHub release as a pre-release, state the missing hardware checks,
  and keep the matching checklist items open. An unverified pre-release is
  only a test candidate, not a release-ready feature or a stable release. Never
  describe it as stable or as hardware-validated until the checks actually pass.
- Default-HACS submission and any stable release remain deferred until
  functionality, automated coverage, and applicable physical BILRESA validation
  are done.

## 6. Required session handoff

Update `PROJECT_STATUS.md` before leaving the repository. Include exact commands
and results, distinguish CI from hardware, list dirty files, and name one best
next action. The next agent should be able to continue without reading chat
history.

When abandoning an approach, record why. Do not silently leave speculative code
in the working tree.
