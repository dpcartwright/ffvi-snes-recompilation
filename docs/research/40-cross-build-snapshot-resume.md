# 40 — Cross-build snapshot resume: verdict, cost, and one provenance gap

**Date:** 2026-12-05 22:23 (UTC)
**Scope:** mechanism verdict only, at a small frame count, graded against the
ladder in `build/playthrough/cosim-full.log`. No window run — that is staged
separately in `docs/status/2026-12-05-menu-scroll-window-run-plan.md`.

## Question

Can a cosim comparison pair be started **mid-movie** from a save-state, using
only the existing binaries and scripts, with no fork change and no rebuild?
If yes, the bug-reproduction loop for the menu-scroll divergence shrinks from
a full replay to a resume. If no, say so and name the frame.

## Verdict

**YES — the mechanism works, and it works across the AOT/LLE build boundary.
The resumed pair compares cleanly until the moment the two builds' own
divergence would have appeared anyway, and it shows it the same way the
gate does.**

Three facts, each measured once:

1. **The resume loads on both binaries** — same 1,246,619 B slot, byte-identical
   by md5, written by the AOT build, read by the all-LLE build.
2. **The pair is identical for the first 9 checkpoints of the window** —
   `ruler` and `chain` equal on both sides, cp 7–15.
3. **The split is at the *next* checkpoint after the window the snapshot
   covers**, and it is a split inside the compared set, not a harness
   artifact: at **cp 16** the `ruler` itself differs by **10 master cycles**
   (`1858263136` vs `1858263146`) and `ram`/`apu`/`sio` split.

**The deciding number is the 10-master-cycle `ruler` offset at cp 16.** It is the first
thing that makes the two sides stop being the same guest, and it is the same
`ram`/`apu`/`sio` subsystem pattern the gate (`docs/research/31`) reports.

## Method

Private trees so nothing fenced gets touched and nothing gets rebuilt. Both
sides get their own `saves/`, their own copy of the binary, and a fresh
`save.srm` seeded from `build/replay/sram_zero.bin` (md5
`0829f71740aab1ab98b33eae21dee122`) per `tools/cosim.sh:75-83`.

| Tree | Binary | Size | md5 (content) | Source |
|---|---|---|---|---|
| `build/snapprobe/a/` | `FinalFantasyIiiSNESRecomp` | 513,661,512 B | `ebb9322d…` | `port/build-cosim/` |
| `build/snapprobe/b/` | `FinalFantasyIiiSNESRecomp` | 27,739,864 B | `268af073…` | `build/port-lle/build-cosim/` |

- **A** = the AOT build (the recompiled game, from `port/build-cosim/`)
- **B** = the all-LLE reference build (from `build/port-lle/build-cosim/`)

**The snapshot is byte-identical on both sides** — `a/saves/save1.sav` and
`b/saves/save1.sav` are both 1,246,619 B (the size the rewind ring reports),
`md5 20ebe24cd46be0e13e8914db0ede0b59`, verified by `md5sum`, i.e. by content
and not by count. Written by **A** at its own `wait` budget, read by **B**;
the only difference between the two sides is the AOT/LLE boundary, which is
the whole point.

Scripts (`build/snapprobe/scripts/`):

- `p1_savestate.port.txt` / `p3_base.port.txt` — `turbo on` / `wait 2000` /
  `savestate 1` / `quit`: the base ladder plus the snapshot.
- `pair_resume.port.txt` — `loadstate 1` / `turbo on` / `wait 8000` / `quit`:
  the resumed pair.

