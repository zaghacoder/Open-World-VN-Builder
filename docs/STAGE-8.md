# Stage 8 — release engineering and product hardening

**Status:** implementation complete for an unsigned, per-user **Windows x64**
build. **Product version:** 0.1.0. **Engine target:** Ren'Py 8.5.3
(8.5.3.26051504). **Evidence date:** 2026-11-30.

This stage turns the Stage 7 feature slice and the Stage 8 readiness checkpoint
into a reproducible desktop release: a frozen Python sidecar, a bundled
framework, an NSIS installer, release checksums, compatibility and performance
gates, a security review, and a keyboard/accessibility pass. It does **not**
claim a signed build, a clean-VM certification, auto-update, or non-Windows
support. Those limits are recorded in section 10.

## 1. Exit criteria

| Gate | Result |
| --- | --- |
| Reproducible Python and Node dependency installs | Pass — locks checked in; `npm ci --dry-run` clean |
| Frozen core works without an external Python | Pass — packaged self-test and sanitized-environment run |
| Bundled Ren'Py framework is found by the installed app | Pass — installer smoke compiles a starter project |
| Installer, upgrade/reinstall, uninstall | Pass — silent install, reinstall, and uninstall exercised |
| Missing sidecar fails safely with an actionable error | Pass — expected nonzero self-test; sidecar restored |
| Single-instance behavior | Pass — second process exits 0; first stays alive |
| Release checksums and manifest | Pass — 2 files hashed; hashes re-verified |
| Project/save compatibility gates | Pass — `tests/test_compatibility.py` |
| Custom-code execution trust boundary | Pass — Studio confirmation + RPC `-32013` |
| Security review | Pass with documented unsigned-build and dev-tool residuals |
| Accessibility/keyboard review | Pass for scoped checks; full screen-reader audit not run |
| Performance budgets | Pass — 250 records, all budgets met |
| Clean VM | **Not run** |
| Authenticode signing | **Not configured** |
| Hosted CI execution | **Not run** — repository has no remote |

## 2. What shipped

### 2.1 Packaging pipeline

- `packaging/sidecar_entry.py` starts the existing JSON-RPC core as a
  PyInstaller entry point. No separate RPC implementation is forked.
- `apps/studio/scripts/build-sidecar.mjs` builds a one-folder
  `owvn-core.exe`, copies it to `apps/studio/resources/sidecar`, performs a
  frozen `app.info` handshake, and writes `build-info.json`.
- `apps/studio/electron-builder.yml` packages:
  - the renderer and Electron main process in `app.asar`;
  - `resources/sidecar` as `resources/sidecar`;
  - the repository `framework/` as `resources/framework`;
  - a per-user NSIS installer with Start-menu and desktop shortcuts.
- The frozen runtime sets `OWVN_ROOT` to Electron `resources`, so the sidecar
  resolves the bundled framework instead of a repository path. It also strips
  development Python/OWVN environment variables and sets
  `PYTHONNOUSERSITE=1` and `PYTHONDONTWRITEBYTECODE=1`.
- `npm run pack` builds the unpacked app; `npm run dist` builds the installer
  and release metadata. Both reuse `npm run build` and the sidecar build.
- `apps/studio/scripts/release-checksums.mjs` writes SHA-256 sums and a
  `release-manifest.json` containing product/version, Electron version,
  unsigned status, sidecar provenance, file sizes, and hashes.

Build-only tools are pinned in `requirements-build.lock`: PyInstaller 6.22.3,
its hooks, and the exact runtime lock.

### 2.2 Frozen sidecar facts

| Property | Value |
| --- | --- |
| Core version | 0.1.0 |
| Python | 3.12.10 |
| PyInstaller | 6.22.3 |
| Files | 73 |
| Bytes | 30,269,929 (28.9 MiB) |
| Executable SHA-256 | `b2e476451e0f98b403592879abed77f83eb6bb884ce8ae12f23fa0acd7859646` |
| Electron | 45.5.0 |
| Chrome | 156.0.8078.109 |

The sidecar is a console executable so stdio remains usable. The Electron main
process spawns it with `windowsHide: true`; no console window is intended.

### 2.3 Installer

> This section records the Stage 8 build. Stage 9.1 rebuilt the same artifact;
> the current size/SHA-256 are in `PROJECT_STATUS_REPORT.txt` and
> `apps/studio/release/SHA256SUMS.txt`.

- Target: NSIS, Windows x64, `perMachine: false`, changeable installation
  directory, elevation allowed only when the user selects a protected path.
