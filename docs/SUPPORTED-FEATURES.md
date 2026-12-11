# Supported features

**Product version:** 0.1.0  
**Engine target:** Ren'Py 8.5.3 (exact; the SDK is external)  
**Status:** Stage 13, Stage 13.1, and Stage 14 complete. The Stage 14 unsigned Windows x64 build is the current release baseline; Authenticode signing is not implemented.

This page is the support boundary for the current build. It is deliberately narrower than the long-term architecture proposal. If a behavior is not listed here, treat it as unsupported until a stage document says otherwise.

## Project lifecycle

| Capability | Status |
| --- | --- |
| Create a project headlessly or in the Studio | Supported |
| Open, validate, compile, lint, test, launch | Supported |
| Stable string IDs for projects and every content record | Supported |
| JSON Schemas for the authored model | Supported |
| Per-record schema versions and project format version | Supported |
| Forward migrations for prior authored formats | Supported, with backup-first behavior |
| Source/build separation | Supported |
| Automatic recovery snapshots and restore | Supported (Stage 5.5) |
| Read-only backup restore preview | Supported (Stage 6.5) |
| Project-wide search and previewed refactor | Supported (Stage 11) |
| Monaco code workspace, diagnostics, navigation, and previewed change sets | Supported (Stage 12) |
| Project audit for orphaned/unregistered assets | Supported (Stage 6.5) |
| Exact dependency lock, bootstrap, and environment doctor | Supported (Stage 6.5) |
| Standalone NSIS installer (Windows x64) | Supported, per-user; unsigned |
| Code signing / auto-update | Not yet |
| Git integration or built-in version control | Not yet |

## Authoring kinds

Fifteen record kinds are authored, validated, stored, and compiled:

1. Characters
2. Locations
3. Variables
4. Dialogues
5. Events
6. Quests
7. Items
8. Relationships
9. Scenes
10. Endings
11. Schedules
12. Encounters
13. Actions
14. Clues
15. Sprites

Every kind has a form editor in Assisted Mode. Dialogues additionally have a graph and node inspector. Scenes have an ordered timeline. Events, encounters, endings, scene steps, choices, and schedules use structured condition/effect rows.

### Dialogue

- Say, choice, jump, effect, and end nodes.
- Stable node IDs, entry node, next/target links, choice conditions, choice effects, per-line localization IDs, speaker, text, sound, and sprite cues.
- Visual graph with persisted node positions under `extensions.studio.positions`.
- Save/reopen round-trips preserve camelCase authored fields; line IDs use `lineId` in the Studio and `lineId` in JSON.
- A dialogue must keep at least one node.

### Scenes and endings

- Scene steps run in timeline order; a step's conditions gate that step, and effects apply before its dialogue runs.
- Scene `location` is optional; when absent the runtime keeps the current location.
- Ending resolution is deterministic: priority descending, then ID. The first matching ending unlocks the gallery entry.

### Gameplay kernel

- Actions are declarative records with locations, category, order, conditions, effects, result text, and a preferred locked reason.
- Costs support minutes, money, generic variables, and items. Cost types and references are validated before build, and costs are preflighted before any mutation.
- Action execution is atomic: a snapshot of runtime state, variables, relationships, clock, inventory, evidence, and music/ambience is restored if any step fails. Sleep and daily effects use the same snapshot.
- Usage policies support once-only, once-per-day, and completion-based cooldowns.
- Evidence clues carry category/order, may start discovered, and record discovery day/minute. The generated Evidence screen groups found clues.
- The day cycle is optional (disabled by default) with wake time, final day, typed sleep conditions, daily effects on midnight crossings, and sleep effects after waking. Recursive `advance_time` in daily/sleep effects is rejected.
- Actions and evidence have generated screens, generated gameplay/UI test suites, search/code-intelligence integration, and a Studio workspace.
- There is no general plugin host, arbitrary effect code, real-time simulation, or autonomous NPC action planner.

### World simulation

