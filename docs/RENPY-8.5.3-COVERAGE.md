# Ren'Py 8.5.3 Documentation Coverage Plan

**Authority:** the SDK's own `doc/` tree and source, not the public site. During this review the public docs served **8.6.3**, while the local SDK docs are **8.5.3**. Any API added after 8.5.3 is out of scope until a compatibility adapter exists.

**Companion artifact:** [`RENPY-8.5.3-PAGE-INVENTORY.md`](RENPY-8.5.3-PAGE-INVENTORY.md) lists all 111 pages with a read checkbox. This file defines what must be proven, in what order, and which behaviors are already verified.

## 1. Verification method

For each page:

1. Read the 8.5.3 HTML in the SDK; record the exact heading/API, not a memory of 8.6 behavior.
2. Cross-check the implementation in `renpy/` when the doc is ambiguous.
3. Encode the behavior as a tiny fixture under `framework/tests/` or `tests/fixtures/`.
4. Run the fixture with the SDK probe (`lint`, launch, testcase) where runtime behavior is involved.
5. Record the result in the compatibility table with a link to the fixture.

**Rule:** a page is not “covered” because it was skimmed. It is covered when the behavior is either (a) exercised by a test, or (b) explicitly marked not applicable with a reason.

## 2. Already verified (targeted)

| Behavior | 8.5.3 evidence | Consequence for the design |
|---|---|---|
| Save/load callback hooks exist | `config.after_load_callbacks`, `config.before_load_callbacks` in `config.html` | Use `after_load` for idempotent state migrations; call `renpy.block_rollback()` if migration mutates state. |
| `config.savedir` is early-only | `config.savedir` must be set in a `python early` block; `config.save_directory` supplies the default | Do not set save paths at normal init; keep `config.save_directory` stable in generated options. |
| `define` vs `default` | `define` values are constants and are not saved; `default` values are saved | Definitions and runtime state are separate; only `default` participates in saves. |
| Rollback reachability | Rollback affects variables changed after init and reachable revertable objects; classes defined in `.rpy` auto-inherit revertable behavior | Keep one saved state root; avoid mutable init-time caches; do not put state in imported `.py` objects. |
| Constant named stores | `init python in <store>: _constant = True` makes the store constant; variables are not saved and do not roll back | Put loadable content definitions, indexes, and pure helpers in a constant store. |
| Init ordering | Lower `init` priorities run first; creator range is `-999..999`; `define`/`default` participate in init ordering | Content load at negative priority, registration at 0, game state after; no runtime registry mutation at main menu. |
| File access through the engine | `renpy.open_file()`/`renpy.file()` opens files through Ren'Py's loader; `renpy.loadable()` checks presence; `config.gamedir` may not be a normal directory on all platforms | Load content with `renpy.open_file`, not raw `open(config.gamedir/...)`; validate paths with `renpy.loadable`. |
| Native screen/menu behavior | Screen language supports conditionals in menus; menu statements can be labeled; screens can call Python helpers | Generate native `menu`/`screen` constructs where possible so skip/history/rollback/translation stay native. |
| Test runner exists | `testcases`/`testsuite` statements and the CLI `test` command are documented in 8.5.3 | The integration gate can drive the real UI, not only import Python functions. |
| Python modules | First-party modules can live in `game/`; third-party packages in `game/python-packages`; imported `.py` objects are not transformed for rollback | Compiler helpers may be `.py`, but any rollback-visible state must be created in `.rpy` or converted to revertable types. |

**Caveat:** these are API/behavior checks, not a claim that every edge case is proven. Runtime fixtures will close that gap.

## 3. Coverage matrix by subsystem

