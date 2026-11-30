# Stage 5.5 — authoring hardening

**Status:** complete. **Engine:** Ren'Py 8.5.3. **Baseline:** Stage 1–5 preserved.

Stage 5.5 turns the Stage 5 vertical slice into a project that can be handed to another author without tribal knowledge. The work is deliberately consolidation-heavy: round-trip fixes, diagnostics, recovery, documentation, and repeatable verification rather than a new gameplay subsystem.

## 1. Exit criteria and results

| Criterion | Result |
| --- | --- |
| Core authoring round-trips for every kind | **Pass** — all 13 kinds are created, saved, reopened, validated, and compiled in `tests/test_authoring_flow.py` |
| Ren'Py compatibility documented | **Pass** — `RENPY-8.5.3-COVERAGE.md`, `SUPPORTED-FEATURES.md`, and this document |
| Reliable asset workflows | **Pass** — shared asset selector, audio preview, sound-cue picker, removal/reference checks, collision-safe import |
| Presentation usability | **Pass** — optional fields emit `null`, asset pickers replace free-text paths, scene-step guard, final-node guard |
| Narrative end-to-end coverage | **Pass** — dialogue line ID edited in the Studio, saved, reopened, and compiled; all six generated suites pass |
| Clean-build diagnostics | **Pass** — structured lint/test diagnostics, correct lint failure detection, timeout fallback |
| Project safety and backup restore | **Pass** — backup listing, validated restore, pre-restore recovery snapshot, rollback on failure, restore UI |
| User manual and representative sample | **Pass** — `MANUAL.md`; `examples/harbor` remains the reference showcase and is source-only after cleanup |

## 2. What changed

### Authoring round-trips

- Fixed the Studio/backend `lineId` mismatch. The old form wrote `line_id`, which the backend ignored; line IDs now persist and survive reopen.
- Saving a record now adopts the server-returned record instead of a stale draft.
- Optional select fields emit `null` rather than an empty string. Scene locations and other nullable relationships are no longer rejected on save.
- Removed the duplicate item icon field and corrected the sprite-layer help to the real `{id, attributes: [{id, image, default}]}` shape.
- Dialogue sound cues use the registered-asset audio picker.
- A dialogue cannot lose its final node; the delete action is disabled.
- Scene steps cannot be added when no dialogue exists to reference.
- Fresh time conditions leave weekday empty (`null`) rather than an invalid empty string.

### Diagnostics

- Added a shared `Diagnostic` type with severity, code, message, path, line, and source.
- Lint parsing accepts both direct `file:line message` records and grouped `file:` / `* line N message` records.
- Test parsing keeps the last failing Python frame and the exception message while ignoring status/header noise.
- **Ren'Py 8.5.3 exits 0 on lint findings.** Failure is now determined by parsed diagnostics, not the process exit code.
- SDK timeouts produce a failed `ProcessResult` with a structured diagnostic instead of an unstructured exception.
- The Studio displays structured diagnostics for lint and every generated test suite.

### Assets and presentation

- Shared `AssetSelect` used by entity fields, scene backgrounds, theme fonts/background, logic music/SFX, and dialogue sound cues.
- Audio preview added to the asset library with a 12 MB preview cap.
- Asset deletion remains blocked while referenced.
- `FieldInput` selects correctly emit `null` for `(none)`.
- Presentation controls retain all Stage 5 theme/audio/accessibility features.

### Safety and recovery

- Authored writes and build commands are serialized with a project lock.
- `advanced.write` is restricted to `custom/`; arbitrary URL/file writes and authored JSON rewriting are refused.
- Added `backup.list` and `backup.restore` to the core, RPC, and CLI.
- Backups are listed newest-first with reason, UTC time, files, and size.
- Restore validates the exact backup name, permits only authored-source paths, creates a recovery snapshot, reloads, and rolls back on any failure. Files created by a failed restore are removed.
- Restore-all and restore-selected-files are supported. It is a file restore, not a merge.
- Backups are visible in **Build & test → Backups & recovery**.

### Studio verification harness

