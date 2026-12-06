# Stage 13.1 — Native gameplay breadth and release refresh

**Status:** implemented and gated.
**Engine target:** Ren'Py 8.5.3.
**Project format:** 2. **Record schema:** 2. **Runtime save schema:** 2. **RPC protocol:** 1
(53 methods, 18 capabilities).

Stage 13.1 validates the native gameplay kernel on a real, checked-in project
instead of adding a second gameplay architecture. It does not start Stage 14.

## Missing external recreation

The earlier plan expected a Game of Life recreation at
`D:\Ren'Py\GameOfLife-8.5.3\owvn-recreation`. That directory was not present,
and no copy exists in this repository, its Git history, the user profile, the
temporary directories, or the Recycle Bin. The original extracted Game of Life
source is third-party copyrighted material and was not copied or modified.

Rather than inventing a port and calling it verified, Stage 13.1 uses the
checked-in Harbor sample as the second native gameplay surface. This keeps the
proof reproducible from this repository and avoids a dependency on unavailable
external files.

## Harbor gameplay loop

Harbor now has five actions, four clues, three player/world variables, and a
fourteen-day cycle:

| Action | Gate | Cost | Outcome |
| --- | --- | --- | --- |
| Walk the Pier | none | 30 min | trust +1, discovers the Harbor Ledger |
| Mend the Nets | energy | 120 min, 2 energy | +$8, once per day |
| Search the Tidepools | lighthouse | 60 min, 1 energy, 720-minute cooldown | discovers the Brass Tidepool Token |
| Mend the Lantern | token, lantern, not already fixed | 30 min, 1 energy, once | sets `lantern_fixed`, discovers the Keeper's Note |
| Share a Meal | Harbor Ledger | 45 min, $2, once per day | trust +1, plays `mara_supper` |

The day cycle wakes at 07:00, resets energy to 10 through a daily effect, and
stops after Day 14. `arrival_notice` starts discovered, so the Evidence screen
is populated from the first playthrough. The free Walk action is deliberately
the first testable action, keeping generated gameplay/UI tests deterministic.

## Real-SDK regression

`tests/test_renpy_integration.py::test_sample_native_gameplay_loop_survives_fourteen_days`
copies the checked-in sample, compiles it, and runs a real Ren'Py test case that:

- checks initial clues, energy, money, lantern state, and action availability;
- spends energy and earns money with Mend the Nets;
- travels to the lighthouse, discovers the token, and observes the cooldown;
- repairs the lantern under clue + item + variable conditions;
- shares a meal under a clue condition and checks money and trust;
- sleeps through the midnight daily effect and reaches Day 14;
- confirms a normal Day 14 action is still available while further sleeping is
  blocked by the final-day cap.

The sample runs all eight generated suites (`owvn_foundation`,
`owvn_progression`, `owvn_story`, `owvn_world`, `owvn_presentation`,
`owvn_gameplay`, `owvn_gameplay_ui`, and `owvn_ui`) with real Ren'Py lint.

## Harness robustness

Ren'Py lint/test commands previously captured output through pipes. When a
Ren'Py launch left a child process holding the inherited stdout/stderr handles,
the harness waited for EOF even though the command had finished, then reported a
misleading timeout with empty output. Stage 13.1 captures output through
temporary files and waits on the process handle instead. The Windows regression
test `test_run_does_not_wait_for_inherited_output_handles` proves that a child
holding the output handles no longer blocks the runner.

The Studio smoke harness keeps its Stage 13 mitigation: renderer background
throttling is disabled, timeout diagnostics are emitted, and a timed-out Electron
tree is removed with `taskkill /T /F`. The original intermittent smoke stall is
still not reproduced deterministically, so it remains a documented risk rather
than a claimed root-cause fix.

## Release refresh

The Stage 13 source is packaged as the unsigned Windows x64 installer
`OpenWorldVNBuilder-Setup-0.1.0.exe`: 134,477,567 bytes, SHA-256
`75b86539fc4ebe82f97b7c12014e6a7a932da757e8fb22751c10632ebe81750d`.
`SHA256SUMS.txt` and `release-manifest.json` were regenerated from that build.
The packaged self-test runs against `release/win-unpacked` with the frozen
sidecar (`owvn-core.exe` SHA-256
`6d21e49ead682dd44169958b9406c80a223c9c640066d61a71627111514aac0c`).

## Verification

| Gate | Result |
| --- | --- |
| Harbor validation | OK: 1 character, 2 locations, 3 variables, 5 actions, 4 clues, 14 assets |
| Harbor Ren'Py lint | PASS |
| Harbor generated suites | 8 of 8 PASS |
| Fourteen-day real-SDK integration | PASS |
| Full Python suite with `RENPY_SDK` | 237 collected; exit 0 |
| Ruff over `packages` and `tests` | clean |
| Doctor with SDK | 8 passed, 0 warnings |
| 250-record benchmark | 0 validation errors; 431.9 ms compile, 2,634.3 ms load |
| Studio smoke | 53 checks; compile 50 files |
| Packaged self-test | 12 checks; frozen sidecar, packaged mode |
| Installer | rebuilt; checksums, manifest, and packaged sidecar hash match |

## Limits

- Harbor remains a small reference sample, not a full game. It proves the
  kernel's mechanics are usable together; it does not claim genre systems such
  as combat, farming, deckbuilding, crafting, or mini-games.
- The external Game of Life recreation remains unavailable and unverified.
- The installer is unsigned and Windows x64 only. Authenticode, auto-update, and
  clean-VM certification remain open.
- The intermittent Studio smoke stall seen during Stage 13 has mitigation
  (renderer background throttling disabled, process-tree cleanup, diagnostics)
  but no proven root cause.