- Directed location connections define travel; regions are labels, not separate records.
- Clock stores day, weekday, and minute-of-day; cross-midnight schedules are allowed.
- A character with no schedule is treated as present for encounter checks.
- Quest stages carry `active`, `complete`, or `failed` outcomes.
- Inventory respects `stackable`; money and item values are integers.
- Relationships have authored dimensions and min/max bounds.

## Presentation

| Feature | Status |
| --- | --- |
| Theme colour tokens (11) | Supported |
| Typography sizes, spacing, text scale, font asset | Supported |
| Scene/dialogue/menu transitions and duration | Supported |
| Music, SFX, voice volumes and fade | Supported |
| Accessibility allow-flags, defaults, content notes | Supported |
| Menu background | Supported |
| Layered sprite definitions and per-line sprite cues | Supported (static layers) |
| Location/scene backgrounds | Supported |
| Image asset preview and audio playback in the Studio | Supported (Stage 5.5 audio preview) |
| Live in-game theme preview / contrast checker | Not yet |
| Sprite animation or ATL timeline authoring | Not yet |

Fullscreen backgrounds use `fit "cover"`; images whose aspect ratio differs from the project are cropped rather than letterboxed.

## Assets

- Import copies a file into `assets/`, hashes it with SHA-256, records MIME/size/image dimensions, and registers it in `assets/registry.json`.
- Identical content is idempotent; filename collisions keep the extension.
- Registered paths are relative to `assets/`. The compiler also accepts and normalizes a leading `assets/`.
- Deletion is blocked while the asset is referenced by authored content or the theme.
- Image and audio previews are available in the Studio. Preview payloads are capped at 12 MB.
- Builds copy the project's whole `assets/` directory. There is no transcoding, resizing, thumbnail cache, or archive packing.

## Conditions and effects

Conditions are typed recursive Boolean expressions. A record's root is either
blank (always active) or a group:

- `all` — every child must pass (at least one child)
- `any` — at least one child must pass (at least one child)
- `not` — its single child must fail (exactly one child)

Groups nest up to 16 levels and 256 total nodes. Leaves use the seven
existing types:

- variable comparison
- quest stage
- item count
- relationship dimension
- clue found / not found
- time (weekday and/or daypart)
- money

The Studio exposes an accessible nested group builder with add/remove,
operator changes, and a readable summary. Legacy flat v1 lists migrate to a
single `all` group; new writes use the canonical group shape. Validation and
project audit point at the failing leaf inside the tree.

Supported effects: set/add variable, set quest stage, give/remove item, change relationship, discover clue, advance time, change money, play music, play sound, stop music.

Effects do not run scripts or call arbitrary Ren'Py labels from the structured editor.

## Localization

- Every say/choice line receives a stable localization ID, with optional manual override.
- Action names, descriptions, locked text, and result text plus clue names and descriptions receive generated stable IDs (`owvn_action_<id>_<field>`, `owvn_clue_<id>_<field>`). Duplicate IDs across dialogue and gameplay prose are rejected at export.
- Export writes CSV and JSON catalogs with optional `field`/`recordId` metadata and a `lineCount` summary.
- Preview/import validates missing, extra, duplicate, changed, and invalid rows, then applies backup-first with rollback.
- Translated dialogue, choices, and gameplay prose are injected at runtime by stable `lineId`; an incomplete catalog falls back to the source language. Action categories and generated UI chrome are not localized.
- Search & refactor includes localization document text in its scope.

## Search and refactor

| Capability | Status |
| --- | --- |
| Search project name, theme name, all 15 content kinds, and localization catalogs | Supported |
| Grouped results by document/field with counts and truncation state | Supported |
| Case-sensitive, whole-word, and regular-expression queries | Supported |
| Scope selection by project/theme/content kind/localization | Supported |
| Protected-field reporting (ids, `lineId`, references, filenames) | Supported |
| Preview diff with validation issues | Supported |
| Backup-first batch apply; one `content_version` bump | Supported |
| Single batch undo via backup restore in the Studio | Supported |
| CLI and JSON-RPC parity with Studio | Supported |
| Rewriting stable IDs, `lineId`, references, or filenames | Not supported by design |
| Refactoring `custom/` Ren'Py/Python sources | Not supported |
| AI-generated mass edits | Not yet |