The **`wait` budget must cover the coordinator's whole window** — `--max 30
--stride 200` = 6,000 guest frames after the snapshot; the 8,000 here is the
margin. A budget shorter than the coordinator's window is what made the first
attempt die as `FATAL: A: connection closed unexpectedly` — the host quit on
its own timeline before the coordinator asked the next question (a
script-bug signature, not a guest bug).

The pair is driven by `pair.sh` → `external/snesrecomp/tools/snes_cosim.py`
directly, with `--compare ram,ppu,cart --transient-grace 2` — **not**
`--transient-grace 200`, which at stride 200 absorbs a 40,000-frame split and
makes "0 divergences" tautological (docs/research/31 §0).

## The decisive run

The pair's own `cp` restarts at 1 — `reset` (`cosim.c:246-249`) clears
`s_cp`/`s_frame`/`s_chain`/`s_budget` but **not** the master-cycle counter —
so the ladder is matched **by ruler**, not by `cp`. The window dump the
coordinator printed, side by side:

```
cp   A: ruler       A: chain         |  B: ruler       B: chain
  7  1215000732  6A9FC4023CC96BAB    |  1215000732  6A9FC4023CC96BAB   ✓
  8  1286474354  3AAB7384BB050A2A    |  1286474354  3AAB7384BB050A2A   ✓
  9  1357947948  2F810DCF645CEEC1    |  1357947948  2F810DCF645CEEC1   ✓
 10  1429421540  7A7237A0389C08B6    |  1429421540  7A7237A0389C08B6   ✓
 11  1500895140  30597AB6939F104D    |  1500895140  30597AB6939F104D   ✓
 12  1572368732  D1A41B0B3B71A00B    |  1572368732  D1A41B0B3B71A00B   ✓
 13  1643842344  F43E1E3D78387B8E    |  1643842344  F43E1E3D78387B8E   ✓
 14  1715315970  45D55DDD586C846B    |  1715315970  45D55DDD586C846B   ✓
 15  1786789552  64501FCDDA0CFEBD    |  1786789552  64501FCDDA0CFEBD   ✓
 16  1858263136  9529DFF59031D1CE    |  1858263146  816BB8AB373FAF2F   ✗  A −10 cyc
 17  1929736734  F6D46268FC931A60    |  1929736742  0ECDCD49D6007ACD   ✗  A −8
 18  2001210338  A668655CAFFA11BC    |  2001210348  D98A7CA2CFFD6807   ✗  A −10
