# YOLO Prototype Audit

**Target read-only.** `D:\Ren'Py\You only live once` was inspected and copied to a scratch directory for lint/launch tests. The original project was not modified. **SDK:** `D:\Descargas\Descargas\renpy-8.5.3-sdk`.

Labels: **[Verified]** directly inspected or executed; **[Inference]** follows from code/behavior but not separately proven; **[Recommendation]** proposed for the new product.

## 1. What was measured

| Item | Result | Evidence |
|---|---|---|
| Project size | 0.72 GB, 668 files | filesystem scan |
| Ren'Py scripts | 19 `.rpy` files, ~9,271 lines | `game/` scan |
| Runtime catalog | 290 assets, 6 characters, 63 events, 72 locations, 61 quests, 42 variables, 4 items, 5 schedule rules, 10 schedule schemes | `game/editor_content_catalog.json` summary |
| Lint | exit 0; 40 dialogue blocks, 719 words, 4,123 characters, 31 menus, 7 images, 32 screens | Ren'Py 8.5.3 lint report |
| Python tests | 43 tests pass in 0.239 s | `companion_editor/test_content_model.py` under Python 3.12 |
| Startup | reached main menu; no new traceback | copied project, smoke launch under 8.5.3 |
| Ren'Py save/load test suite | none checked in | only one `test_*.py`; no `testcases.rpy` |

## 2. Architecture as implemented

```text
Tkinter companion editor (app.py, guided_editors.py)
  -> editable JSON project (format v7)
  -> validation/export (content_model.py, authoring format v2)
  -> game/editor_content.json + content_report.json
  -> Ren'Py before_main_menu loader
  -> mutates catalog/registries, then runs the game
```

**[Verified]** `game/content_catalog.rpy` is both the runtime catalog snapshot and the authored-content loader. It starts at `init 20` (line 9), builds a read-only developer view, and at runtime calls `editor_apply_authored_content()` from `label before_main_menu` (lines 1706-1707).

**[Verified]** The loader checks format/version/report/hash, validates source structure, applies locations, schedules, quests, events, items, characters, relationships, variables, and then calls `editor_validate_content()`. On failure it restores a large set of copies (lines ~1522-1665).

**[Verified]** The editor project is format `you-only-live-once-editor-project`, version 7 (`content_model.py` lines 16-20); the export is `you-only-live-once-authored-content`, version 2. Migrations from versions 1-6 exist (lines 991-1028), but they are ad-hoc Python migrations, not schema-driven.

## 3. What is genuinely good

- **Content breadth proves the domain.** The catalog already models locations with time variants, schedules, quests, events, relationships, variables, items, and 290 assets. It is useful evidence for entity shape and validation rules.
- **Validation is taken seriously.** Export is blocked on validation; the report is written separately; the last good export is preserved. `write_authoring_export` stages both files, backs up originals, and rolls back on failure (`content_model.py` lines 1222-1281).
- **Export is content-hashed.** Metadata and report share an `export_id` derived from canonical JSON; the loader rejects mismatches (`content_catalog.rpy` lines 1132-1135).
- **The editor has real authoring aids.** Tree browsers, validation panel, guided condition/effect dialogs, backup/restore, and explicit “what this means” copy are better than raw JSON.
- **The runtime has useful safety checks.** It validates save-referenced quest stages/locations before replacement and refuses incompatible exports (lines ~1515-1520).
- **The YOLO game is a useful compatibility fixture.** It exercises menus, screens, images, saves, and a large data set; it is not a toy project.

## 4. Structural problems that should not be copied

### 4.1 Definitions and runtime state are coupled

`editor_content_catalog()` reads `store.characters` (lines 258-280), which is save-backed runtime state, and labels values as runtime snapshots. The catalog is therefore partly a definition export and partly a save snapshot. A definition edit, a save, and a rollback can disagree.

**Impact:** the editor boundary is not stable; generated data can encode a particular save's state. **Recommendation:** authored definitions are immutable source; runtime state is a separate `default` tree; the content pack never contains live save values.

