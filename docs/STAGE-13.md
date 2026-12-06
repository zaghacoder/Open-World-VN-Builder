# Stage 13 — Gameplay kernel

**Status:** implemented and gated.  
**Engine target:** Ren'Py 8.5.3.  
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1.

Stage 13 adds the cross-cutting gameplay layer that a free-roaming visual novel
needs without turning the project into a scripting engine:

- declarative **actions** with costs, requirements, effects, and clear locked reasons;
- an optional **day cycle** with a wake time, a final day, and daily/sleep effects;
- **evidence clues** with discovery time and evidence-journal grouping;
- a generated **action hub** and **Evidence** screen;
- generated gameplay and UI regression suites;
- deterministic, atomic state transitions and validation before build.

The kernel is native, not a plugin host. Genre systems such as combat, farming,
deckbuilding, crafting, and mini-games remain outside this schema. Trusted,
hand-written Ren'Py under `custom/` remains the escape hatch.

## Authored records

### Action

`content/actions/<id>.json`:

| Field | Meaning |
| --- | --- |
| `id`, `name`, `description`, `tags` | Standard authored record fields. |
| `locations` | Location IDs where the action appears. Empty means everywhere. |
| `category`, `order` | Grouping and ordering in the action hub. |
| `hidden` | Hide from the hub; useful for scripted or conditional actions. |
| `conditions` | Typed condition tree; fails closed with `lockedText`. |
| `effects` | Normal typed effects, including `discover_clue`. |
| `cost.minutes` | World-clock minutes consumed before effects run. |
| `cost.money` | Money paid up front; preflighted before any mutation. |
| `cost.variables` | `[{variable, amount}]`; amounts must match the variable type. |
| `cost.items` | `[{item, quantity}]`; checked against inventory before mutation. |
| `resultText` | Shown after success. |
| `lockedText` | Preferred reason when requirements or costs fail. |
| `dialogue` | Optional dialogue to play after the result. |
| `once` | Permanently consumed after one completion. |
| `oncePerDay` | At most one start per clock day. Mutually exclusive with `once`. |
| `cooldownMinutes` | Minimum completion-to-start interval. |

Costs are preflighted, then the action snapshots `owvn_state`, variable values,
relationship values, and clock fields. If anything fails, all of it is restored
and the error is logged. No partial state mutation is possible. External side
effects that already happened, such as music started by an earlier effect, are
not reversible and are not rolled back.

### Clue

`content/clues/<id>.json`:

| Field | Meaning |
| --- | --- |
| `category` | Evidence screen group. |
| `order` | Stable ordering within a group. |
| `initial` | Discovered when the game starts or an old save is loaded. |
| `hidden` | Reserved for journal-suppression policies; validation warns when an initial clue is hidden. |
| `name`, `description`, `tags` | Standard record fields. |

A discovered clue stores `{found, day, minute}` in
`owvn_state["clues"][id]`. The time is the clock after the action's duration,
so evidence timestamps describe when the character actually found it.

## Day cycle

`project.settings.dayCycle`:

```json
{
  "enabled": true,
  "wakeMinute": 420,
  "maxDay": null,
  "conditions": null,
  "dailyEffects": [],
  "sleepEffects": []
}
```

- The cycle defaults to **disabled** so existing projects are unchanged. The
  starter project opts in explicitly.
- Sleeping is available in the action hub when enabled. It advances to
  `wakeMinute` on the next day and requires at least one minute of sleep.
- `maxDay` is optional. Sleep and any action whose duration would pass the
  final day are refused with a clear reason.
- `dailyEffects` run once for every midnight crossed by travel, actions, sleep,
  or other `advance_time` effects. Each effect is individually snapshotted and
  restored on failure.
- `sleepEffects` run after waking. Neither list may contain `advance_time`;
  validation rejects recursion.
- `conditions` gate the sleep prompt. A disabled or blocked cycle is explained
  rather than silently hidden.

Day-cycle records use the same typed condition/effect language as the rest of
the project. There is no second scripting language.

## Runtime semantics

### Action order

1. Resolve the action and preflight all conditions, location, usage policy,
   cooldown, variable/money/item costs, and the projected final day.
2. Snapshot mutable runtime state.
3. Pay variable, money, and item costs.
4. Advance the clock by `cost.minutes`.
5. Apply the action's effects.
6. Record usage: `count`, start day in `lastDay`, completion clock total in
   `lastTotal`.
7. Compute newly discovered clues and return a structured result.

Effects that add time (for example a staged `advance_time`) run after the
action duration, so total time is unchanged by the ordering but clue timestamps
and other effects see completion time.

### Usage and reasons

- `once` refuses after the first completed start.
- `oncePerDay` compares the current clock day with the start day.
- Cooldown is measured from completion time, not start time.
- Locked reasons prefer `lockedText`, then a specific cost, location, day-limit,
  or usage explanation.
- `owvn_action_hub_available()` keeps the quick-menu entry hidden when no
  actions exist and the day cycle is disabled.

