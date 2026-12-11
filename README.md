# Open World Visual Novel Builder

**Status: Stage 18 complete: a scenario is now authored as steps rather than typed as JSON — one row per step with a field for everything that kind accepts, add, duplicate, delete and reorder, per-field change detail as you edit, and a JSON toggle over the same document. This builds on Stage 17, which made a playthrough readable, previewable, and savable in the Studio with backup-on-save and rename-aware baselines, on Stage 16, which put listing, validation, runs, saved baselines, and field-level comparison in the Studio, and on Stage 15, where a playthrough became a versioned scenario file that ran against the real SDK and produced a deterministic, comparable JSON trace, and on the Stage 14 gameplay localization and audio-atomic rollback, the Stage 13 native gameplay kernel, and the Stage 13.1 fourteen-day Harbor loop. The Stage 17 unsigned Windows x64 installer remains the current release baseline.** A desktop studio, a tested headless core, and a reusable Ren'Py 8.5.3 runtime. A small game can be authored, validated, compiled, linted, tested, played, and traced — with dialogue, scenes, endings, map travel, a calendar clock, schedules, encounters, economy, relationships, a theme system, layered sprites, audio, transitions, accessibility controls, an asset pipeline, structured diagnostics, validated backup recovery, a guarded editor for hand-written Ren'Py/Python, local-first AI dialogue drafting with explicit approval, project-wide previewed refactoring, and nested `all`/`any`/`not` conditions. Project format 2 and record schema 2 migrate v1 projects with backups. See `docs/STAGE-18.md` for the step editor, `docs/STAGE-17.md` for scenario editing, `docs/STAGE-16.md` for the Studio scenario panel, `docs/STAGE-15.md` for reproducible scenario traces, `docs/STAGE-14.md` for gameplay localization and audio-atomic rollback, `docs/STAGE-13.md` for the gameplay kernel, `docs/STAGE-13.1.md` for the native-loop and release evidence, `docs/STAGE-12.md` for the code workspace; `docs/adr/0002-recursive-logic-v2.md` covers recursive logic and `docs/STAGE-8.md` remains the packaging foundation.

## What works

