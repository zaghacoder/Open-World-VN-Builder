# Stage 8 readiness

**Status:** historical pre-Stage-8 checkpoint. Stage 8 release engineering is
recorded in `docs/STAGE-8.md`; this file preserves the readiness findings and
the gates that existed before packaging. Ren'Py target: **8.5.3**. Verified
platform: **Windows x64**.

This record covers the work done after Stage 7 and before Stage 8 formally
started. It is a checkpoint, not a release claim. At the time of writing the
product had no installer, signing, frozen Python sidecar, or automated
clean-machine run. Several of those gates are now closed; see `STAGE-8.md` for
the current evidence and the genuinely open limits.

## Why this checkpoint exists

Stage 7 was feature-complete but the repository had no Git history, no CI, no
protection against losing unsaved Studio edits, and a development shell that
still trusted test hooks in a packaged build. Those are release risks, not
features, so they were closed before adding Stage 8 scope.

## What changed

### 1. Repository baseline and iteration history

- Git repository initialized on `main`; baseline commit `713564f`
  (`chore: establish Stage 7 baseline`) and tag `stage-7-baseline`.
- Readiness work was committed separately on `stage-8-readiness` (unsaved guard
  `2860725`, Electron hardening `578f24e`), then merged into `main` and tagged
  `stage-8-readiness`.
- `.gitignore` excludes `.venv/`, `node_modules/`, Vite/Electron output, Python
  caches, `.owvn/`, `.ruff_cache/`, coverage, and release/artifact folders.
- No generated build output, editor state, sample backups, or SDK files are
  tracked.
- No Git remote is configured yet; CI has not run on a hosted runner.

### 2. Unsaved-change protection

A shared registry in `apps/studio/src/unsaved.ts` installs one `beforeunload`
handler and exposes a dirty flag per editor. It now guards:

- project open, new project, refresh, and every view/sidebar navigation;
- entity selection and new-record creation;
- presentation theme replacement, including unrelated snapshot refreshes;
- Advanced custom-file changes (its local file-change prompt remains).

New records count as dirty until saved. Internal post-save view changes do not
prompt. The smoke harness edits a dialogue line ID, attempts to navigate while
`window.confirm` returns false, verifies the inspector remains, and verifies
exactly one prompt.

### 3. Electron and IPC hardening

- `devMode = !app.isPackaged` gates `OWVN_CAPTURE_SCRIPT`,
  `OWVN_CAPTURE_RESULT`, `OWVN_CAPTURE_EXIT`, `OWVN_SCREENSHOT`,
  `OWVN_OPEN_PROJECT`, `OWVN_PYTHON`, `OWVN_REPO_ROOT`, and
  `VITE_DEV_SERVER_URL`. Packaged builds ignore them.
- The renderer runs with `sandbox: true`, `contextIsolation: true`, and
  `nodeIntegration: false`. New windows and renderer navigation/redirects are
  denied.
- Every IPC handler verifies the sender is the main frame of the Studio window.
  Core calls also reject method names outside
  `^[a-z][a-z0-9_.]{0,63}$`.
- Reveal only accepts an existing path.
- The CSP is mode-aware: Vite development permits `localhost:5173` HTTP/WS;
  the built `dist/index.html` permits `connect-src 'self'` only.

### 4. CI and lint

- `.github/workflows/ci.yml` runs on Windows for push, pull request, and manual
  dispatch. The `unit` job installs the exact lock, runs Ruff, runs
  `pytest -m "not integration"`, installs Studio dependencies, and builds.
- The `integration` job is intentionally manual (`workflow_dispatch`) and runs
  on a self-hosted runner labelled `self-hosted`, `windows`, `x64`,
  `renpy-sdk`. It requires the repository variable `RENPY_SDK` to point at an
  external SDK and then bootstraps, runs the full suite, builds, and smokes.
- The SDK is never downloaded by the product or committed. Until a runner and
  `RENPY_SDK` variable exist, the integration job is configured but unproven.