| Subsystem | Critical pages | Current state | Exit gate |
|---|---|---|---|
| Project/runtime storage | `config`, `save_load_rollback`, `persistent`, `lifecycle`, `python`, `file_python`, `store_variables`, `namespaces` | 5 of 8 targeted; save/rollback semantics read | Fixture proves new game → save → load → rollback → after_load migration |
| Narrative | `label`, `dialogue`, `menus`, `conditional`, `screen_actions`, `history`, `multiple`, `nvl_mode` | Stage 3 generates scene labels, conditional menus, history and ending screens; runtime fixtures pass for choices, conditional visibility, save/load/rollback, and ending unlock. `multiple`/`nvl_mode` remain inventoried. | Generated dialogue fixture with choices, conditions, history, rollback |
| Screens/UI | `screens`, `screen_special`, `screen_python`, `screen_optimization`, `gui`, `gui_advanced`, `style`, `style_properties`, `text`, `custom_text_tags` | screens/GUI indexed; Stage 5 adds a theme-token say/choice/HUD/journal/map/endings/accessibility/main-menu layer, and all six generated suites run at 1920×1080. No full page read. | Theme + HUD + journal fixture compiles and renders at 1920×1080 |
| World simulation | `rooms` (inventoried), `screen_actions`, `python`, `save_load_rollback`, `label`, `persistent` | Stage 4 map travel, clock, schedules, encounters, economy, and relationship state pass generated `owvn_world` tests. This is fixture evidence, not a read of every world-related page. | World suite travels, advances time, checks presence/encounters, and survives save/load |
| Visual assets | `displaying_images`, `displayables`, `layeredimage`, `sprites`, `side_image`, `atl`, `transforms`, `transitions`, `movie`, `audio`, `audio_filters`, `im` | Stage 5 compiles and runs fullscreen backgrounds, a layered sprite with expression/prop groups, music/ambience/sfx, and scene/step transitions in the sample. `displaying_images`, `layeredimage`, `sprites`, `transforms`, `transitions`, and `audio` have fixture evidence; `movie`, `atl`, `audio_filters`, `im`, and `side_image` remain unexercised. | Sprite expression + layered image + audio + transition fixture |
| Build/distribution | `build`, `distributor`, `cli`, `launcher`, `template_projects`, `security` | `cli` read; build inventoried | Clean build from a machine with only the external SDK; artifact launches |
| Translation | `translation`, `translating_renpy` | Stable line IDs and CSV/JSON export implemented; no extraction/import round-trip or translated-text injection yet. | Stable text IDs, extraction/round-trip on a two-language fixture |
| Test/debug | `testcases`, `developer_tools`, `director`, `editor` | `testcases` read; others inventoried | Testcase suite runs in CI; failure output maps to source IDs |
| Platform | `android`, `android-packaging`, `ios`, `web`, `chromeos`, `raspi`, `downloader`, `updater`, `iap` | inventoried | N/A for V1 Windows, but build profile must not assume desktop paths |
| Systems | `achievement`, `persistent`, `rooms`, `splashscreen_presplash`, `preferences`, `keymap`, `input`, `drag_drop` | inventoried | Only read when the corresponding system enters the milestone |

## 4. Page inventory and reading order

The full 111-page checklist is in the companion file. Priority order:

1. **P0 — runtime contract:** `lifecycle`, `python`, `store_variables`, `namespaces`, `config`, `save_load_rollback`, `persistent`, `file_python`, `label`, `dialogue`, `menus`, `conditional`.
2. **P1 — content projection:** `screens`, `screen_special`, `screen_python`, `screen_actions`, `style`, `text`, `displaying_images`, `layeredimage`, `atl`, `transforms`, `transitions`, `audio`.
3. **P2 — product systems:** `history`, `preferences`, `input`, `keymap`, `drag_drop`, `achievement`, `rooms`, `splashscreen_presplash`, `translation`, `translating_renpy`.
4. **P3 — distribution:** `build`, `distributor`, `cli`, `launcher`, `template_projects`, `security`, `developer_tools`, `testcases`.
5. **P4 — out of V1 scope:** mobile/web/console-adjacent pages and specialty rendering pages, read only when a feature requires them.

## 5. Behaviors that must be proven before Stage 2 exit

These are the original Stage 2 gates, retained as a checklist rather than a claim that every item is now closed. Later stages prove save/load, rollback, stable IDs, generated testcases, and themed screen compilation; archived-asset loading, lint-to-source mapping, translation round-trip, and a studio-absent clean build remain open.

- [ ] A generated `default` state survives save/load with a changed content pack via an idempotent migration.
- [ ] Rollback after a generated choice restores the exact prior quest/relationship/inventory state.
- [ ] A generated dialogue label can be skipped, viewed in history, and translated without losing a line.
- [ ] Generated screens compile with no style warnings at 1920×1080 and 1280×720.
- [ ] `renpy.open_file` works for a packed/archived asset path on the build profile.
- [ ] Lint catches a deliberately broken generated reference and maps it back to the authored entity.
- [ ] A testcase drives new game → choice → save → quit/load → assert state, under 8.5.3.
- [ ] A clean build runs with the studio absent and no project JSON present.

## 6. Known traps to test, not assume

| Trap | Why it matters | Planned test |
|---|---|---|
| 8.6 docs describe different APIs | silent incompatibility | CI checks SDK version and rejects 8.6-only symbols |
| `open(config.gamedir/...)` fails in archives/mobile | content pack not found | load through `renpy.open_file` in a packed fixture |
| Imported `.py` objects are not rollback-aware | state corruption | keep state in `.rpy`; fixture rolls back a mixed object |
| `after_load` re-runs `default` assumptions | lost or duplicated state | migration fixture with an old save |
| Screen styles changed after init | undefined behavior/warnings | generated styles only in init; lint gate |
| Python class identity changes on reload | `isinstance`/migration failures | use schema tags/IDs; versioned migration fixture |
| Generated label renames break saves | progress/rollback failure | stable-ID fixture and label diff check |

## 7. Documentation deliverables

- `docs/RENPY-8.5.3-PAGE-INVENTORY.md` — the 111-page checklist.
- `docs/compatibility/runtime-contract.md` — final verified API table (Stage 1).
- `docs/compatibility/test-matrix.md` — page → fixture → command → result (Stage 1 onward).
- Each compatibility claim in code comments links to the page/API and fixture.

**Not yet done:** full read of all 111 pages. The checklist exists so this is visible and auditable; the implementation must not pretend otherwise.