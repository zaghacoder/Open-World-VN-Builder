# Open World VN Builder — user manual

This manual covers the Stage 14 Studio and headless CLI for Ren'Py 8.5.3. For the exact support boundary, read `docs/SUPPORTED-FEATURES.md`; for gameplay-prose localization and audio rollback read `docs/STAGE-14.md`, for the gameplay kernel read `docs/STAGE-13.md` and `docs/STAGE-13.1.md`, for Stage 12 code-workspace evidence read `docs/STAGE-12.md`, and for the install/upgrade/uninstall baseline read `docs/STAGE-10.md`.

## 1. Requirements

- Windows 10/11 x64 (the current release target).
- Installed release: no Python or Node.js installation is required. Development/packaging from source needs Python 3.12+ and Node.js 22.12+.
- An external Ren'Py **8.5.3** SDK. The SDK is never copied into a project or modified.
- No separate Ren'Py install is needed to create, validate, compile, or audit a project. Lint, generated tests, and launch need the SDK.
- Optional AI drafting needs an OpenAI-compatible endpoint. A local KoboldCpp, llama.cpp, LM Studio, or Ollama server is recommended; no model is bundled.

### Installed release

1. Verify `OpenWorldVNBuilder-Setup-0.1.0.exe` with the adjacent `SHA256SUMS.txt`.
2. Run the installer. It is per-user, installs without administrator rights by default, and lets you choose the directory.
3. Launch **Open World VN Builder** from the Start menu or desktop shortcut.

The build is unsigned, so Windows SmartScreen may ask for confirmation. The installed app includes Electron, the frozen Python sidecar, and the OWVN framework. Uninstall removes the application directory but preserves `%APPDATA%\owvn-studio` (settings and logs are kept; projects live wherever you created them). The external Ren'Py SDK is still required for lint, tests, and launch; set it in **Build & test**.

The repository virtual environment is the recommended Python environment:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
.\.venv\Scripts\owvn.exe doctor
cd apps\studio
npm ci
```

For a manual install, use `pip install -r requirements.lock` followed by `pip install -e . --no-deps` so the lock stays authoritative. `scripts\bootstrap.ps1 -CheckOnly` verifies an existing environment without modifying it.

### Clean-machine checklist

For a packaged release, verify the artifact hash, install it, launch it, create and compile a project, then uninstall. The app must work without Python, Node.js, or a Ren'Py SDK; lint/test/launch still require the SDK. This procedure has been run on the current Windows host but **not** in a clean VM; do not treat it as a clean-machine certification until that run is attached to `docs/STAGE-8.md`.

For development from a checkout, on a machine with Python 3.12 and Node.js 22.12+ but no repository environment:

1. From the checkout root, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bootstrap.ps1`.
2. Set `RENPY_SDK` to the external 8.5.3 SDK and run `.\.venv\Scripts\owvn.exe doctor --sdk $env:RENPY_SDK`.
3. Run `.\.venv\Scripts\python.exe -m pytest -o addopts= -q`.
4. In `apps\studio`, run `npm run build`, `npm run smoke`, and (for packaging) `npm run dist`.
5. Open `examples\harbor`, compile, lint, and run the generated suites.

The bootstrap installs the exact `requirements.lock`, the editable package without dependency resolution, and Studio from `package-lock.json`. It then runs the doctor. `-CheckOnly` verifies an existing environment and changes nothing.

## 2. First project

### Studio

```powershell
cd apps\studio
npm run dev
```

1. Select **New project**.
2. Choose an empty folder. The folder becomes the project root and receives a starter content pack.
3. Enter a project name and create it.
4. The project opens in **Overview**. The path is remembered for the next launch.

Use **Open** to choose an existing OWVN folder. A folder is an OWVN project when it contains `project.json` and the expected content folders.

### CLI

```powershell
.\.venv\Scripts\owvn.exe init examples\Demo --name "Demo"
.\.venv\Scripts\owvn.exe validate examples\Demo
.\.venv\Scripts\owvn.exe compile examples\Demo
```

