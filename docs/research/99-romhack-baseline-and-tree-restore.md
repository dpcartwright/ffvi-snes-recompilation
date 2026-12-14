# Doc 99 - Goal-4 honest baseline (verified), and the shared-tree restorations

Date 2026-12-13, host <build-host>. Both sections are facts I read back from the host myself.

## 1. The romhack corpus result, verified from `out/r9-full/summary.tsv` and the merged table (14:12 / 15:25)

55 entries, run on `exe-frame` (binary sha `cc99bf3a…`, built 08:44, recorded source
`logs/frame-build.status: src interp_bridge.c = de2e5396e94d7698`).

The `r9-full` arm alone (55 rows, `out/r9-full/summary.tsv`, before the retries) read: 10 clean pass,
17 `rc=4`, 1 timeout (`rc=124`), 26 never terminated. Those 26 non-terminators were then retried
individually (`r9-retry47`, 2 workers, 27/27 done), which moved 8 of them to pass. The **merged**
verdict is therefore:

| outcome | count |
|---|---|
| clean pass (`rc=0`) | **18** |
| fail (storm gate: `[brk]`/`[interp_cap]`) | 29 |
| never terminated | 8 |

**This is the correction that matters:** the ticket's framing of "11 passing saves" is wrong. It is
**18 of 55**, i.e. **37 entries fail** - 29 abort with a reported cause, 8 never terminate. A romhack
baseline must state the failure set that large, not a passing count that small.

## Correction, 2026-12-13 — "never terminated" mostly means "never run", not "hangs"

The counts above are correct and stand. What needs correcting is the *reading* of the final
bucket. Measured by the parent directly on <build-host> on 2026-12-13, from `out/r9-full/summary.tsv`
and the directory tree:

- `r9-full/summary.tsv` holds **55 rows**: 28 with a real result, 27 reading verbatim
  `MISSING -1 0 0` (`frames = -1`).
- Of those 27, **26 have no run directory at all** — including `ff3_save03-s1`, whose sibling
  `ff3_save03-s2` does have 31 files. Exactly one, `ff6save09Perfect_Zozo-s1`, has a directory
  and a storm (18 files, 124 frames logged, `brk=8 cap=96`).

A row reading `MISSING -1 0 0` with no directory means the **runner never produced a run**, not
that an emulator hung. Of the final 8 never-terminated entries, 7 are of that kind; **only Zozo
was actually observed storming**. So keep quoting the count (8 never-terminated), but do not
describe it as eight saves that hang the emulator — most were never started. Closing that gap is
a corpus-coverage task, not a recompiler fix, and any pass/fail *rate* should not be quoted until
the coverage gap is closed.

Evidence: `<tree>/romhack-exp/nonterm/<doc>.md` (subagent, claim re-verified), with the
parent's own re-measurement 2026-12-13 (`awk -F'\t'` over `summary.tsv` plus a per-save `find`).

The interpreted share over the **PASS set only** is **18.2654% of cycles** (3,179,267,508 of
17,405,943,590). That is the goal-4 number for the romhack, and it is roughly an order of magnitude
more interpreted work than the vanilla story corpus (~0-4%). The 29 storm legs are 58.2670% of their own
cycles and are counted separately, never averaged into the pass-set figure.

Control: the base arm (`exe-base`, sha `5424d0e3…`, **lineage unattested**) passes **1/55**, so the
behaviour fixes are worth +17 passes with no regressions. (`ff3_save01-s1` is *not* a regression: it
passes only at 3,000 frames; at 20,000 both arms give the identical `rc=4 8 3 / 81.6449%`.)

Caveat carried forward: `exe-frame`'s lineage is recorded by its build status; the control run's binary
(`exe-base`, sha `5424d0e3…`) has **no** status file, so its lineage is recorded as **unattested**.
Both runs predate the 10:09/11:11/14:06 edits to the live `fw-fix` tree, so no run's result depends on
the contaminated file.

## 2. Shared-tree contamination, fully attributed and repaired

Three delegated tasks edited shared framework trees in place. All three disclosed after a broadcast;
all edits are reverted, and the two I judged not adequately restored I restored myself from a verified
snapshot. Every action below is hash-verified.

| tree | was | now | who |
|---|---|---|---|
| `fw/runner/src/snes/interp_bridge.c` | `88bfdcfc…` (+`SNESRECOMP_PCW`) | **`e42e8bafca482660…`** | PheonixCaveTriage reverted it; proved byte-identical to its clean snapshot, 0 PCW markers |
| `fw-fix/runner/src/snes/interp_bridge.c` | `4d073cd9…`→`720aa70c…` (a hybrid) | **`642ba94e4286e594…`** | I restored from `<work>/r8b/interp_bridge.c` (13:43 snapshot); broken copy kept as `.bak-coord-145331` |
| `port/CMakeLists.txt` | broken `if(0)` at line 51 | **`5c0ff21f13e7de8b…`** = the 08:42 backup | I restored from the backup; broken copy kept as `.bak-broken-145409` |

Why `fw-fix` needed a manual restore: `VectorTriage`'s patch script was aimed at the **shared** path and its
`cp` had silently failed (the Windows `cmd.exe` ate an `&&`), so it patched `fw-fix` in place with no backup;
its revert removed its own block but left the file a 351,007-byte hybrid, not the 351,006-byte clean
snapshot. `VectorTriage` also had to correct an earlier "I never touched `fw/` or `fw-fix/`" statement.

Why `CMakeLists` needed one: predating this batch (mtime **11:38**), the whole desktop-executable block
(`if(NOT FF3_HEADLESS_ONLY)` through `target_include_directories`) had been replaced by a bare **`if(0)`**
and its `endif()` removed, so the file closed one `if` short and **nothing could configure** (`cmake`:
`CMake Error at CMakeLists.txt:51 (if)`). After the restore the configure proceeds past line 51 and fails
only on an environmental SDL3 check (`SDL could not find X11 or Wayland`, a scratch-dir artifact), which
proves the nesting break is gone. The `FF3_HEADLESS_ONLY` option remains the intended way to skip the
desktop target.

**Rules now in force** (broadcast to all tasks): private copies only, no writes to shared trees; lineage
comes from the per-build record (`logs/*-build.status`), never the live file; never describe a tree as
pristine - state the binary sha, its stamp, and the recorded source sha; disclose any edit with
before/after sha256.