Limits: queries are capped at 500 characters, replacements at 8,000 characters, and matches at 2,000. A truncated search is non-applicable. Empty queries, empty regex matches, and invalid regexes are rejected. Preview tokens are process-local, expire after 15 minutes, and are invalidated by project/AI/backup changes. Apply rechecks the content version under the project lock.

## AI-assisted authoring

| Capability | Status |
| --- | --- |
| OpenAI-compatible `/v1/models` and `/v1/chat/completions` | Supported |
| Loopback HTTP and remote HTTPS endpoints | Supported |
| API key header and `OWVN_AI_API_KEY` fallback | Supported |
| Redirects, URL credentials, query strings, and fragments | Refused |
| Project-aware dialogue prompt and compact context | Supported |
| Model JSON beats to validated dialogue graph | Supported |
| One automatic retry for malformed JSON | Supported |
| Staged proposals, 15-minute TTL, content-version check | Supported |
| Explicit Apply/Discard in Studio and `--apply` CLI | Supported |
| Streaming, tool calls, embeddings, retrieval, prompt log | Not yet |
| Choices, scene wiring, sprites, effects, or translation generation | Not yet |

Generated dialogues are linear say chains plus an `end` node. The model may
not invent characters, assets, effects, or targets. Unknown speakers become
narrator lines with a warning. Providers are described further in
`docs/STAGE-7.md` and `docs/RPC.md`.

## Reproducible scenarios

| Capability | Status |
| --- | --- |
| Versioned `owvn.scenario` JSON (setup, action, travel, sleep, advance, assert, checkpoint) | Supported |
| Strict validation: unknown fields, duplicate labels, invalid IDs, bad comparisons | Supported |
| Generated scenario testsuite plus a stable JSON trace per step and checkpoint | Supported |
| Real-SDK run: compile, lint, and execute in one command | Supported |
| Trace comparison with field-level expected/actual differences | Supported |
| CLI `scenario list`, `validate`, `run`, and `compare`, with `run --save-baseline` | Supported |
| Saved baseline per scenario with automatic comparison on the next run | Supported |
| RPC `scenario.list`, `scenario.validate`, `scenario.run`, `scenario.compare` | Supported |
| Studio Scenarios panel: select, validate, run, save baseline, compare, inspect failures | Supported |
| RPC `scenario.source`, `scenario.preview`, `scenario.save`, `scenario.create` | Supported |
| Editing scenarios in the Studio: live validation, change count, backup on save, rename warning | Supported |
| RPC `scenario.steps`: parsed steps plus the editor vocabulary for every step kind | Supported |
| Step editor: one row per step with typed fields per kind, add, duplicate, delete, reorder | Supported |
| JSON toggle for the same document, so hand-written fields stay reachable | Supported |
| Per-field change detail in preview (`edits`: step, kind, field, before, after) | Supported |
| Rename journal replays an interrupted baseline move on the next listing | Supported |
| CLI `scenario preview` and `scenario save` (file or stdin), starter template | Supported |
| Drag-and-drop step reordering, undo history in the editor, or saving an invalid draft | Not yet |
| Grid or cellular-automaton simulation primitives | Not supported by design (use `custom/`) |

Traces record day, minute, weekday, location, money, variables, inventory, clues, action usage, relationships, quests, ending, language, sleep availability, and the availability and reason of every action. Two runs of the same scenario produce byte-identical traces, so an external recreation can be compared against a recovered baseline instead of being declared verified by assertion.

## Studio