## 3. Studio tour

| Area | Purpose |
| --- | --- |
| Overview | Project name, start dialogue/scene/location, money, clock, resolution, developer mode, validation summary |
| AI Writer | Local-first dialogue drafting, connection/model check, preview, Apply/Discard |
| 15 content workspaces | Record list + structured form (and graph/timeline where relevant) |
| Presentation | Theme tokens, typography, motion, audio defaults, accessibility, asset library |
| Search & refactor | Project-wide prose search, scoped preview, backup-first batch replacement, batch undo |
| Build & test | SDK path, compile, lint, generated Ren'Py suites, launch, backups |
| Advanced | Read-only view of generated, authored JSON, and `custom/` files |

All normal edits are through forms. No Ren'Py or Python knowledge is needed in Assisted Mode. Stage 12 adds a code workspace for hand-written Ren'Py under `custom/`; `content/` and `build/` remain read-only there.

## 4. Authoring workflow

### Characters, variables, quests, items, relationships, sprites

Select the workspace, create a record, fill the fields, and press **Save**. IDs are stable and cannot be changed after creation. Use the asset pickers for sprite bases, item icons, backgrounds, and sounds; do not type a path unless it is already registered or intentionally unregistered.

Layered sprites use the **Layers** JSON field. The accepted shape is:

```json
[
  {
    "id": "expression",
    "attributes": [
      { "id": "neutral", "image": "sprites/mara/neutral.png", "default": true },
      { "id": "smile", "image": "sprites/mara/smile.png" }
    ]
  }
]
```

Layer and attribute IDs become Ren'Py sprite attributes. Use registered image paths. A sprite can use a base image, layers, or both.

### Dialogues

1. Create a dialogue and set its entry node.
2. In the graph, select a node to open the inspector.
3. Build say, choice, jump, effect, and end nodes. Link them with next/target or choice targets.
4. Give important lines a localization ID. It must match `^[a-z][a-z0-9_]{1,127}$`; dots are invalid.
5. Save. The graph persists node positions automatically under the dialogue's Studio metadata.

Conditional choices hide when their conditions fail. A choice without conditions is always visible. Keep at least one node in a dialogue.

### AI Writer

AI Writer drafts a linear dialogue from a short scene instruction. It is
optional and does not change the project until you approve a draft.

1. Start an OpenAI-compatible server and note its URL, for example
   `http://127.0.0.1:5001/v1`.
2. Open **AI Writer**, enter the endpoint, and press **Test connection**. The
   model field lists what the endpoint reports; choose one or keep the default.
3. Enter a title and a concrete prompt: who speaks, what changes, and how the
   exchange should end. Keep it under 4,000 characters.
4. Press **Generate draft**. A local 4K-context model can take roughly 30
   seconds. Generation only stages a proposal.
5. Review the beats, warnings, usage, and raw JSON. Unknown speakers are
   rendered as narrator lines with a warning.
6. Press **Apply dialogue** to write one validated `content/dialogues/<id>.json`
   record, or **Discard**. Apply is refused if the project changed since the
   draft or the generated ID already exists.

The draft is a say chain plus an `end` node. It does not create choices,
effects, sprites, audio, scene references, or translations; wire it into a
scene or ending with the normal editors. The API key stays in the form for the
current session only. For a remote provider, set `OWVN_AI_API_KEY` before
launching the Studio if you do not want to retype it.

CLI equivalent:

```powershell
.\.venv\Scripts\owvn.exe ai status --base-url http://127.0.0.1:5001/v1
.\.venv\Scripts\owvn.exe ai draft examples\harbor `
  --base-url http://127.0.0.1:5001/v1 `
  --prompt "Mara finds a cargo manifest that does not match the crates." `
  --title "The Mismatched Manifest"
```

Add `--apply` only after reviewing the result. `--json` prints the full proposal
and metadata as JSON; without it, the CLI prints a compact beat preview.

### Scenes

