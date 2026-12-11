# Architecture Proposal

**Status:** approved; Stages 7–13.1 implemented, from AI-assisted authoring through the native gameplay kernel and its Harbor breadth/release refresh. **Target engine:** Ren'Py 8.5.3. **YOLO:** reference only.

> **Implementation note (Stage 12):** the sections below preserve the approved design rationale and long-term direction. The shipped Studio uses React + TypeScript + Vite, React Flow, Monaco 0.52, plain CSS, and no Tailwind, Radix, or Zustand. Stage 7 adds a local-first AI dialogue client with staged, approval-gated proposals. Pre-Stage-8 hardening added unsaved-change guards, Electron/IPC restrictions, a production CSP, Git history, and CI scaffolding. Stage 8 adds a frozen Python sidecar, a per-user NSIS installer, release checksums, compatibility/performance gates, and the custom-code trust boundary; the build remains unsigned and Windows-only. There is still no plugin host. Stage 12 upgrades Advanced Mode to a Monaco code workspace with offline diagnostics, navigation, previewed multi-file change sets, backups, and undo; generated output stays read-only, and only `custom/` is writable. Stage 13 adds a native gameplay kernel: declarative actions, costs, evidence clues, and an optional day cycle, with a generated hub and Evidence screen. Stage 13.1 exercises that kernel through a five-action, four-clue, fourteen-day Harbor loop and rebuilds the unsigned Windows x64 release. Stage 14 adds action/clue prose to the localization catalog and restores music/ambience when gameplay rollback fires. It deliberately remains a native kernel plus the trusted `custom/` escape hatch rather than a plugin host. Section 14 records the implemented boundaries and is authoritative where the proposal differs.

Labels used throughout: **[Verified]** inspected in the SDK/project; **[Recommendation]** proposed design; **[Assumption]** to confirm.

## 0. Product boundary

The deliverable has two parts:

1. A reusable **framework project** that is copied into an authored game and runs with a stock Ren'Py 8.5.3 SDK.
2. A standalone **studio application** that edits projects, validates them, compiles a content pack, drives Ren'Py lint/test/launch, and packages builds.

The studio is not a Ren'Py game. The shipped game does not contain the studio, editor metadata, the AI client, or the project JSON source of truth. The shipped game contains the runtime framework, compiled content, generated scripts/screens, assets, and the author's custom scripts.

## 1. Verified baseline

- **[Verified]** The exact SDK is at `D:\Descargas\Descargas\renpy-8.5.3-sdk`; `renpy.exe` reports/uses Ren'Py 8.5.3, and the bundled `doc/` is titled 8.5.3.
- **[Verified]** The public Ren'Py documentation site served 8.6.3 during this review, so version-specific answers must come from the local 8.5.3 SDK docs/source, not the current website.
- **[Verified]** YOLO is a 0.72 GB, 668-file Ren'Py project. Its runtime catalog contains 290 assets, 6 characters, 63 events, 72 locations, 61 quests, 42 variables, 4 items, 5 schedule rules, and 10 schedule schemes.
- **[Verified]** YOLO passes Ren'Py 8.5.3 lint (exit 0): 40 dialogue blocks, 719 words, 4,123 characters, 31 menus, 7 images, 32 screens. Its 43 Python model tests pass under Python 3.12 (0.239 s).
- **[Verified]** A smoke launch of a YOLO copy under 8.5.3 reached the main menu without a new traceback.
- **[Verified]** YOLO remains structurally game-specific: a Tkinter monolith, a single generated JSON export pair, a runtime catalog snapshot, and a `before_main_menu` loader that mutates init-time registries.

## 2. Architecture at a glance

```text
┌─────────────────────────────────────────────────────────────┐
│ Studio UI (Electron + React + TypeScript)                    │
│  Assisted: forms, graph, timeline, map, theme designer      │
│  Advanced: Monaco, diagnostics, file/ownership browser     │
└──────────────────────────┬──────────────────────────────────┘
                           │ typed JSON-RPC over stdio
┌──────────────────────────▼──────────────────────────────────┐
│ Studio Core (Python 3.12, headless and testable)            │
│  project store │ schemas │ validation │ index │ compiler   │
│  migrations │ SDK bridge │ AI tool host │ plugin host       │
└───────────┬──────────────────────────────┬──────────────────┘
            │                              │
   authored JSON/assets              Ren'Py 8.5.3 SDK
            │                              │
            └──────── compile ─────────────┘
                           │
                 build/<profile>/game/
                 ├─ owvn_runtime/*.rpy/.py
                 ├─ owvn_content/*.json
                 ├─ owvn_generated/*.rpy
                 ├─ images/audio/fonts
                 └─ custom/*.rpy
```

**Key rule:** the authoring model and the runtime never share mutable objects. Compilation emits a normalized, validated, immutable content pack; the game loads it read-only.

## 3. Technology stack

**[Recommendation] Electron + React + TypeScript for the studio, Python 3.12 for the core sidecar.**

| Layer | Choice | Why |
|---|---|---|
| Desktop shell | Electron | Mature Windows packaging, Chromium consistent rendering, easy Monaco/React Flow integration, no embedded Ren'Py. |
| UI | React + TypeScript + Vite | Strong ecosystem for graphs, virtualized tables, drag/drop, code editing. |
| Design system | Tailwind + Radix primitives | Accessible, themeable, fast to build a dense desktop UI. |
| Graph | React Flow (`@xyflow/react`) | Dialogue/quest/world graphs with custom nodes; proven interaction model. |
| Code editor | Monaco | Ren'Py/Python/JSON editing, diagnostics, search, diff view. |
| Forms | React Hook Form + generated JSON Schema components | One schema drives validation and assisted forms. |
| State | Zustand + TanStack Query | Local UI state vs. server/project state separated. |
| Core | Python 3.12 + Pydantic v2 | Same language as Ren'Py 3.12; schemas, validation, compiler, tests, SDK bridge. |
| IPC | JSON-RPC 2.0 over stdio | No localhost port, no CORS, easy lifecycle, streaming notifications. |
| Index | SQLite + FTS5 | Fast cross-entity search/references; portable cache, rebuildable. |
| Packaging | electron-builder + PyInstaller | Unsigned NSIS installer; Python sidecar bundled as a one-folder app. |
| Tests | pytest, Vitest, Playwright, Ren'Py lint/test | Unit → integration → actual-engine E2E. |

