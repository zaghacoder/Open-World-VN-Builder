# Stage 6 — Advanced Mode

**Status: complete for the focused Stage 6 scope.**
Target: Ren'Py 8.5.3. Date: 2026-11-30.

## 1. Scope

Stage 6 makes the Advanced view a working code editor without weakening the
structured authoring model:

- hand-authored Ren'Py and Python live under `custom/`;
- generated `build/` files and authored `content/` data remain read-only in
  Advanced Mode;
- every custom write is path-contained, size-limited, UTF-8 validated, and
  backed up before replacement;
- custom files can be created and deleted from the Studio;
- **Check with Ren'Py** saves, compiles, runs lint, and renders structured
  diagnostics;
- generated build files retain ownership hashes and cannot be overwritten by a
  rebuild without an explicit `--force`.

This stage does not turn generated code into a second source of truth.

## 2. Backend changes

### `advanced.files`

Each entry now reports `owner` and `editable`:

| Root | Owner | Editable |
| --- | --- | --- |
| `build/` | generated | no |
| `content/` | authored | no |
| `custom/` | custom | yes |

Only `.rpy`, `.py`, `.json`, `.md`, and `.txt` files are listed. Symlinks and
Windows junctions are skipped by the listing and refused by read/write/delete
path resolution.

### `advanced.read`

Reads are restricted to `build/`, `content/`, and `custom/`; arbitrary project
paths such as `project.json` or `.owvn/` are refused. Files must be UTF-8, no
larger than 512 KB, and use one of the supported suffixes. A resolved target
must remain inside the project.

### `advanced.write`

- only writable under `custom/`;
- only the five supported text suffixes;
- 512 KB byte limit and no NUL bytes;
- creates parent directories for a new file;
- backs up an existing file before replacement;
- uses the store lock and atomic replace;
- returns the normalized path, byte size, `created`, and backup path.

### `advanced.delete`

Deletes only a custom source file, after taking a backup. It never deletes
generated or authored structured files.

### Recovery integration

Custom-file backups use the same `.owvn/backups/` store as authored JSON.
`backup.list` and `backup.restore` now include custom files, and recovery
snapshots include the `custom/` tree. Restore is still a full-file restore, not
a merge.

## 3. Studio changes

- Custom files open in a code editor with line numbers, monospace text,
  unsaved-change state, `Ctrl+S`, reload, create, and delete.
- Generated and authored files still open in the read-only code view with an
  owner badge.
- Switching files or leaving the application with unsaved changes prompts for
  confirmation.
- **Check with Ren'Py** saves the current custom file, compiles, runs lint, and
  shows each diagnostic with severity, file/location, and message.
- The Advanced header now states the boundary: custom is editable; generated
  output and structured content are not.
- Vite splits the React Flow vendor code into its own chunk so the main
  renderer bundle stays below the 500 KB warning threshold.
- The Electron smoke capture waits for the opened project's reload before
  running checks and exits deterministically, removing an intermittent startup
  race.

## 4. Verification

### Python

```powershell
$env:RENPY_SDK='D:\Descargas\Descargas\renpy-8.5.3-sdk'
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
```

Result: **136 passed in 72.93s** (132 unit/RPC plus 4 real-SDK integration
tests). Stage 5.5 ended at 135; Stage 6 added a custom edit/delete/restore
round-trip test and extended the advanced path-boundary test.

### Sample

```powershell
.\.venv\Scripts\owvn.exe lint examples\harbor
.\.venv\Scripts\owvn.exe test examples\harbor --suite all --timeout 240
.\.venv\Scripts\owvn.exe compile examples\harbor --json
```

- Lint: PASS. 8 dialogue blocks, 51 words, 265 characters, 1 menu, 3 images,
  20 screens.
- Suites: PASS for `owvn_foundation`, `owvn_progression`, `owvn_story`,
  `owvn_world`, `owvn_presentation`, and `owvn_ui`.
- Compile: 47 files, content hash
  `6f419f59261407285e333227e1d0713500cef49034400b4cb9a537787640079a`
  (unchanged from Stage 5.5).

### Studio

```powershell
cd apps\studio
npm run build
npm run smoke
```

- Build: TypeScript, Vite, and Electron passed.
- Renderer: 298.21 kB (88.27 kB gzip); React Flow chunk: 203.43 kB
  (66.47 kB gzip); CSS: 39.34 kB (7.95 kB gzip).
- Smoke: **26 checks passed in four consecutive runs**, including opening
  Advanced, editing and saving a custom file, creating and saving a custom
  Ren'Py script, running **Check with Ren'Py**, deleting the file, all 13
  content views, line-ID save/reopen, backup restore, and compile of 46 files
  in the temporary project.

## 5. Boundaries and limits

- There is no Monaco, syntax highlighting, full-text search, diff viewer,
  ownership fork workflow, or build-profile editor. The editor intentionally
  uses a dependency-free textarea with a line gutter.
- Advanced Mode edits `custom/` only. It does not allow arbitrary edits to
  generated output or structured JSON.
- `Check with Ren'Py` requires the external SDK configured for **Build & test**
  or `RENPY_SDK`.
- Custom-file backup restore can overwrite the selected custom file with the
  backed-up version. It is not a three-way merge.
- The Stage 5.5 generated suites remain regression/smoke coverage, not a claim
  of full Ren'Py behavior coverage.

## 6. Gates retained

Stage 1–5.5 behavior is unchanged. Stage 6 keeps the regression gate:

- 136 Python tests;
- all six generated Ren'Py suites;
- sample lint and compile;
- the Studio smoke harness.

Stage 7 remains a separate decision. It must not start by treating this
focused advanced editor as a full IDE.