### 4.2 The loader mutates init-time registries at `before_main_menu`

The loader does `clear()`/`update()` on module-level dictionaries and replaces tuples (`CHARACTER_IDS`, `FAMILY_NAME_IDS`), then rebuilds relationships and speaker variables. It deep-copies a large rollback set for failure recovery.

**Impact:** this is fragile under init-order changes, reloads, multiple starts, and future save/load work. A single missed global leaves a partially applied export. **Recommendation:** load immutable content once in `init`, register in a deterministic init order, and never mutate definitions after the game starts.

### 4.3 Save compatibility is a late, narrow check

The loader checks the active save's location and quest/stage IDs, and the UI warns to start a new game after structural changes. It does not version runtime state, migrate removed characters/events/variables, or prove that an existing save remains playable.

**Impact:** players can lose progress or hit missing IDs after content edits. **Recommendation:** content version + state schema version in every save, idempotent `after_load` migrations, fixture saves in CI, and an explicit compatibility report before export.

### 4.4 The export pair is a bespoke protocol

Two sidecar JSON files (`editor_content.json`, `content_report.json`) are validated by hand in the runtime. There is no shared schema package, no generated types, and no compiler boundary. The editor and game both know the protocol.

**Impact:** every format change is a two-sided code change with no single schema. **Recommendation:** Pydantic/JSON Schema as the contract; compile a normalized pack; runtime validates a manifest/hash, not editor internals.

### 4.5 The editor is a monolith

`companion_editor/app.py` is ~145 KB; `content_model.py` is ~162 KB; `guided_editors.py` is ~82 KB. UI, validation, export, backup, and migration live in three files. `app.py` is Tkinter with tree/notebook forms.

**Impact:** hard to test UI behavior, hard to add graph/timeline/theme editors, and no clean plugin boundary. **Recommendation:** separate core domain, command layer, and UI; generate forms from schema; keep the core headless.

### 4.6 No graph, timeline, map, or theme authoring

The current UI is form/tree based. Dialogue is represented in event/conversation records, not a node graph; there is no visual world map, schedule timeline, scene timeline, layered-sprite editor, screen/theme designer, or live preview.

**Impact:** the “Assisted Mode” requirement is only partly met. **Recommendation:** make graphs and previews primary views, not later add-ons.

### 4.7 No real integration test loop

There is no checked-in `testcases.rpy`, no save/load/rollback test, no Electron/UI test, no screenshot regression, and no CI configuration. Lint was run manually; the 43 tests cover the model, not the engine.

**Impact:** init-order and save bugs can ship despite green unit tests. **Recommendation:** every milestone runs against the actual 8.5.3 SDK; generated fixtures exercise dialogue, choices, events, save/load, and rollback.

### 4.8 No ownership model for generated/manual code

YOLO edits JSON and applies it at runtime; it does not generate `.rpy` files. That avoids one collision class but also means no code generation, no screen generation, and no path for advanced users to own generated artifacts. The new product will generate code, so ownership must be designed in from day one.

## 5. Reuse decision

| Asset/concept | Decision |
|---|---|
| Entity vocabulary and domain breadth | **Reuse as input**, not as schema |
| Validation rules and edge cases | **Reuse as test cases**, rewrite against new schema |
| Save-referenced ID checks | **Reuse concept**, implement versioned migrations |
| Content-hash/report handshake | **Reuse idea**, replace with pack manifest/hash |
| Tkinter UI code | **Do not reuse** |
| Runtime registry mutation loader | **Do not reuse** |
| YOLO story/assets | **Do not copy**; reference only |
| YOLO project as fixture | **Optional** compatibility corpus after Stage 2 |

## 6. Conclusion

YOLO is a strong **domain prototype** and a weak **platform foundation**. It proves the breadth of content a visual novel builder must represent and supplies concrete edge cases. It does not provide the isolation, schema contracts, code ownership, save migrations, visual authoring, or test loop the new product requires.

The new project should start from a clean framework/runtime boundary, use YOLO to seed requirements and regression fixtures, and never mutate the YOLO project or SDK.