- Desktop studio (Electron + React) for characters, locations, variables, branching dialogues, scenes, events, endings, schedules, encounters, actions, clues, quests, items, relationships, sprites, theme tokens, and presentation assets.
- Visual dialogue graph with a structured node inspector: conditional choices, line IDs, effects, and stable IDs.
- Branching scene timelines: typed outcomes, first-match resolution, forward merges, terminal steps, cycle/forward-target validation, unreachable-step warnings, and Studio outcome editing with reorder/delete.
- Scene timeline for sequencing dialogue, with per-step conditions, effects, and conditional outcomes.
- Recursive condition editor for choices, events, scene steps, endings, schedules, and encounters: `all`/`any`/`not` groups, nested add/remove, keyboard-accessible controls, readable summaries, and time/money leaf rules.
- World editing for connected map locations, travel minutes, a starting clock and money, NPC schedules, and once-only/cooldown encounters.
- Gameplay kernel for declarative actions with location/category grouping, time/money/variable/item costs, typed conditions and effects, once/per-day/cooldown policies, and clear locked reasons. Failed actions, sleep, and daily effects roll back authored prose state, clock, variables, inventory, clues, and music/ambience.
- Evidence clues with discovery timestamps and a generated Evidence journal, plus an optional day cycle with wake time, final-day limit, daily effects, and sleep effects.
- Presentation editing for 11 theme colour tokens, typography, motion, audio defaults, accessibility notes, menu background, and asset import/preview/remove; layered sprites are authored in the Sprites workspace.
- AI Writer for project-aware dialogue drafting through an OpenAI-compatible endpoint: connection test, model list, compact prompt, beat preview, warnings, raw JSON, and Apply/Discard. Drafts are staged server-side; Apply is the only write step.
- Assisted mode forms plus a Monaco-backed Advanced code workspace: generated build output and authored JSON stay read-only, while hand-written files under `custom/` can be created, edited, renamed, saved, deleted, and checked with Ren'Py. Multi-file tabs, folding, bracket matching, search/replace, and configurable appearance are included.
- Create, validate, and compile portable projects without the SDK.
- Generate a playable Ren'Py 8.5.3 game with runtime state, map travel, clock/calendar, NPC presence, encounters, quests, inventory, economy, relationships, conditions, effects, start events, scene sequencing, priority-resolved endings, an action hub, evidence journal, and an optional day cycle.
- Themed dialogue, choice, HUD, journal, inventory, bonds, map, actions, evidence, endings, accessibility, save/load, preferences, and main-menu screens.
- Fullscreen location and scene backgrounds, layered sprites with expression/prop groups, per-line sprite cues and sounds, music/ambience/audio effects, and scene/step transitions.
- Text scale, high-contrast palette, reduced-motion mode, and authored content notes.
- Asset import with content hashes, image dimensions, flattening, duplicate detection, reference checks, and build copying.
- Endings gallery, in-game history, and stable localization IDs with CSV/JSON export, preview, and import. Translated dialogue, choices, action names/descriptions/locked text/results, and clue names/descriptions are loaded by `lineId` from `owvn_content/translations.json`; incomplete catalogs fall back to the source language.
- 250-command draft undo/redo with field coalescing, debounced autosave, and crash recovery of an unsaved entity draft.
- Generated Ren'Py test suites for foundation, progression (save / load / rollback), story/endings, world state/travel, presentation, gameplay semantics, gameplay UI, UI screens, and an optional localization suite when translated content is present; real-SDK tests also cover gameplay-prose localization and audio rollback.
- Reproducible scenario traces: a versioned JSON playthrough drives native actions, travel, sleep, clock advances, assertions, and checkpoints through a generated suite, then writes a deterministic state trace. `owvn scenario list|validate|run|compare` validates without an SDK, executes against the real SDK, saves a baseline, and reports field-level expected/actual differences. A Scenarios panel in Build & test lists, validates, runs, saves, and compares them, and its editor works on steps — typed fields per kind, add, duplicate, delete, and reorder — validating as you type, naming the fields that changed, warning before a rename moves a baseline, and backing the previous file up on save; `owvn scenario preview|save` does the same headlessly. The checked-in Harbor loop is a 52-step scenario.
- Run lint and tests through the external SDK, or launch the game.
- Structured lint/test diagnostics with file and line, including Ren'Py's exit-zero lint quirk and process-tree termination on timeout.
- Project-wide search and refactor across project/theme text, all 15 content kinds, and localization, with case/whole-word/regex flags, grouped results, protected-field reporting, per-field diff preview, one batch backup, and a single undo step. Stable IDs, line IDs, references, and filenames are never rewritten.
- Offline Ren'Py/Python/JSON/Markdown diagnostics with severity, source, line/column, go-to-definition, find-references, generated-vs-authored relationships, and an integrated problems panel; real Ren'Py lint remains authoritative.
- Previewed multi-file code change sets with unified diffs, conflict detection, one batch backup, atomic apply and rollback, per-file or whole-set undo, and journals that survive a core restart. Only `custom/` is writable.
- Automatic authored-file, refactor-batch, and custom-source backups, newest-first listing, read-only restore previews, recovery snapshots, validated restore, and rollback on failure.
- Project audit for validation errors plus orphaned and unregistered assets, available in the CLI, RPC, and Build & test.
- JSON-RPC 2.0 sidecar over stdio; no localhost listener. A versioned protocol catalog advertises methods, schema versions, and capabilities.
- Sidecar readiness handshake, per-method timeouts, bounded restart with backoff, status reporting in the studio, rotating logs, and a single-instance guard.
- Exact Python dependency lock, one-command bootstrap, and an `owvn doctor` environment check.
- Export JSON Schemas for the authored model.
- Unsaved-change guards across project open, view navigation, refresh, entity selection, theme edits, and Advanced files; a shared registry also covers window unload.
- Electron hardening for packaged builds: development-only test hooks, renderer sandboxing, denied navigation/new windows, trusted-sender and method validation on IPC, and a production CSP without development origins.
- Frozen Python sidecar and framework bundled into a per-user NSIS installer; the packaged app needs no Python, Node, or Ren'Py SDK to create, validate, compile, and audit a project.
- Deterministic packaging gates: frozen `app.info` handshake, repaired packaged self-test, release checksums/manifest, and a hardened Electron 45 runtime.
- Compatibility gates for project format 2, record schema 2, and runtime save schema 2, including forward-version rejection before writes and newer saves logged without rewriting their schema version.
- Backup-first, idempotent v1→v2 condition migration; legacy flat lists become one `all` group, empty lists become always-active, and `extensions` data is preserved.
- Explicit custom-code trust: `.py` / `.rpy` files under `custom/` block lint, tests, and launch until the user confirms; the core enforces the same acknowledgement (`-32013`), and the CLI requires `--trust-custom-code`.
- Git tags through `stage-16-final` mark each verified stage, alongside Windows CI (hosted lint/unit/build, manual self-hosted full-SDK integration) and an unsigned release workflow.
- A permanent 50-check Electron smoke harness for navigation, core readiness, keyboard skip/dialog behavior, recursive condition editing/save, AI Writer navigation/failure paths, the Monaco workspace (save, diff, preview, apply, revert, create, rename, delete), code search, quick open, diagnostics/lint, line-ID save/reopen, the unsaved-change guard, audit, backup preview/restore, grouped search, refactor apply/undo, negative authorization paths, protocol catalog, and compile. A separate JavaScript harness proves 100 undo/redo steps and history limits; a two-process forced-kill recovery smoke is included for capable hosts.