- Artifact: `OpenWorldVNBuilder-Setup-0.1.0.exe`.
- Size: 133,670,362 bytes.
- SHA-256:
  `4c7b0218309522b3ce57ab70b341095cfa36cd5877336d51d40be745324cb2ed`.
- Installed footprint: 405,828,211 bytes (about 387 MiB) in the tested path.
- User data: `%APPDATA%\owvn-studio`; uninstall preserves it.
- Projects are ordinary folders chosen by the user and are never tied to the
  install directory.

`deleteAppDataOnUninstall` is false. The uninstaller removes the application
directory and shortcuts but leaves settings/logs. There is no auto-update and
no uninstall data-retention prompt.

### 2.4 Packaged diagnostics and smoke harness

`apps/studio/scripts/packaged-smoke.mjs` launches the real executable with no
development hooks. It supplies a temporary `userData` and self-test result path
through environment variables, deletes `ELECTRON_RUN_AS_NODE`, and enforces:

- window created and renderer mounted;
- frozen core handshake;
- project create, reopen, validate, compile, and audit;
- packaged=true, frozen mode, and a complete check list;
- `studio.log` contains the packaged boot and frozen-core records.

The self-test is an internal diagnostic, not a general capture hook. It is only
activated by `OWVN_SELF_TEST_RESULT` in the main process.

## 3. Verification matrix

| Check | Command / action | Evidence |
| --- | --- | --- |
| Python tests, external SDK | `pytest -o addopts= -q` with `RENPY_SDK` | 173 passed |
| Python lint | `ruff check packages tests scripts` | all checks passed |
| Environment doctor | `owvn doctor --sdk ...` | 8 passed, 0 warnings, 0 failed |
| Studio build/typecheck | `npm run build` | typecheck, Vite, Electron tsc passed |
| Studio smoke | `npm run smoke` | 40 checks passed |
| Performance budget | `benchmark.py --records 250 --check` | all budgets met |
| Packaged self-test | `npm run smoke:packaged` | passes against `win-unpacked` and installed app |
| Installer hash | `Get-FileHash` / manifest comparison | both files OK |
| Signature status | `Get-AuthenticodeSignature` | `NotSigned` (expected) |
| Install | silent NSIS install | exit 0; framework present |
| Reinstall | same installer, same directory | exit 0; smoke still passes |
| Missing sidecar | rename `owvn-core.exe` | self-test exits nonzero with path-specific reinstall message |
| Single instance | launch twice with one profile | first alive; second exits 0 |
| Sanitized environment | launch with only System32 on `PATH` | packaged self-test passes |
| Uninstall | `Uninstall OpenWorldVNBuilder.exe /S` | target removed; user-data marker preserved |
| Schema drift | `tests/test_schema.py` | 3 passed — checked-in schemas match models |
| Compatibility | `tests/test_compatibility.py` | 9 passed |
| RPC trust gate | `tests/test_rpc.py` | 13 passed |
| Frozen trust gate | direct RPC to installed `owvn-core.exe` | `-32013`, file list returned |

The installer checks were run on the current Windows 11 x64 host. They are not a
clean-VM result, and no hosted CI run exists for the final commit.

## 4. Installer evidence

### Install

```powershell
$installer = "apps\studio\release\OpenWorldVNBuilder-Setup-0.1.0.exe"
Start-Process $installer -ArgumentList "/S", "/D=C:\owvn-stage8-install" -Wait
```

- Exit code 0.
- `OpenWorldVNBuilder.exe`, `resources\sidecar\owvn-core.exe`, and
  `resources\framework\runtime\10_core.rpy` present.
- Packaged self-test passed create/reopen/validate/compile/audit with the frozen
  core and reported Electron 45.5.0 / Python 3.12.10.
- A direct RPC check against the installed sidecar created a project, added
  `custom/probe.py`, and confirmed lint returned `-32013` with
  `data.files == ["custom/probe.py"]`.

### Reinstall

The same artifact was run again against the same install directory. It exited 0
and the packaged self-test passed again. This exercises the NSIS
overwrite/reinstall path; it is not a version-to-version downgrade test.

### Missing sidecar

Renaming `resources\sidecar\owvn-core.exe` produced a controlled failure:

```text
Bundled OWVN core was not found at ...\resources\sidecar\owvn-core.exe.
Reinstall Open World VN Builder or rebuild the sidecar.
```

The self-test exited nonzero and the executable was restored immediately.

### Single instance

The first installed process stayed alive. The second process exited 0 without
creating a second window. This is the expected `requestSingleInstanceLock`
behavior; projects are not protected by a cross-process lease, so parallel
copies of the same project remain unsupported.

### Sanitized environment