Create a dialogue first, then create a scene and add steps. A step selects a dialogue, transition, optional note, conditions, effects, and optional outcomes. By default, a failed step condition skips that step and the scene continues to the next step. Add an outcome to branch instead: outcomes are evaluated in order, the first match wins, and a target may jump to a later scene step or end the scene. When no outcome matches, the scene falls through to the next step. Only forward targets are legal; cycles and backward jumps are rejected. The scene location is optional.

### Events, encounters, endings, schedules

- **Events** trigger at game start, at dialogue end, or on travel, according to their authored trigger and conditions.
- **Encounters** are checked when the player is at a location; use conditions and a once/cooldown policy.
- **Endings** are evaluated by priority (descending), then ID. Their condition expression must pass.
- **Schedules** determine NPC presence by weekday/daypart. A character with no schedule is present for encounter checks.

Use the structured condition/effect editors. A blank condition panel means the
record is always active. **Add condition** creates an `all` group with one
leaf. Use **+ Condition** to add a leaf to a group, **+ Group** to nest, and the
operator selector to switch between **All must pass**, **Any may pass**, and
**Not (one condition)**. `not` keeps exactly one child. Groups are limited to
16 levels and 256 nodes. For time conditions, choose a weekday and/or daypart;
an empty field means any.

### Actions, evidence, and the day cycle

Open **Actions** in the entity navigation. Each action can declare:

- one or more **location IDs** (empty means available everywhere);
- a **category** and **order** for the generated hub;
- **cost JSON** with `minutes`, `money`, `variables`, and `items`;
- typed **conditions** and **effects** using the same editors as events;
- **result text**, a preferred locked reason, and an optional follow-up dialogue;
- **once only**, **once per day**, or a **cooldown in minutes**.

The cost editor expects an object shaped like:

```json
{
  "minutes": 30,
  "money": 2,
  "variables": [{"variable": "energy", "amount": 1}],
  "items": [{"item": "lantern", "quantity": 1}]
}
```

Costs are checked before anything changes. If an action fails midway, costs,
time, inventory, variables, relationships, clues, action usage, and the music/ambience tracks are restored. Sleep and daily-effect failures use the same rollback.

Action names, descriptions, locked text, and result text plus clue names and descriptions are exported to localization catalogs automatically. Open **Evidence** to author clues. A clue marked **Starts discovered** appears
in the journal immediately; otherwise it needs an action or effect with
**Discover clue**. Evidence records the discovery day and minute.

Open **Overview** to enable the day cycle, set the wake time, and optionally set
a final day. Daily effects run at each midnight; sleep effects run after waking.
The generated hub shows a **Sleep** button when the cycle is enabled and gives a
reason when sleeping is blocked.

The generated tests `owvn_gameplay` and `owvn_gameplay_ui` exercise these
systems automatically. `owvn_gameplay_ui` drives the real action and Evidence
screens, so it is slower than the pure suites.

## 5. Presentation

### Theme

Open **Presentation → Theme**. Edit the 11 colour tokens, typography, text-scale bounds, transitions, motion, audio defaults, and accessibility defaults. Press **Save theme**. Changes are validated before they reach disk.

Fonts and backgrounds must be registered image/font assets. Leave the font blank to use the Ren'Py default.

### Assets

Open **Presentation → Assets**:

1. Choose a file (PNG/JPEG/WebP/GIF, OGG/Opus/MP3/WAV, TTF/OTF).
2. Give it a name, tags, and description.
3. Import. The file is copied under `assets/`, hashed, and registered.
4. Preview images, play audio, reveal a file, or remove it.

Removal is blocked while authored content still references the asset. The build copies the whole `assets/` tree; unused assets are not pruned automatically.

## 6. Validate, compile, lint, test, launch

### CLI

```powershell
$env:RENPY_SDK = "D:\path\to\renpy-8.5.3-sdk"

.\.venv\Scripts\owvn.exe validate examples\harbor
.\.venv\Scripts\owvn.exe compile examples\harbor --force
.\.venv\Scripts\owvn.exe lint examples\harbor
.\.venv\Scripts\owvn.exe test examples\harbor --suite all
.\.venv\Scripts\owvn.exe launch examples\harbor
```