## Requirements

- Python 3.12.
- Node.js 22.12+ and npm (development and packaging only; the installed app bundles its runtime).
- Ren'Py 8.5.3 SDK (external; set `RENPY_SDK` or pass `--sdk`). The SDK is never embedded or modified.
- Optional for AI drafting: an OpenAI-compatible local endpoint such as KoboldCpp, llama.cpp, LM Studio, or Ollama. No model is bundled or downloaded.

## Quick start

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
.\.venv\Scripts\owvn.exe doctor

.\.venv\Scripts\owvn.exe init examples\Demo --name "Demo"
.\.venv\Scripts\owvn.exe validate examples\Demo
.\.venv\Scripts\owvn.exe compile examples\Demo
.\.venv\Scripts\owvn.exe lint examples\Demo --sdk "D:\path\to\renpy-8.5.3-sdk"
.\.venv\Scripts\owvn.exe test examples\Demo --sdk "D:\path\to\renpy-8.5.3-sdk"
```

`compile` never needs the SDK. `lint`, `test`, and `launch` do; set `RENPY_SDK` to avoid repeating `--sdk`.

AI drafting is optional and separate:

```powershell
.\.venv\Scripts\owvn.exe ai status --base-url http://127.0.0.1:5001/v1
.\.venv\Scripts\owvn.exe ai draft examples\harbor --base-url http://127.0.0.1:5001/v1 --prompt "Mara finds a mismatched cargo manifest."
```

Review the JSON, then add `--apply` to write the validated dialogue. The Studio equivalent is **AI Writer**.

For a manual environment, install the exact runtime lock, then the package without resolving newer dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
```

`bootstrap.ps1 -CheckOnly` runs the same `doctor` checks without changing the environment.

## Install the Windows build

The release artifact is an unsigned, per-user NSIS installer for Windows 10/11 x64:

```powershell
.\OpenWorldVNBuilder-Setup-0.1.0.exe
```

Verify it against the adjacent `SHA256SUMS.txt` before running it. Windows SmartScreen may warn because the build is not Authenticode-signed. The installed app bundles Electron, Python, and the OWVN framework; Python, Node.js, and the Ren'Py SDK are not required to create, validate, compile, or audit a project. The external Ren'Py 8.5.3 SDK is still required for lint, generated tests, and launch. User data is kept under Electron `userData` and is preserved by uninstall. See `docs/STAGE-8.md` for install, upgrade, uninstall, and release-verification details.

## Studio

```powershell
cd apps\studio
npm ci
npm run dev
```

For a production renderer build:

```powershell
npm run build
npm start
```

The studio finds the repository virtual environment automatically. In development, set `OWVN_PYTHON` to use a different Python interpreter; packaged builds ignore that override. The Ren'Py SDK path is entered in **Build & test** and stored locally, not in the project.