**Why not PySide6 alone:** a single Python UI stack is simpler to package, but a node graph, timeline, theme editor, diff view, and rich text tooling are materially slower to build and less accessible. **Why not Tauri:** smaller binaries, but adds Rust and WebView2 variability without changing the core architecture. **Why not a browser app:** fails the desktop authoring requirement and complicates local SDK/process access.

**Python version:** 3.12 for the sidecar to match Ren'Py 8.5.3's embedded Python, avoiding type/behavior drift in shared validation code. The studio does not import Ren'Py modules directly; it invokes the SDK as an external process.

## 4. Directory structure

```text
D:\Ren'Py\Open World VN Builder\
├─ apps/
│  └─ studio/                 # Electron main/preload + React renderer
│     ├─ src/main/            # window, sidecar lifecycle, menus, updates
│     ├─ src/preload/         # narrow, typed IPC bridge
│     └─ src/renderer/        # Assisted and Advanced UI
├─ services/
│  └─ core/                   # Python JSON-RPC service (thin)
├─ packages/
│  ├─ core/                   # owvn_core: schemas, storage, compiler, validation
│  ├─ schema/                 # generated JSON Schemas + TypeScript types
│  ├─ ui-kit/                 # shared React components
│  └─ plugin-sdk/             # manifest types, host API, test harness
├─ framework/
│  ├─ runtime/                # reusable Ren'Py .rpy/.py runtime
│  ├─ template/               # minimal playable Ren'Py project skeleton
│  └─ tests/                  # framework-only fixtures and Ren'Py testcases
├─ tools/
│  ├─ cli/                    # headless create/validate/compile/lint/test/build
│  └─ sdk-bridge/             # version probe and process adapters
├─ tests/
│  ├─ fixtures/               # tiny projects, golden outputs
│  ├─ integration/            # compile + lint + launch
│  └─ e2e/                    # Electron + real Ren'Py flows
├─ docs/
│  ├─ ARCHITECTURE.md
│  ├─ YOLO_AUDIT.md
│  ├─ RENPY-8.5.3-COVERAGE.md
│  └─ decisions/              # ADRs
└─ README.md
```

### Authored project layout

```text
<project>/
├─ project.json               # identity, engine target, settings, format version
├─ content/
│  ├─ characters/<id>.json
│  ├─ locations/<id>.json
│  ├─ variables/<id>.json
│  ├─ dialogues/<id>.json
│  ├─ events/<id>.json
│  ├─ quests/<id>.json
│  ├─ items/<id>.json
│  ├─ relationships/<id>.json
│  ├─ schedules/<id>.json
│  ├─ activities/<id>.json
│  ├─ shops/<id>.json
│  ├─ endings/<id>.json
│  ├─ achievements/<id>.json
│  └─ ui/<id>.json
├─ assets/                    # imported files + registry.json + thumbnails/
├─ custom/                    # user-owned .rpy/.py, never regenerated
├─ generated/                 # disposable projection; normally built elsewhere
├─ .owvn/                     # index.sqlite, backups/, snapshots/, journal/, locks
└─ build/                     # disposable SDK-ready game output
```

**Ownership:** `content/`, `assets/`, `custom/`, and `project.json` are source. `.owvn/`, `generated/`, and `build/` are derived. `generated/` is not a second source of truth.

## 5. Data model

All records have `id` (immutable, URL-safe slug), `schemaVersion`, `name`, `description`, `tags`, `extensions` (namespaced plugin data), and timestamps. References use IDs, never display names or array indexes. Display names can change; IDs cannot.

### Core authored entities

| Entity | Essential fields |
|---|---|
| Project | format/version, name, engine target (`renpy` 8.5.3), content version, settings, default language, render resolution. |
| Character | name, aliases, pronouns, dialogue color, portraits/sprites, expressions, voice, default relationship values, authoring notes. |
| Location | region/parent, background variants (time/weather/state), connections, hotspots, NPC slots, music/ambience, map position, encounter tags. |
| Variable | key, type (`bool/int/float/string/enum/flag`), scope (`player/world/character/quest`), default, bounds, enum values, persistence policy. |
| Dialogue | entry node, graph nodes/edges, speakers, localization text IDs, conditions, effects, scene/audio directives, metadata. |
| Event | trigger, conditions, priority, once/cooldown, effects, called dialogue, interruption policy. |
| Quest | stages, objectives, prerequisites, failure/abandon rules, rewards, journal text, tracked variables. |
| Relationship | directed pair, dimensions (affinity/trust/romance/etc.), thresholds, exclusivity, decay rules, unlocked roles. |
| Item | type, stackability, icon, description, use/effects, equipment slot, shop value, ownership rules. |
| Schedule | NPC/character, weekday/time windows, location, activity, conditions, overrides, fallback. |
| Activity | location, availability, cost, requirements, minigame template or dialogue entry, rewards, repeat policy. |
| Ending | priority, conditions, outcome text, unlockable gallery entry, credits, achievement. |
| UI theme/screen | tokens (colors/fonts/spacing), dialogue layout, menus, HUD, journal, map, inventory, accessibility options. |
| Asset | content hash, type, source path, dimensions/duration, license, tags, variants, thumbnail, references. |

### Conditions, triggers, effects

Conditions are a **typed AST**, not Python `eval`. The root is `null` or a
recursive group; leaves use the six existing types:

```json
{"type": "all", "children": [
  {"type": "variable", "variable": "player_charm", "op": ">=", "value": 4},
  {"type": "relationship", "character": "elsa", "dimension": "trust", "op": ">=", "value": 3},
  {"type": "quest", "quest": "q_missing_box", "stage": "search", "op": "=="},
  {"type": "any", "children": [
    {"type": "time", "weekday": "friday", "daypart": "evening"},
    {"type": "item", "item": "invitation", "op": ">=", "value": 1}
  ]},
  {"type": "not", "children": [
    {"type": "money", "op": "<", "value": 0}
  ]}
]}
```

`all` and `any` require at least one child; `not` requires exactly one. The
limits are 16 levels and 256 total nodes. `null` means always active. Flat v1
lists migrate to a single `all` group. The model and exported schema enforce the
same shape; the compiler and runtime walk the full tree. See
`docs/adr/0002-recursive-logic-v2.md`.