Compile does not need the SDK. Lint/test/launch do. `--json` is available on commands that return machine-readable summaries.

### Studio

Enter the SDK path in **Build & test** and press **Detect SDK**. Then use:

- **Compile** to produce `build/dev`.
- **Lint** to compile and run Ren'Py lint.
- **Run all tests** for the eight always-generated suites (plus `owvn_localization` when translations are present).
- **Audit project** to check validation plus asset hygiene without building.
- **Play** to launch the built game.

Diagnostics are shown with severity, file, line, and message. Ren'Py 8.5.3 can exit successfully while lint still reports problems; OWVN treats parsed lint findings as failures.

Project audit reports validation errors plus warnings for registered assets that nothing references and files under `assets/` that are not registered. Asset paths that differ only by case are errors, because Windows would resolve them but Linux would not. CLI: `owvn audit examples\harbor --json`.

### Test suites

The generated suites are:

- `owvn_foundation`
- `owvn_progression` (save/load/rollback)
- `owvn_story` (dialogue, choices, endings)
- `owvn_world` (state, travel, clock, encounters)
- `owvn_presentation`
- `owvn_gameplay` (costs, usage policy, cooldowns, day cycle, clues)
- `owvn_gameplay_ui` (action hub and Evidence screen)
- `owvn_ui`
- `owvn_localization` — generated only when translated dialogue/choices exist; checks a translated say, a translated choice rendered through `renpy.substitute`, and language reset. A separate real-SDK Stage 14 test covers translated action/clue prose.

Run one suite from the CLI:

```powershell
.\.venv\Scripts\owvn.exe test examples\harbor --suite owvn_story
```

Generated testcases describe the authored content. They are not a replacement for gameplay QA and do not claim full Ren'Py coverage.

### Scenario traces

A scenario is a versioned JSON playthrough. It drives native actions, travel, sleep, clock advances, assertions, and checkpoints, then writes a stable trace. Use it when you need to prove that two builds behave the same, not merely that both launch.

```powershell
.\.venv\Scripts\owvn.exe scenario list examples\harbor
.\.venv\Scripts\owvn.exe scenario validate examples\harbor\scenarios\fourteen-days.json
.\.venv\Scripts\owvn.exe scenario run examples\harbor fourteen-days --save-baseline
.\.venv\Scripts\owvn.exe scenario run examples\harbor fourteen-days
.\.venv\Scripts\owvn.exe scenario compare baseline.json .\.owvn\harbor-trace.json
```

A scenario can be named instead of pathed: names and `scenarios/relative.json` paths both work. `--save-baseline` stores the trace at `scenarios/traces/<name>.json`; every later plain `run` compares against that file and prints `Baseline: match` or the differing fields. Pass `--trace` for a throwaway comparison with some other build's trace.

`scenario run` compiles with tests, lints the real build, and executes the generated `owvn_scenario` suite. A lint error, failed assertion, unexpected step outcome, or missing trace returns non-zero. A baseline mismatch is reported but does not change the exit code, because the run itself succeeded. `--json` returns the whole trace, the comparison, and diagnostics in one object.

In the Studio, **Build & test → Scenarios** lists every `scenarios/*.json` with its step count and baseline state, validates the selected file without an SDK, runs it against the configured SDK, saves or refreshes a baseline, and shows the failing steps plus field-level differences grouped by state family. Custom code still requires confirmation, and the core enforces the same acknowledgement.

The same panel edits scenarios. Selecting one opens its steps, one row per step, with a control for every field that kind accepts: an assertion gets a path, an operator, and a value; an advance gets its minutes; a travel gets its destination. Each row can be moved up or down, duplicated, or deleted, and the six kind buttons under the list add a new step with usable defaults. Switching a step's kind keeps its label.

