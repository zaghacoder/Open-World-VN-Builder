# Stage 1 — Foundation

Stage 1 is the headless, testable foundation for the Open World Visual Novel Builder.

## Delivered

- Python 3.12 core package (`owvn-builder`) with Pydantic v2 schemas and stable ID rules.
- Authored project storage under `project.json`, `content/`, `custom/`, `assets/`, and `.owvn/`.
  Authored records and editor metadata are separate from generated build output.
- Atomic JSON/text writes, per-record backups, a PID-aware project lock, and project snapshots.
- One-version-at-a-time migration registries for project and record formats.
- Referential validation for records, dialogue graph targets, speakers, variables, effects,
  location backlinks, reachability, duplicate choice captions, and type/bounds checks.
- Deterministic content pack with a SHA-256 content hash and a per-file build manifest.
- Reusable Ren'Py 8.5.3 runtime: content loader, state, dialogue/choice screens, quick menu,
  main menu, preferences, save/load, confirm, notify, and input screens.
- Generated character, state, dialogue, start, options, and testcase files.
- Generated testsuites: foundation branching checks and UI menu/save checks.
- External SDK detection pinned to exactly Ren'Py 8.5.3, lint, test, and launch bridges.
- JSON Schema export for project, character, location, variable, dialogue, and content pack.
- Headless CLI: `init`, `validate`, `compile`, `lint`, `test`, `launch`, `sdk detect`,
  `schema export`, and `info`.

## Build layout

```text
<project>/
  project.json
  content/{characters,locations,variables,dialogues}/<id>.json
  custom/                         # user Ren'Py/Python files copied into builds
  assets/                         # copied to game/assets
  .owvn/                          # lock, backups, lint reports, snapshots
  build/dev/                      # generated, replaceable output
    game/
      owvn_runtime/               # framework runtime
      owvn_content/               # normalized JSON + hash manifest
      owvn_generated/             # generated .rpy definitions/state/dialogue
      script.rpy, options.rpy, testcases.rpy
      assets/, custom/
    .owvn-build.json
    build-manifest.json
```

Generated files are owned by the compiler. A rebuild refuses to overwrite a generated file
whose bytes no longer match the last build manifest; `owvn compile --force` is the explicit
escape hatch. Move lasting changes into authored content or `custom/`.

## Commands

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\owvn.exe init projects\Starter --name "Starter"
.\.venv\Scripts\owvn.exe validate projects\Starter
.\.venv\Scripts\owvn.exe compile projects\Starter
$env:RENPY_SDK = "D:\Descargas\Descargas\renpy-8.5.3-sdk"
.\.venv\Scripts\owvn.exe lint projects\Starter
.\.venv\Scripts\owvn.exe test projects\Starter
```

`lint`, `test`, and `launch` require the external SDK. `compile` does not.

## Verification

- `pytest`: 49 unit/CLI/schema/migration tests pass; the real-SDK integration test is skipped
  unless `RENPY_SDK` is set (50 tests collected in total).
- Real Ren'Py 8.5.3 integration: generated project passes lint and both `owvn_foundation`
  and `owvn_ui` testsuites.
- `owvn schema export` writes the six schemas, index, and README into `packages/schema/`.
- The starter project has one character, two locations, one typed variable, and one branching
  dialogue graph. It exercises effects, save/load, choices, and generated assertions.

## Explicitly not in Stage 1

- The Electron/React studio and its visual editors.
- The AI assistant and local llama.cpp provider.
- Plugins, additional gameplay systems, localization workflow, and packaged installers.
- Full coverage of all 111 Ren'Py 8.5.3 documentation pages. The page inventory is a plan;
  only the targeted pages recorded in that document have been read so far.

## Next

Stage 2 is the first vertical authoring slice: project browser, character/location/dialogue
forms and graph editing, validation diagnostics, compile/lint/test actions, and a shared
project model between the studio and the Python core.
