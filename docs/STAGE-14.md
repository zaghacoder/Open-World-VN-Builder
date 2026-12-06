# Stage 14 — Gameplay prose localization and audio-atomic rollback

**Status:** complete. Stage 14 closes the two concrete gameplay limits recorded at the end of Stage 13. Project format 2, record schema 2, runtime save schema 2, and RPC protocol 1 are unchanged.

## Scope

Stage 14 has two tracks:

1. **Gameplay prose localization.** Action and clue prose joins the existing dialogue/choice localization catalog, so translators can work on gameplay text without editing content records.
2. **Audio-atomic gameplay rollback.** A failed action, sleep, or daily-effect pass now restores the music and ambience tracks that were playing before the attempt, in addition to state, clock, variables, inventory, relationships, and evidence.

The tracks are independent and ship together because they remove the two limits that Stage 13 documented as deliberate.

## Localization contract

`line_entries()` now emits dialogue, choice, action, and clue prose in deterministic order. Existing dialogue/choice keys do not change.

| Record | Field | Generated `lineId` |
| --- | --- | --- |
| Action | `name` | `owvn_action_<id>_name` |
| Action | `description` | `owvn_action_<id>_description` |
| Action | `lockedText` | `owvn_action_<id>_locked_text` |
| Action | `resultText` | `owvn_action_<id>_result_text` |
| Clue | `name` | `owvn_clue_<id>_name` |
| Clue | `description` | `owvn_clue_<id>_description` |

Empty optional fields are omitted. Keys depend only on the record ID and field, so editing prose does not move a translation. IDs satisfy the existing `LINE_ID_PATTERN`; dots are not used.

CSV catalogs add `field` and `recordId` columns. JSON rows carry the same metadata. Dialogue/choice rows use `field: text` and a blank `recordId`; action/clue rows use `kind: action` or `kind: clue` with the corresponding record ID. Importers that only read `lineId`, `source`, and `translation` remain compatible.

Duplicate line IDs across dialogue and gameplay prose now fail export with a `ProjectError` instead of producing an ambiguous catalog.

At runtime, `owvn_action_text()` and `owvn_clue_text()` resolve a generated key through the existing `owvn_t()` catalog lookup and fall back to the authored source. They are used by the action hub, action result, action locked reasons, the Evidence screen, and new-clue notices. `owvn_clue(id)` exposes the clue definition defensively for authored/custom screens.

Action categories, clue categories, and generated UI chrome (for example "Actions" and "Evidence") remain English. They are structural labels rather than authored prose.

## Audio rollback contract

Before an action, sleep, or daily-effect pass mutates anything, the runtime snapshots:

- the `music` channel's current track and queued loop;
- the `ambience` channel's current track and queued loop;
- the one-shot `sound` channel track.

If the attempt raises, `_owvn_restore()` restores the state and variables snapshot, then restores audio: a changed music/ambience track or queued loop is stopped or replayed from the snapshot, and a changed one-shot sound is stopped or restarted. Comparing the queued loop is important because Ren'Py keeps the outgoing track in `get_playing()` until a fade completes; the queue is what lets rollback cancel a pending crossfade. Audio restoration is best-effort and logged; it cannot mask the original failure or prevent state rollback.

Mixer volume/pan settings are not part of the snapshot because gameplay effects do not change them. Ren'Py's **history rollback** (the player rolling back through dialogue) still does not rewind external audio; Stage 14 atomicity applies to failed gameplay transactions.

## Runtime and compatibility

- No new content kinds, record fields, migrations, save-version bump, or RPC methods.
- Action usage and clue timestamps keep their Stage 13 semantics.
- The compiler emits the same runtime files; localization data continues to load from `owvn_content/translations.json`.
- `run_test(..., enable_sound=True)` is a test-harness option that removes `RENPY_DISABLE_SOUND` while keeping the dummy SDL audio driver. Normal generated suites keep sound disabled for deterministic headless runs.

## Verification

Stage 14 adds:

- Python tests for gameplay line entries, metadata, stable IDs, and a translation round trip.
- A real-Ren'Py integration test that imports a French catalog and asserts translated action name/description/result text and clue name in the running build.
- A real-Ren'Py integration test that starts ambience, injects a post-effect failure into an action that changes music with a real fade, waits for the fade window, and asserts the ambience track is restored before a later successful action changes it.
- A unit test for the sound-enabled test environment switch.

| Gate | Result |
| --- | --- |
| Full Python suite with `RENPY_SDK` | 242 collected; all passed |
| Harbor generated suites | 8 of 8 pass |
| Harbor lint | PASS |
| Ruff over `packages` and `tests` | clean |
| Doctor with SDK and Harbor | 10 passed, 0 warnings |
| Studio smoke | 53 checks; compile 50 files |
| Packaged self-test | 12 checks pass; frozen sidecar, packaged mode |
| Installer | rebuilt; checksums and manifest match the packaged sidecar |
| Installer SHA-256 | `a0a25607039acdaf968bafc70f2a56f76d19dc9719f198e3b697e7c69a2506d0` |
| Frozen sidecar SHA-256 | `310a56356855941518881f0e1a055ed22572b8195b25aa2d976d69fb1ad97c27` |

See `SUPPORTED-FEATURES.md` for the support boundary and `MANUAL.md` for authoring steps.

## Deliberate limits

- Action and clue categories are not localized.
- Generated UI chrome and cost labels remain English.
- Audio restore covers music, ambience, and one-shot sound tracks, not mixer volume/pan state or Ren'Py history rollback.
- A one-shot sound that was already playing is restarted from its beginning when rollback has to restore it.