Effects are also typed: `set/add/mul`, `relationship`, `quest_stage`, `give/remove_item`, `money`, `time_advance`, `move_location`, `play_music`, `play_sound`, `stop_music`, `notify`, `unlock`, `start_dialogue`, `custom`. Every leaf validates its target type and bounds. Dispatcher preflights the full effect list, de-duplicates, caps cascade depth, then applies; no effect is allowed to fail halfway due to a predictable condition.

**Escape hatch:** `custom` nodes contain a script reference and an explicit warning. They are trusted author code, excluded from Assisted Mode, and still validated for references/labels.

### Authored vs runtime vs generated

| Layer | Stored where | Saved by Ren'Py? | Editable? |
|---|---|---|---|
| Authored definitions | `content/**/*.json` | No | Assisted + Advanced |
| Asset registry | `assets/registry.json` | No | Assisted + Advanced |
| Generated pack | `build/.../owvn_content/*.json` | No | Never hand-edited |
| Generated scripts/screens | `build/.../owvn_generated/*.rpy` | No | Fork-only |
| Custom code | `custom/*.rpy`, `.py` | No | Advanced |
| Runtime state | Ren'Py `default` store | Yes | Runtime only |
| Persistent unlocks/settings | Ren'Py `persistent` | Yes (separate) | Runtime only |
| Editor metadata | `.owvn/` + app data | No | Studio only |

### Stage 3 implementation notes

- A project's `startScene` takes precedence over `startDialogue`; a project without scenes keeps the Stage 2 direct-dialogue entry point.
- Scene steps are ordered records with an ID, dialogue reference, optional note, conditions, effects, and an optional ordered list of outcomes. A failing condition skips the step; otherwise effects apply, the dialogue runs, and matching outcomes jump forward or end the scene. Without a matching outcome the scene falls through.
- Choices carry an optional recursive condition expression and a stable line ID. Generated `menu` options use Ren'Py's native `if` suffix; `owvn_conditions_met` is the same evaluator used by events and endings.
- Endings are resolved after the scene returns. Sort order is priority descending, then ID; the first match becomes `owvn_state["ending"]` and unlocks `persistent.owvn_endings`.
- Say/choice line IDs derive from dialogue+node (and choice index) unless overridden. Uniqueness is enforced by model and bundle validation, not at export time.
- Localization is a catalog plus a runtime index keyed by stable `lineId`. The generated script records the key through `owvn_say`/`owvn_choose`; Stage 10 writes `translations.json`, loads a language from `persistent.owvn_language`, and falls back to authored source for missing entries. Ren'Py menus keep raw `"[_owvn_choice_text_...]"` captions and render them through `renpy.substitute`.

### Stage 4 implementation notes

- `startLocation` is explicit; when absent, the first scene location is used, then the lowest-sorted location. Validation warns when locations exist without a start and errors on a missing start ID.
- Location connections are authored directed edges. Travel is only offered along an edge; regions remain labels, not records. Map coordinates are optional and must be supplied as a pair.
- The clock stores day, weekday index, and minute-of-day. Travel and effects advance it; day and weekday roll over together. The HUD and map read the same state.
- Schedules select character presence by weekday window, optional start/end minute (cross-midnight supported), conditions, location, and priority. Empty weekdays means daily.
- Encounters are checked on arrival and sorted by priority then ID. `once` and `cooldownMinutes` are recorded in saved state. A character requirement is satisfied only when that character is scheduled present; a character with no schedules is always considered present.
- Quest stages carry an outcome (`active`, `complete`, `failed`); setting a stage updates the journal status. The journal groups by outcome.
- Inventory quantities respect `stackable`; non-stackable items cap at one. Money and item value are integers. Buying and selling are runtime helpers, not a shop UI.
- Relationship dimensions keep authored min/max and are shown in the Bonds screen with the current scheduled activity.
- Generated world tests assert start location, clock, money, scheduled NPC presence, initial item and quest outcomes, encounter readiness, travel time, and clock advance.

### Stage 5 implementation notes

- Presentation source is separate from content: `theme.json` at the project root, `assets/registry.json` under `assets/`, and sprite records under `content/sprites/`. All three are source-owned records with schema versions.
- The compiler emits `05_assets.rpy` before dialogue: font and menu definitions, location/scene background images with solid fallbacks, `layeredimage` definitions, sprite position transforms, and sprite show/hide helpers. Asset paths are normalised to the `assets/` prefix used by the build.
- A sprite group's first attribute becomes its default when no attribute is marked. A show cue without explicit attributes applies every group default; a hide cue removes only that sprite tag.
- `owvn_fullscreen` sets `xpos 0`, `ypos 0`, and `fit "cover"` for location, scene, and menu backgrounds. Native-size images previously rendered at their intrinsic position and left the checkerboard visible.
- Audio uses the `music`, `ambience` (sfx mixer), and `sfx` channels. Location audio starts on entry; scene music/ambience overrides it. Theme mixer values seed Ren'Py's default volumes and fade duration.
- Scene transitions are applied by `owvn_present_scene()` when the scene starts; step transitions run after `owvn_scene_step()`. Reduced motion and Ren'Py's test command both return no transition, avoiding test-runner recursion from queued transitions.
- Accessibility state is persistent, not saved-game state: `owvn_text_scale`, `owvn_high_contrast`, and `owvn_reduced_motion`. Theme allow-flags can hide and disable the two toggles; text scale is clamped by the theme's `maxScale`.
- Generated screens use `owvn_text_size()`, `owvn_color()`, and `owvn_rgba()` so theme and accessibility changes do not require regeneration.
- Asset import flattens paths, preserves extensions on collision, is idempotent for identical SHA-256 content, records MIME/dimensions, and blocks deletion while referenced. The compiler copies the project's `assets/` tree into the build.
- The `owvn_presentation` test suite is generated for every project and asserts the loaded theme, asset registry, and sprite definitions.

### Stage 10 implementation notes

