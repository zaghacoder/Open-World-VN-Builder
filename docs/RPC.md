# RPC and extension contract

The Studio talks to the Python core over line-delimited JSON-RPC 2.0 on stdio.
There is no localhost listener. Each request is one JSON object on one line;
each response is one JSON object on one line.

## Handshake

Call `app.info` first. It returns the application version, the integer
`protocolVersion`, the project and record schema versions, the capability list,
and the sorted method names.

```powershell
owvn protocol --json
```

`rpc.catalog` returns the same contract with one descriptor per method:

```json
{
  "name": "project.create",
  "summary": "Create a starter project",
  "params": {"path": "string", "name": "string"},
  "result": "ProjectSnapshot"
}
```

The descriptor is documentation and a compatibility check, not a second
validator. The Python models and handler checks remain authoritative.

## Versioning policy

- `protocolVersion` is an integer. It changes only for a breaking request or
  response change, a removed method, or a changed error meaning.
- Adding a method, an optional parameter, a result field, or a capability is
  backward compatible and does not bump the protocol version.
- Method removal or a required-parameter change bumps the version and is
  announced in the stage documentation.
- `schemaVersions.project` and `schemaVersions.record` come from the migration
  registry. Stage 11 publishes **2** and **2**. A client must refuse a document
  newer than it understands; the core already refuses newer project and record
  formats with an "Update OWVN" message.
- Project format 2 and record schema 2 introduce recursive condition groups.
  Old flat condition lists remain accepted at the Python/API boundary and are
  normalized on read; new writes always use the group shape. See
  `docs/adr/0002-recursive-logic-v2.md`. Stage 10 adds optional
  `SceneStep.outcomes`; because the field defaults to `[]`, it is additive and
  does not bump either schema version.
- Plugins and future clients must declare the protocol version and capabilities
  they require. They must not import Python internals as their integration
  surface. See `docs/adr/0001-extension-contract.md`.

## Capabilities

The current list is `projects`, `structured-authoring`, `compile`, `lint`,
`renpy-tests`, `localization-export`, `localization-import`, `backup-restore`,
`advanced-custom-edit`, `project-audit`, `ai-assisted-authoring`,
`project-search-refactor`, `recursive-logic`, `code-intelligence`,
`code-change-sets`, `editor-navigation`, `project-diagnostics`,
`gameplay-kernel`, and `scenario-traces` (19 capabilities). Capabilities are
additive; clients must check the ones they need rather than assuming a fixed
count. `recursive-logic`
indicates that project/record format 2 and nested `all`/`any`/`not` conditions
are available. `gameplay-kernel` indicates that `actions` and `clues` are
supported record kinds and that generated projects include the native action
hub, evidence journal, and optional day cycle. `scenario-traces` indicates that
the `scenario.*` methods exist and that a project's `scenarios/` folder is
readable through them.

## Method groups

| Group | Methods |
| --- | --- |
| Application | `app.info`, `rpc.catalog`, `sdk.detect` |
| Project | `project.create`, `project.open`, `project.close`, `project.snapshot`, `project.update`, `project.validate`, `project.audit` |
| Search and refactor | `project.search`, `project.refactor.preview`, `project.refactor.apply`, `project.refactor.discard` |
| Authoring | `theme.save`, `entity.create`, `entity.save`, `entity.delete` |
| Assets | `asset.import`, `asset.preview`, `asset.delete` |
| Build and run | `project.compile`, `project.lint`, `project.test`, `project.launch`, `project.reveal` |
| Localization | `localization.export`, `localization.preview`, `localization.import` |
| Recovery | `backup.list`, `backup.preview`, `backup.restore` |
| Advanced Mode | `advanced.files`, `advanced.read`, `advanced.write`, `advanced.delete` |
| Code intelligence | `code.files`, `code.read`, `code.search`, `code.diagnostics`, `code.definitions`, `code.references`, `code.relationships` |
| Code change sets | `code.changes.preview`, `code.changes.apply`, `code.changes.discard`, `code.changes.list`, `code.changes.show`, `code.changes.undo` |
| AI authoring | `ai.status`, `ai.propose`, `ai.apply`, `ai.discard` |
| Scenarios | `scenario.list`, `scenario.steps`, `scenario.source`, `scenario.preview`, `scenario.save`, `scenario.create`, `scenario.validate`, `scenario.run`, `scenario.compare` |