### Public runtime API

Pure/query helpers:

- `owvn_action(id)`, `owvn_action_ids()`, `owvn_actions_here()`
- `owvn_action_groups()`
- `owvn_action_reason(id)`, `owvn_action_available(id)`
- `owvn_action_used(id)`, `owvn_action_cost_label(action)`
- `owvn_action_hub_available()`
- `owvn_has_clue(id)`, `owvn_clue_found_at(id)`, `owvn_clue_count()`
- `owvn_evidence_groups()`
- `owvn_sleep_reason()`, `owvn_can_sleep()`

Mutating helpers:

- `owvn_do_action(id)` — atomic action execution.
- `owvn_discover_clue(id)` — idempotent discovery.
- `owvn_sleep()` — atomic day advance.

Generated tests may use `owvn_test_action(id)`, `owvn_test_sleep()`, and the
test-only `owvn_test_fail_next_action(id)` rollback hook. These test hooks
are not part of the authored schema.

## Generated UI

- The quick menu adds **Actions** when the kernel is available.
- `owvn_actions` groups visible actions by category, shows the cost and locked
  reason, and exposes a **Sleep until wake time** button when the day cycle is active.
- The hub is entered through `renpy.call_in_new_context("owvn_action_hub")`, so
  actions can safely display dialogue and return to the hub.
- **Evidence** lists found clues by category, including discovery day and time.
- Widths and heights follow `config.screen_width` / `config.screen_height`;
  the action and evidence lists use an external `vbar` plus `YScrollValue`
  because the internal `scrollbars` style blanked viewport content at this
  layout.
- Action results and notices use compact, responsive frames and never depend on
  fixed 1920×1080 assumptions.

## Validation

Errors include:

- `action.missing_dialogue`
- `action.missing_location`
- `action.missing_cost_variable`
- `action.missing_cost_item`
- `action.cost_variable_type`
- `day_cycle.max_day_before_start`
- `day_cycle.recursive_time`

Condition and effect problems use the normal shared `condition.*` and
`effect.*` diagnostic codes with an `actions/<id>.json` path.

Warnings include:

- `day_cycle.already_final_day` when the project starts on its final day;
- `day_cycle.disabled_config` when sleep effects, conditions, or a limit are
  authored while the cycle is disabled;
- `clue.hidden_initial` when an initially discovered clue is hidden.

All action and clue references participate in the normal project-wide
reference, search, code-intelligence, and build pipelines. Action and clue prose
is not yet part of the dialogue localization catalog; that remains a deliberate
limit.

## Verification and compatibility

The stage was checked with the real SDK, not only the Python model:

| Gate | Result |
| --- | --- |
| `pytest` with `RENPY_SDK` | 235 passed |
| Ruff over `packages` and `tests` | clean |
| Sample `owvn lint` | pass, 59 generated files |
| Generated Ren'Py suites | all eight pass, including gameplay and UI |
| Studio smoke | 53 checks, compile 50 files |
| Packaged self-test | 12 checks, frozen sidecar |
| Benchmark, 250 records | 37 files, 0 validation errors |

### Save compatibility

- Generated state starts at `schema_version: 2` and includes empty
  `actions` and `clues` maps.
- `owvn_after_load` fills missing maps for schema-1 saves, seeds initial clues,
  and upgrades the in-memory save schema to 2.
- Newer saves are still rejected rather than downgraded; the pre-Stage-13
  forward-version rule is unchanged.

### Regression coverage

- Model and validation tests cover cost bounds, duplicate variables/items,
  `once`/`oncePerDay` conflicts, missing references, cost type checks, and
  day-cycle limit/recursion rules.
- A real-Ren'Py integration suite proves rollback after an injected
  mid-action failure, cost application, one-time and once-per-day policies,
  cooldowns, sleep/wake/final-day behavior, clue timestamps, and schema-1
  migration.
- Generated `owvn_gameplay` and `owvn_gameplay_ui` suites pass through the real
  SDK; the UI suite drives the action hub and Evidence screen.
- The Harbor sample remains source-only. Stage 13.1 expands it to five actions,
  four clues, energy/money/item/clue gating, cooldowns, action dialogue, and a
  fourteen-day day cycle, with a real-SDK loop regression; see
  `STAGE-13.1.md`.

## Deliberate limits

- No general plugin host, visual scripting language, or arbitrary effect code.
- No real-time simulation; the day cycle advances only on authored time changes.
- No automatic action scheduling or NPC autonomous plans.
- No crafting, combat, farming, deckbuilding, or mini-game primitives.
- No per-clue visibility rules beyond `hidden`/`initial`; richer journal policy
  belongs in `custom/` or a later extension pack.
- Action and clue prose was not yet exported to the localization catalog. Stage 14 adds this; see `STAGE-14.md`.
- Rollback restored state and clock, not external audio playback. Stage 14 restores music/ambience for gameplay failures; Ren'Py history rollback still does not rewind audio.