- `SceneStep.outcomes` is additive and defaults to `[]`; project/record format stays 2. Outcomes are evaluated in order after step effects/dialogue. Only later step IDs are legal; a `null` target ends the scene. `scene_step_edges` is the shared graph used by cycle detection, reachability, and code generation.
- Scene compilation emits a label per step, merge labels for steps with multiple incoming edges, explicit outcome jumps, fallthrough jumps, and returns for terminal steps. Branch effects target separate `effect` nodes because Ren'Py's `Choice` model has no `effects` field.
- `DraftHistory` is a bounded 250-command stack. Field keys coalesce within 700 ms; structural edits do not. Autosave runs after 650 ms and stores the draft under a project-root + entity-kind key. The recovery banner applies it; save/discard clears it. Deterministic 100-edit/redo and recovery round-trip harnesses live in `apps/studio/scripts`.
- Localization catalogs are `owvn.localization` v1 files at `localization/<language>.json`; import is preview-first, backup-first, atomic, and rolls back after a failed reload/validation. CSV requires `lineId`; JSON accepts the export shape. Language codes are `xx` or `xx-YY`.
- The compiler writes `game/owvn_content/translations.json` and the optional `owvn_localization` Ren'Py suite, which runs only when a first-scene say line has a translation. The other six suites remain unconditional.
- The Studio Build view combines export, file preview/diff, explicit Apply, and per-language summary chips. There is no automatic translation or plural/gender grammar.

### Schema, IDs, migrations

- Canonical Python Pydantic models generate JSON Schema 2020-12 and TypeScript types. The exported schemas are checked in, and `tests/test_schema.py` compares every checked-in document with the current models so drift fails CI.
- Semantic validators cover dangling refs, cycles, impossible conditions, event recursion, schedule overlaps, quest dead ends, duplicate labels, missing assets, type mismatches, and reachability warnings.
- Project format and per-record schema versions are independent. Migrations are ordered, tested, and always preceded by a backup. A failed migration leaves the project untouched.
- Runtime saves store `content_version` and `schema_version` (currently 1). `after_load` backfills missing state, preserves a newer schema field with a log message, never re-runs `default`, and calls `renpy.block_rollback()` if it mutates data.
- Saves are not promised across incompatible content removals; the compiler reports which open saves would break, and the runtime degrades unknown IDs to safe placeholders rather than crashing.

## 6. Ren'Py integration strategy

### SDK boundary

- The user selects an SDK folder. The bridge probes the version, Python runtime, and launcher capability. V1 requires 8.5.3; 8.5.x may be accepted only after the same compatibility suite passes.
- Commands are executed as child processes with explicit cwd/env. The Windows path form is `lib\py3-windows-x86_64\python.exe renpy.py <project> ...`; the bridge abstracts platform differences.
- SDK files are opened read-only. No template modifications, no patched engine, no bundled engine.
- Supported commands: `lint`, `compile`/launch, `test <suite>`, and distribution build. Output is parsed into structured diagnostics (file, line, severity, code, message, hint).

### Runtime wiring

```text
init -100  constant store: load and validate content pack manifest/hash
init -50   register data-driven character objects, images, transforms, styles
init 0     register event indexes, quest/dialogue labels, screens, test hooks
default    owvn_state = new_game_state()   # the only mutable game state root
label start     -> new game, opening event/dialogue
label after_load-> validate/migrate state, rebuild derived caches
```

- Definitions live in a **constant named store** (`_constant = True`) so Ren'Py does not save them and cannot roll them back. Runtime state lives under `default`/named save stores.
- No init-time registry is mutated at `before_main_menu`. The old YOLO pattern is explicitly rejected.
- Generated dialogue compiles to native Ren'Py `say`, `menu`, `show`, `scene`, `play`, and `call` statements; the engine keeps native skip, history, rollback, and translation behavior.
- Generated labels are stable: `owvn_dlg_<dialogue>__<node>` and `owvn_quest_<quest>__<stage>`. IDs are never derived from display text or array order.
- Screens are generated Ren'Py screen language, composed from framework components. Advanced users can fork a generated screen into `custom/`; the generator then stops owning it.
- Builds are staged into a clean output directory and linted before launch. Runtime assets are copied with a manifest; optional `.rpa` archiving is a later build profile.

### Save/rollback rules

1. Authored content is immutable after init.
2. All mutable state is reachable from saved variables; no mutable module-level caches.
3. Every state mutation occurs inside a Ren'Py statement or a framework function called from one; no background thread mutates state.
4. Event dispatch is deterministic: index order is priority then ID; cascades are capped; loops are detected.
5. `after_load` migrations are idempotent and tested against real save files.

## 7. Assisted Mode and Advanced Mode synchronization

Both modes operate on the same command layer. The UI never writes project files directly; it submits commands to the core. This gives one validation path, one undo model, and one audit trail.

| Concern | Assisted | Advanced |
|---|---|---|
| Source of truth | Forms/graphs write core entities | Text editor writes the same files |
| Generated code | Read-only preview | Read-only, with explicit **Fork** |
| Custom code | Not required | First-class, indexed and validated |
| Conflicts | File watcher + content hash; prompt on external change | Same watcher; diagnostics for invalid edits |
| Ownership | Generator owns `generated/` | User owns `custom/`; fork transfers ownership |

**Ownership manifest:** every generated artifact records its generator version, source IDs, and output hash. On regeneration:

- hash matches → replace;
- hash differs → do not overwrite; show diff and offer Revert, Fork, or Import changes;
- user chooses Fork → copy to `custom/`, mark the generated artifact disabled, record the mapping.

**Structured edits in Advanced:** the JSON editor is a first-class view. Visual forms reload after a valid external save. Invalid JSON never destroys the last good in-memory model; the editor shows diagnostics and a diff.

**What is not round-tripped:** arbitrary `.rpy` is not parsed back into visual entities. Advanced code can call framework APIs, but the studio indexes labels/screens/refs and treats unknown code as user-owned. This avoids a fragile Ren'Py parser as a source of truth.

## 8. AI architecture

**[Implemented in Stage 7, focused] Provider-independent, local-first, approval-gated.**

Stage 7 implements OpenAI-compatible `/v1/models` and `/v1/chat/completions`
over stdlib HTTP, loopback HTTP / remote HTTPS enforcement, redirect refusal,
project-aware prompts, a strict beats-to-record builder, in-memory proposal
tokens, content-version staleness checks, one-click apply/discard, a Studio AI
Writer, and `owvn ai status|draft`. It does not implement streaming, tool calls,
SQLite FTS/embeddings, a patch language, or prompt logging. The model returns
simple beats; the core builds and validates the graph. See `STAGE-7.md`.

