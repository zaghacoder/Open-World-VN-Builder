# Stage 15 — Reproducible scenario traces

**Status:** implemented and gated.
**Engine target:** Ren'Py 8.5.3.
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1
(53 methods, 18 capabilities).

Stage 15 adds an acceptance harness, not another gameplay primitive. It turns a
playthrough into a versioned file, executes it against the real SDK, and emits a
deterministic trace that can be compared with another build. The checked-in
Harbor fourteen-day loop is now driven this way.

## Why this exists

The Stage 12 Game of Life recreation found a real compiler defect, but its
acceptance evidence was a one-off suite and the external recreation is no longer
available. Later gameplay work could only be checked against Harbor, a sample
owned by this repository. That is useful for regression, but it cannot answer
whether a *different* project was recreated faithfully.

A scenario trace makes that question testable. Success is no longer "the game
launches and lint passes"; it is a field-level comparison of what the game
actually did.

## Scenario format

A scenario is UTF-8 JSON. Unknown fields are errors, so a typo cannot silently
disable a check.

```json
{
  "format": "owvn.scenario",
  "formatVersion": 1,
  "name": "Harbor fourteen-day loop",
  "description": "Optional human-readable purpose.",
  "steps": [
    { "type": "assert", "label": "start money", "path": "money", "equals": 12 },
    { "type": "action", "label": "walk", "id": "walk_the_pier" },
    { "type": "travel", "label": "to lighthouse", "destination": "lighthouse" },
    { "type": "sleep", "label": "night one" },
    { "type": "advance", "label": "wait", "minutes": 60 },
    { "type": "checkpoint", "label": "after-walk" }
  ]
}
```

| Step | Effect | Extra fields |
| --- | --- | --- |
| `action` | Calls the native action transaction | `id`, optional `expect` |
| `travel` | Moves through a declared connection | `destination` or `location`, optional `expect` |
| `sleep` | Runs the native sleep transaction | optional `expect` |
| `advance` | Advances the clock by positive minutes | `minutes`, optional `expect` |
| `assert` | Compares one trace path | `path` plus exactly one of `equals`, `notEquals`, `contains` |
| `checkpoint` | Writes a labelled snapshot | `label` |

`expect` defaults to `true`. A step whose actual `ok` differs from `expect` is a
failure, which lets a scenario prove that a gate *should* reject an action.

### Trace paths

Paths are dotted, with no array indexing. The available roots are:

- `day`, `minute`, `weekday`
- `location`, `money`, `ending`, `language`
- `canSleep`, `sleepReason`
- `variables.<id>`
- `inventory.<id>`
- `clues.<id>.day`, `clues.<id>.minute`
- `actions.<id>.count`, `actions.<id>.lastDay`, `actions.<id>.lastTotal`
- `relationships.<character>.<dimension>`
- `quests.<id>.stage`, `quests.<id>.state`
- `actionsAvailable.<id>`
- `actionReasons.<id>`

An absent path reads as `null`, so `notEquals: null` proves that an action has a
reason without depending on the exact wording.

## Generated suite and trace

`scenario run` compiles the project with tests, writes `game/scenario_tests.rpy`,
runs Ren'Py lint on the result, then executes the `owvn_scenario` suite. The
generated file is build output; authored content and `custom/` are untouched.

The suite writes one JSON file per step and checkpoint into
`<build>/scenario-trace/`, then writes `result.json` and fails the Ren'Py test if
any assertion or expected step outcome was violated. The result is the portable
artifact:

```json
{
  "format": "owvn.trace",
  "formatVersion": 1,
  "steps": [{ "index": 6, "kind": "action", "ok": true, "state": {} }],
  "assertions": [{ "index": 1, "path": "money", "passed": true }],
  "checkpoints": [{ "index": 0, "label": "Harbor fourteen-day loop" }],
  "failures": [],
  "final": { "day": 14, "minute": 420, "money": 18 }
}
```

`final` contains the complete state roots listed above. Per-step files are
available while debugging; only `result.json` is needed for comparison.

## Commands

```powershell
$env:RENPY_SDK = "D:\path\to\renpy-8.5.3-sdk"

.\.venv\Scripts\owvn.exe scenario validate examples\harbor\scenarios\fourteen-days.json
.\.venv\Scripts\owvn.exe scenario run examples\harbor examples\harbor\scenarios\fourteen-days.json --trace .\.owvn\harbor-trace.json
.\.venv\Scripts\owvn.exe scenario compare baseline.json .\.owvn\harbor-trace.json
```

All three support `--json`. `scenario run` returns non-zero on a lint failure, a
Ren'Py test failure, a missing trace, or a recorded failure. `scenario compare`
returns non-zero when any state field differs.

## Trace comparison

Comparison uses the `final` state only and flattens it into dotted paths. It
ignores the step list and checkpoint labels so a trace from a different but
equivalent run remains comparable. At most 200 differences are reported, each
with expected and actual values. Extra keys and missing keys both count as
differences.

## Deliberate limits

- The harness drives native actions, travel, sleep, clock advances, and state
  assertions. It does not click arbitrary screens, choose dialogue options, or
  capture screenshots.
- There is no save/load step, no rollback step, and no input recording. Generated
  suites still cover those contracts.
- Custom Python/Ren'Py under `custom/` is trusted code. `scenario run` requires
  `--trust-custom-code`, exactly like lint and test.
- Randomness inside `custom/` is not seeded by the harness, so a trace from such
  a project is deterministic only if the custom code is.
- A trace is a behavioral record, not a proof of visual parity. Typography,
  layout, animation, and audio mixing remain outside this artifact.
- There is no Studio panel or RPC method yet. Stage 15 is CLI-first on purpose.

## Repeating the external experiment

The honest protocol is:

1. Recover the original recreation or a runnable build. If neither exists, label
   the work a new reproduction, not a repeat.
2. Record a baseline trace from the original, or write down the expected values
   from a complete playthrough before touching the recreation.
3. Encode those observations as one scenario file.
4. Recreate the project and run the same scenario unchanged.
5. Compare traces; inspect the first divergent field instead of the last symptom.
6. Keep screenshots or manual QA for presentation claims that a trace cannot make.

Without step 1, Stage 15 still provides a reproducible benchmark and prevents
future regressions from passing unnoticed. It cannot manufacture missing evidence.

## Verification

| Gate | Result |
| --- | --- |
| Harbor scenario | 52 steps: 28 assertions, 20 operations, 5 checkpoints |
| Real-SDK run | lint PASS; trace PASS; Day 14 at 07:00; energy 10; money 18; trust 3 |
| Determinism | two runs produced identical full trace documents |
| Failure path | wrong assertion and wrong step expectation both recorded |
| Mutated project | changing one relationship effect produced exactly one trace difference (`relationships.mara.trust`, 3 vs 4) |
| Regression | 265 Python tests (242 baseline, 24 scenario/CLI tests, one old loop test replaced) |
| Packaging | `npm run pack` plus 12-check packaged smoke pass; no project, save, or RPC version change |
