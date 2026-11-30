# Stage 2 — Vertical Slice

> **Superseded by [Stage 3](STAGE-3.md).** This document records the Stage 2 baseline.
> Stage 2 projects remain compatible; Stage 3 adds scenes, structured logic, conditional
> choices, line IDs, history, endings, and localization export.

Stage 2 turns the Stage 1 foundation into one playable authoring loop, end to end.

## Delivered

- Electron + React studio with a project welcome screen, project browser, and eight content
  workspaces: characters, locations, variables, dialogues, events, quests, items, and
  relationships.
- Form editing backed by the Python core through a JSON-RPC 2.0 stdio sidecar. The sidecar
  has no localhost listener and the renderer has no Node.js access.
- Stable IDs, immutable IDs after creation, validation diagnostics, and guarded delete.
- Dialogue graph editing with an entry node, say/choice/jump/effect/end nodes, choice and
  effect JSON editing, node selection, and a node inspector. Node positions are stored under
  `extensions.studio.positions`.
- Build & test view: SDK detection pinned to 8.5.3, compile, lint, test, launch, force rebuild,
  output log, and build-folder reveal.
- Read-only Advanced view over authored and generated files.
- Runtime extensions:
  - Start and dialogue-end events with conditions, effects, priority, and once semantics.
  - Quests with ordered stages.
  - Inventory with key, consumable, equipment, and material items.
  - Relationships with per-character dimensions, bounds, and clamping.
  - Typed conditions and effects shared by events and dialogue nodes.
- Eight authored collections in the project model, bundle, validation layer, compiler,
  generated JSON pack, and JSON Schema export.
- Generated runtime state for quests, inventory, relationships, events, choices, and variables.
- Generated test suites:
  - `owvn_foundation`: start event, dialogue entry, choices, effects, and state assertions.
  - `owvn_progression`: play, save, load, assert restored state, roll back, assert reverted state.
  - `owvn_ui`: Journal, Bag, and Bonds screens.
- Studio verification hooks (`OWVN_OPEN_PROJECT`, `OWVN_CAPTURE_SCRIPT`, `OWVN_SCREENSHOT`)
  used for repeatable UI smoke tests without adding test-only production code.

## Sample project

`examples/harbor` is a complete Stage 2 slice:

| Record | ID | Purpose |
| --- | --- | --- |
| Character | `mara` | Harbor keeper and speaker |
| Locations | `harbor`, `lighthouse` | Connected world locations |
| Variable | `harbor_visits` | Saved numeric state |
| Dialogue | `arrival` | Say nodes, a two-way choice, effects, and an end |
| Event | `lantern_welcome` | Start event granting the lantern and starting the quest |
| Quest | `find_keeper` | `search` → `return` |
| Item | `lantern` | Key item |
| Relationship | `mara_trust` | `trust`, clamped to `-10..10` |

The player starts with the lantern and quest `search`, can choose to stay (sets
`harbor_visits = 1`, advances the quest to `return`, raises trust) or leave, then can open
the Journal, Bag, and Bonds screens.

## Commands

```powershell
# Core
.\.venv\Scripts\owvn.exe init examples\Demo --name "Demo"
.\.venv\Scripts\owvn.exe validate examples\Demo
.\.venv\Scripts\owvn.exe compile examples\Demo
$env:RENPY_SDK = "D:\path\to\renpy-8.5.3-sdk"
.\.venv\Scripts\owvn.exe lint examples\Demo
.\.venv\Scripts\owvn.exe test examples\Demo
.\.venv\Scripts\owvn.exe test examples\Demo --suite owvn_progression

# RPC sidecar
'{"jsonrpc":"2.0","id":1,"method":"app.info","params":{}}' | .\.venv\Scripts\owvn.exe serve

# Studio
cd apps\studio
npm install
npm run dev
```

For a production renderer build, `npm run build` followed by `npm start`.

## Verification performed

- Core suite: 71 tests pass and 1 real-SDK integration test is skipped when `RENPY_SDK` is
  unset; with `RENPY_SDK` set, all 72 pass.
- Real Ren'Py 8.5.3 lint passes for the generated sample.
- Foundation, progression, and UI suites pass against the real SDK. Progression asserts saved
  state restoration and rollback reversion.
- Studio production renderer and Electron main process build with TypeScript type checking;
  the Vite development path renders with live reload enabled.
- Studio smoke checks: project opens, overview renders with no diagnostics, character form
  saves through RPC, dialogue graph renders 9 nodes/9 edges, inserts a line without breaking
  the chain, and saves it through RPC, Compile reports 20 files, Run all tests reports all
  three suites passing, Advanced lists and reads generated files, and Launch starts a live
  Ren'Py process.

## Explicitly not in Stage 2

- Packaging/installers, auto-update, and a bundled Python runtime.
- Full coverage of all 111 Ren'Py 8.5.3 documentation pages. The page inventory remains the
  plan; no full-coverage claim is made.
- Visual event/quest/item/relationship editors beyond validated forms.
- Full undo/redo across the studio, multi-project tabs, localization workflow, and plugins.
- The AI assistant and llama.cpp provider.
- Editing generated Ren'Py in Advanced mode. Generated output is replaceable, not a source of
  truth.

## Next

Stage 3 should harden the shared editing model: undo/redo, dependency graph, asset import and
validation, richer event/quest authoring, localization, plugin boundaries, and a packaged
desktop distribution. Coverage work should continue page by page against the inventory rather
than being claimed wholesale.