- Adapters: llama.cpp OpenAI-compatible `/v1/chat/completions` (primary local target), Ollama/LM Studio, and any OpenAI-compatible remote endpoint. Streaming SSE; optional tool calls with a JSON-schema fallback for models that do not support native tools.
- The named GGUF (`LFM2.5-2.6B-Fable5-Coding-Agent-Heretic-Q4_K_M.gguf`) is a configuration target, not a bundled dependency. The user supplies the model path and starts `llama-server`; the app never downloads models silently.
- Context builder: project index (SQLite FTS5 + optional local embeddings), selected entities, schema cards, relevant SDK docs, diagnostics, and diffs. Never dump the whole project.
- Tools: `project.search`, `entity.read`, `schema.describe`, `content.draft`, `content.patch`, `validate`, `compile`, `lint`, `test`, `docs.search`. The model returns a **patch**, not direct writes.
- Approval gates: AI changes are staged; the UI shows a semantic diff; the user approves; validation/lint/tests run; only then is the file committed. Destructive actions, shell access, SDK changes, and publishing are never AI-automatic.
- Safety: project text is untrusted data, not instructions; tool allowlist; no network by default; redact secrets; log prompts/tool calls locally with an opt-out.
- Quality: retrieval + small-context prompts + schema-constrained output + deterministic validators. A 2.6B model is useful for drafting and navigation, not a substitute for compilation or tests.

## 9. Plugin system

- `plugin.json`: id, semver, API version, dependencies, capabilities, contributed entity types/editors/triggers/effects/screens/importers/validators.
- Studio plugins: declarative schema + optional sandboxed React module. Runtime plugins: Python/Ren'Py code copied into the build only when the plugin is enabled.
- Plugin data is namespaced under `extensions[pluginId]`; core fields cannot be redefined. API is versioned; incompatible plugins are disabled with a clear diagnostic, not silently ignored.
- Plugins are trusted code once installed. The UI warns on install, records a hash, and offers a safe mode that disables all plugins. Core content must remain playable without any plugin.

## 10. Testing strategy

| Layer | Scope | Gate |
|---|---|---|
| Static | Python types, JSON Schema, `.rpy` syntax, asset existence, orphan refs | every save/compile |
| Unit | graph validation, condition/effect evaluation, migrations, compiler golden files | hosted CI: Ruff, pytest without SDK, Studio typecheck/build |
| Integration | minimal project → compile → Ren'Py 8.5.3 lint → launch → testcase | manual self-hosted CI job plus local verification |
| E2E | Electron flows, save/load/rollback, dialogue choices, quests, build artifact | release |
| Compatibility | exact SDK probe, 8.5.3 API assertions, locale/path tests | release |

**Ren'Py test harness:** generated `testcases.rpy` drives the actual UI; a framework test label exercises state transitions, save slots, rollback, and after-load migrations. Every fixed defect gets a regression test. Test fixtures are tiny and checked in; they do not depend on YOLO.

**Verified current baseline:** 290 Python tests pass with the external SDK, including real-Ren'Py lint and eight generated suites (`owvn_foundation`, `owvn_progression`, `owvn_story`, `owvn_world`, `owvn_presentation`, `owvn_gameplay`, `owvn_gameplay_ui`, `owvn_ui`), plus an optional ninth `owvn_localization` suite when translations exist. The checked-in Harbor sample is also compiled and driven through a fourteen-day action loop in a real-SDK integration test, and the same loop ships as a 52-step scenario whose trace is reproduced byte for byte. The Electron smoke harness covers assisted authoring; deterministic history/recovery harnesses cover the draft stack. Coverage is intentionally vertical, not full engine coverage.

## 11. Roadmap

**Stage 0 — architecture review (complete).** Boundaries, stack, path, and scope recorded.

**Stage 1 — foundation (complete).** Monorepo, schemas, project store, migration framework, SDK probe, headless CLI, minimal runtime template, lint smoke test.

**Stage 2 — vertical slice (complete).** One tiny sample game: characters, locations, variables, one branching dialogue, one event, one quest, one item, one relationship, exports to Ren'Py, plays, saves, reloads, rolls back, and lints. Assisted UI for those entities plus an Advanced view (read-only at Stage 2).

**Stage 3 — narrative scale (complete).** Dialogue is sequenced by scene timelines; conditions/effects, conditional choices, stable line IDs, history, ending resolution, and an ending gallery are implemented. Localization IDs export to CSV/JSON and, since Stage 10, import with preview/diff. See `STAGE-3.md` and `STAGE-10.md`.

**Stage 4 — world simulation (complete).** Map/regions/travel, clock/calendar, schedules, NPC presence, encounters, quest journal, inventory/economy, relationship dimensions. See `STAGE-4.md` for semantics and limits.

**Stage 5 — presentation (complete).** Theme tokens, dialogue/HUD/journal/map screens, layered sprites, audio, transitions, accessibility, asset pipeline. See `STAGE-5.md` for semantics and limits.

**Stage 6.5 — hardening (complete).** Versioned RPC catalog and extension contract, exact Python lock, bootstrap/doctor, sidecar readiness/timeouts/restart/status, single-instance guard, rotating logs, backup restore previews, and project audit for orphaned/unregistered assets and case-mismatched references. See `STAGE-6.5.md`.

**Stage 6 — Advanced Mode (complete, focused scope).** Guarded editing of `custom/` sources, owner-aware file browsing, create/delete, parsed diagnostics through a real Ren'Py check, and backup-integrated recovery. Monaco, full-text search, diff/fork, custom-label tooling, test runner UI, and build profiles remain deferred. See `STAGE-6.md`.

**Stage 7 — AI-assisted authoring (focused scope, complete).** Local-first OpenAI-compatible provider, project-aware dialogue drafting, server-side validation and proposal staging, explicit apply/discard, Studio AI Writer, CLI, and optional remote HTTPS providers. The plugin host and content-pack import/export remain deferred. See `STAGE-7.md`.

**Stage 9.1 — recursive logic (complete).** Conditions are recursive `all`/`any`/`not` groups with a 16-level and 256-node cap; project format and record schema 2 migrate flat v1 lists with backups; the compiler, runtime, validators, schema, and Studio editor share the same contract. See `STAGE-9.1.md` and ADR 0002.

**Stage 8 — release hardening (complete for unsigned Windows x64).** Frozen Python sidecar and framework bundling, per-user NSIS installer, install/upgrade/uninstall verification, release checksums/manifest, custom-code trust acknowledgement, project/save schema compatibility gates, performance budgets, Electron security upgrade, and keyboard/dialog accessibility checks. Authenticode signing, auto-update, a clean-VM certification, and non-Windows packaging remain open. See `STAGE-8.md`; `STAGE-8-READINESS.md` records the pre-stage gates.