- Ruff `0.11.13` is pinned in `requirements.lock`; existing unused imports and
  one dead assignment were removed. `ruff check packages tests scripts` passes.

### 5. Release fixture and performance harness

- `tests/test_release_gate.py` asserts `examples/harbor` stays source-only
  (34 files, no `build/`, no `.owvn/`), opens a copy, checks format version 1,
  14 registered assets, and no validation errors. Stage 9.1 updated the sample
  and this assertion to format version 2.
- `scripts/benchmark.py` measures seeding, reload, validation, and compilation
  for synthetic character records. It is a regression tool, not a UI
  benchmark and not yet a pass/fail gate. A local 250-record run measured
  3,506 ms seed, 2,348 ms reload, 0.1 ms validation, and 472 ms compile; these
  are one-host observations, not release budgets.

## Verification

| Check | Result |
| --- | --- |
| Python tests with external SDK | 163 passed (4 are SDK integration tests) |
| Python tests without SDK | 159 passed, 4 deselected |
| Ruff | pass |
| Studio typecheck/build | pass; renderer 311.25 kB (92.02 kB gzip), Flow 203.43 kB (66.47 kB gzip), CSS 44.27 kB (8.80 kB gzip) |
| Electron smoke | 38 checks |
| Ren'Py lint | pass; 8 dialogue blocks, 51 words, 265 characters |
| Generated suites | all six pass: foundation, progression, story, world, presentation, UI |
| Doctor | 10 pass, 0 warn, 0 fail |
| Sample | source-only, 34 files, content version 31, 14 assets |

These are local workspace results. The GitHub workflow itself has not run.

## CI setup

1. Push the repository to its remote.
2. Confirm the `unit` job is green on a Windows hosted runner.
3. Provision a Windows self-hosted runner with Python 3.12, Node 22, and an
   external Ren'Py 8.5.3 SDK.
4. Add repository variable `RENPY_SDK` with that SDK path.
5. Run **CI -> Run workflow** and confirm the integration job and six-suite
   run are green.

The integration job is manual so a missing self-hosted runner cannot leave
every pull request permanently queued. Make it automatic only after the runner
is a supported piece of infrastructure.

## Stage 8 exit gates

### 8A - Release engineering

- Freeze the Python sidecar into a one-folder artifact and make the Studio
  launch it without a repository checkout or system Python.
- Add an installer, version metadata, uninstall/upgrade behavior, and
  checksums.
- Sign the executable and installer, or document the unsigned-build warning
  explicitly.
- Verify install, first launch, project create/open, compile, and uninstall on
  a clean Windows VM.
- Confirm logs, crash recovery, and single-instance behavior in the packaged
  layout.

### 8B - Product hardening and QA

- Fix the supported platform matrix (Windows-only or additional platforms) and
  test it.
- Add save/migration fixtures for content-version changes and prove rollback
  compatibility.
- Turn benchmark measurements into documented budgets for sidecar start,
  project open, validation, compile, and large-project editing.
- Complete a security review of file access, custom Python execution, and
  project trust prompts.
- Run accessibility and keyboard review on the packaged app.
- Close the remaining documentation and support-boundary gaps.

### Exit criteria

- Hosted unit/build CI green.
- Self-hosted full-SDK CI green.
- Clean-VM install and smoke evidence attached to the Stage 8 record.
- No open release-blocking security, data-loss, or migration issue.

## Iteration policy

- One logical change per commit; keep tests and docs in the same iteration.
- Update this record and `PROJECT_STATUS_REPORT.txt` when counts or guarantees
  change.
- Tag stage boundaries. Do not tag a release until 8A and 8B exit criteria are
  met.
- Never commit `.venv/`, `node_modules/`, build output, backups, the external
  SDK, or changes to the YOLO reference project.

## Explicit non-claims

- No standalone installer, code signing, auto-update, or frozen sidecar.
- No macOS/Linux verification.
- No remote CI result yet.
- No plugin host and no content-pack import/export.
- No claim of full Ren'Py coverage or general save compatibility.
