# Stage 6.5 — hardening and future-proofing

**Status:** complete. **Engine target:** Ren'Py 8.5.3 (exact). **Scope:** preserve Stage 1–6 behavior while making the contract, environment, desktop process, and recovery path dependable enough for the Stage 7 ecosystem.

## 1. Why this stage exists

Stage 6 closed the Advanced Mode boundary. The next planned work adds plugins, imports, AI-assisted edits, and possibly remote providers. Those features amplify three existing weaknesses:

1. There was no versioned RPC contract, so a plugin or external client would have to depend on Python internals.
2. A fresh machine could resolve different Python or npm versions; there was no exact lock, bootstrap path, or environment check.
3. The desktop sidecar started after a fixed 120 ms delay, had no call timeouts, did not restart after a crash, and had no user-facing status. Bulk imports and long-running work would expose that.

Stage 6.5 fixes those foundations before expanding the product surface. It does not add a plugin host, AI, cloud providers, or installers.

## 2. Delivered

### 2.1 Versioned RPC contract

- `owvn_core/protocol.py` is the single source of truth for protocol version, schema versions, capabilities, and all 30 public RPC methods with parameter/result summaries.
- `rpc.catalog` returns the full catalog; `app.info` also returns `protocolVersion`, `schemaVersions`, and `capabilities`.
- `docs/RPC.md` documents transport, handshake, versioning, method groups, errors, and the extension boundary.
- ADR `docs/adr/0001-extension-contract.md` makes the RPC surface, authored JSON, and exported schemas public while keeping Python internals private. Plugins may write `custom/` or call authoring RPC; there is no in-process untrusted plugin host.

### 2.2 Reproducible environment

- `requirements.lock` pins every installed Python package, including transitive dependencies.
- `pyproject.toml` pins the build backend and runtime/test dependencies.
- `scripts/bootstrap.ps1` creates `.venv` with Python 3.12, installs the lock and the editable package without dependency resolution, optionally runs `npm ci`, then runs the doctor. `-CheckOnly`, `-SkipStudio`, and `-Python` are supported.
- `owvn doctor` checks Python, Pydantic, Node, npm, the repository root, exact locked versions, the npm lockfile, the Ren'Py SDK, and optionally a project open plus audit. Failures exit 1; optional missing items warn.
- `owvn audit` reports validation issues, orphaned assets, unregistered files under `assets/`, case-mismatched asset references, and backup storage.

### 2.3 Asset-reference correctness

- Validation now emits `asset.case_mismatch` as an error when a reference differs from the registered path only by case. This catches a Windows-only lookup that would fail on Linux.
- The Harbor sample theme now uses `fonts/dejavusans.ttf`, matching the registered path exactly. Its compiled content hash therefore changed from Stage 6.

### 2.4 Sidecar resilience

- Startup performs an `app.info` readiness handshake (20 s) instead of sleeping for 120 ms. The generous budget covers cold Windows process startup; a timed-out handshake still fails and is retried.
- Calls use method-specific timeouts: 10 minutes for `project.test`, 5 minutes for lint, 3 minutes for compile/launch, 60 seconds otherwise.
- A timed-out request is removed from the pending map; a late response is ignored.
- Unexpected exit rejects all pending calls and triggers a bounded exponential restart (250 ms doubling to 4 s, at most five attempts). A 30-second stable window resets the attempt counter, so a rapid crash loop is capped rather than retried forever. The next user action can also start a new core.
- Core status (`starting`, `ready`, `stopped`, `error`, detail, attempt) is pushed to the renderer. A banner reports disconnection/error and the sidebar/status bar show the current state.
- The desktop app takes a single-instance lock and focuses the existing window. Capture/smoke runs are exempt so the harness can run beside a normal Studio.
- Main-process and sidecar stderr go to a rotating `studio.log` under Electron `userData` (2 MB limit, one `.1` archive).
- Shutdown is explicit: pending calls reject, the child is killed, and no restart is scheduled.

