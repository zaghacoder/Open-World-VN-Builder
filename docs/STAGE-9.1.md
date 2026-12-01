# Stage 9.1 — recursive logic

- Status: complete for the focused scope below
- Date: 2026-12-01
- Baseline: Stage 8 unsigned Windows x64 release
- Contract: project format 2, record schema 2, content-pack format 1, runtime save schema 1

## Scope

Stage 9.1 makes conditions a recursive typed expression instead of a flat AND
list. It does not add new leaf semantics, branching scenes, custom
actions/triggers, plugins, content-pack import/export, AI changes, animation,
shops, or progression changes.

## Authored contract

Every condition field is either `null` (always active) or a group:

```json
{"type": "all", "children": [
  {"type": "variable", "variable": "harbor_visits", "op": "==", "value": 0},
  {"type": "any", "children": [
    {"type": "item", "item": "lantern", "op": ">=", "value": 1},
    {"type": "time", "weekday": "friday", "daypart": "evening"}
  ]}
]}
```

- `all` and `any` require at least one child; `not` requires exactly one.
- Leaves remain the six existing types: `variable`, `quest`, `item`,
  `relationship`, `time`, and `money`.
- Maximum depth is 16 and maximum total nodes is 256.
- A blank root is `null`, not an empty group.
- The same root shape applies to choices, scene steps, endings, schedules,
  encounters, and events.

The checked-in JSON Schemas are generated from the Pydantic models. They use a
recursive `ConditionGroup` definition and a discriminated union for leaves.

## Migration and compatibility

- **Project format 2** and **record schema 2** are introduced together.
- Existing `[]` becomes `null`.
- Existing `[leaf, ...]` becomes one `all` group.
- A legacy bare leaf root becomes one `all` group.
- The migration is backup-first, idempotent, preserves `extensions`, and walks
  project records, dialogue nodes, choices, and scene steps.
- v2 projects are refused by older binaries that only understand v1. The
  project format is one-way for this release; no downgrade tool is provided.
- A v3 project or record is refused before writing, with an "Update OWVN"
  message.
- Conditions are authored content, not runtime save state; the save schema
  remains **1**.
- The `recursive-logic` capability is additive. Protocol version remains **1**
  and no RPC method was added.

See `docs/adr/0002-recursive-logic-v2.md` for the decision record.

## Implementation

### Core

- `models.py`: recursive `ConditionGroup`, discriminated leaves, root
  coercion, node/depth counters, and caps.
- `migrations.py`: global project/record 1→2 migrations and legacy
  normalization with no double wrapping.
- `validation.py`: recursive validation with pointer-style issue paths such as
  `#conditions.children[1].children[1]`.
- `compiler.py`: serializes the whole expression into all six gates and
  evaluates the same tree in the in-process simulator.
- `protocol.py`: advertises `recursive-logic`; schema versions report 2/2.
- `packages/schema/*.schema.json`: regenerated recursive schemas.
- `examples/harbor`: migrated to format/schema 2 and left source-only.

### Runtime

- `framework/runtime/10_core.rpy` evaluates `all`/`any`/`not` recursively for
  choices, steps, endings, schedules, encounters, and events.
- The runtime depth guard mirrors the authored 16-level cap.
- Legacy list input is still accepted by the public helper and evaluated as
  implicit `all`, so older generated content or callers do not break.
- JSON-loaded condition groups are evaluated correctly. Ren'Py aliases
  `dict` to `RevertableDict` in the init store, so the evaluator checks for a
  mapping-like `get` method rather than `isinstance(..., dict)`.

### Studio

- New `ConditionEditor.tsx` provides a recursive editor: root operator,
  add/remove leaves and groups, nested depth labels, readable summaries, and
  keyboard-accessible native controls.
- `not` enforces one child; switching a multi-child group to `not` wraps the
  children in an `all` group so no authored condition is discarded.
- The effects editor and condition editor are separate paths; effects are
  unchanged.
- New choices and scene steps start with a blank condition.
- The unsaved-change guard, stable IDs, and localization line IDs are unchanged.

## Verification

### Python and static gates