Edits validate as you type: the header reports the step count, the per-kind breakdown, and how many steps differ from the file on disk, and the change list names the fields that moved (`label night → night two`). A **JSON** toggle shows the same document as text for anything the forms do not cover; the two views cannot disagree, because both edit the same parsed document. **Revert** restores the saved file. **Save scenario** re-validates, copies the previous file into `.owvn/backups/`, and writes under the project lock; **New scenario** starts from a two-step template. Nothing is written while the document is invalid.

The command line offers the same cycle, for scripted edits or review:

```powershell
.\\.venv\\Scripts\\owvn.exe scenario preview examples\\harbor fourteen-days --file edited.json
.\\.venv\\Scripts\\owvn.exe scenario save examples\\harbor fourteen-days --file edited.json
.\\.venv\\Scripts\\owvn.exe scenario save examples\\harbor --save-as "Day 1 loop" --file edited.json
Get-Content edited.json | .\\.venv\\Scripts\\owvn.exe scenario preview examples\\harbor fourteen-days --file -
```

`preview` prints the step count, the per-kind breakdown, and the number of added or changed steps, and exits non-zero when the document is invalid. `save` refuses an existing name instead of overwriting it and prints the backup it created.

The trace records day, minute, weekday, location, money, variables, inventory, clues, action usage, relationships, quests, ending, language, sleep availability, and every action's availability and reason. Assertions use dotted paths such as `variables.energy`, `clues.harbor_ledger.day`, or `actionReasons.mend_nets`. State comparison reports field-level expected and actual values.

Scenario steps and limits are defined in `docs/STAGE-15.md`; the Studio panel is documented in `docs/STAGE-16.md`. The harness does not click screens, choose dialogue options, capture screenshots, or load saves; generated suites still cover those contracts.

## 7. Backups, autosave, and recovery

Every authored write, every refactor batch, and every custom-file overwrite/delete keeps the previous version in `.owvn/backups/`. The backup panel is in **Build & test → Backups & recovery**.

Separately, the Studio autosaves the **current unsaved draft** after 650 ms of inactivity. If the app closes before you press **Save**, the next launch of that project shows a recovery banner. Apply the draft to restore the fields, or discard it. Ctrl/Cmd+Z undoes up to 250 draft edits; Ctrl/Cmd+Shift+Z or Ctrl+Y redoes. Consecutive changes to one field coalesce into one undo step; structural graph edits do not.

- **List**: newest first, with reason, time, file count, and size.
- **Preview changes**: a read-only comparison reporting create, update, or unchanged for each file in the backup.
- **Restore**: confirm, then OWVN restores the selected files and reloads the project.
- A recovery snapshot of the current state, including `custom/`, is created before any restore.
- If validation or reload fails, the restore is rolled back. Newly created files from the failed restore are removed.

CLI:

```powershell
.\.venv\Scripts\owvn.exe backup list examples\harbor
.\.venv\Scripts\owvn.exe backup preview 20260101T120000123456Z-manual-abcdef --project examples\harbor
.\.venv\Scripts\owvn.exe backup restore 20260101T120000123456Z-manual-abcdef --project examples\harbor
# Restore only one file:
.\.venv\Scripts\owvn.exe backup restore <name> --project examples\harbor --file content/characters/mara.json
```

Restoring an old backup is a full-file restore, not a merge. It can also revert newer unrelated edits contained in that backup. Compile output is not part of backups; rebuild after restoring. Custom-source restores use the same backup list and `--file custom/<path>`.

## 8. Advanced Mode and custom files

**Advanced** separates three ownership classes:

- `build/` — generated output, read-only in the Studio.
- `content/` — structured authored JSON, read-only in Advanced Mode (edit it through the entity workspaces).
- `custom/` — hand-written Ren'Py, Python, JSON, Markdown, and text, editable in the Studio.