The example at `examples\harbor` contains the complete reference world/presentation/gameplay sample: one character, two connected map locations, three variables, four dialogues, five actions, four evidence clues, a start event, a daily NPC schedule, a one-time encounter, a fetch quest with a completed outcome, a starting lantern, a relationship dimension, one scene timeline, one conditional ending, one layered sprite, a "Harbor Nocturne" theme, and 14 presentation assets (10 images, 3 audio, 1 font). Its native action loop spends energy and money, gates a repair on a discovered clue and an item, supports once-per-day and cooldown work, resets energy at midnight, and ends after Day 14. It opens at the scene and starts at the harbor on Monday at 08:00 with $12. `examples\branching` is the Stage 10 branch/merge sample: one scene with two forward merge points (`crossing`, `finale`), three ending records, conditional outcomes, and no unreachable steps.

## Layout

- `packages/core/src/owvn_core` — models, storage, validation, compiler, SDK bridge, RPC, CLI.
- `apps/studio` — Electron main/preload and React renderer.
- `framework/runtime` — Ren'Py runtime copied into builds.
- `packages/schema` — exported JSON Schemas.
- `examples/harbor` — the reference world/presentation sample (source only).
- `examples/branching` — branching sample with two merge points, three endings, and no unreachable scene steps.
- `experiments/game-of-life-parity` — the life-simulation parity experiment: original content that
  reproduces the reference game's gameplay systems with native kinds only. See its
  `PARITY.md` for the fidelity table, the checked-in scenario trace, and the mechanisms that are
  deliberately not reproduced (randomness, six dayparts, bag-click item use, statistics panel).
- `tests` — unit, release-fixture, and external-SDK integration tests.
- `scripts` — bootstrap, doctor helpers, and the coarse `benchmark.py` core benchmark.
- `packaging` — frozen-sidecar entry point, icon generator, and build-only requirements.
- `apps/studio/electron-builder.yml` — NSIS/unpacked packaging and bundled sidecar/framework resources.
- `.github/workflows/ci.yml` — hosted Windows lint/unit/build and a manual self-hosted Ren'Py integration job.
- `.github/workflows/release.yml` — tag/manual unsigned installer build and checksum gate.
- `requirements.lock` — exact Python runtime/test pins; `scripts/bootstrap.ps1` installs them. `requirements-build.lock` adds PyInstaller for packaging.
- `docs` — architecture, stage records, RPC contract, audit, release readiness, and compatibility checklist.

## Documents

- `docs/STAGE-14.md` — gameplay-prose localization and audio-atomic rollback contract, verification, and limits.
- `docs/STAGE-13.1.md` — native gameplay breadth, fourteen-day Harbor loop, harness robustness, verification, and limits.
- `docs/STAGE-13.md` — gameplay kernel contract, semantics, verification, and limits.
- `docs/STAGE-12.md` — Monaco code workspace, diagnostics/navigation, change-set contract, verification, and limits.
- `docs/STAGE-11.md` — project-wide search/refactor contract, verification, and limits.
- `docs/STAGE-10.md` — branching, undo/recovery, localization import, benchmark, verification, and limits.
- `docs/STAGE-9.1.md` — recursive logic scope, migration/format contract, verification, and limits.
- `docs/adr/0002-recursive-logic-v2.md` — the condition AST and schema-v2 decision.
- `docs/STAGE-8.md` — release engineering, security/accessibility review, compatibility/performance gates, installer evidence, and remaining limits.
- `docs/STAGE-8-READINESS.md` — historical pre-Stage-8 hardening record, CI setup, and the gates this stage closed.
- `docs/STAGE-7.md` — Stage 7 AI-assisted authoring scope, provider contract, verification, and limits.
- `docs/STAGE-6.5.md` — Stage 6.5 hardening scope, verification, and residual limits.
- `docs/STAGE-6.md` — Stage 6 Advanced Mode scope, verification, and limits.
- `docs/RPC.md` — protocol handshake, method catalog, errors, and extension boundary.
- `docs/adr/0001-extension-contract.md` — the public extension surface and plugin boundary.
- `docs/STAGE-5.5.md` — Stage 5.5 hardening scope, verification, and known limits.
- `docs/MANUAL.md` — setup, authoring, build/test, backups, and troubleshooting.
- `docs/SUPPORTED-FEATURES.md` — support boundary and explicit non-goals.
- `docs/STAGE-5.md` — Stage 5 presentation scope, semantics, verification, and known limits.
- `docs/STAGE-4.md` — Stage 4 world scope, semantics, verification, and known limits.
- `docs/STAGE-3.md` — Stage 3 scope, semantics, verification, and known limits.
- `docs/STAGE-2.md` — Stage 2 vertical slice.
- `docs/STAGE-1.md` — Stage 1 foundation.
- `docs/ARCHITECTURE.md`
- `docs/YOLO_AUDIT.md`
- `docs/RENPY-8.5.3-COVERAGE.md`
- `docs/RENPY-8.5.3-PAGE-INVENTORY.md`