- Added `apps/studio/scripts/smoke.mjs` and `apps/studio/smoke/authoring-smoke.js`.
- The harness copies `examples/harbor` to a temporary directory, launches Electron against it, navigates every view, edits a dialogue localization ID, saves, reopens, restores the dialogue from its backup, and compiles.
- The Electron capture path now writes an `OWVN_CAPTURE_RESULT` JSON file and exits non-zero when a script or screenshot fails.
- `npm run smoke` is the supported repeatable UI check.

### Documentation

- `docs/MANUAL.md` — setup, authoring, presentation, build/test/launch, backups, custom files, troubleshooting.
- `docs/SUPPORTED-FEATURES.md` — exact support boundary and explicit non-goals.
- This document — evidence and remaining limits.

## 3. Verification evidence

### Automated test suite

```powershell
$env:RENPY_SDK = "D:\Descargas\Descargas\renpy-8.5.3-sdk"
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
```

Result at the Stage 5.5 close: **135 passed in 73.55s**. This includes four real-SDK integration tests:

- positive lint + all six generated suites on a fresh project,
- conditional choice hiding at runtime,
- a real lint failure that becomes a `game/custom/probe.rpy:2` diagnostic,
- a real missing-testcase failure that becomes a diagnostic.

The real lint probe confirmed the important compatibility quirk: Ren'Py returned exit code `0`, and OWVN still reported `ok: false` with the missing-label diagnostic.

### Generated Ren'Py suites

The six suites were run through the real SDK against a fresh compiled project:

- `owvn_foundation`
- `owvn_progression`
- `owvn_story`
- `owvn_world`
- `owvn_presentation`
- `owvn_ui`

All passed. They are generated smoke/regression suites, not proof of full Ren'Py behavior coverage.

### Studio

```powershell
cd apps\studio
npm run build
npm run smoke
```

`npm run build` completed TypeScript, Vite, and Electron compilation. The 22-check smoke run navigated Overview, Presentation, Build & test, Advanced, and all 13 content workspaces; round-tripped `lineId`; reopened the project; restored the dialogue from the backup panel; and compiled 46 files in its temporary copy.

### Sample project

`examples/harbor` remains the representative authored sample: three dialogues, two connected locations, a start event, a daily schedule, a one-time encounter, a fetch quest, a scene, an ending, a layered sprite, and 14 presentation assets. It opens at the scene and starts at the harbor on Monday at 08:00 with $12.

The sample is source-only when delivered: `assets/`, `content/`, `custom/`, `project.json`, `theme.json`. Generated build output, lint reports, and local editor state are cleaned before handoff.

## 4. Known limits

- Stage 5.5 is still a vertical slice, not full Ren'Py coverage.
- Conditions are flat AND lists; there is no arbitrary boolean tree.
- Scene steps are linear; conditions gate steps but do not branch the timeline.
- Regions are labels on locations, not records. Travel follows authored connections; there is no pathfinding.
- NPC presence comes from schedules; unscheduled characters are treated as present for encounter checks.
- Economy is item value plus a money counter; there is no shop or negotiation system.
- Localization is export-only. Translation import/application is not implemented.
- Sprite layers are static image groups; there is no ATL/authoring timeline or visual compositor.
- Assets are copied as-is; no transcoding, resizing, thumbnail cache, or archive packing.
- The theme editor has no live in-game preview or contrast checker.
- Advanced mode is read-only. Hand-authored Ren'Py belongs in `custom/`.
- The Studio is not packaged as a standalone signed installer.
- AI, plugins, arbitrary boolean logic, and richer migration tooling remain later work.

## 5. Stage 6 gate

Stage 6 may begin only after this document's checks are reproducible from a clean checkout. The next stage is **Advanced Mode**, not a broad gameplay expansion: diagnostics and editing for authored Ren'Py/Python, safe ownership-aware edits, and an explicit boundary between structured content and custom scripts.

Stage 1–5 behavior remains the regression baseline. Any Stage 6 change must keep the Python regression suite, the six Ren'Py suites, and the Studio smoke harness green, or update the evidence with an explicit reason. Stage 6 closed with 136 Python tests; see `STAGE-6.md`.

Stage 6 was accepted on the workspace evidence recorded there. Clean-machine reproducibility was not re-proven and remains a documented residual limit.