**Advanced → Code** is the Stage 12 code workspace. Select a file under **custom** to open it in Monaco. The editor provides line numbers, folding, bracket matching, search/replace, multi-file tabs, per-file and global dirty state, undo/redo, and `Ctrl+S`. It also provides offline Ren'Py/Python/JSON/Markdown diagnostics, go-to-definition, find-references, project-wide code search, quick open, recent files, and authored-vs-generated badges. **Check with Ren'Py** saves the current file, compiles, runs real Ren'Py lint, and lists diagnostics with file and line. Creating a file requires one of `.rpy`, `.py`, `.json`, `.md`, or `.txt`; the 512 KB limit applies.

Code changes go through the change-set pipeline. **Preview changes** shows a unified diff per file and flags stale revisions; **Apply** writes only after validating the path, the 512 KB limit, and the `baseHash`, and backs up each previous version atomically. A change set can be reverted as a whole or file by file. The journal lives under `.owvn/change-sets/` and is limited to 4 MB per batch. Ren'Py syntax errors block apply; warnings do not.

Put hand-written Ren'Py files in the project's `custom/` directory. They are copied into the build. Do not edit files under `build/` directly; builds are generated and ownership-hashed. If a generated file was edited by hand, the build stops rather than silently replacing it. Use **Compile with force** only when you intend to discard that edit.

The RPC `advanced.write` method is restricted to `custom/`; reads are restricted to `build/`, `content/`, and `custom/`. Paths are resolved and contained, writes are UTF-8 and size-checked, and existing custom files are backed up before replacement or deletion. Deletes keep a backup that can be restored from the backup panel.

## 9. Localization

Assign stable localization IDs in the dialogue node inspector. OWVN uses them as the `lineId` keys in catalogs; keep them stable after translators start work. Action names/descriptions/locked text/results and clue names/descriptions use generated keys such as `owvn_action_mend_nets_name` and `owvn_clue_arrival_notice_description`; these stay stable as long as the record ID does.

### Export

```powershell
.\.venv\Scripts\owvn.exe localization export examples\harbor --language es
```

This writes `localization/es.csv` and `localization/es.json` and reports the line count. Catalogs use `owvn.localization` version 1, language `xx` or `xx-YY`, and rows keyed by `lineId`. Gameplay rows also carry `field` and `recordId` metadata so translators can see whether a string is an action name, locked reason, result, or clue description.

### Preview and import

Preview a translator's file before applying it:

```powershell
.\.venv\Scripts\owvn.exe localization preview examples\harbor localization\es.csv --language es
```

Preview reports missing, extra, duplicate, changed, and invalid rows. Import applies the same checks, refuses invalid/duplicate rows or a mismatched declared language, backs up the previous `localization/<language>.json`, writes atomically, reloads and validates the project, and rolls back on failure:

```powershell
.\.venv\Scripts\owvn.exe localization import examples\harbor localization\es.csv --language es
```

Import stores translations in `localization/<language>.json`. It never rewrites dialogue or gameplay records. A missing translation falls back to the authored source text at runtime; action categories and generated screen labels remain English. If a catalog source changed since translation, preview reports it as `changed`; review it before treating the translation as current. Studio: **Build & test → Localization** provides the same preview/diff and an explicit **Apply** confirmation.

## 10. Search and refactor

**Search & refactor** in the sidebar finds authored prose across the whole project: the project name, theme name, all 15 content kinds, and localization translation text. It is a safe find-and-replace, not a general identifier rename.

### Search

1. Enter a query.
2. Choose **Case sensitive**, **Whole word**, and/or **Regular expression** if needed.
3. Leave the scope chips at **All** or deselect scopes.
4. Click **Search**.

Results are grouped by file. Each row shows the field path and a highlighted match. A badge marks a match as **protected** with its reason. Results report total matches, documents, replaceable matches, and whether the 2,000-match limit truncated the search.

Protected fields include stable `id` values, dialogue `lineId` values, and references such as dialogue/scene/location/sprite/asset names, variable names, and paths. They are deliberately visible so you can find references, but a refactor never rewrites them. File names never change.

### Preview and apply