| Gate | Result |
|---|---|
| Full pytest with external SDK | **186 passed** in 295.17 s |
| Ruff | All checks passed |
| Schema regeneration/check | checked-in schemas match models |
| Project audit of `examples/harbor` | 0 errors, 0 warnings, 14/14 assets |
| `owvn doctor` | 8 passed, 0 warnings, 0 failed |
| Benchmark (250 records) | load 2799.2 ms, compile 911.8 ms, validate 0.4 ms, 33 generated files |

The full suite includes migration, compatibility, schema, validation, compiler,
RPC, CLI, release-gate, and real-SDK integration tests. The six generated Ren'Py
suites and the real lint path pass on Ren'Py 8.5.3.26051504.

### Studio

- `npm run build`: TypeScript, Vite, and Electron builds pass.
- `npm run smoke`: **41 checks** pass, including
  **recursive condition editor and save**: switch the root to `any`, add a
  nested group, verify the nested depth label, save, and verify the persisted
  snapshot root is `any` with at least two children.
- The smoke also covers Advanced Mode, AI failure paths, all 13 entity views,
  localization line IDs, unsaved-change guard, backup restore, negative
  authorization paths, RPC catalog, and compile.

### Packaged Windows x64 release

- `npm run dist` rebuilt the unsigned NSIS installer and frozen sidecar.
  Installer: 133,676,150 bytes, SHA-256
  `b879a915872ab05f9c68d52f31c932623cf5e8bdda5983c8bbfb7eef6c174cb9`.
  Sidecar: SHA-256
  `b8ceecd720af93422d5a935313f7773be09a04e065e3b2b8715a4d5977038e7d`,
  73 files, 30,273,605 bytes.
- `npm run smoke:packaged` passes all eight checks: window created, renderer
  mounted, core handshake, project create, project reopen, project validate,
  project compile, and project audit. Runtime mode is `frozen`,
  `packaged=true`, Electron 45.5.0, Python 3.12.10.

### Acceptance mapping

| Requirement | Evidence |
|---|---|
| v1 opens, migrates, validates, compiles, lints, runs without loss | migration/compatibility tests; migrated sample validation/audit; six SDK suites |
| Recursive truth tables at all six gates | compiler tests for choices, steps, endings, schedules, encounters, events; runtime truth table |
| Depth/node caps produce diagnostics | model, validation, compiler, and real-Ren'Py depth tests |
| Checked-in schema matches models | `test_schema.py` recursive group discriminator checks |
| Stable labels/localization IDs | existing compiler/localization tests; line-ID smoke round trip |
| Keyboard and Studio smoke | native controls plus the 41-check Electron harness |
| Old-client RPC refusal | version gates and forward-version tests |
| Documentation | this note, ADR 0002, architecture, manual, supported features, RPC |

## Defects found and fixed

1. **Double wrapping during v1→v2 migration.** Nested children were normalized
   as roots. Child normalization now passes `wrap_leaf=False`; only a root leaf
   is wrapped.
2. **Root append was a no-op in the Studio editor.** Adding a leaf or group to
   the root returned the root unchanged. Root append now creates a new group
   with the child.
3. **Runtime rejected JSON-loaded dicts.** The evaluator used
   `isinstance(condition, dict)`, but Ren'Py's init store aliases `dict` to
   `RevertableDict`; plain dicts loaded from `events.json` failed the check.
   This caused start events not to fire and broke the progression suite. The
   evaluator now accepts mapping-like objects and a real-SDK regression asserts
   a JSON-loaded group evaluates true.
4. **Smoke race after Advanced save.** The New custom file and Ren'Py check
   buttons can be disabled while a save/refresh is finishing. The harness now
   waits for the enabled state instead of clicking immediately.
5. **Packaged self-test expected format 1.** The Stage 8 self-test asserted
   `created.project.formatVersion !== 1`, so the first Stage 9.1 installer
   failed packaged verification. It now asserts format 2 and passes.

## Limits

- Conditions can nest, but scenes are still linear; this stage does not add
  branching timelines.
- No new leaf types or arbitrary Python expressions.
- The caps are hard limits, not configurable per project.
- Format 2 is not readable by v1 binaries.
- No content-pack import/export or plugin host.
- No AI changes; proposals still produce a linear dialogue chain.
- Packaging remains unsigned; Authenticode, auto-update, and a clean-VM matrix
  remain future work.

## Next

1. **Stage 9.2:** branching scenes with explicit outcome edges and compiler
   validation.
2. **Stage 9.3:** typed custom actions and triggers with safe registration.
