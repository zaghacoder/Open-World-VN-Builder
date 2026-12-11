# Game of Life parity experiment

This directory is an acceptance experiment, not a product example. It asks one question: **can the
gameplay systems a life-simulation visual novel needs be reproduced with Open World VN's native
content kinds and runtime, with no custom code and no external additions?**

The project is original content. No text, art, audio or code was copied from the reference game;
only its *mechanics* were measured and re-expressed. Names, places and prose here are new.

## The reference

`D:\Ren'Py\GameOfLife-8.5.3` (read-only, untouched) is a large life-simulation VN: roughly 7,500
dialogue blocks, 273 menus, 1,019 images and 73 screens. The mechanics that matter for this
experiment, read from its scripts:

- ten tracked statistics (`health`, `energy`, `strength`, `dexterity`, `intelligence`, `perception`,
  `submissiveness`, `dominance`, `psypower`, `crimson_dust`) with fixed starting values (100, 100,
  3, 3, 3, 3, 10, 10, 0, 0) and a starting purse of 100;
- a day counter that cycles Monday to Sunday and a time-of-day counter that cycles through six
  periods (Early Morning, Late Morning, Early Afternoon, Late Afternoon, Evening, Night);
- a location graph where travel costs time, and travel can fire random events (`bus_event`,
  `taxi_event`) rolled with `renpy.random` and weighted by a `gender` value;
- activities that consume time, energy, money and variables, and that are gated on stats, items,
  money, quest state and time;
- an inventory of `Item(name, image)` entries with add/drop and click-to-use dispatch through
  `ITEM_USE_LABELS` into `renpy.call_in_new_context(label)`;
- quests, and a developer cheat panel (`Shift+C`) that sets statistics directly.

## What was built

Eleven variables (the ten statistics at the reference's exact starting values, plus a `campus_pass`
flag), five locations on a connected travel graph, three items, eight actions, one quest with three
stages, one clue, one relationship, two characters, four dialogues, one start event, one encounter,
one ending, one scene, and the `parity-loop` scenario. Everything is ordinary content JSON.

## Fidelity

| Reference mechanic | Native mechanism | Result |
| --- | --- | --- |
| Ten statistics, fixed baselines | `variables` (int, `scope: player`, 0-100) | match |
| Purse starts at 100 | `settings.startingMoney` | match |
| Monday-Sunday day cycle | clock `weekday` + `day`, rolled by the clock | match |
| Six time-of-day periods | `_OWVN_DAYPARTS`: morning / afternoon / evening / night | **narrower (4 bins)** |
| Time cost per activity | `cost.minutes` | match |
| Travel graph with travel time | `locations.connections` + `travelMinutes` + Travel screen | match |
| Random travel events | none | **gap** |
| Gates on stat / item / money / quest / time | `conditions` (`all`, `any`, `not` over seven leaves) | match |
| Once per day, cooldowns, one-shot flags | `oncePerDay`, `cooldownMinutes`, `once` | match |
| Stat, money and time effects | `add_variable`, `set_variable`, `change_money`, `advance_time` | match |
| Inventory with quantities and values | `items` + a counted bag | equivalent (counted, not per-instance) |
| Click-to-use item that runs a label | item-gated action that consumes the item | **narrower** |
| Quests with stages | `quests` + `stages` + `set_quest_stage` | match |
| Save / rollback integrity | Ren'Py save + rollback, asserted by the generated progression suite | match |
| Clock and purse on the HUD | `owvn_hud` | match |
| Cheat panel (`Shift+C`) | none in game | **gap** (dev tooling lives in the Studio and RPC) |

Clues, bonds and endings are native kinds this build also uses; they are not part of the reference
mechanics above, so they are not counted as parity evidence.

## Evidence

Run from the repository root with `RENPY_SDK` set to a Ren'Py 8.5.3 SDK:

```
owvn validate experiments/game-of-life-parity
owvn compile  experiments/game-of-life-parity
owvn lint     experiments/game-of-life-parity
owvn test     experiments/game-of-life-parity
owvn scenario run experiments/game-of-life-parity parity-loop --save-baseline
```

Results: validation is clean (no warnings), compile writes 36 files, lint passes, all eight
generated suites pass, and the scenario completes 49 steps with 28 assertions and no failures.
The scenario drives the lecture, the work shift, the shop purchase, drinking the can, the
laptop study session, the night search of the old town, sleeping through midnight and handing in the
ledger; it ends on day 2 (Tuesday) 14:50 with $145, intelligence 5, perception 4, psypower 1,
energy 95, quest `handed`, `rhea.trust` 1 and the ledger clue logged on day 1.

`scenarios/traces/Parity_Loop.json` is the checked-in trace. A second independent run produced an
identical trace (`owvn scenario compare` reports `Traces match`), which is the point: the runtime
has no randomness, so a parity run is evidence rather than a sample.

A Python regression test (`tests/test_game_of_life_parity.py`) keeps the project honest: it copies
the project to a temporary directory, asserts the content inventory and the ten reference baselines,
and, with an SDK present, runs the scenario twice and compares the traces.

## Gaps, stated rather than approximated

1. **No randomness.** Nothing under `packages/core/src` calls `random`; determinism is a design
   requirement because scenario baselines have to reproduce exactly. The reference's
   `renpy.random.randint(1, 100)` travel events therefore have no native equivalent, and none was
   faked with a `custom/` script.
2. **Four dayparts, not six.** `DayPart` is morning/afternoon/evening/night (05:00-12:00,
   12:00-17:00, 17:00-21:00, 21:00-24:00). Content that gates on Late Morning versus Early
   Afternoon cannot be expressed; gate on the minute clock or on a weekday instead.
3. **Items are used through actions, not the bag.** The bag lists name, quantity, type, value and
   description; there is no use button and no icon rendering. Using a can is an action that requires
   the item and pays it as a cost. This is a native pattern, but it is one click further away than
   the reference's bag.
4. **No statistics panel.** The HUD shows the clock, the location and the purse; authored text is
   escaped, so a statistic cannot be printed in dialogue either. Statistics are observable only
   through what they gate and what they change. The reference surfaces them in its own UI; its
   cheat panel, for instance, lists all ten.
5. **No in-game cheat panel.** Setting a variable by hand is a Studio or RPC operation.
6. **Endings resolve at story finish.** `owvn_finish_story()` runs after the start scene, and the
   scenario step types stop before that point, so `trace.final.ending` is null. The scenario asserts
   the ending's gate (quest `handed`) instead of its record.

## A defect this experiment found

The generated progression suite asserted that every item starts at zero, so any project whose items
start held failed `owvn_progression::save_load_rollback`. The compiler's simulated start state now
seeds the bag from `initialQuantity` exactly as `10_core.rpy` does (unstackable items capped at one),
and `tests/test_compiler.py::test_generated_progression_test_uses_initial_item_quantities` pins it.

## Verdict

The reference's *gameplay systems* - statistics, purse, weekday clock, travel costs, gated
activities, per-day limits, effects, items, quests, save/rollback - are reproduced natively and run
end to end on the real Ren'Py 8.5.3 runtime, with no custom code, no external additions and no
workarounds. Six mechanisms are not reproduced, and they are listed above rather than emulated:
randomness, six dayparts, bag-click item use, the statistics panel, the cheat panel, and scenario
access to the final ending record. Statistics display is the one gap that a player would notice
immediately; the other five are either deliberate product boundaries or are reachable through
native equivalents.