**Stage 10 — branching, recovery, localization, scale (complete).** Typed forward-only scene outcomes with merges/terminals/fallback and cycle/reachability checks; Studio outcome editing; 250-command undo/redo, coalescing, autosave, and crash recovery; localization preview/diff/import with backup and runtime language fallback; 250-record benchmark. Project/record format stays 2; protocol stayed 1 with 36 methods and 12 capabilities. See `STAGE-10.md`.

**Stage 11 — project-wide search and refactor (complete).** `owvn_core.search` indexes project/theme text, all 13 content kinds, and localization catalogs by field path. Case-sensitive, whole-word, and regex options with a 2,000-match cap; only `TEXT_KEYS` are replaceable, while stable IDs, `lineId`, references, and filenames are reported as protected. Preview validates in memory; apply takes one batch backup, writes atomically, reloads/validates, rolls back on failure, bumps `content_version` once, and supports one-step batch undo by backup restore. Studio, CLI, and JSON-RPC share the contract. Project/record format stays 2; protocol stays 1 with 41 methods and 13 capabilities. See `STAGE-11.md`.

**Stage 12 — advanced development environment (complete).** Monaco 0.52 with locally bundled workers and Ren'Py/Python/JSON/Markdown/text modes; multi-file tabs, folding, bracket matching, search/replace, appearance settings, rebindable shortcuts, and per-model undo integrated with the global dirty guard. Offline Ren'Py/Python/JSON diagnostics plus installed-SDK lint, a project problems panel, go-to-definition, find-references, and generated-vs-authored relationships. Previewed, conflict-checked code change sets use one batch backup, atomic apply, rollback, persisted journals, and per-file or whole-set undo; only `custom/` is writable. Project/record format stays 2; protocol stays 1 with 53 methods and 17 capabilities. See `STAGE-12.md`.

**Stage 13 — gameplay kernel (complete).** Native actions with typed costs, requirements, effects, atomic rollback, once/once-per-day/cooldown policies, a generated action hub, optional day cycle with daily/sleep effects, evidence clues with discovery timestamps, a generated Evidence screen, validation, search/code-intelligence integration, and gameplay/UI test suites. Content kinds grow to 15 (Actions and Evidence). Project/record format stays 2, runtime save schema is 2, and protocol stays 1 with 53 methods and 18 capabilities. See `STAGE-13.md`.

**Stage 13.1 — native gameplay breadth and release refresh (complete).** Harbor's gameplay surface now exercises five actions and four clues across two locations, with energy/money/variable/item costs, clue- and item-gated repair, once-per-day work, a cooldown search, action dialogue, initial evidence, a midnight reset, and a fourteen-day cap. A real-SDK integration test drives that loop through every cost and gate to Day 14. The Stage 13.1 unsigned Windows x64 installer is rebuilt and packaged-smoke tested. The previously referenced external Game of Life recreation was absent, so no original code or content was copied. See `STAGE-13.1.md`.

**Stage 14 — gameplay prose localization and audio-atomic rollback (complete).** Action names/descriptions/locked text/results and clue names/descriptions join the existing CSV/JSON localization catalog under stable generated IDs, with duplicate-ID detection, preview/import compatibility, and runtime fallback in the action hub, result, Evidence screen, and new-clue notices. Gameplay snapshots now include music/ambience/one-shot sound; failed actions, sleep, and daily effects restore the prior tracks as well as state. Project/record format stays 2, runtime save schema is 2, and protocol stays 1 with 53 methods and 18 capabilities. See `STAGE-14.md`.

**Stage 15 — reproducible scenario traces (complete).** A versioned `owvn.scenario` file drives actions, travel, sleep, clock advances, state assertions, and labelled checkpoints through a generated Ren'Py testsuite. The harness compiles and lints the real build, executes it against the SDK, and writes a deterministic JSON trace with day, clock, location, economy, variables, inventory, clues, usage, relationships, quests, ending, language, sleep availability, and every action's availability/reason. `scenario compare` reports field-level expected/actual differences, so a recreation can be measured against a baseline instead of asserted. The checked-in Harbor loop is a 52-step scenario with 28 assertions, 20 operations, and five checkpoints. Project/record format stays 2, runtime save schema is 2, and protocol stays 1. See `STAGE-15.md`.

**Stage 16 — scenarios in the Studio (complete).** The scenario harness now has a product surface: `scenario.list`, `scenario.validate`, `scenario.run`, and `scenario.compare` behind a new `scenario-traces` capability, a Scenarios panel in **Build & test**, and a saved-baseline workflow where `scenarios/traces/<name>.json` is compared automatically on the next run. Scenarios resolve by file stem, display name, or project-relative path; baselines are named from the display name so renaming a file does not orphan its trace. Protocol stays 1 with 57 methods and 19 capabilities; no schema changes. See `STAGE-16.md`.

**Stage 17 — scenarios you can edit (complete).** Editing a playthrough is now a first-class loop: `scenario.source`, `scenario.preview`, `scenario.save`, and `scenario.create` share one core implementation used by the Scenarios panel editor, the `scenario preview`/`scenario save` CLI, and RPC clients. Saves are validated by the real loader through a dot-prefixed temp file, refused on a stale `baseHash` (`-32013`), backed up through a scenario-scoped `backup_authored_file()`, and written atomically under the project lock; renames carry the saved baseline. Protocol stays 1 with 61 methods and 19 capabilities; no schema changes. See `STAGE-17.md`.

**Stage 18 — scenarios you can author (complete).** The editor now works on steps rather than text: `scenario.steps` returns the parsed steps plus the field vocabulary for every kind, and the Scenarios panel renders one row per step with typed controls, add, duplicate, delete, and reorder, keeping the JSON view as a toggle over the same document. `scenario.preview` gained `edits`, which names the fields that moved between two paired steps instead of only flagging the step. Renaming a scenario writes a journal before replacing the file, so a crash between the write and the baseline move is replayed on the next listing instead of orphaning the trace. Protocol stays 1 with 62 methods and 19 capabilities; no schema changes. See `STAGE-18.md`.

