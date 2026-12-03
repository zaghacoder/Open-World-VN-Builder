# Stage 10 — Branching, recovery, localization, and scale

**Status:** complete for the focused Stage 10 scope. Stage 10 rebuilt the
unsigned Windows x64 release; see section 4. Project format **2**, record schema
**2**, runtime save schema **1**, and protocol version **1** are unchanged.

## Scope delivered

Stage 10 makes scenes genuinely branchable, adds draft-level undo/autosave and
recovery, turns localization into a previewed round trip, and proves the
authoring core at 250 records.

### 1. Typed branching scenes with forward merges

`SceneStep.outcomes` is an additive list of `SceneOutcome` records:

```json
{
  "id": "crossing",
  "dialogue": "crossing",
  "outcomes": [
    {
      "label": "Take the lantern road",
      "target": "lantern_merge",
      "conditions": {
        "type": "all",
        "children": [
          {"type": "variable", "op": ">=", "variable": "route", "value": 1}
        ]
      }
    },
    {"label": "Cliff fallback", "target": "cliff_merge"}
  ]
}
```

Semantics:

- Outcomes run **after** the step's dialogue and effects, in author order.
- The first outcome whose conditions pass wins.
- A `null` target ends the scene; it is a terminal path.
- If no outcome passes, the scene falls through to the next step.
- Only targets at a later step index are accepted. Backward edges, self-edges,
  and cycles fail validation.
- An unconditional outcome makes every later outcome unreachable and is
  rejected/warned rather than silently shadowing authored content.
- A terminal step must be last, or every path past it becomes unreachable.

Compiler output emits a label per step and per reachable merge, plus explicit
jumps for each outcome and fallthrough. Merge labels are emitted once. The
compiler and validator share `scene_step_edges`, so the graph that is validated
is the graph that is compiled.

Validation covers unknown dialogue targets, duplicate step IDs, empty scenes,
forward/self/cycle targets, unreachable steps, unconditional shadowing, and
ending reachability. The sample `examples/branching` has **two merge points**
(`crossing`, `finale`), **three endings** (`beacon`, `long_watch`, `drift`),
and zero validation issues or unreachable warnings.

Studio: the scene timeline edits outcomes inline, including label, target,
recursive conditions, reorder, and delete. Renaming a step patches every
outcome that targets it.

### 2. Draft undo/redo, autosave, and crash recovery

- `DraftHistory` keeps up to **250** command snapshots and clears the redo
  branch on a new edit.
- Consecutive field keystrokes coalesce within 700 ms; structural edits
  (scene graph, dialogue nodes) never coalesce.
- Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z (or Ctrl+Y) are wired in the entity workspace.
- Drafts autosave to `localStorage` after 650 ms of inactivity, keyed by
  project root + entity kind. A recovery banner applies the draft, and saving
  or discarding clears the entry.
- A two-process forced-kill harness is checked in as
  `apps/studio/scripts/recovery-smoke.mjs`. It waits for the autosave key to
 reach the locked LevelDB log before killing Electron. The faster deterministic
 harnesses
  `test:history` and `test:recovery` cover the 100-edit stack, coalescing,
  bounds, recovery round trip, project isolation, invalidation, and quota
  failure.

The two-process harness is intentionally separate because it kills Electron
with `taskkill /T /F`; Chromium's network service can be unstable on a
memory-constrained host. The full forced-kill path now passes: autosave reaches local
storage, the draft is restored after a hard kill, saving persists it, and the
banner clears. The deterministic harnesses remain the fast gate.

### 3. Localization import with preview and diff

Catalogs use `owvn.localization` format version 1 and live under the project's
`localization/<language>.json`. A language is `xx` or `xx-YY`; each line has a
stable `lineId`, source text, and translation (up to 8,000 characters).

`localization.preview` parses the chosen CSV/JSON and reports counts plus
`missing`, `extra`, `changed`, and `duplicate` line IDs. `localization.import`
repeats the preview, creates a backup, writes the catalog atomically, reloads
the project, validates it, and rolls back on failure. Importing a
mismatched-language file is rejected. CSV needs a `lineId` column; JSON accepts
the export shape (BOM tolerated).