- Electron desktop shell with a React/TypeScript renderer.
- Project overview, AI Writer, Search & refactor, 15 content workspaces, presentation, build/test, and a Monaco-backed Advanced code workspace.
- All writes go through the Python core over line-delimited JSON-RPC 2.0 on stdio. No localhost HTTP listener.
- RPC protocol version 1 exposes a catalog of methods, schema versions, and capabilities; `docs/RPC.md` and ADR 0001 define the extension boundary.
- Mutating RPC calls and builds are serialized with a project lock. The desktop app holds a single-instance lock, but a cross-process project lease is not yet implemented.
- Startup waits for a core readiness handshake; calls time out per method, pending calls fail cleanly on exit, and the sidecar restarts with bounded backoff. Core status is shown in the studio and logged to a rotating file.
- Unsaved edits prompt before project open, view changes, refresh, entity selection, theme replacement, and closing the window. New records count as dirty until saved.
- The Electron shell enables renderer sandboxing, denies new windows and renderer navigation, validates that IPC comes from the main frame, restricts core method names, and ignores development overrides in packaged builds.
- The packaged app runs a frozen Python sidecar with a bundled `framework/`; Python, Node.js, and the Ren'Py SDK are not required for create/validate/compile/audit.
- Custom `.py`/`.rpy` files under `custom/` require a Studio trust confirmation before lint, tests, or launch; the RPC core rejects those calls without the matching acknowledgement, and the CLI requires `--trust-custom-code`.
- Project format/schema and runtime save-schema versions are checked; newer project formats are rejected before any write, and newer saves are logged and left unchanged rather than migrated backward.
- Development builds permit Vite HMR origins in the CSP; production builds allow `connect-src 'self'` only.
- Assisted Mode requires no coding.
- Advanced Mode lists build, content, and custom files with an owner/editable badge. Generated `build/` output and structured `content/` JSON stay read-only; files under `custom/` are editable.
- The Studio discovers the repository virtual environment automatically; `OWVN_PYTHON` can override it.
- A permanent 50-check Electron smoke harness covers keyboard skip/dialog behavior, navigation, core readiness, AI Writer navigation/failure paths, the Monaco workspace (save, diff, preview, apply, revert, create, rename, delete), code search, quick open, diagnostics/lint, a dialogue line-ID save/reopen, the unsaved-change guard, audit, backup preview/restore, grouped search, refactor apply with a backup, one-step batch undo, negative authorization paths, protocol catalog, and compile (`npm run smoke`).

## Advanced Mode

- Read-only viewer for generated build output and authored content.
- Editor for hand-written `.rpy`, `.py`, `.json`, `.md`, and `.txt` files under `custom/`.
- Line-numbered editor with unsaved-change prompts, reload, `Ctrl+S`, create, and delete.
- **Check with Ren'Py** saves, compiles, runs lint through the external SDK, and renders parsed diagnostics with file/line.
- Writes are limited to `custom/`, resolved inside the project, UTF-8 only, and capped at 512 KB. NUL bytes and unsupported suffixes are rejected. Symlinked/junction paths are refused.
- Existing custom files are backed up before overwrite or delete; backups can be restored from the regular backup panel.
- Monaco 0.52 with locally bundled workers, Ren'Py/Python/JSON/Markdown/text modes, line numbers, folding, bracket matching, auto-indent, search/replace, multi-file tabs, and configurable appearance.
- Offline diagnostics plus authoritative Ren'Py lint, a project problems panel, go-to-definition, find-references, and generated-vs-authored relationships.
- Previewed multi-file change sets with unified diffs, one batch backup, atomic apply, stale-revision conflicts, and per-file or whole-set undo. Journals survive restarts.
- Project-wide code search, fuzzy quick open, recent files, and rebindable shortcuts.
- No fork workflow, build-profile editor, embedded terminal, debugger, or live reload. Search/refactor remains a separate view and never rewrites `custom/` sources or stable IDs.

## Code intelligence and change management

| Capability | Status |
| --- | --- |
| Monaco editor with Ren'Py/Python/JSON/Markdown/text modes | Supported |
| Multi-file tabs, dirty tracking, per-model undo, save with `baseHash` revision check | Supported |
| Safe create, rename, and delete under `custom/` with backups and in-app confirmation | Supported |
| Offline Ren'Py/Python/JSON/Markdown diagnostics with file/line/column/severity/source | Supported |
| Ren'Py lint through the real SDK, parsed into clickable diagnostics | Supported |
| Project diagnostic panel, go-to-definition, find-references, unresolved labels/assets | Supported |
| Generated-vs-authored relationships and read-only root filtering | Supported |
| Unified diffs for one file or a multi-file change set | Supported |
| Preview-only plans, conflict detection, one batch backup, atomic apply, rollback | Supported |
| Per-file or whole-set undo; persisted journals survive a core restart | Supported |
| Project-wide code search, quick open, recent files, rebindable shortcuts | Supported |
| Writing `content/`, `build/`, or files outside the five custom suffixes | Refused |
| Renaming stable IDs, `lineId`, references, or filenames | Refused by design |
| Embedded terminal, debugger, live reload, Monaco fork workflow | Not yet |

