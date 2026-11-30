# Stage 4 — World Simulation

**Status:** implemented and verified against Ren'Py **8.5.3.26051504**. Stage 3 continues to pass unchanged.

## Scope

Stage 4 turns the narrative vertical slice into a small simulated world:

- a connected location map with authored coordinates and travel time;
- a calendar clock and a money counter;
- weekday/time NPC schedules and derived presence;
- arrival encounters with priorities, once-only behavior, and cooldowns;
- quest journal outcomes;
- inventory, item value, and buy/sell helpers;
- relationship dimensions with authored bounds.

The stage is a complete working slice, not a claim of full Ren'Py coverage. AI, plugins, packaging installers, and full migration tooling remain later stages.

## Project settings

`project.json` now carries:

```json
"startLocation": "harbor",
"settings": {
  "startingMoney": 12,
  "clock": {
    "startDay": 1,
    "startWeekday": "monday",
    "startMinute": 480
  }
}
```

- `startLocation` must name an authored location when locations exist. If it is absent, the runtime falls back to the first scene's location, then the lowest-sorted location. Validation warns when a project has locations but no explicit start, and errors when the named start is missing.
- `startingMoney` is a non-negative integer, applied once when a new game begins.
- The clock starts at a day number, weekday, and minute of day. `480` is 08:00.

## Map, regions, and travel

Each `Location` gains:

| Field | Meaning |
| --- | --- |
| `region` | Optional label such as `North Shore`; regions are not separate records. |
| `mapX`, `mapY` | Optional authored map position, each 0–1000. Both or neither. |
| `connections` | Directed location IDs reachable from this location. |
| `travelMinutes` | Minutes added to the clock when arriving at **this** location. 0–1440. |

Travel is route-based: the map only enables a destination present in the current location's `connections`. There is no pathfinding and no diagonal adjacency rule. A missing back-connection is a validation warning, because one-way routes are legal.

The generated `owvn_map` screen draws every location at its authored position (or a stable fallback grid position), marks the current location, disables unreachable locations, and shows the current clock and present NPCs. `Close` returns the sentinel `"__close__"` so the map label exits cleanly instead of reopening.

Travel procedure:

1. Confirm the destination is connected.
2. Set `owvn_state["location"]`.
3. Advance the clock by the destination's `travelMinutes`.
4. Dispatch `travel` events in priority order.
5. Pick the highest-priority eligible encounter, mark it, and call its generated label.
6. Return to the map until the player closes it.

## Clock and calendar

Clock state is saved with the game:

```python
{ "day": 1, "weekday": 0, "minute": 480 }
```

Weekdays are Monday through Sunday. There are no months, years, seasons, or daylight-saving rules in this stage. Advancing time rolls the weekday with the day, including multi-day jumps. Helpers:

- `owvn_weekday()`, `owvn_minute()`, `owvn_daypart()`;
- `owvn_clock_total()` for cooldown arithmetic;
- `owvn_clock_label()` for the HUD and map;
- `owvn_advance_minutes(minutes)`.

Day parts are morning 05:00–12:00, afternoon 12:00–17:00, evening 17:00–22:00, night 22:00–05:00.

## Schedules and NPC presence

A `Schedule` binds a character to a location and a time window:

| Field | Meaning |
| --- | --- |
| `character`, `location` | Required authored IDs. |
| `weekdays` | Optional list; empty means every day. |
| `startMinute`, `endMinute` | Minute of day. Start must differ from end. |
| `priority` | Display/selection priority; higher wins for `owvn_npc_schedule`. |
| `activity` | Short text shown with relationship details and schedules. |
| `conditions` | Flat AND list evaluated against live state. |

A window with `startMinute < endMinute` is active on the same day. A window with `startMinute > endMinute` crosses midnight. **The weekday test uses the day on which the current minute falls**, so an overnight Monday 22:00–06:00 schedule needs Tuesday in `weekdays` to remain active after midnight. Empty `weekdays` avoids the issue.

Presence rules:

- `owvn_npcs_at(location)` returns characters with an active, condition-passing schedule at that location.
- `owvn_npc_present(character, location)` is true when that character has an active schedule there. A character with **no schedules at all** is treated as always present for encounter checks.
- `owvn_npc_schedule(character)` returns the highest-priority active schedule, used to show current activity.

Validation reports overlaps for the same character, plus missing characters and locations.

## Encounters

An `Encounter` connects a location to a dialogue:

| Field | Meaning |
| --- | --- |
| `location`, `dialogue` | Required authored IDs. |
| `character` | Optional; when set, the character must be scheduled present. |
| `priority` | Higher runs first. |
| `once` | Default true; a completed encounter never runs again in that save. |
| `cooldownMinutes` | Minimum elapsed world time before it can run again. |
| `conditions`, `effects` | Normal Stage 3 rules. Effects apply before the dialogue. |

Eligibility checks the location, once/cooldown records, character presence, and conditions. Candidates are sorted by priority descending, then ID. `owvn_pick_encounter` picks one arrival encounter; the map then reopens after its dialogue returns.

Generated encounter labels are emitted into `owvn_generated/40_encounters.rpy`; the record itself is in `owvn_content/encounters.json`.

## Quests, inventory, and economy

Quest stages now carry an outcome:

```json
"outcome": "active" | "complete" | "failed"
```

`owvn_set_quest_stage` updates both the current stage and the journal state. The journal groups quests by active, complete, and failed. Stage IDs remain stable per quest.

Items gain `initialQuantity`. Non-stackable items cap at one in the runtime and in the model. Quantity effects are positive. Inventory state is a saved `{item_id: count}` map.

Economy helpers:

- `owvn_money`, `owvn_add_money`, `owvn_can_afford`, `owvn_spend_money`;
- `owvn_buy_item` and `owvn_sell_item` using item `value`;
- `owvn_inventory_value()`.

Money is clamped at zero. Buying rejects non-stackable items that are already held. There is no shop screen, haggling, or per-character currency in this stage.

## Relationships

Relationship dimensions keep authored `minimum`, `maximum`, and `initial`. `change_relationship` clamps to those bounds. The Bonds screen lists each character dimension with its current value and, when scheduled, the active activity. This is the data foundation for later affinity systems, not a full dialogue-unlock system.

## Conditions and effects

Added condition types:

| Type | Fields |
| --- | --- |
| `time` | Optional `weekday`, optional `daypart`; both must match when supplied. |
| `money` | `op` and non-negative integer `value`. |

Added effect types:

| Type | Fields |
| --- | --- |
| `advance_time` | `minutes` 1–10080. |
| `change_money` | Integer `value`; result clamps at zero. |

Event triggers now include `travel` alongside `start` and `dialogue_end`.

## Validation

New diagnostics:

- `world.start_location_missing`, `world.no_start_location`;
- `location.self_connection`, `location.missing_connection`, `location.non_reciprocal`, `location.unreachable`;
- `schedule.missing_character`, `schedule.missing_location`, `schedule.overlap`;
- `encounter.missing_location`, `encounter.missing_character`, `encounter.missing_dialogue`;
- `quest.missing_initial_stage`, `quest.duplicate_stage`.

All condition/effect references are checked against variables, quests, stages, items, characters, dimensions, and the world.

## Generated output

A Stage 4 build adds:

```text
game/owvn_content/schedules.json
game/owvn_content/encounters.json
game/owvn_generated/40_encounters.rpy
game/owvn_runtime/30_world.rpy
```

`script.rpy` still owns flow, `20_state.rpy` owns saved defaults, and the content manifest records counts, world settings, and the content hash. Runtime files keep the Stage 3 ownership/hash behavior.

The generated `owvn_world` Ren'Py suite asserts start location, clock, money, weekday, scheduled presence, starting items, initial quest outcomes, eligible encounters, travel time, and a clock advance. It is emitted only when a world test can be made meaningful: locations exist, the start location is explicit, it has a connected target, and the opening dialogue has a say node.

## Studio

Stage 4 adds:

- Overview settings for start location, starting money, and clock day/weekday/time;
- Schedules and Encounters workspaces with world fields and structured conditions/effects;
- map coordinates and travel minutes on locations;
- `initialQuantity` on items, quest outcomes, time/money conditions, and time/money effects;
- a `travel` event trigger;
- the Stage 4 checklist and diagnostics.

Assisted Mode still needs no JSON. Advanced Mode remains a read-only authored/generated file view.

## Verification

Executed against the external SDK at `D:\Descargas\Descargas\renpy-8.5.3-sdk`.

- `pytest`: **106 passed** (104 unit tests plus 2 SDK integration tests).
- Sample `owvn validate`: **OK** — 1 character, 2 locations, 1 variable, 3 dialogues, 1 event, 1 scene, 1 ending, 1 schedule, 1 encounter, 1 quest, 1 item, 1 relationship.
- Sample `owvn lint`: **PASS** under Ren'Py 8.5.3.26051504.
- Sample `owvn test --suite all`: all five suites pass — `owvn_foundation`, `owvn_progression`, `owvn_story`, `owvn_world`, `owvn_ui`.
- Compiled content hash for the sample: `6b10020a8d6f8de5d74d48a1e2465a4f57d29250f02d589a0192d87d1faf74fa`.
- Studio production build: TypeScript typecheck, Vite renderer, and Electron main all pass.
- Studio smoke test: Stage 4 overview and settings save, schedule condition editor, encounter condition/effect editors, location map fields, and the `travel` trigger all present.

## Sample

`examples\harbor` is now **Harbor: Stage Four**:

- starts at the harbor on Monday, day 1, 08:00 with $12;
- harbor `(180, 520)` and lighthouse `(620, 220)`, 20 minutes per arrival;
- Mara's daily harbor schedule and her pier encounter;
- a third dialogue for the encounter;
- the fetch quest's return stage marked complete, and a starting lantern;
- the existing scene, conditional ending, and relationship.

## Known limits

- Regions are labels; no region records, map zoom/pan, or pathfinding.
- The clock has no months, years, or seasons.
- Weekday schedules are evaluated against the current day; overnight windows are not anchored to the start day.
- Schedules drive presence only; there is no autonomous NPC movement simulation.
- Encounters run on arrival and are one at a time; there are no random encounter tables.
- Economy has no shop UI, price modifiers, or currencies beyond one integer.
- Relationship dimensions are values and bounds; no automatic unlock rules.
- Save migration adds missing world keys at load but does not rewrite an old save's clock history.