## Search and refactor

`project.search` accepts `query`, optional `caseSensitive`, `wholeWord`, and
`regex` booleans, an optional `kinds` array, and an optional `limit` in
`1..2000`. `kinds` may contain `project`, `theme`, `localization`, and the 13
singular content kind names; an empty or omitted list means all scopes. A
result is grouped per document and includes `matchCount`, `totalMatchCount`,
`documentCount`, `replaceableCount`, `truncated`, `limit`, and `documents`.
Each match carries `path`, `field`, `match`, `before`, `after`, `replaceable`,
and an optional protected `reason`.

`project.refactor.preview` needs the same query options plus `replacement`.
It returns a validated in-memory plan with `changes`, `issues`, `applicable`,
counts, a `summary`, and an opaque `token` with `createdAt`. `applicable: false`
means Apply is blocked, for example a 2,000-match truncation or validation
failure. The preview writes nothing.

`project.refactor.apply` takes `{token}` and writes the batch only when the
project, content version, and plan still match. It takes one batch backup,
writes changed files atomically, reloads and validates the project, rolls back
on failure, bumps `content_version` once, and returns files, backup,
`backupName`, snapshot, summary, and changes. `project.refactor.discard` takes
`{token}` and returns `{discarded}`.

Apply refuses an unknown/expired token with `-32011` and a stale token with
`-32012`. Invalid query options use `-32602`. Tokens are memory-only, expire
after 15 minutes, are capped at 8 outstanding (oldest evicted), and are
invalidated by apply, discard, project create/open, AI apply, or backup restore.
Stable IDs, `lineId` values, references, and filenames are reported but never
rewritten.

## Code workspace

`code.files` indexes `custom/`, `content/`, and `build/` and returns each file's
normalized `path`, `owner` (`custom`, `authored`, `generated`), `editable`,
`language`, `size`, `revision`, `tooLarge`, and record identity. `code.read`
accepts only `.rpy`, `.py`, `.json`, `.md`, and `.txt`, requires UTF-8, and
caps files at 512 KB. Symlinks, junctions, and paths outside the project are
refused with `-32006`.

`code.search` accepts `query`, optional `caseSensitive`, `wholeWord`, `regex`,
`owners`, and `limit` (`1..500`). Results are grouped per file with line and
column; 500 matches truncates. `code.diagnostics` analyzes the disk or the
unsaved `overrides` map and returns `{diagnostics, summary, files}` where each
diagnostic carries `path`, `line`, `column`, `endColumn`, `severity`, `source`,
`code`, and `message`. `code.definitions` and `code.references` take a path,
line, and column and return locations. `code.relationships` maps every authored
record to its generated data/script.

`code.changes.preview` accepts `{files: [{path, text?, delete?, baseHash?}]}`
and returns `{applicable, token, files, conflicts, issues, summary, counts,
contentVersion, createdAt}`. Each file carries `action` (`create`, `update`,
`delete`), `diff` (unified), `beforeRevision`, `afterRevision`, `beforeText`,
`afterText`, and `conflict`. It writes nothing. Tokens are memory-only, expire
after 1,800 seconds, are capped at 8 outstanding, and are invalidated by
apply, discard, project create/open, AI apply, and backup restore.

`code.changes.apply` takes `{token, files?}`. It rechecks every revision and
the content version under the project lock, takes one batch backup, writes a
journal at `.owvn/change-sets/<name>.json`, writes/deletes atomically, reloads
and validates, and rolls back on failure. It bumps `content_version` once.
`code.changes.undo` takes `{name, files?}` and restores one file or the whole
set, reporting files edited since apply as conflicts. `code.changes.list`
lists persisted journals newest first, `code.changes.show` returns one journal
with per-file diffs and availability, and `code.changes.discard` drops a
preview token. Unknown/expired tokens return `-32011`; stale revisions return
`-32013` or are reported as conflicts.

