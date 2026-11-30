# Stage 3 — Narrative scale

**Status: implemented and verified against Ren'Py 8.5.3 (8.5.3.26051504).** Stage 4 builds on this pass; the test counts and sample content below are the Stage 3 baseline. See `STAGE-4.md` for current status.

Stage 3 turns the Stage 2 branching-dialogue slice into a small narrative system:
scenes sequence dialogue, conditions and effects are editable without JSON,
choices can be gated, player-visible lines have stable translation keys, and
endings are resolved, persisted, and displayed in a gallery. Stage 2 projects
still open, validate, compile, lint, and play.

## What shipped

| Area | Implemented |
|---|---|
| Scenes | `scenes/<id>.json` with an ordered list of steps, each pointing at a dialogue, with optional conditions, effects, and a note. |
| Project entry | `startScene` starts a scene timeline; `startDialogue` remains the fallback for projects without scenes. |
| Logic | Typed, structured condition and effect editors for events, endings, scene steps, choices, and effect nodes. Flat lists are ANDed / applied in order. |
| Dialogue | Choice conditions, stable choice IDs, explicit or derived localization line IDs, duplicate-line-ID validation, and a choice card editor. |
| Endings | `endings/<id>.json` with priority, hidden flag, conditions, effects, and epilogue. Highest-priority matching ending wins. |
| History | Generated quick menu and main-menu entry, using Ren'Py's `_history_list` and the project's `historyLength` setting. |
| Localization | `line_entries()` and `owvn localization export` write a CSV + JSON catalog keyed by stable line IDs. |
| Studio | Scene Timeline, structured Logic Editor, choice cards, start-scene selector, localization export button. |
| Schemas | `scene.schema.json` and `ending.schema.json` added to the generated schema set. |

## Data model

### Scene

```json
{
  "id": "harbor_night",
  "name": "A Night at the Harbor",
  "schemaVersion": 1,
  "location": "harbor",
  "background": null,
  "steps": [
    {
      "id": "arrival",
      "dialogue": "arrival",
      "note": "Meet Mara at the pier.",
      "conditions": [],
      "effects": []
    },
    {
      "id": "morning",
      "dialogue": "morning",
      "conditions": [
        {"type": "quest", "quest": "find_keeper", "stage": "return", "op": "=="}
      ],
      "effects": []
    }
  ]
}
```

Scenes are sequential. A step whose conditions fail is skipped; a step whose
conditions pass runs its effects and calls its dialogue. The dialogue returns
to the scene, then the next step is considered. The scene ends after the last
step and the ending resolver runs.

### Ending

```json
{
  "id": "stay_at_harbor",
  "name": "Stay at the Harbor",
  "schemaVersion": 1,
  "priority": 10,
  "hidden": false,
  "conditions": [
    {"type": "quest", "quest": "find_keeper", "stage": "return", "op": "=="}
  ],
  "effects": [],
  "epilogue": "The lantern gutters, but the harbor is warm."
}
```

Endings are sorted by descending priority, then ID. The first ending whose
conditions pass is stored in `owvn_state["ending"]`, added to
`persistent.owvn_endings`, and shown in the finale. An ending with no
conditions is always a match, so use conditions or a low priority deliberately.
Hidden endings are concealed in the gallery until unlocked.

### Line IDs

Say nodes derive `line_<dialogueId>_<nodeId>`; choices derive
`line_<dialogueId>_<choiceId>` from the stable choice ID, not its position, so
reordering choices does not change the translation key. A legacy choice without
an ID falls back to its position. An explicit `line_id` on a say node or choice
overrides the derived value. IDs must be unique across the whole project and
match `^[a-z][a-z0-9_]{1,127}$`.

The generated script calls `owvn_say(lineId)` before each say and
`owvn_choose(choiceId, lineId)` before each choice, so history and local
bookkeeping know the stable key. **Exporting a catalog is implemented;
automatic translation application and a translation editor are not.** The
catalog is the contract a later localization pass consumes.

## Runtime

Generated files:

- `game/owvn_generated/35_scenes.rpy` — one `owvn_scene_<id>` label per scene.
- `game/owvn_content/scenes.json`, `endings.json` — normalized content pack.
- `game/owvn_generated/20_state.rpy` — new saved fields: `last_line`,
  `scene`, `scene_step`, `ending`, `endings`.

Runtime screens:

- `screen history()` — scrollable history with Back.
- `screen owvn_endings()` — unlocked-ending gallery, available from main menu
  and the quick menu.