### 2.5 Recovery and audit UI

- `backup.preview` (RPC and `owvn backup preview`) compares a backup with the current project without writing and reports `create`, `update`, or `unchanged` per file.
- The backup panel shows a read-only preview, counts, and per-file actions before restore.
- Build & test adds **Audit project**, with error/warning counts, asset coverage, and issue details.

### 2.6 Failure-path coverage

The Electron smoke harness grew from 26 to 34 checks. New checks cover core readiness, project audit, backup preview, the protocol catalog, and four rejected operations: an advanced read outside the allowed roots, an advanced write to authored `content/`, an unknown backup preview, and opening a missing project.

## 3. Verification

Commands run from the repository root on Windows with the external SDK at `D:/Descargas/Descargas/renpy-8.5.3-sdk`:

```powershell
$env:RENPY_SDK = 'D:/Descargas/Descargas/renpy-8.5.3-sdk'
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
.\.venv\Scripts\python.exe -m owvn_core doctor --project examples/harbor --json
.\.venv\Scripts\python.exe -m owvn_core validate examples/harbor
.\.venv\Scripts\python.exe -m owvn_core compile examples/harbor
.\.venv\Scripts\python.exe -m owvn_core lint examples/harbor
.\.venv\Scripts\python.exe -m owvn_core test examples/harbor
cd apps/studio
npm run build
npm run smoke
```

### Results

| Check | Result |
| --- | --- |
| Python test suite | **145 passed** in 72.68 s |
| `owvn doctor` | **10 pass, 0 warn, 0 fail** |
| Sample validate | 14 assets, all records valid |
| Sample compile | **47 files**, content hash `c68fff55f35263a2f13e6d7cf09992949212691e614e158544797ebb0983ad27` |
| Sample lint | **PASS** on Ren'Py 8.5.3.26051504 |
| Sample generated tests | **PASS** for all six suites |
| Studio production build | 67 modules; renderer 301.07 kB (89.05 gzip), flow 203.43 kB (66.47 gzip), CSS 41.08 kB (8.22 gzip) |
| Electron smoke | **34 checks passed** |

The smoke run printed the expected rejected-IPC errors to the Electron console; each was asserted as a rejection by the harness and did not fail the run.

## 4. Behavior preserved

- All Stage 1–6 tests and the complete sample flow still pass.
- The generated Ren'Py runtime, screens, test suites, schemas, and authored formats are unchanged.
- Advanced editing remains limited to `custom/` with the same suffix allowlist and 512 KB cap.
- Backup restore keeps its recovery snapshot and full rollback behavior; preview is read-only and does not alter selection or restore semantics.
- The Studio still uses line-delimited JSON-RPC over stdio, with no localhost listener.

## 5. Residual limits and Stage 7 recommendations

- No plugin host yet. The contract is stable enough to build one, but plugin isolation, permissions, and signing are Stage 7 design work.
- The single-instance guard is per desktop session, not a cross-process project lease. Two independent checkouts (or a CLI plus Studio) still rely on the per-project lock and backup-first writes.
- A restart can recover from a sidecar crash, but an in-flight mutation may have completed or failed before the exit. The project lock, atomic writes, backup-first writes, and validation-on-load make this recoverable; there is no operation journal.
- Clean-machine verification is a documented procedure plus the doctor, not a CI matrix. Installer packaging, signing, macOS/Linux release checks, and a compatibility matrix remain Stage 8.
- The sample has 14 assets and modest record counts. A large-project fixture is still needed before making scale claims.
- Windows-only verification remains; the case-mismatch error is the first concrete portability guard.

## 6. Exit criteria

Stage 6.5 is complete when the protocol catalog and ADR exist, the lock/bootstrap/doctor path is runnable, the sidecar has readiness/timeout/restart/status/logging, restore preview and audit are available, failure paths are exercised by the smoke harness, and the full Python/Studio/sample verification passes. All criteria were met on the evidence above.