The compiler writes `game/owvn_content/translations.json` and the runtime indexes
it by `lineId`. Language comes from `persistent.owvn_language`; a missing line
falls back to authored source. Translated say lines use a precomputed variable
and the say screen's `[owvn_line_text]` interpolation. Menus keep Ren'Py's raw
`"[_owvn_choice_text_...]"` caption and render it with `renpy.substitute(caption)`,
because the `Choice` object stores the raw caption. When translated content is
present, the test generator adds the optional `owvn_localization` suite; this
keeps projects without translations at the existing six-suite baseline.

Studio: **Build & test → Localization** chooses CSV/JSON, creates a preview,
shows counts and row diffs, requires explicit Apply confirmation, and exports
the current language catalog. The old export-only button was removed.

### 4. Benchmark and verification

`scripts/benchmark.py --records 250 --check` is the gate. Latest run:

| Metric | Result |
|---|---:|
| Records | 250 |
| Seed | 7,038.6 ms |
| Load | 2,643.2 ms |
| Compile | 794.8 ms |
| Validate | 0.1 ms |
| Validation errors | 0 |

Final verification for this baseline:

- **197 pytest tests passed** in 102.73 s with the external Ren'Py 8.5.3 SDK.
- Ruff: clean.
- Schemas: all 18 checked-in JSON Schemas current; schema tests pass.
- Ren'Py lint: clean; six generated suites pass on Ren'Py 8.5.3.26051504.
- Studio: TypeScript/Vite/Electron build clean; 41-check authoring smoke passes.
- History smoke: 100 undo + 100 redo, coalescing, and limit behavior pass.
- Recovery unit smoke: round trip, project isolation, invalidation, quota safety.
- Stage 10 installer rebuilt: `OpenWorldVNBuilder-Setup-0.1.0.exe`,
  133,693,788 bytes, SHA-256
  `69fe7e2b32de89039c643dadaad5c95340028b8222202f12b84b3784d5686547`.
- Packaged self-test passed: window, renderer, core handshake, create, reopen,
  validate, compile, and audit; frozen sidecar, `packaged=true`, Electron
  45.5.0, Python 3.12.10.
- Installer install, reinstall/upgrade, and silent uninstall passed on the
  Windows 11 x64 host; the installed executable passed the packaged self-test
  from its installation directory.
- Branching sample: validation clean, lint clean, tests pass, no unreachable steps.
- `owvn doctor`: 8 pass, 0 warn, 0 fail.

## Compatibility and migrations

- `SceneStep.outcomes` defaults to `[]`; existing project JSON remains valid.
- No project/record schema bump is required; all 18 schemas were regenerated.
- Runtime save schema stays 1. Unknown language/line IDs are safe fallbacks.
- Existing flat conditions remain readable and normalize to recursive groups.
- Backup-first import and migration behavior is unchanged.

## Known limits and deferred work

- Branching is **forward-only**. Loops/cycles require a future explicit
  loop-back design with runtime guards. A scene's final step is terminal after
  its outcomes; there is no next scene chaining.
- `SceneOutcome` has no stable ID of its own; reorder/delete is positional in
  the Studio. This is adequate for the focused scope but not for external
  references to outcomes.
- Localization has no plural/gender rules, machine translation, per-character
  voice metadata, or runtime language switch animation. It translates authored
  dialogue/choice text, not UI strings.
- Project-wide search/refactor (P1) is deferred. Advanced Mode still has no
  Monaco, syntax highlighting, full-text search, diff/fork, or build profiles.
- The two-process forced-kill harness passes on this host but is
 environment-sensitive on low-memory Windows hosts; the deterministic
 history/recovery harnesses are the default gate.
- Plugins/content packs, autonomous AI expansion, shops/pathfinding/animation,
  typed custom actions/triggers, and the asset pipeline remain deferred.

## Commands

```powershell
$env:RENPY_SDK = "D:\Descargas\Descargas\renpy-8.5.3-sdk"
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
.\.venv\Scripts\python.exe -m ruff check packages tests scripts
.\.venv\Scripts\python.exe scripts\benchmark.py --records 250 --check
.\.venv\Scripts\owvn.exe validate examples\branching
.\.venv\Scripts\owvn.exe lint examples\branching
.\.venv\Scripts\owvn.exe test examples\branching --suite all

cd apps\studio
npm run test:history
npm run test:recovery
npm run build
npm run smoke
# optional on a capable host:
npm run smoke:recovery
npm run dist
npm run smoke:packaged
```