A direct launch with `PATH` reduced to `System32` and `Windows`, and with
`PYTHONPATH`, `PYTHONHOME`, `OWVN_PYTHON`, and `RENPY_SDK` removed,
still passed the packaged self-test. This demonstrates that the packaged
authoring path does not depend on the developer Python or Ren'Py installation.
It is not equivalent to a clean Windows VM.

### Uninstall

Silent uninstall exited 0 and removed the install directory. A marker placed in
`%APPDATA%\owvn-studio` survived, confirming the configured data-preserving
uninstall behavior.

## 5. Security and trust review

### Electron runtime

- Upgraded from Electron 36.9.5 to **45.5.0** after the audit showed high-severity
  Electron advisories, including context-isolation and IPC issues, in the old
  runtime.
- `contextIsolation: true`, `sandbox: true`, and `nodeIntegration: false`.
- Preload exposes a narrow API; the renderer never receives `ipcRenderer` or
  Node globals.
- Navigation and new windows are denied. IPC checks the trusted WebContents and
  validates method names against the catalog.
- Production CSP is `default-src 'self'` with no Vite or loopback development
  origins. Development-only capture hooks are gated by `!app.isPackaged`.
- The packaged core is launched directly, not through a shell; its environment
  is rebuilt rather than inherited wholesale.

### Custom code

`.py` and `.rpy` files under `custom/` are executable. Compile and audit do
not execute them; lint, generated tests, and launch can. The Studio asks for
explicit confirmation and sends `acknowledgeCustomCode: true`. The core rejects
the three executing methods with code `-32013` and returns the file list/count
otherwise. The CLI likewise refuses lint, test, and launch until
`--trust-custom-code` is supplied. This is a speed bump plus an informed-consent boundary, not a
sandbox: once trusted, custom code runs with the sidecar's user privileges.

### Dependency audit

`npm audit --omit=dev` reports **0 production vulnerabilities**. The full
audit reports **6 moderate** issues in the build toolchain
(`electron-builder` / `app-builder-lib` / `@electron/universal` /
`minimatch`). They are used only to build the installer, are not part of the
shipped application, and the suggested fix is a major downgrade of
`electron-builder`. They remain an accepted build-time residual until an
upstream-compatible fix is available. Install scripts are allow-listed by
package version; the unused Squirrel-oriented `electron-winstaller` postinstall
is explicitly denied rather than executed.

### Signing and distribution

The build is **not Authenticode-signed**. Windows SmartScreen or Defender may
warn. SHA-256 sums and the manifest are published so users can verify the
artifact, but hashes do not establish publisher identity. Code signing,
timestamping, and an auto-update signature chain remain release-engineering
work for a later iteration. CI actions are referenced by major version tags,
not commit SHAs; that is another supply-chain hardening item.

## 6. Accessibility and keyboard review

Changes made in this stage:

- A visible-on-focus **Skip to workspace** link targets `#studio-main`.
- Global `:focus-visible` outlines; button/link mouse focus no longer removes
  the keyboard cue.
- The New Project dialog has `role="dialog"`, `aria-modal="true"`, a labelled
  title, Escape-to-close, a Tab/Shift+Tab focus loop, and focus restoration.
- Active navigation has `aria-current="page"`; decorative icons are hidden from
  assistive technology.
- Toasts use `role="status"` and `aria-live="polite"`.

The 40-check Studio smoke harness now asserts the skip link is focusable and
that the dialog closes on Escape. This is a scoped keyboard review, not a full
WCAG audit. No screen-reader session, automated axe pass, forced-colors review,
high-zoom review, or graph/timeline keyboard traversal has been performed. The
dense React Flow graph remains mouse-centric.

## 7. Compatibility and migration

> Historical note: Stage 9.1 advanced project format and record schema to 2.
> The runtime save schema remains 1. See `STAGE-9.1.md`.

- Project `formatVersion` is 1. A future format is rejected before mutation;
  the compatibility test verifies the project digest is unchanged and no backup
  is created.
- Record schema version is 1. Future record versions fail validation/migration
  with a structured issue instead of being silently interpreted.
- Forward migrations remain backup-first. Authored JSON and generated build
  output remain separately owned; generated files stop rebuilds if hand-edited.
- Runtime save state carries `OWVN_SAVE_SCHEMA = 1`. Missing/older state is
  backfilled; a newer schema is logged and its version field is left unchanged,
  so the runtime does not silently rewrite it as current.
- Stable IDs, localization IDs, and the existing save/load semantics are
  unchanged. Compatibility across incompatible content removals is still not
  promised.
- Ren'Py compatibility remains exactly 8.5.3; the SDK is external and is never
  copied into the packaged app.

## 8. Performance baseline

