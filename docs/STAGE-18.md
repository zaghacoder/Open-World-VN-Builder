# Stage 18 — Scenarios you can author

**Status:** implemented and gated.
**Engine target:** Ren'Py 8.5.3.
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1
(62 methods, 19 capabilities).

Stage 17 made a scenario editable but still asked the author to type JSON. This
stage replaces the raw text with a typed step list: one row per step, one control
per field, and the JSON view kept as a toggle for anything the forms do not
cover. Saving, previewing, and the guards around them are unchanged — the editor
builds a document and hands it to the same `scenario.preview` / `scenario.save`.

## What changed

| Area | Change |
| --- | --- |
| RPC | `scenario.steps` returns the parsed steps plus the editor vocabulary (61 → 62 methods) |
| Core | `STEP_FORM`, `diff_details()`, `edits` on the preview payload, a rename journal with recovery |
| Studio | Step editor with typed fields, add, duplicate, delete, and reorder; JSON toggle |
| Studio | The change summary now names the fields that moved, e.g. `label night → night two` |
| Smoke | The scenario check drives the step editor, the diff, add/delete, save, and revert |

No schema, version, capability, or file format changed. `STEP_FORM` describes
only what the Studio renders; validation still goes through `STEP_FIELDS` and the
loader.

## The step editor

Each row shows the step number, its kind, its label, and one control per field of
that kind. Changing the kind keeps the label and resets the rest to a working
default, so a new `action` step is never born invalid. Steps can be moved up or
down, duplicated, and deleted; the buttons that add a step are the six kinds
themselves, so nothing has to be remembered.

The vocabulary is not hard-coded in the client: `scenario.steps` returns `form`,
the field list for every kind, and the panel renders whatever it receives. Adding
a kind on the core side needs no Studio change.

Assertions are the one asymmetric case. On disk an assertion stores its operator
as a key — `equals`, `notEquals`, or `contains` — so the editor shows one operator
selector plus one value field and moves the value when the operator changes
rather than leaving two competing keys behind.

The document, not the text, is what the forms edit. Every mutation rebuilds
`{...document, steps}` and re-serializes, so the JSON view and the step list can
never disagree; a document that does not parse disables the step list and says so.

Assertions can legitimately expect `null`, so the value field shows `null` rather
than an empty box: an unset field and a field set to null are different
assertions, and the editor says which one it is.

## Field-level diffs

`scenario.preview` now also returns `edits`: one entry per step that differs, with
`change` set to `added`, `removed`, or `edited` and, for an edit, a `fields` list
of `{field, before, after}`. The pairing comes from the same sequence matcher
that already decided which steps changed, so a single edited step stays a single
entry instead of flagging every step after it.

`changes` is still returned and still counts steps, so existing clients keep
working; `edits` explains them.

## Renaming cannot orphan a baseline

Moving a saved trace with a renamed scenario was two operations — copy, then
delete — with a window in between. A crash there left the trace under the old
name while the scenario claimed a baseline that did not exist.

`save_scenario()` now writes `scenarios/.rename-journal.json` before it replaces
the scenario and removes it after the trace moves. `list_scenarios()` replays any
journal it finds, so the next look at the panel finishes the move; the entry is
idempotent, and a journal that names missing files is discarded rather than
raised. The journal is dot-prefixed, so `*.json` listings never see it.

## Deliberate limits

- Reordering is a pair of arrow buttons, not drag and drop.
- There is no undo stack. The saved file is the undo point: **Revert** restores
  it, and every save leaves a copy in `.owvn/backups/`.
- A step whose `type` is not one of the six cannot be repaired in the step list.
  The JSON view is the way out, and the preview says which step is at fault.
- Still no screen clicking, dialogue choices, screenshots, or save/load steps.

## Verification

| Gate | Result |
| --- | --- |
| Core | field diffs for edits, adds, and removals; `STEP_FORM`/`STEP_FIELDS` drift guard; interrupted rename recovery; clean rename leaves no journal; a journal naming paths outside `scenarios/traces/` is discarded |
| RPC | `scenario.steps` vocabulary and steps, `edits` on the preview payload |
| Studio | `npm run smoke` passes with the step editor, diff, add/delete, save, and revert checks |
| Regression | 290 Python tests, `ruff check`, `git diff --check` |
| Protocol | 62 methods, 19 capabilities, protocol version 1 |