## Fixed constraints

- Ren'Py **8.5.3** is the compatibility target.
- The SDK is external and is never bundled, copied into the project, or modified.
- Authored definitions, runtime state, player persistence, generated files, user scripts, and editor metadata stay separate.
- Generated files are never overwritten after a user edits them; rebuilds stop and suggest
  `--force` instead of silently replacing the file.
- The YOLO project is reference material only and remains untouched.

## Known limits

- Stages 1–12 are a working vertical slice, not full Ren'Py coverage. The page inventory is being read incrementally; no full-coverage claim is made.
- Scene steps with outcomes can branch forward to later steps or terminal paths; backward/cyclic targets are rejected. Conditions are recursive `all`/`any`/`not` groups (Stage 9.1).
- Regions are labels on locations, not separate records. The map graph follows authored connections; there is no pathfinding or diagonal movement.
- NPC presence comes from schedules. A character with no schedule is treated as present for encounter checks.
- Economy is item value plus a money counter; there is no shop screen or negotiation system yet.
- Localization imports CSV/JSON catalogs with preview, duplicate/extra/changed-row reporting, language validation, backup-first apply, and rollback. Dialogue/choices plus action names/descriptions/locked text/results and clue names/descriptions are translatable; action categories and generated UI chrome remain English. Translated choices keep Ren'Py's raw menu caption and are rendered through `renpy.substitute`. Catalogs are per language under `localization/`; there is no automatic machine translation or plural/gender grammar.
- Gameplay rollback restores the music and ambience tracks captured before an action, sleep, or daily-effect failure. One-shot sounds are stopped and restarted only if one was already playing, and Ren'Py's history rollback still does not rewind external audio. Mixer volume/pan changes are not part of the gameplay snapshot.
- The installer is unsigned and Windows x64 only. Windows SmartScreen/Defender may warn; SHA-256 sums are published, but no Authenticode certificate is configured. A clean-VM install matrix has not been run; packaging is verified on the current Windows host, including install, upgrade, uninstall, missing-sidecar, single-instance, and sanitized-environment smoke tests. Hosted CI has not yet run because the repository has no remote.
- The Monaco code workspace edits only text files under `custom/` (`.rpy`, `.py`, `.json`, `.md`, `.txt`; 512 KB limit). Generated build output and authored JSON remain read-only. There is no fork workflow, build-profile editor, embedded terminal, debugger, or live reload. Search/refactor is a separate view and never rewrites `custom/` sources.
- Search/refactor replaces only prose fields. Stable IDs, `lineId` values, references, and filenames are reported as protected and cannot be renamed; there is no cascading rename workflow. A 2,000-match cap blocks apply until the search is narrowed.
- Layered sprites are static layer groups. There is no authored sprite animation/ATL timeline, and the studio has no visual compositor; transparent props need artist-supplied transparent PNGs.
- Assets are copied as-is. There is no transcoding, resizing, compression, thumbnail cache, or archive packing yet; the build copies the project's whole `assets/` tree.
- The theme editor has no live in-game preview, contrast checker, or per-background focal point. Fullscreen backgrounds use `fit "cover"` and crop at aspect mismatches.
- AI drafting is limited to one linear dialogue proposal per request. It does not generate choices, scene wiring, sprites, audio, effects, translations, or mass edits. The plugin runtime, content-pack import/export, and full migration tooling remain deferred; no in-process untrusted plugin path exists.