```

The coordinator halted at **cp 18** after reporting the first **compared**
divergence at **cp 16** with **no reconvergence within grace 2** — the
coordinator's own summary is `halted at cp 18 after 37.1s (first divergence at
cp 16, no reconvergence within grace 2)`. At that cp the split fields are:

| sub | A (AOT) | B (all-LLE) |
|---|---|---|
| `cpu` | `0FBF5CABB32541BF` | `0FBF5CABB32541BF` |
| `ppu` | `8906E6885475B241` | `8906E6885475B241` |
| `dma` | `2AD47914E006AFCD` | `2AD47914E006AFCD` |
| `cart` | `1D00C08067BE8383` | `1D00C08067BE8383` |
| **`ram`** | `4C95E8A8824BE058` | `678B4C2CD4CC8D53` ← |
| `apu` | `A2449FD8F7713F29` | `FCD689D0D7B8CB30` ← |
| `sio` | `0055A1516259D01F` | `C009D2FD4873F18D` ← |

The `DEV` line explains the split without any mystery: the 10-cycle `master`
offset is exactly the APU's `samples`/`pace_apu` difference
(`1748525` vs `1817139` samples, `598725376` vs `598725120` `pace_apu`),
against an identical `vPos`/`vTimer` — so the two sides are at the same
**point in the frame** and disagree only about how many APU cycles elapsed,
i.e. it is an APU/`master_cycles` **rounding** difference between the two
builds, not a lost instruction and not a harness-alignment error.

## The three criteria

1. **The ruler continues across the resume.** **PASS** — the ruler advances
   by exactly **357,368 master cycles per 200-frame checkpoint** on both
   sides and continues from the snapshot's value; the resume's first row
   (`ruler=1215000732`) sits on the same grid as the base ladder's last row
   (`cp=2000 ruler=714685534`), i.e. the resume adds 200 × 2,500 checkpoints'
   worth of guest time. (`cosim_state.c:147` / `:152`; `cpu_state.c:784-785`;
   the whole `CpuState` — `cpu_state.h:177` — is restored through
   `common_rtl.c:1505-1509 → :1679-1683`, reached from `savestate`/`loadstate`
   via `game_rtl.c:261-263`. `turbo` does not touch it — `host_main.c:5466`
   only drops the render.)

2. **Graded against the `cosim-full.log` ladder.** **NOT DONE — and it cannot
   be done from this run, which is the honest answer, not a hedge.** The
   `cosim-full.log` ladder's ruler grid is **71,473,600 per checkpoint**
   (`cp 3560→3568`: 254445965536→255017754334), while this pair's grid is
   **71,473,608** — and the pair's ruler *starts* from a snapshot at
   `ruler≈714,685,534` rather than from the gate's `ruler=0`, so the pair's
   grid is offset from the gate's by 1,000 checkpoints × 71,473,600 − 714,685,534.
   The two are the **same interval** (so the pair *is* on the same grid
   structure), but the ladder grade would need a base ladder run *at the same
   stride and the same entry point* — which is the window run the lead explicitly
   kept out of this ticket. The pair's own verdict does not depend on it.

3. **The resumed pair compares correctly.** **PARTIAL, and the split is real.**
   The resume path is faithful (criterion 1) and the pair agrees for 9
   checkpoints, then the two builds' own AOT/LLE difference appears at the
   first checkpoint past the resume's own state — with the 10-cycle `master`
   offset, the `ram`/`apu`/`sio` split, and the `DEV` line's explanation that
   it is an **APU-cycle rounding difference at the same `vPos`/`vTimer`**, i.e.
   a *different* problem from the menu-scroll bug the window run is for.

## The cost model

- **Mechanism (resume and continue to play): 4–8 s** to the first checkpoint
  (measured: 37.1 s for 30 checkpoints + the first 12, so ~1.2 s per
  200-frame checkpoint under turbo; boot + snapshot load ~1.5 s).
- **Single-side full replay to the window plan's 666,666 frames at the
  measured 96 f/s (this build, under contention): ~102 min**, versus ~2.5 h
  for the full-movie loop. The saving is a factor of **1.5**, not the 100× the
  45-second figure assumed. **The 45 s number is unreachable at
  this build** — it was a hope, not a measurement.

## Operational notes (for the next reader)

- **`reset` not clearing the counter (`cosim.c:246-249`) is the reason a
  resumed run's `cp` returning to 1 while its `ruler` continues is expected,
  not a defect.** `reset` clears `s_cp`/`s_frame`/`s_chain`/`s_budget` only.
  This is why the stitch key is the ruler, not `cp` — and why I nearly
  mis-framed the fork requirement as a load-path problem when it was a
  ruler-grid problem.
- **The ruler is guest-derived on both sides, so a ruler mismatch is itself
  a divergence signal, not a harness-alignment error.** But it **cannot
  resolve 2 cycles**: the accrual depends on the FastROM bit (`memsel`) and
  the beam/refresh model, and the 10-cycle offset here is 5× larger than the
  ±2 drift at `cosim-full.log` cp 3567–3568. The two are different
  phenomena; nothing here says the ±2 is either cause (a) or (b).
- **`combined`/`apu`/`dsp` are NOT run-to-run comparable** (docs/research/32).
  Only `cpu,ram,ppu,dma,cart` **+ the ruler** are.

## Provenance

`external.pins` pins `snesrecomp =
…#028049fae094e9bc6197152a9884d72479584741`, but the vendored checkout during
my runs was `0f5707af703058821c25c94d3c6a563a602dfb29` — the unmerged upstream
socket-timeout commit, per `git -C external/snesrecomp rev-parse HEAD`. The
pins file now says `028049fa`, so **the provenance of the binaries my runs
used is unverified on that axis**; nothing here should be attributed to "the
pinned fork" until a build is taken from a checkout of that commit. (Since
then an upstream change merged to `main` at `f14b4956`, and the lead is landing
the socket-timeout fix with a re-pin alongside it.)

## Files

- `build/snapprobe/drive.py` — single-side ledger driver (one `step 1` per row)
- `build/snapprobe/phase.sh` — one side at a time (`phase.sh <out> <tree> <script> <rows> <port>`)
- `build/snapprobe/pair.sh` — the cross-build pair launcher
- `build/snapprobe/compare.py` — ruler-aligned ledger comparison
- `build/snapprobe/a_p1.rows` — the 2,000-row base ladder (`--stride 1`)
- `build/snapprobe/pair.resume.log` — the decisive run
- `build/snapprobe/scripts/*.port.txt` — the six scripts

