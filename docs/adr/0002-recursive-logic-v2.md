# ADR 0002: Recursive logic v2

- Status: accepted for Stage 9.1
- Date: 2026-11-29

## Context

Stage 3–8 project formats represented conditions as a flat list. The list was
implicitly ANDed, so authors could not express OR, NOT, or precedence. The
runtime, compiler, validators, and Studio all depended on that flat shape, and
existing projects must keep opening without losing author work.

The six leaf condition types are sufficient. The missing capability is Boolean
composition, not new leaf semantics.

## Decision

1. Every gated record stores either `null` or a recursive **condition group**.
   The root is never a bare leaf. A group is:

   ```json
   {"type": "all", "children": [ ... ]}
   ```

   `type` is `all`, `any`, or `not`. `all` and `any` require at least one
   child; `not` requires exactly one. Leaves keep the existing six types:
   `variable`, `quest`, `item`, `relationship`, `time`, and `money`.

2. The limits are part of the authored format:
   - maximum depth: **16** (a group containing one leaf has depth 2);
   - maximum total nodes: **256**.

   The model, exported JSON Schema, validator, compiler test data, and runtime
   all enforce or respect the same limits.

3. The root group is optional. `null` or an absent `conditions` key means
   "always active". An empty v1 list becomes `null`, not an empty group. This
   avoids two encodings of the same condition.

4. Legacy flat lists are accepted only as migration input. The record
   migration normalizes `[leaf, ...]` to
   `{"type": "all", "children": [...]}`, a bare legacy leaf to an `all` group,
   and `[]` to absence. New writes are canonical groups. The model also accepts
   a leaf or list at the Python boundary for compatibility, but serialized
   output always follows the group shape.

5. Project format **2** and record schema **2** are introduced together. The
   record schema version is global across all 13 record kinds because
   `record_migrations` is a single versioned registry, not a per-kind registry.
   Splitting versions per kind would require a second migration mechanism and
   is deliberately out of scope.

6. Migration runs through the existing backup-first store path. Every migrated
   project and record is backed up before replacement. Migrations are
   idempotent and never modify `extensions`. A future project or record version
   is refused with an "Update OWVN" message; it is not rewritten.

7. Conditions are authored content, not saved game state. The runtime save
   schema remains **1**. The compiler embeds the full expression into generated
   guards and content packs. `owvn_conditions_met` evaluates the same expression
   for choices, scene steps, events, endings, schedules, and encounters.

8. Studio delegates condition editing to a recursive, keyboard-accessible
   group builder. It edits the root group in place, supports add/remove/nesting,
   and offers a plain-language summary. The Advanced Mode JSON remains the
   escape hatch.

9. Recursive logic is advertised as the additive `recursive-logic` capability.
   The JSON-RPC protocol version stays **1** and no RPC method is added.

## Compatibility

- A v1 project opens, migrates to v2, validates, compiles, and runs without
  losing effects, IDs, localization IDs, or extension data.
- A v2 project is readable by this release and later. A v1 binary cannot open
  it; the v2 project must be migrated back only by an explicit downgrade tool,
  which this release does not provide.
- A v3 or newer project or record is refused rather than partially read.
- Old clients that only send flat lists still work at the Python/API boundary,
  but they receive canonical group shapes from new snapshots.

## Consequences

- The generated schema is recursive and uses a discriminated union. Consumers
  must walk `children` rather than assuming one list level.
- Validation diagnostics point into the tree, for example
  `events/lantern_welcome.json#conditions.children[1].children[1]`.
- Generated labels, localization IDs, output names, and RPC method names are
  unchanged.
- Future leaf types can be added without changing the group envelope. Future
  group operators are a format change and must follow the version policy.

## Non-goals

- Scene branching, custom actions/triggers, plugins, content-pack import/export,
  AI proposal changes, animation, shops, and progression changes.
- Per-record schema versions, downgrade tooling, or a separate save-schema
  migration.