Command:

```powershell
.\\.venv\\Scripts\\python.exe scripts/benchmark.py --records 250 --check
```

Result (Windows 11 x64, warm local filesystem):

| Measurement | Result | Budget |
| --- | ---: | ---: |
| Seed 250 records | 5,128.0 ms | 15,000 ms |
| Load project | 2,316.7 ms | 10,000 ms |
| Validate | 0.3 ms | 2,000 ms |
| Compile | 672.6 ms | 10,000 ms |
| Generated files | 33 | > 0 required |

The benchmark exercises the headless core, not renderer frame rate, React Flow
layout, or Ren'Py runtime performance. The numbers are host-specific and are a
regression gate, not an SLA.

## 9. CI and release automation

- `.github/workflows/ci.yml`: hosted Windows lint, SDK-independent tests,
  benchmark budget, and Studio build; the full SDK suite remains a manual
  self-hosted job.
- `.github/workflows/release.yml`: tag `v*` or manual build of the unsigned
  Windows x64 installer, with Ruff, SDK-independent tests, the performance
  budget, checksum verification, and artifact upload before publishing. It
  installs `requirements-build.lock`, runs `npm ci`, and runs `npm run dist`.
- No remote is configured, so neither workflow has executed on GitHub. Local
  equivalents (tests, Ruff, build, smoke, dist, checksum verification) were run.
  Do not cite hosted CI as passed until the workflows run and the logs are
  attached.

## 10. Known limits and open gates

1. **Unsigned.** No Authenticode certificate, timestamp, or SmartScreen
   reputation. Users must verify hashes and accept the OS warning.
2. **No clean-VM certification.** Verification used the current host, including
   an installed copy and a sanitized environment. A clean Windows VM with a
   fresh user profile and no development tools is still required for release
   sign-off.
3. **Windows x64 only.** No macOS/Linux packaging, ARM64, or portable ZIP is
   built.
4. **No auto-update or downgrade tooling.** Uninstall/reinstall is the supported
   path. User data is preserved, but a downgrade may hit a newer save schema and
   will load conservatively rather than migrate backwards.
5. **Accessibility is scoped.** No screen-reader/axe/forced-colors/high-zoom
   certification; the graph editor is not fully keyboard-operable.
6. **Build-only audit residuals.** Six moderate npm advisories remain in the
   electron-builder toolchain; production dependencies are clean.
7. **No hosted CI run and no remote.** Workflow files are reviewed locally but
   unexecuted.
8. **No plugin host/content-pack import.** Unchanged from Stage 7.
9. **No full Ren'Py page coverage.** The compatibility target is a tested slice,
   not a claim over every SDK page.

## 11. Release procedure

1. Confirm the working tree is clean and the version/tag are intentional.
2. Run the full suite with the external SDK, Ruff, and `owvn doctor`.
3. Run `npm ci`, `npm run build`, `npm run smoke`, and
   `scripts/benchmark.py --records 250 --check`.
4. Run `npm run dist`. Keep `SHA256SUMS.txt`, `release-manifest.json`, the
   installer, and its blockmap together.
5. Recompute hashes and compare them to the manifest.
6. Install silently into a fresh directory; run `npm run smoke:packaged` with
   `OWVN_EXE` pointing at the installed executable.
7. Reinstall over the same directory; repeat the packaged smoke.
8. Test the missing-sidecar failure, single-instance behavior, and uninstall
   with user-data preservation.
9. Record hashes, sizes, OS/build host, and any deviations here. Do not mark a
   clean-VM gate complete without an actual VM run.
10. For a signed release, configure Authenticode in the release workflow and
    repeat steps 4–8 against the signed artifact.

## 12. Evidence artifacts

Release output is intentionally excluded from Git:

- `apps/studio/release/OpenWorldVNBuilder-Setup-0.1.0.exe`
- `apps/studio/release/OpenWorldVNBuilder-Setup-0.1.0.exe.blockmap`
- `apps/studio/release/SHA256SUMS.txt`
- `apps/studio/release/release-manifest.json`

The frozen sidecar under `apps/studio/resources/sidecar` is also excluded and
is rebuilt by `npm run build:sidecar`. Source-of-truth files are the packaging
scripts, `electron-builder.yml`, `requirements-build.lock`, and the framework
under `framework/`.

Related records:

- `docs/STAGE-8-READINESS.md` — pre-stage hardening checkpoint and original
  gates.
- `docs/SUPPORTED-FEATURES.md` — current support boundary.
- `docs/MANUAL.md` — install, authoring, build, and troubleshooting.
- `docs/ARCHITECTURE.md` — boundaries and implementation notes.