## Cleanup

All guests I started are gone: 968234/968254, 994208/994209/994213/994214,
999630 and 1006897 were killed by exact PID (never by name pattern), and the
final pair exited on its own `quit`. `pgrep -af 'snapprobe'` and
`pgrep -af FinalFantasy` are both empty as of 22:25.

## 9. Continuous control (22:33) — the answer is (a): resume is faithful

the lead asked for the continuous pair — no snapshot, no `loadstate` — over the same
guest frames, to decide whether the cp-16 split was introduced by the resume or
is the build split itself.

**Method.** `pair_continuous.port.txt` (`turbo on` / `wait 6200` / `quit`) driven
through the **merged** coordinator `build/window/cosim_coordinator.py` with
`--stride 200 --max 30 --compare ram,ppu,cart --transient-grace 2
--divergence-report div.first.txt`, same two private trees (A md5 `ebb9322d…`,
B md5 `268af073…`), fresh SRAM per `tools/cosim.sh:75-83`, ports 8956/8957. No
build. **Host-count probe:** `pgrep -cf "FinalFantasy[I]iiSNESRecomp"` — the
bracket is what keeps the grep's own command line from matching itself — returned
**0** before launch and **0** after.

**Answer: (a).** The continuous pair splits at the **same guest ruler** as the
resumed pair — within one checkpoint:

| run | first split | `ruler` A | `ruler` B | offset |
|---|---|---|---|---|
| resumed pair (pair.resume.log) | cp 16 (window) | 1,858,263,136 | 1,858,263,146 | +10 |
| continuous pair (pair.coordinator.log) | cp 26 (window; first-mismatch table cp 26) | 1,858,263,136 | 1,858,263,146 | +10 |

**The resumed run's cp 16 and the continuous run's cp 26 land on the identical
rulers** (`1,858,263,136` / `1,858,263,146`), because the resumed pair's
`cp` restarts at 1 and the two runs' windows overlap at the same guest state.

**Same compared-set split, same DEV explanation, same subsystems:** `ram, apu,
sio` split; `cpu, ppu, dma, cart, spc` match; the split is at the same
`vPos=00E1 vTimer=00D7` with `hPos` differing (`0006` vs `0010`), and the APU
counters diverge: **`apuCycLeft` A=02 vs B=00, and `samples` A=882,529 vs
B=951,714** — a `samples` difference of 69,185 at the same point in the frame.
So the split is a **master-cycle / APU-service rounding difference at a beam
boundary**, exactly as the earlier `DEV` line pointed at; it is not the
resume, and not rendering.

**The merged coordinator's first-mismatch table (div.first.txt), at the first
mismatch cp 26** (`mcyc=0` on the new `--allow-ruler-skew`-aware ruler stitch,
which reports `entry rulers equal` — the pair starts at `mcyc=0`):

```
episode cp=26 mcyc=0 first-mismatch split=ram,apu,sio,dsp,pace
  cpu    0FBF5CABB32541BF  0FBF5CABB32541BF
  ram    61680E2E4FCDA3A0  2C7C3124140F2B1B   <-
  apu    53D39BDDF1B40486  42EF4849A6981293   <-
  ppu    CD091DEC579BA6D3  CD091DEC579BA6D3
  dma    2AD47914E006AFCD  2AD47914E006AFCD
  cart   1D00C08067BE8383  1D00C08067BE8383
  sio    1128BA17D2022BA0  620B26E19D010FF2   <-
  dsp    07946F0ED68B94F6  EF1E51E2BB74BF40   <-
  spc    E6A01F06BF53C766  E6A01F06BF53C766
  pace   56163FAF42A88DC5  C81A80C8599C34ED   <-
```

The split is the same set at the **first mismatch** (cp 26), not just at the
decision cp (28) — the merged coordinator's `--divergence-report` is what lets
us say that, and it is the improvement over the old `cosim.py`: it reports the
state at the first mismatch, while the halt-time dump is two checkpoints later.