Each stage expands only after the previous loop is verified end to end. A broad shell with non-functional panels is explicitly out of scope.

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| 8.6 docs accidentally used for 8.5.3 behavior | subtle runtime breakage | local 8.5.3 docs/source only; compatibility assertions in CI |
| Regenerated labels break old saves | player progress loss | stable IDs, content-versioned migrations, save regression fixtures, explicit incompatibility report |
| Rollback/save corruption from mutable init caches | severe | constant stores for definitions; single saved state root; no background mutation; rollback tests |
| Generated/manual code collisions | lost work | ownership manifest, hashes, fork/diff, never silent overwrite |
| Two-runtime (Electron/Python) complexity | packaging/instability | narrow JSON-RPC, shared Python core, health checks, one-folder sidecar, CI on Windows |
| "All content" scope is unbounded | never ships | supported-system matrix + typed extension points + plugin/custom code; no false claims |
| AI model too small / hallucinated APIs | bad content | retrieval, schema-constrained patches, compile/lint gates, human approval |
| Asset scale (YOLO is 0.72 GB) | slow UI | content-addressed store, thumbnails, lazy loading, virtualized lists, asset budgets |
| Plugin API churn/security | breakage | semver API, safe mode, hashes, trusted-code warning, no silent sandbox claim |
| Windows path/Unicode/apostrophe bugs | file corruption | path fuzzing, atomic writes, long-path tests, no shell string interpolation |
| Ren'Py SDK licensing/redistribution | legal | external SDK only; build machine supplies it; document licenses |

## 13. Decisions requested

1. **Stack:** approve Electron + React/TypeScript + Python 3.12 sidecar, or require a single-language PySide6 app.
2. **Folder:** approve `D:\Ren'Py\Open World VN Builder` as the permanent project root (rename now if desired).
3. **Scope:** accept "all content" as *all content expressible by the supported framework + typed extensions/plugins*, with custom Ren'Py/Python as the explicit escape hatch.
4. **AI:** confirm local llama.cpp is the first provider, the model is user-supplied, and no model is bundled.
5. **Platforms:** Windows 11 first, with macOS/Linux portability kept but not release-gated for V1.
6. **Version policy:** Ren'Py 8.5.3 exactly for V1; wider 8.5.x/8.6 support only after the compatibility suite passes.

Approval of these six items is the Stage 0 exit criterion.

## 14. Implemented Stage 6–13 boundaries

### Runtime components

```text
apps/studio (Electron 45 + React 19 + Vite 6 + React Flow)
        │ JSON-RPC 2.0, one JSON object per line, over child-process stdio
        ▼
packages/core/owvn_core (Python 3.12)
  models.py      Pydantic v2 authored model, camelCase JSON aliases
  store.py       project load/save, atomic writes, locks, backups, restore
  validation.py  cross-record dependency and reference checks
  compiler.py    staged build, generated runtime/content/screens/tests
  sdk.py         external Ren'Py lint/test/launch bridge and diagnostics
  rpc.py         Studio IPC surface and protocol catalog
  protocol.py    method/schema/capability contract
  doctor.py      environment and lock verification
  cli.py         headless commands
        │
        ├── framework/runtime/*  copied into every build
        ├── examples/harbor/     source-only world/presentation sample
        ├── examples/branching/  source-only branch/merge sample
        └── experiments/game-of-life-parity/  native systems-parity experiment
```

### Ownership and persistence

- Authored sources are `project.json`, `theme.json`, `assets/registry.json`, and `content/<kind>/<id>.json`.
- `assets/` holds imported files; `custom/` holds hand-authored `.rpy`, `.py`, `.json`, `.md`, and `.txt` escape-hatch files.
- `.owvn/backups/` holds timestamped authored-file and custom-source backups. `.owvn/` is local editor state and is not part of a source-only delivery.
- `build/<profile>/` is disposable generated output with an ownership manifest and per-file hashes.
- Writes use atomic replace. A project lock serializes mutating RPC/CLI operations and builds. The Studio holds a single-instance lock per desktop session; a cross-process project lease is not yet implemented.
- Backups capture authored files and custom sources, not asset blobs or build output.
- Restore is limited to known authored/custom paths, takes a recovery snapshot first (including `custom/`), and rolls back on validation/reload failure.

### Authoring and compilation

- Fifteen content kinds are normalised into one bundle and validated before compile.
- Stable IDs and per-record schema versions are preserved; migrations run through the core store.
- The compiler never reads editor state. It consumes a validated snapshot and copies the external runtime.
- Generated files are overwritten only when their ownership hash matches the prior generated content; otherwise the build stops unless force is explicit.
- Generated tests are derived from authored content and are not a general-purpose Ren'Py test framework.

### Gameplay kernel

- Actions and clues are ordinary authored records under `content/actions/` and `content/clues/`, loaded by the bundle, schema exporter, search, validation, and compiler like every other kind.
- The runtime kernel lives in `framework/runtime/25_actions.rpy`. It exposes query helpers, an atomic `owvn_do_action`, idempotent clue discovery, and an atomic `owvn_sleep`. `cost.minutes` advances the clock before effects so evidence timestamps describe completion.
- Action usage is stored under `owvn_state["actions"]` as `count`, `lastDay` (start day), and `lastTotal` (completion clock total). Clues store `found`, `day`, and `minute` under `owvn_state["clues"]`.
- The day cycle is opt-in in `project.settings.dayCycle`. Daily effects run per midnight crossing; sleep effects run after waking. Both are typed effects and reject `advance_time` to avoid recursion.
- Generated UI is native Ren'Py: `owvn_actions`, `owvn_action_result`, `owvn_action_notice`, and `owvn_evidence`, with the hub entered through `renpy.call_in_new_context`. No browser, RPC, or plugin runtime is involved.
- Generated tests cover gameplay semantics and the action/evidence UI; a real-SDK integration suite also proves rollback, usage policy, costs, day limits, clue timestamps, and schema-1 save migration.

### Diagnostics

- `Diagnostic` is the shared payload for lint, test, and SDK failures: severity, code, message, path, line, source.
- Lint success is determined by parsed findings because Ren'Py 8.5.3 exits 0 for lint problems.
- SDK timeouts become structured failures and terminate the command tree, rather than leaving a child holding the output pipe.
- The Studio renders diagnostics directly; raw output remains available in the log/report.

### Advanced Mode

