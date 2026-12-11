# Stage 16 — Scenarios in the Studio

**Status:** implemented and gated.
**Engine target:** Ren'Py 8.5.3.
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1
(57 methods, 19 capabilities).

Stage 15 made a playthrough reproducible but reachable only from a command
line. Stage 16 gives that harness a place in the product: a Scenarios panel in
**Build & test**, four RPC methods behind it, and a saved-baseline workflow that
turns a one-off run into a regression check.

## What changed

| Area | Change |
| --- | --- |
| RPC | `scenario.list`, `scenario.validate`, `scenario.run`, `scenario.compare`; capability `scenario-traces` |
| Core | Scenario discovery, name resolution, saved baselines, `trace_outcome()`, `difference_summary()` |
| CLI | `scenario list`; `run --save-baseline`; baseline comparison on every plain `run`; name-based references |
| Studio | Scenarios panel: chips, validation, run, run-and-save, compare, failure and difference display |
| Smoke | Two new Electron checks (scenario list, validation round trip) |

No project, record, or save schema changed, and no protocol version bumped:
the additions are a new method group, a new capability, and a new project
folder that nothing generated reads.

## Project layout

```
scenarios/
  fourteen-days.json          authored playthrough
  traces/
    Harbor_fourteen-day_loop.json   saved baseline trace
```

`scenarios/` is authored content; `scenarios/traces/` holds generated traces and
can be deleted and regenerated at any time. A scenario reference may be the file
stem (`fourteen-days`), the scenario's own display name, or a path relative to
the project. Baselines are named from the scenario's display name so renaming
the file does not silently orphan its trace.

## Baseline workflow

1. Run a scenario with **Run and save baseline** (or `run --save-baseline`).
2. Change the project.
3. Run the same scenario again. The panel (or CLI) compares the new trace with
   the saved one and lists differing fields with expected and actual values.
4. If the change was intended, save the baseline again.

The baseline is written only after the scenario's own assertions pass, and a
mismatch does not change the exit code: a successful run with a different
outcome is a finding, not a failure of the harness.

## Deliberate limits

- The Studio panel runs and compares scenarios; it does not edit them. Scenarios
  remain hand-authored JSON, as in Stage 15.
- `scenario.run` holds the project lock only while it compiles, so the panel
  does not block other builds while Ren'Py lints and runs the suite.
- Comparison covers the final state only. Step and assertion lists are shown for
  diagnosis but are not part of the equality check.
- Still no screen clicking, dialogue choices, screenshots, or save/load steps.

## Verification

| Gate | Result |
| --- | --- |
| RPC | list/validate/compare unit tests, custom-code refusal for `scenario.run` |
| Baseline | real-SDK run, save, re-run, and compare all agree |
| CLI | `scenario list`, name resolution, baseline detection |
| Studio | `npm run smoke` passes with the two scenario checks |
| Regression | 271 Python tests, `ruff check`, `git diff --check` |
| Protocol | 57 methods, 19 capabilities, protocol version 1 |