- `screen owvn_ending()` — finale with the selected ending name and epilogue,
  Return to main menu, and the gallery.

`owvn_begin()` resets transient narrative state on a new story.
`owvn_after_load()` supplies defaults when older saves lack the new keys.
Ending unlocks live in `persistent.owvn_endings`, separate from save slots.

## Studio

Assisted Mode now exposes the Stage 3 model:

- **Scenes** — list + metadata form + timeline. Add, reorder, delete steps;
  pick dialogue; add conditions/effects per step.
- **Dialogues** — the graph remains the primary editor. Selecting a node opens
  a structured inspector: say text, speaker, line ID, next; choice cards with
  text, target, line ID, tooltip, and conditions; effect nodes use the logic
  editor.
- **Events / Endings** — structured conditions and effects replace raw JSON.
- **Overview** — start-scene selector, fallback start dialogue, and the Stage 3
  checklist.
- **Build & test** — **Export localization** writes `localization/strings.csv`
  and `strings.json` through JSON-RPC.

No new panels are decorative: each control writes through the same validated
project store used by the CLI and tests.

## CLI and RPC

```powershell
owvn localization export examples\harbor --output examples\harbor\localization --language en
owvn localization export examples\harbor --output strings.csv --language en --json
```

JSON-RPC method: `localization.export` with optional `output` and
`language`. It returns `csv`, `json`, `lineCount`, and `language`.

`owvn validate` reports counts for all ten collections, including
`scenes` and `endings`.

## Compatibility

- A Stage 2 project without `content/scenes` or `content/endings` opens with
  those collections empty instead of failing; opening creates the directories.
- Projects without `startScene` keep starting from `startDialogue`.
- `examples/harbor` is now a Stage 3 source-only sample. It still has one
  character, two locations, one variable, two dialogues, a start event, a fetch
  quest, a key item, and a relationship; it adds one scene and one conditional
  ending. Its original project ID is retained as stable identity even though the
  display name and save directory now say Stage Three.

## Verification

Core suite:

```text
92 passed
```

Sample:

```text
OK Harbor: Stage Three | 1 characters, 2 locations, 1 variables, 2 dialogues,
1 events, 1 scenes, 1 endings, 1 quests, 1 items, 1 relationships
Built ...\examples\harbor\build\dev
Content hash: 9e5539acba0b2d5e37533de3b2c0fb43faa266cf01e104e41396e9581240b110
Files: 23
```

Ren'Py 8.5.3 lint: **PASS**, no warnings or errors (7 dialogue blocks, 1 menu).

Generated Ren'Py suites, all **PASSED**:

| Suite | Assertions / status |
|---|---|
| `owvn_foundation` | 6 assertions, PASSED |
| `owvn_progression` | 17 assertions, save/load/rollback, PASSED |
| `owvn_story` | ending unlock and gallery, PASSED |
| `owvn_ui` | main menu, history, endings, journal, bag, bonds, save, PASSED |

The integration suite also builds a temporary project where the second choice is
conditional and false, then asserts at runtime that Ren'Py's choice screen has
exactly one item and that it is **Stay a while**.

An Electron smoke pass exercised the Stage 3 studio: add a scene step and a step
condition, open a choice node and add a choice condition, add an ending condition,
and export localization (9 lines, CSV + JSON).

Schemas: 12 model documents + `index.json` + generated `README.md`.

## Known limits

- Scene steps are linear. There is no scene-level branch, loop, jump, or
  parallel track yet; conditions gate a step but do not choose a path.
- Conditions are a flat AND list. Nested `all`/`any` groups and time-of-day
  conditions remain future work.
- Scenes carry a location and optional background field; generated transitions,
  sprite staging, music, and voice directives are not emitted yet.
- Choice conditions are evaluated by Ren'Py's native `menu` condition suffix.
  If every choice in a menu is false, the menu has no visible options; the
  compiler warns about this but does not synthesize a fallback option.
- Ending priority is resolved in compiled Python; thresholds, achievements,
  credits, and per-ending artwork are not implemented.
- History uses Ren'Py's default `_history_list`; custom history layouts and
  per-project history styling are not exposed.
- Localization is export-only: stable IDs, CSV, and JSON. There is no import,
  translation status tracking, plural handling, or automatic `_()` injection.
- The ending gallery is persistent per player profile, not per save.
- Stage 3 does not claim full Ren'Py coverage. The 111-page SDK inventory is
  still read incrementally; see `RENPY-8.5.3-COVERAGE.md`.