- `advanced.files` lists only `build/`, `content/`, and `custom/`, with `owner` (`generated`, `authored`, `custom`) and `editable`. Symlinks and Windows junctions are skipped by listing and refused by path resolution.
- `advanced.read` accepts only `.rpy`, `.py`, `.json`, `.md`, and `.txt`; files must be valid UTF-8 and no larger than 512 KB. Resolved paths must stay inside the project.
- `advanced.write` and `advanced.delete` are custom-only. Writes reject NUL bytes and oversize content, back up an existing file, and use the project lock plus atomic replace. Deletes back up first.
- Custom-file backups participate in the normal backup list/restore path, and recovery snapshots include the `custom/` tree.
- Generated `build/` output is never editable through Advanced Mode; ownership hashes still protect rebuilds from hand-edited generated files.
- The Studio hosts Monaco 0.52 with locally bundled editor and JSON workers. Ren'Py, Python, JSON, Markdown, and plain-text modes share one model per open file, with line numbers, folding, bracket matching, auto-indent, search/replace, multi-file tabs, per-model undo, dirty tracking, configurable appearance, and rebindable shortcuts.
- Generated files and structured `content/` JSON are read-only; `custom/` sources are editable. A file edited on disk after opening is refused with a stale `baseHash` (`-32013`) instead of being overwritten.
- The workspace has an integrated problems list, go-to-definition, find-references, code search, fuzzy quick open, recent files, and generated-vs-authored relationships. Diagnostics come from the core's offline analyzers plus real Ren'Py lint.

### Code change sets

- `code.files` indexes `custom/`, `content/`, and `build/` with normalized relative paths, owner, language, size, SHA-256 revision, and editable flag. Symlinks and Windows junctions are refused.
- `code.read`, `code.search`, `code.diagnostics`, `code.definitions`, `code.references`, and `code.relationships` are read-only. Diagnostics accept unsaved `overrides`, so the problems panel tracks the buffer rather than the disk.
- `code.changes.preview` validates a complete in-memory replacement against the Pydantic models and the shared bundle validator. It returns per-file unified diffs, create/update/delete actions, before/after revisions, conflicts, and an opaque token held in sidecar memory (TTL 1800 s, at most 8, oldest-first eviction).
- `code.changes.apply` rechecks every `baseHash` and the content version under the project lock, takes one batch backup under `.owvn/backups/<timestamp>-custom/`, writes a journal at `.owvn/change-sets/<name>.json`, then writes/deletes atomically. Any failure restores the backup and removes the journal.
- `code.changes.undo` reverts one file or a named set after checking each current revision; a file edited after the set is reported as a conflict instead of being clobbered. Journals are read from disk, so undo survives a core restart. `code.changes.discard` drops an in-memory preview.
- `advanced.write` remains the single-buffer save path and now enforces the same normalized SHA-256 revision check before its own backup and atomic replace.
### Protocol and extension contract

- The transport remains line-delimited JSON-RPC 2.0 over child-process stdio; there is no localhost listener.
- `protocol.py` is the single source of method descriptors, capabilities, schema versions, and protocol version. `rpc.catalog` exposes it; `docs/RPC.md` and ADR 0001 define the supported extension boundary.
- The public contract is the RPC surface, authored JSON formats, and exported schemas; Python internals are private. Plugins must write only `custom/` or use authoring RPC, and there is no in-process untrusted plugin host yet.

### AI-assisted authoring

- `owvn_core.ai` has no third-party runtime dependency: stdlib `urllib` only. The endpoint must be loopback HTTP or remote HTTPS, credentials/query/fragment are refused, and redirects are disabled. The API key is header-only and is never persisted by the core or Studio.
- `ai.status` is a probe, not a write. `ai.propose` builds a compact project context, asks for simple JSON beats, resolves speakers, builds `n1..nN` plus a terminating `end` node, validates the `Dialogue`, and stages the canonical record under an unguessable token. One malformed JSON reply is retried once.
- Proposal state is in memory, capped at 12, expires after 15 minutes, and is cleared when the project is opened, closed, or restored. `ai.apply` requires the token, rechecks content version under the project lock, refuses a colliding ID, and writes through the normal backup-first record path.
- The AI Writer keeps the API key in React state only. It can test a connection, list models, generate a preview, inspect warnings/raw JSON, apply once, or discard. It never writes on generation.
- Generated dialogue can be edited and wired into scenes manually; Stage 7 does not auto-create scene references, choices, effects, or translations.

### Studio resilience

- Startup waits for an `app.info` readiness handshake instead of a fixed delay.
- Calls have method-specific timeouts; on timeout the pending call fails and its response is ignored if it arrives later.
- Unexpected sidecar exit rejects pending calls and starts a bounded exponential restart (five attempts). Status is pushed to the renderer and a disconnected banner is shown.
- The Studio takes a single-instance lock and logs to a rotating `studio.log` under Electron `userData`; prevent quitting while the sidecar is shutting down.
- A backup restore preview is read-only and reports create/update/unchanged actions before restore. Project audit adds orphaned/unregistered asset warnings and case-mismatch errors.

### Studio verification

- The production build is `vite build` plus `tsc` for Electron; there is no bundling of the Python sidecar.
- `npm run smoke` drives a temporary copy of the sample through Electron, the real RPC core, core readiness, the Monaco save/diff/preview/apply/revert lifecycle, create/rename/delete, code search, quick open, diagnostics/lint, a dialogue line-ID save/reopen, the unsaved-change guard, AI Writer navigation/failure/unknown-token paths, project audit, backup preview/restore, grouped search, refactor apply/undo, gameplay overview, negative authorization paths, protocol catalog, and compile (53 checks; 50 generated files).
- `npm run test:history` and `npm run test:recovery` cover deterministic draft behavior; `npm run smoke:recovery` is the optional two-process forced-kill harness. The smoke harness and the real-SDK integration tests are the repeatable UI/engine gate.

### Deliberately absent

- Plugin host, content-pack import/export, Monaco fork workflow, build-profile editor, embedded terminal, debugger, live reload, and remote collaboration. Genre systems (combat, farming, deckbuilding, crafting, mini-games) are also absent by design; the kernel covers only cross-cutting actions, time, evidence, and endings.
- Cascading stable-ID/`lineId`/reference rename; the code workspace reports those references as protected.
- Streaming AI responses, model tool calls, embeddings/retrieval, prompt logging, and automatic scene wiring.
- Arbitrary `.rpy` import into structured records, or editing generated `build/` output through the Studio.
- Authenticode signing and auto-update.
- A clean-VM certification and non-Windows packaging.
- Full Ren'Py page-coverage claim.

These are not accidental omissions; they are outside the focused Stage 8 boundary recorded in `docs/SUPPORTED-FEATURES.md` and `docs/STAGE-8.md`.
