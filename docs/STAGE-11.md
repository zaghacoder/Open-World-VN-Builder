# Stage 11 — Project-wide search and refactor

**Status:** complete for the focused Stage 11 scope. Project format **2**,
record schema **2**, runtime save schema **1**, and protocol version **1** are
unchanged. The Stage 11 unsigned Windows x64 release is rebuilt; see section 4.

## Scope delivered

Stage 11 adds one safe, previewed, backup-first way to find and rewrite authored
prose across a whole project, with the same semantics in the Studio, the CLI,
and JSON-RPC.

Explicitly out of scope: refactoring hand-written `custom/` sources, plugin
hooks, AI-driven mass edits, and rewriting any stable identifier.

### 1. What is searched

Every authored document is indexed by `owvn_core.search`:

| Scope | Source | Replaceable text |
|---|---|---|
| `project` | `project.json` | `name` |
| `theme` | `theme.json` | `name` |
| 13 content kinds | `content/<kind>/<id>.json` | `name`, `description`, `title`, `label`, `text`, `epilogue`, `outcome` and other prose keys |
| `localization` | `localization/<language>.json` | `text` and `translation` lines |

Generated `build/` output, the `.owvn/` metadata tree, assets, and the external
SDK are never read or written.

The indexer walks string leaves in order and reports each with its JSON path
(`nodes[4].text`, `outcomes[0].label`, `settings.saveDirectory`, ...). A leaf is
**replaceable** only when its key is in `TEXT_KEYS`; every other leaf is still
reported so authors can find references, but it is marked protected with a
reason ("Stable identifier", "Reference or non-text field"). Stable `id`
fields, `lineId`, filenames, scene/dialogue/location/sprite/asset references,
condition variables, and slugs therefore cannot be rewritten by a refactor.

### 2. Query options

- Case sensitive (default: insensitive).
- Whole word (default: off).
- Regular expression (default: off).
- Scope: any subset of project, theme, the 13 content kinds, and localization.
- Match limit: `MAX_MATCHES = 2000`; `project.search` accepts
  `limit` in `1..2000`.

Validation rejects an empty or whitespace query, a query longer than 500
characters, a replacement longer than 8,000 characters, an invalid regular
expression, a pattern that matches empty text, and unknown scope names.

Results are grouped per document with match counts:

```json
{"query":"Harbor","matchCount":36,"totalMatchCount":36,"documentCount":14,
 "replaceableCount":21,"truncated":false,"limit":2000,
 "documents":[{"document":"content/locations/harbor.json","kind":"locations",
   "kindLabel":"Location","name":"Old Harbor",
   "matches":[{"document":"content/locations/harbor.json","path":"id","field":"id",
     "match":"Harbor","before":"","after":"","replaceable":false,
     "reason":"Stable identifier"}]}]}
```

### 3. Preview and batch apply

`plan_refactor` builds the complete replacement **in memory**: it revalidates
every rewritten document against its Pydantic model, then runs the same
`validate_bundle` gate the compiler uses, and reports any issue per file. It
never touches the disk, so a preview cannot corrupt a project.

`store.apply_refactor(project, bundle, theme, translations,
expected_content_version, reason="refactor")` is the only write path:

1. Refuses to run when `content_version` changed since the preview.
2. Under the project lock, writes **one batch backup** named
   `<timestamp>-refactor-<hash>/<relative path>` containing every file the batch
   will change.
3. Writes each changed file atomically, reloads the project, and validates the
   reloaded bundle.
4. Rolls every touched file back from the batch backup on any failure.
5. Bumps `content_version` exactly once and returns
   `{"reason","files","backup","backupName","contentVersion"}`.

Because the backup holds exactly the pre-apply bytes of the changed files,
restoring that one backup is the exact inverse of the batch. Studio Undo uses
this: after Apply it records a single batch entry
`{backupName, query, replacement, contentVersion, files}`, and **Undo last
refactor** calls `backup.restore` with that name and refreshes the snapshot.
Ten replacements still undo in one step.

A truncated search (more than 2,000 matches) produces
`search.truncated` as an **error**, so the preview is non-applicable and must be
narrowed before applying.

### 4. Surfaces

CLI:

```powershell
owvn search Harbor examples\harbor
owvn search "har\w+" examples\harbor --regex --kind locations --json
owvn refactor Harbor Cove examples\harbor                  # preview only
owvn refactor Harbor Cove examples\harbor --apply --json    # backup-first apply
```

`search` accepts `--case-sensitive`, `--whole-word`, `--regex`, repeatable
`--kind`, `--limit`, and `--json`. `refactor` additionally accepts `--apply`;
without it the command prints a preview and writes nothing. Exit code 2 marks
usage errors (unknown `--kind`); validation/refactor failures exit 1.

JSON-RPC (protocol version 1, capability `project-search-refactor`):

| Method | Purpose |
|---|---|
| `project.search` | Grouped matches, counts, truncation flag |
| `project.refactor.preview` | Validated plan plus an opaque `token` |
| `project.refactor.apply` | `{token}` → writes the batch, returns files, backup, snapshot |
| `project.refactor.discard` | `{token}` → `{discarded:true}` |

