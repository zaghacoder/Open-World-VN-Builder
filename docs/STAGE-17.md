# Stage 17 — Scenarios you can edit

**Status:** implemented and gated.
**Engine target:** Ren'Py 8.5.3.
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1
(61 methods, 19 capabilities).

Stage 16 gave scenarios a product surface but left them hand-authored files:
the panel could run a playthrough, not change one. Stage 17 closes that loop. The
same four-step cycle — read, edit, preview, save — is available in the Scenarios
panel, from the CLI, and over RPC, and it shares one implementation so all three
cannot drift apart.

## What changed

| Area | Change |
| --- | --- |
| RPC | `scenario.source`, `scenario.preview`, `scenario.save`, `scenario.create` (57 → 61 methods) |
| Core | Canonical step reading, ordered serialization, `preview_scenario()`, `save_scenario()`, starter template, `scenario_revision()` |
| Store | `backup_authored_file()`, a scenario-scoped backup that cannot reach outside `scenarios/` |
| CLI | `scenario preview --file`, `scenario save [--save-as] [--file]`, `-` for stdin |
| Studio | JSON editor in the Scenarios panel with live validation, change count and rename warning |
| Smoke | The scenario check now edits a step, saves, and reverts it |

No schema, version, or capability changed: this is a new method group on the
existing `scenario-traces` capability plus a project-lock-guarded write path.

## The authoring cycle

1. `scenario.source {name}` returns the file text and its `revision`.
2. The client edits the text and calls `scenario.preview {name, text}`,
   optionally with `baseHash: revision`.
3. The result says whether the document is valid, how many steps it holds, the
   per-kind counts, and exactly which steps differ from the file on disk.
4. `scenario.save {name, text, baseHash}` re-validates, backs the file up, and
   writes it atomically under the project lock.

Preview is the authoritative validator: a document that previews invalid cannot
be saved, and save runs the same check again rather than trusting the client.

## How a save is guarded

- **Content**: `preview_scenario()` writes the candidate to a dot-prefixed temp
  file inside `scenarios/` (so `scenario.list` and `*.json` globs ignore it),
  loads it through the real loader, and always unlinks it in a `finally` block.
- **Concurrency**: a stale `baseHash` is refused with `-32013` before anything is
  written, so two windows cannot silently clobber each other.
- **Recovery**: the previous file is copied into `.owvn/backups/` before the
  write. `backup_authored_file()` re-checks that the target is a `.json` file
  directly inside `scenarios/`; the `custom/` ownership rule is not weakened.
- **Names**: `scenario.save` without `newName` never moves a file, and creating
  an existing slug is refused rather than overwritten.

## Renaming keeps the baseline

Baselines are named from a scenario's display name, so a rename would otherwise
orphan `scenarios/traces/<name>.json`. `save_scenario()` moves the baseline with
the file and reports `renamedFrom` and the new `baseline` path; the panel warns
before saving and the CLI prints the rename. A file-only change (one that does
not alter the display name) leaves the baseline untouched.

## Deliberate limits

- The editor writes JSON. There is no step builder, and the document must stay
  valid to be saved, so there is no "save draft". *(The step builder arrived in
  Stage 18; drafts still do not exist.)*
- Preview compares whole steps. A one-field change flags the step; field-level
  diffs are not shown. *(Stage 18 adds the per-field detail.)*

- A renamed scenario's old baseline is moved, not copied, so a crash between the
  two operations could leave the trace under the previous name in `backups/`.
  *(Stage 18 journals the move and replays it on the next listing.)*

- Still no screen clicking, dialogue choices, screenshots, or save/load steps.


## Verification

| Gate | Result |
| --- | --- |
| Core | preview unchanged/edit/delete/invalid JSON, ordered serialization, backup, stale hash, rename migration |
| RPC | source/preview/save round trip, `-32602`/`-32013`/`-32014`, duplicate create, no SDK or trust needed |
| CLI | preview and save round trip, duplicate refusal, stdin path |
| Studio | `npm run smoke` passes with the edit-and-revert check |
| Regression | 282 Python tests, `ruff check`, `git diff --check` |
| Protocol | 61 methods, 19 capabilities, protocol version 1 |