`advanced.write` now requires the current `baseHash` (normalized SHA-256) and
rejects a stale write with `-32013` before backing up or replacing the file.
## Localization catalogs

`localization.export` writes a CSV and a JSON catalog and returns both paths,
the language, and the line count. `localization.preview` and
`localization.import` accept a CSV or JSON path (plus an optional target
language) and resolve it inside the project. A catalog uses
`owvn.localization` version 1, language `xx` or `xx-YY`, and rows keyed by the
stable `lineId`; source/translation text is capped at 8,000 characters.

Preview is read-only and returns:

```json
{
  "ok": true,
  "language": "es",
  "declaredLanguage": "es",
  "lineCount": 42,
  "translatedCount": 40,
  "missingCount": 2,
  "extraCount": 0,
  "duplicateCount": 0,
  "changedCount": 1,
  "missing": [{"lineId": "...", "source": "..."}],
  "extra": [{"lineId": "...", "reason": "..."}],
  "duplicate": [{"lineId": "..."}],
  "changed": [{"lineId": "...", "previousSource": "...", "currentSource": "...", "reason": "imported-source-changed"}],
  "invalid": []
}
```

Import previews again, refuses invalid/duplicate rows or a mismatched declared
language, backs up the previous `localization/<language>.json`, writes
atomically, reloads and validates the project, and rolls back on failure. It
returns the preview, resolved language, written path, backup path (or `null`),
and the new content version. A missing translation falls back to the authored
source at runtime; importing a catalog never rewrites dialogue records.

## AI proposals

`ai.status` probes an OpenAI-compatible `/v1` endpoint and returns the loaded
model list. A transport failure is reported as `{"ok": false, "error": ...}` so
a status panel can show it without treating the endpoint as a bad request.

`ai.propose` accepts `operation: "dialogue.draft"`, a prompt (at most 4,000
characters), an optional title, and a provider:

```json
{
  "baseUrl": "http://127.0.0.1:5001/v1",
  "model": "",
  "apiKey": "",
  "temperature": 0.7,
  "maxTokens": 900,
  "timeout": 120
}
```

HTTP is accepted only for loopback hosts; remote endpoints must use HTTPS.
Redirects are refused so an API key cannot be forwarded to another origin.
The key is never returned in a result or stored in the project. An empty key
falls back to `OWVN_AI_API_KEY`.

The model returns dialogue beats, not an arbitrary graph. The core resolves
speaker IDs against the project, creates stable node IDs and a terminating
`end` node, validates the resulting `Dialogue`, and stages it in memory. A
proposal contains a random token, the canonical record, warnings, usage, and
the `contentVersion` it was drafted from. Proposals expire after 15 minutes,
are capped at 12, and are cleared when the project is opened, closed, or
restored.

`ai.apply` is the only write step. It rejects a missing, expired, or stale
token with `-32011` or `-32012`, refuses a colliding ID, then writes the record
through the same backup-first `save_record` path as authored content. The
Studio never applies automatically.

## Custom-code confirmation

`project.lint`, `project.test`, and `project.launch` refuse a project that
contains `.py` or `.rpy` files under `custom/` unless the request includes
`"acknowledgeCustomCode": true`. The refusal is `-32013` with
`data.files` (first 20) and `data.count`. Compile, audit, and structured
authoring do not execute custom code and do not require it. The Studio asks
once per project and sends the flag; a raw CLI client must opt in explicitly.

## Errors

Standard JSON-RPC errors are used for framing and unknown methods. Expected
builder failures use the server range and include a message; validation errors
include structured `issues` where available.

| Code | Meaning |
| --- | --- |
| -32700 | Parse error |
| -32600 | Invalid request or JSON-RPC version |
| -32601 | Unknown method |
| -32602 | Invalid parameter shape |
| -32603 | Unexpected internal error |
| -32000 | Expected builder failure (validation, compile, SDK, project) |
| -32002 | No project is open |
| -32004 | Unknown record, file, or asset |
| -32005 | Unsafe, unsupported, too large, or non-text content |
| -32006 | Path outside the Advanced Mode boundary |
| -32010 | AI endpoint unavailable or returned an unusable draft |
| -32011 | AI proposal or code change-set preview is unknown or expired |
| -32012 | AI proposal, refactor preview, or code change-set is stale; the project changed |
| -32013 | Custom executable code requires explicit confirmation, or a file write is stale (`baseHash` mismatch) |