Preview tokens live only in sidecar memory (TTL 900 s, at most 8 outstanding,
evicted oldest-first). A token is invalidated by apply, discard, project
create/open, an AI apply, a backup restore, or any content-version change; a
stale apply returns `-32012` and writes nothing. Bad query options return
`-32602`.

Studio: **Search & refactor** in the sidebar. The view has query and replacement
fields, case/whole-word/regex toggles, scope chips for project, theme, all 13
content kinds, and localization, grouped results with highlighted matches,
counts, protected-field badges with reasons, a per-field diff preview with
issue list, an explicit Apply confirmation, and a batch strip with
**Undo last refactor**.

## Verification

- **211 pytest tests passed** with the external Ren'Py 8.5.3 SDK
  (previous baseline: 197). New: `tests/test_search.py`,
  `tests/test_search_rpc.py`, and `tests/test_search_cli.py` cover scope
  filtering, flags, protected identifiers, invalid patterns, plan/apply
  transactionality, batch backup, single version bump, stale plans, RPC
  tokens, discard, CLI JSON/human output and exit codes.
- Ruff clean; every core module byte-compiles.
- Schemas unchanged: all 18 still current; schema tests pass.
- Ren'Py lint clean on `examples/harbor`; six always-generated suites pass on
  Ren'Py 8.5.3.26051504.
- 250-record benchmark gate passed: seed 3,758.3 ms, load 729.0 ms, compile
  319.4 ms, validate 0.2 ms, 0 validation errors (cold runs: 4,056-4,158 ms
 seed, 1,471-1,800 ms load).
- Studio: TypeScript/Vite/Electron build clean (74 modules; renderer
  340.51 kB, React Flow 203.43 kB, CSS 51.54 kB).
- Electron authoring smoke: **44 checks**, including grouped search results,
  a refactor preview that includes `project.json`, apply with a backup, and a
  single batch undo that restores the project name.
- History and recovery-unit harnesses still pass.
- `owvn doctor`: 8 pass, 0 warn, 0 fail.
- Stage 11 installer rebuilt (generated 2026-12-03T17:41Z):
  `OpenWorldVNBuilder-Setup-0.1.0.exe`, 133,713,857 bytes, SHA-256
  `dbf6abc5ef85df265398ac24d14002250a3d78d4630dcee35c16ab741ae9d126`
  (blockmap 140,406 bytes, SHA-256
  `fde5a295df7661f4d12f285abe7abe7e4250a8001c85ede09767f7b6883feed6`;
  sidecar SHA-256
  `918c5620206e5db6c7dbf43ab7d98cee64d27b2b342e62fac2166dad1be847dd`,
  73 files, 30,305,131 bytes).
- Packaged self-test passed 12 checks: window, renderer, core handshake,
  project create/reopen, **project search**, **refactor preview**,
  **refactor apply**, **refactor batch restore**, validate, compile, audit;
  frozen sidecar, `packaged=true`, Electron 45.5.0, Python 3.12.10.
- Installer lifecycle on this Windows 11 x64 host: silent install to a fresh
  directory, reinstall over it, and silent uninstall all exited 0 and removed
  the target; the installed executable passed the 12-check packaged self-test
  before and after the reinstall.

## Compatibility and migrations

- No format or schema change. No new record fields. No migration required.
- Search and refactor are additive RPC methods; existing methods, error codes,
  and the protocol version are unchanged.
- Refactor preserves byte-identical stable IDs, `lineId` values, and file
  names.
- Existing backup listing, preview, restore, and rollback behavior is unchanged;
  refactor batches simply appear with the reason `refactor` and can be restored
  file-by-file from **Build & test → Backups** as well.

## Known limits and deferred work

- Only `TEXT_KEYS` are replaceable. Renaming a stable ID, a `lineId`, a scene,
  a location, or an asset path still requires an explicit, dedicated rename
  workflow; search will only report those references.
- Refactoring is literal/regex substitution. It does not rewrite
  `custom/` Ren'Py/Python sources, plugin code, or generated `build/` output.
- Cascading rewrites are not re-searched: a replacement that would create a
  new match (`Harbor` → `Harbor Cove`) is applied once per original match.
- Localization catalogs are searched, but the source `lineId` that joins them
  is protected, so translations stay attached after a refactor.
- AI-mass-edit proposals and a diff/fork review workflow remain deferred.
- The installer is still unsigned, Windows x64 only, with no auto-update and
  no clean-VM certification.

## Commands

```powershell
$env:RENPY_SDK = "D:\Descargas\Descargas\renpy-8.5.3-sdk"
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
.\.venv\Scripts\python.exe -m ruff check packages tests scripts
.\.venv\Scripts\python.exe scripts\benchmark.py --records 250 --check
.\.venv\Scripts\owvn.exe search Harbor examples\harbor
.\.venv\Scripts\owvn.exe refactor Harbor Cove examples\harbor

cd apps\studio
npm run test:history
npm run test:recovery
npm run build
npm run smoke
npm run dist
npm run smoke:packaged
```