1. Enter a replacement.
2. Click **Preview replacement**.
3. Review the per-field diff. Removed text is shown in red and added text in green; validation issues, if any, are listed and block Apply.
4. Click **Apply** and confirm.

Apply is transactional. It takes one batch backup of every file it will change, writes atomically, reloads and validates the project, rolls back on failure, and increments `content_version` once. Stable IDs and file names are untouched. A **batch strip** then offers **Undo last refactor**; that restores the whole batch in one step, even when it changed many files.

A search that hits the 2,000-match cap is not applicable. Narrow the query, scope, or flags until it is complete. Preview tokens expire after 15 minutes and are discarded if the project changes, another project opens, an AI proposal is applied, or a backup is restored. Applying a stale preview returns an error and writes nothing.

### CLI

```powershell
.\.venv\Scripts\owvn.exe search Harbor examples\harbor
.\.venv\Scripts\owvn.exe search "har\w+" examples\harbor --regex --kind locations --json
.\.venv\Scripts\owvn.exe refactor Harbor Cove examples\harbor
.\.venv\Scripts\owvn.exe refactor Harbor Cove examples\harbor --apply --json
```

`search` accepts `--case-sensitive`, `--whole-word`, `--regex`, repeatable `--kind`, `--limit`, and `--json`. `refactor` adds `--apply`; without it the command prints a preview and writes nothing. `--kind` accepts `project`, `theme`, `localization`, and the singular content kind names (for example `locations` or `dialogues`). Exit code 2 is a usage error; validation/refactor failures exit 1.

Search never reads or writes generated `build/` output or `custom/` source. Refactoring custom Ren'Py/Python code is not supported; edit those files in **Advanced** and use its explicit save path.

## 11. Project files

```text
project.json           project settings and start state
theme.json             presentation theme
assets/registry.json   registered assets
assets/                imported asset files
content/<kind>/*.json  authored records, one file per record
custom/                hand-authored Ren'Py/Python escape hatch
.owvn/backups/         automatic authored and custom-file backups
.owvn/                 local editor state (not part of a source-only sample)
build/<profile>/       generated Ren'Py project
```

`examples/harbor` is intentionally source-only: `assets/`, `content/`, `custom/`, `project.json`, and `theme.json`.

## 12. Troubleshooting

**The Studio cannot find Python.** Install the repository virtual environment. In a development launch, `OWVN_PYTHON` can point at a Python 3.12 executable that can import `owvn_core`; packaged builds intentionally ignore that override. Run `owvn doctor` to check Python, packages, Node, and the lock.

**SDK not found.** Set `RENPY_SDK` or enter the SDK root in **Build & test**. The root must contain `renpy.py` and `renpy/vc_version.py`, and the version must be exactly 8.5.3.

**Lint reports success in the console but the Studio fails.** Ren'Py 8.5.3 exits 0 for lint findings. OWVN reads the lint report and reports each finding as a diagnostic.

**A test appears to hang.** A Ren'Py error screen can wait for input after an unhandled failure. OWVN applies a timeout and returns a structured failure diagnostic; inspect the traceback and the generated testcase.

**Advanced Mode will not save.** Writes are limited to `.rpy`, `.py`, `.json`, `.md`, and `.txt` under `custom/`, with a 512 KB limit. Generated `build/` files and structured `content/` data are intentionally read-only there.

**Check with Ren'Py or a build asks to trust custom code.** The project contains `.py` or `.rpy` files under `custom/`. These are executable. Review the files, then confirm once for the project; the core rejects lint, tests, and launch with error `-32013` until the Studio sends `acknowledgeCustomCode: true`. The CLI is deliberately explicit: `owvn lint`, `owvn test`, and `owvn launch` require `--trust-custom-code` after you review the files.

**Check with Ren'Py cannot find the SDK.** Set the SDK root in **Build & test** or set `RENPY_SDK`. The check compiles the project before linting, so a compile or ownership error is reported first.

**A build stops with an ownership error.** A generated file was edited by hand. Move custom code into `custom/`, or rebuild with **Compile with force** / `--force` if the edit is disposable.