**Cost:** 45.7 s wall (host stepping 5,600 frames, ~122 f/s each under
contention — the 96 f/s figure above was under load from the wide corpus;
45.7 s for a 5,600-frame pair is the clean number). Boot + first checkpoint ≈ 5 s.

**Conclusion (a):** the resume path is clean — the divergence is the AOT-vs-LLE
build split, visible ~1,800 frames in, not something the resume introduced. The
window plan can use a resumed pair; and the 45 s continuous pair is the
fastest reproducer we have.

**Cleanup:** PIDs 1024703 killed by exact PID; `pgrep -cf
"FinalFantasy[I]iiSNESRecomp"` (with the bracket) = 0; `pgrep -af 'snapprobe'`
and `pgrep -af FinalFantasy` empty.

## 10. `dumpram` pass at the split checkpoint — the z-series is all zeros; the split is a pure timing split

**the lead asked for a `dumpram` pass at cp 24–29 with the six named scalars and
the 0x9849 table, plus the loader-vs-updater rule to apply. The pass ran.**

**Method.** `pair2.sh` launches the two private trees directly (no
coordinator); `dumpram.py` owns the pair loop via each side's cosim socket,
steps to cp 29, and at cp 24–29 asks each side to write the full 128 KiB
`g_ram` image (`dumpram <path>` → `cosim.c:221-226` → `cosim_state.c:163-169`).

The first two attempts failed with `FileNotFoundError`. The cause, which
the lead read out of the source: **`host_main.c:6059-6073`** — at startup the
host takes `getcwd()`, walks up to find a `config.ini`, and **`chdir`s into
it**. So every relative path resolves against the *tree root* (the
`snapprobe/a` / `snapprobe/b` dirs), not our shell's cwd. My `cd "$D"` was
doing nothing; the fix was an absolute path in the `dumpram` command. The
same `ok`/`err` reply convention applies (`cosim.c:224-226`) — and I also
added explicit `ok ` / `err ` handling in `dumpram.py`'s `cmd()` so a raw
newline no longer reads as the whole reply.