## Extension boundary

The stable extension surface is the protocol above plus the documented JSON
formats and the generated-file ownership hashes. It is not the Python module
layout. Future plugin work must be additive to this catalog, must operate on
`custom/` or through authoring RPC methods, and must never edit `build/` or
authored `content/` directly.

## Scenarios

`scenario.list` takes no parameters and returns `{scenarios}`. Each entry has
`name` (the scenario's own name), `path` (`scenarios/<file>.json`), `absolutePath`,
`valid`, `error`, `steps`, `description`, and `baseline` (the saved trace path or
`null`). An invalid file is reported, not thrown.

`scenario.validate` takes `{name}` — a file stem, a display name, or a path
relative to the project — and returns the scenario summary plus `report.kinds`
and `report.baseline`. It never needs the SDK.

`scenario.run` takes `{name, sdk?, timeout?, saveBaseline?, acknowledgeCustomCode?}`,
compiles, lints, and executes the scenario, then returns the run summary with
`outcome` (steps, assertions, failures, final state, and `comparison` when a
baseline exists) and `savedBaseline`. Custom code is refused with `-32013` until
acknowledged. A failed run is still a result object; only invalid input or a
missing SDK raises an error.

`scenario.compare` takes either `{expected, actual}` or `{name, actual?}`; the
second form uses `scenarios/traces/<name>.json` as the expected side and raises
`-32014` when no baseline has been saved. A missing trace file is also `-32014`.
Results carry `mode`, the resolved paths, `equal`, `differences`, and `groups`
(per-family difference counts).
`scenario.steps` takes `{name}` and returns `{path, name, description,
revision, steps, kinds, form}`. `steps` are the authored step objects, and `form`
is the editor vocabulary — the ordered field list for every step kind, with each
field's `name`, `type`, and whether it is `required` — so a client can build a
structured editor without hard-coding the schema.

`scenario.source` takes `{name}` and returns `{path, text, revision, name,
description, steps, texture}`. `revision` is the SHA-256 of the file's text with
LF line endings, so a client can prove the file did not change underneath it.

`scenario.preview` takes `{text, name?, baseHash?}` — `text` may be JSON text or a
structured object — and validates it without writing. It returns `{valid, error,
steps, kinds, baseline, changed, changes, edits, rename, name}`. `changes` is one
boolean per step in the new document, `true` where a step was added or replaced;
it is empty without a `name` to compare against. `edits` explains those changes
one step at a time: `{index, kind, label, change, fields}`, where `change` is
`added`, `removed`, or `edited` and `fields` lists `{field, before, after}` for
each value that moved. `rename` names the previous display name when saving
would move a saved baseline. Invalid JSON and schema errors are
reported in `valid`/`error`, not thrown, so an editor can poll it as the author
types; only a missing reference or an oversized document is `-32014`/`-32005`.

`scenario.save` takes `{text, name?, newName?, baseHash?}` and validates, backs
up, and writes under the project lock. With `name` it overwrites that file; with
`newName` it creates `scenarios/<slug>.json`. It returns `{path, name, steps,
created, renamedFrom, baseline, backup, revision, report}`. A `baseHash` that no
longer matches is `-32013` (the file changed on disk), a duplicate `newName` is
`-32013`, invalid content is `-32602` with the validator's message, and an unknown
`name` is `-32014`. Renaming a scenario moves its saved baseline; the backup is
written to `.owvn/backups/` like any other authored file.

`scenario.create` takes `{name}` and writes a two-step starter scenario
(a `start` checkpoint and one `sleep`), returning the same result as `save` plus
`text`. An existing name is `-32013`.

Authoring methods never need the SDK and never execute `custom/` code, so they
work without `--trust-custom-code`.