**A restore fails.** The project is rolled back automatically. Check the reported validation issue, then choose an older backup or repair the authored source.

**No audio preview.** The file may be larger than the 12 MB preview limit or use a format the Electron runtime cannot decode. The asset can still be valid for Ren'Py; verify it with Ren'Py lint/test.

**AI Writer says the endpoint is unavailable.** Confirm the server is running
and that the URL ends at `/v1`. Plain HTTP is accepted only for `127.0.0.1`,
`localhost`, or `::1`; a remote endpoint must be HTTPS. Check the server is
loaded with a model, then press **Test connection** again.

**The model returned invalid JSON.** The core retries one malformed reply. If
it still fails, retry with a shorter prompt, lower **temperature**, and a title
that names the intended scene. A 2.6B model at 4K context is a drafting aid,
not a reliable JSON compiler.

**Apply is refused.** A proposal lasts 15 minutes and is invalidated when the
project changes. Generate a fresh draft. An ID collision means a dialogue with
that ID already exists; choose another title.

**The API key disappears.** The Studio keeps it in memory only. Set
`OWVN_AI_API_KEY` before launch for a persistent local secret, or paste it again.
**The core disconnected banner appears.** The sidecar exited or failed its readiness handshake. The Studio retries with backoff; the next action starts a fresh core. If it keeps failing, read `studio.log` under Electron `userData` (the banner shows the reason), then run `owvn doctor`.

**A second Studio window does not open.** The Studio holds a single-instance lock; the existing window is focused instead. Use a separate project checkout for parallel work.

**The Studio window is blank after a build.** Run `npm run build` in `apps/studio` before `npm start`; `npm run dev` serves the renderer from Vite.

**Windows says the installer is unsafe.** The artifact is unsigned. Verify the SHA-256 against `SHA256SUMS.txt` and the release manifest before choosing **More info → Run anyway**. Do not disable SmartScreen globally.

**The installed app says the bundled core is missing.** The sidecar was not installed or was quarantined. Reinstall the app and check that `resources\sidecar\owvn-core.exe` exists beside the executable. The error message includes the exact expected path.

**The installed app will not start a second copy.** This is intentional: the single-instance lock focuses the existing window. If the existing process is wedged, end it in Task Manager before relaunching.

## 13. Verification commands used for this release

```powershell
$env:RENPY_SDK = "D:\Descargas\Descargas\renpy-8.5.3-sdk"
.\.venv\Scripts\python.exe -m pytest -o addopts= -q
.\.venv\Scripts\owvn.exe doctor --sdk $env:RENPY_SDK
.\.venv\Scripts\python.exe scripts\benchmark.py --records 250 --check
cd apps\studio
npm run test:history
npm run test:recovery
npm run build
npm run smoke
npm run dist
npm run smoke:packaged
```

`npm run smoke` performs 53 checks, including keyboard skip/dialog behavior, core readiness, AI Writer navigation/failure paths, recursive conditions, localization line IDs, the unsaved-change guard, audit, backup preview/restore, grouped search results, refactor apply with a backup, one-step refactor undo, gameplay overview, and negative RPC paths. `npm run smoke:packaged` launches the frozen, packaged app and checks the window, renderer, core handshake, project create/reopen, search, refactor preview/apply/batch restore, validate, compile, audit, startup log, and frozen mode. Build the installer with `npm run dist`; see `docs/STAGE-14.md` for current checksums and evidence, `docs/STAGE-13.1.md` for the previous release, and `docs/STAGE-10.md` for the install/upgrade/uninstall baseline.

Run lint and the SDK-independent suite with:

```powershell
./.venv/Scripts/python.exe -m ruff check packages tests scripts
./.venv/Scripts/python.exe -m pytest -o addopts= -q -m "not integration"
```

`docs/STAGE-8.md` documents the release artifacts, security/accessibility review, compatibility/performance gates, and remaining limits. `docs/STAGE-8-READINESS.md` remains the historical pre-Stage-8 checkpoint.