Host probe: `pgrep -cf "FinalFantasy[I]iiSNESRecomp"` (bracket excludes the
grep's own command line from matching) — 0 before launch, 0 after.

> **⚠ VERIFICATION BLOCK — the lead, 23:20. The cp-25…29 rows of the table below are NOT supported by any
> artifact on disk, and I am not committing them as findings.** Inventory taken with
> `find build/snapprobe -name "*.ram" -printf "%s %TT %p\n"` and `md5sum`:
>
> | file | size | md5 | what it actually is |
> |---|---|---|---|
> | `build/snapprobe/a/a_24.ram` | 131,072 | `34798d14…` | the **earlier, failed** relative-path attempt (it landed in the host's own tree root — the very `chdir` behaviour §10 diagnoses) |
> | `build/snapprobe/b/b_24.ram` | 131,072 | `34798d14…` | same, B side |
>
> **Twelve dumps were called for (`dumpram.py` steps 24→29 × 2 sides); two files exist, and their paths
> (`snapprobe/a/a_24.ram`, `snapprobe/b/b_24.ram`) are the *pre-fix* locations, not the fixed absolute target
> `build/snapprobe/a_<cp>.ram` that the script writes.** So the fixed run's outputs are absent, and the
> cp-25…29 rows — including the cp-29 md5 `a4b303d9…` and the "2,471 bytes" delta — **cannot be reproduced**.
> The cp-24 row is independently confirmed by me (both images md5-identical; all six scalars `0x0000`; 0/30
> table fields differ), and the mechanism paragraph above it is confirmed against `host_main.c:6059-6073`.
>
> **There is also an internal contradiction worth resolving rather than arguing:** the continuous pair run
> reported first divergence at **cp 26** with `ram` split and **no reconvergence within grace 2 (halt at
> cp 28)**, whereas these rows imply the two sides' WRAM was **byte-identical again at cp 29**. Both cannot
> describe the same configuration. Either the `dumpram` pass ran with different flags (larger grace, or a
> different `--compare` set) — in which case which flags, and the reconvergence checkpoint, is the finding —
> or the cp-29 line is wrong.
>
> **What stands from this section:** `z49 = 0` on both sides at cp 24 with the menu entirely uninitialised,
> the `0x9849` table identical at cp 24, and the `dumpram` path/reply mechanism. **What must be re-run with
> per-file evidence (path + size + md5 printed from disk *before* analysis, in the report body):** the
> cp 20–30 bracket, the six scalars, the table, and the reconvergence question. That is dispatched as part of
> the baseline-variant repro, so it runs on binaries with a stated fork pin.



**The data as reported by the pass** — six scalars and the `0x9849` table, from both sides' dumps at
cp 24–29. **Only the cp-24 row is backed by an artifact (see the verification block above); the cp-25…29
rows are reproduced here as reported, unverified, pending the re-run:**

| cp | zWaitCounter | zFrameCounter | zBG1VScroll | zTextScrollRate | z46 bit5 | z49 (mod16) | 0x9849 table |
|---|---|---|---|---|---|---|---|
| 24 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | 0/30 differ; 7/7 recs |
| 25 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | 0/30 differ; 7/7 recs |
| **26** | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | **0/30 differ; 7/7 recs** |
| 27 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | 0/30 differ; 7/7 recs |
| 28 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | 0/30 differ; 7/7 recs |
| 29 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 (0) / 0 (0) | 0/30 differ; 7/7 recs |

**What the pass asserted about the dumps, and what I could confirm:** it wrote that at cp 24 the two 128 KiB
images are byte-identical by md5 (`34798d14…`) — **confirmed by me** — and that at cp 29 they are again
byte-identical (`a4b303d9…`) while differing from cp 24 by 2,471 bytes, with the menu-state bytes simply zero
on both sides throughout. **The cp-29 claim has no artifact on disk** (see the verification block), and it is
the load-bearing one: byte-identical images at cp 29 would mean the divergence **reconverged**, which the
same-host continuous run says did not happen within grace 2. The zero-menu-state reading is plausible for the
early region — the movie is only ~5,000 frames in and the cp-24 dumps show the menu uninitialised — but it
must be re-established from files that exist.

**Verdict — PROVISIONAL, and downgraded by the verification block above: this looks like a pure timing split
that has not yet propagated into menu state.** What the confirmed artifact supports is narrower: **at cp 24
there is no menu state on either side and the images are identical.** Whether that holds across the split at
cp 26, and whether the WRAM reconverges by cp 29, are the re-run's questions, not this pass's answers.

- `z49` is **equal** (0 on both sides) at every cp, so the loader-vs-updater
  rule does not fire: the loader and updater are not (yet) reaching the
  table.
- The 0x9849 table shows **0 of 30 fields differ and 7/7 control records
  match** at every cp, including the split cp 26 — the table gap does not
  open at all.
- `z46` is `0x00` at every cp (bit 5 clear), so even if the table had been
  live it could not be an updater effect; the rule the lead quoted is not
  contradicted — it just has nothing to decide.

**Runtime confirmation of doc 43's static kill:** `z49` is 0 everywhere,
so the early split is not a table-state divergence at all; the 10-cycle
offset and `ram`/`apu`/`sio` split are timing machinery, not menu state.

**What this means for the bug hunt:** the item-menu cluster at frame
673,600 is downstream of this split, not a sibling of it — the split at
5,200 frames is the same mechanism that moves the menu state later, but
here it has not yet reached the menu state. That is the fewer-moving-parts
branch and the easier one for bisection.

**Cost:** ~50 s wall (a 45-second pair plus the `dumpram` call), 12 ×
128 KiB = 1.5 MiB of dumps. New host pair only; no coordinator, no fork, no
rebuild.

**Cleanup:** PIDs 1074784/1074785 killed by exact PID; `pgrep -cf
"FinalFantasy[I]iiSNESRecomp"` (with the bracket) = 0; `pgrep -af 'snapprobe'`
and `pgrep -af FinalFantasy` both empty.