Limits: previewed change sets are capped at 4 MB, editor files at 512 KB, search at 500 matches, and project diagnostics at the shared file caps. Preview tokens are memory-only, expire after 30 minutes, and hold at most 8 outstanding entries. Applying rechecks every `baseHash` under the project lock. Advanced diagnostics are heuristic; Ren'Py lint remains authoritative.
## Diagnostics and ownership

- Ren'Py lint output is parsed into `{severity, code, message, path, line, source}` diagnostics.
- Ren'Py 8.5.3 exits `0` even when lint reports problems; the parsed report, not the exit code, determines `ok`.
- Test tracebacks are parsed into a file/line diagnostic with the exception message.
- SDK timeouts return a failed result with a structured diagnostic instead of an unstructured crash.
- Generated files carry ownership hashes. Rebuilding over a hand-edited generated file stops unless `--force` is explicit.
- Builds are staged atomically and include a manifest.

## Backups

- Every authored write and every refactor batch takes a timestamped backup under `.owvn/backups/`.
- `owvn backup list` and **Build & test → Backups & recovery** list newest first with reason, time, files, and size.
- `backup.preview` / `owvn backup preview` compares each backed-up file to the current project without writing; the studio shows create/update/unchanged before restore.
- Restore validates the backup name, restricts paths to authored sources (`project.json`, `theme.json`, `assets/registry.json`, `content/<kind>/*.json`, `localization/<language>.json`), creates a recovery snapshot, reloads the project, and rolls everything back on failure.
- A restore can be scoped to selected files with `--file`.
- Restoring an older backup restores every file in that backup; it is not a three-way merge.

## Explicit non-goals for this stage

- Full Ren'Py language coverage or arbitrary `.rpy` parsing back into visual records.
- Save/load compatibility across incompatible content removals.
- Shops, negotiation, pathfinding, diagonal movement, or sprite animation editing.
- Renaming stable IDs, line IDs, references, or filenames through search/refactor.
- Refactoring hand-written `custom/` sources or AI-generated mass edits.
- In-process untrusted plugins and content-pack import/export. The versioned extension contract exists, but the plugin host does not.
- Authenticode signing, auto-update, a clean-VM certification, and non-Windows installers. The Stage 14 installer is unsigned and Windows x64 only.
- AI streaming, tool calling, embeddings/retrieval, automatic scene wiring, or generated choices.
- A full visual compositor for sprite layers.

## Related documents

- `docs/MANUAL.md` — hands-on usage.
- `docs/STAGE-14.md` — gameplay-prose localization, audio rollback, verification, and current release evidence.
- `docs/STAGE-13.1.md` — native gameplay breadth, fourteen-day loop, harness robustness, and release evidence.
- `docs/STAGE-13.md` — gameplay kernel contract, semantics, and limits.
- `docs/STAGE-12.md` — code workspace, diagnostics, navigation, change-set contract, and Stage 12 release evidence.
- `docs/STAGE-11.md` — search/refactor contract and Stage 11 release evidence.
- `docs/STAGE-8.md` — release engineering, installer evidence, security/accessibility review, and remaining limits.
- `docs/STAGE-7.md` — AI-assisted authoring scope, provider contract, verification, and limits.
- `docs/STAGE-6.5.md` — hardening scope, verification, and residual limits.
- `docs/RPC.md` — protocol catalog, errors, and extension boundary.
- `docs/STAGE-5.5.md` — hardening scope, verification, and limits.
- `docs/ARCHITECTURE.md` — boundaries and implementation notes.
- `docs/RENPY-8.5.3-COVERAGE.md` — SDK compatibility checklist.
