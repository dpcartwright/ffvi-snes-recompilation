# 32. Segmented / resumable co-simulation: measurement, verdict, fork change

**Assignment:** make the full-playthrough co-sim parallel across cores and
resumable across interruptions. **Verdict on the 30–45 min target: NOT MET,
and not reachable today without a fork change.** The mechanism exists
(end-to-end frame-exact restore, measured); the *entry point* does not
(the reference side cannot be started from a snapshot), so the pairs that
would run in parallel are only the A-side ones.

**Do not write `tools/cosim_segments.py`.** It would be a wrapper whose
"parallel segments" it cannot actually start: the coordinator has no
load-state flag for either side, and the snapshot slot path is hardcoded
per-exe, so no segment pair can be constructed. The price to unblock is
small and named in §5 — roughly **30 lines** for `--b-load-state`, **10
lines** for a save-dir env override, **15 lines** for a
checkpoint-relative `loadstate`. Until those land, the throughput numbers
in §3 are all single-side and say nothing about segmentation.

All paths below are repo-relative to this project root.
Spike scripts: `build/segspike/` (`seg.py`, `side.py`, `spike.py`, `spike2.py`,
`spike3.py`, `spike4.py`, `split2.py`, `split3.py`, `stitch.py`, `seg40k.py`,
`spike_final.py` — kept as the record of what was measured, plus the
`*.port.txt` scripts and `*.txt` checkpoint tables those scripts produced).

## 1. Mechanism, with evidence

| Capability | Where | Status |
|---|---|---|
| Full-machine save/restore (guest blob + beam chunk + rollback residue) | `external/snesrecomp/runner/src/common_rtl.c:1129` (`RtlSaveSnapshot`), `:1172` (`RtlLoadSnapshot`), `:1216` (`RtlSaveSnapshotToMemory`), `:1245` (`RtlLoadSnapshotFromMemory`), struct `:1312` | works |
| Script-driven `savestate N` / `loadstate N` | `external/snesrecomp/runner/src/desktop/host_main.c:1014-1015`, `:1081-1087` | works |
| Slot file path is derived from the **exe's own directory** (`RtlSaveSlotPath`, `common_rtl.c:3036`) | `saves/<prefix><N>.sav` next to the binary | **gap 1** (hardcoded, no env override) |
| `master_cycles` restored from the snapshot | residue carries `CpuState` (`common_rtl.c:1312`); confirmed at runtime (below) | works |
| Snapshot size | 1,246,619 bytes (~1.2 MB) | measured |
| `dumpram` / `dumpfb` (read-only, park-safe) | `external/snesrecomp/runner/src/cosim.c:221`, `external/snesrecomp/runner/src/cosim_state.h:79` | works |

Runtime confirmation of the key property: in a resumed run the ruler
(`master_cycles`) **continues from the snapshot**, while the cosim
ledger's own `cp` counter restarts at 1. So the ruler — not the cp
number — is the alignment key for stitching segments. (`RtlReset` does
not re-init `master_cycles`, `common_rtl.c:625`.)

## 2. Blocker, confirmed

The lead's record is correct. `snes_cosim.py` offers no load-state flag at
all: its flags are `--a-cmd --b-cmd --a-port --b-port --stride --max
--audit --inject --inject-at --a-env --b-env --compare --transient-grace
--ram-mask` (`external/snesrecomp/tools/snes_cosim.py:224-248`); there is
no `--a-load-state` and no `--b-load-state` (the handoff's belief that
`--a-load-state` existed was wrong — grep of `add_argument` shows no such
line). The **only** way to start a host from a snapshot is the script's
`loadstate` entry, whose slot path is fixed by the exe location.

Consequence for the intended parallel design: **segment pairs cannot be
produced**. The only machine that can be resumed from a snapshot is one
host at a time, and even then only through the script channel. The B
side of every pair must run the whole movie from frame 0.

## 3. Measured numbers

All runs: private copies of the cosim-enabled hosts in
`build/segspike/{a,b}/` (copied out of `build/port-pin1/build-cosim/` and
`build/port-lle/build-cosim/`; no shared tree was touched), stride 200,
`turbo on`, `SNESRECOMP_COSIM_SOCK_TIMEOUT=180`, `SNESRECOMP_HEADLESS=1`,
`SNESRECOMP_NO_AUDIO=1`, `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`.
**Rewind was ON in every run** — `SNESRECOMP_REWIND` was never set, so
`snes_rewind.c:97-98` kept the default ring (`60` snapshots every `6`
frames, 71.3 MB per host). Every number below therefore carries the
rewind cost, same as the 117.7 f/s figure quoted elsewhere in this repo — **which is not a
throughput figure** (see `docs/research/16:68`: an internal `frame service: implementation=HLE
fps=117.708` from a single 5,000-frame run whose wall clock was 147.4 s, in a doc whose own verdict is
that no delta was ever obtained); neither is comparable to a rewind-off run.
Wall clocks are **not** comparable to the 40.9 f/s paced-lockpair baseline:
the box ran 12–27 other agents' loads during these runs. Throughput in
**frames/s** and the per-checkpoint **command** timings (which bound
`--stride`) are the comparable numbers.

| Run | Wall | Frames | f/s |
|---|---|---|---|
| 20 cp (4 000 f), single A-side | 21 s | 4 000 | ~190 |
| 200 cp (40 000 f), single A-side (`s40k`) | 197 s | 40 000 | ~203 |
| 40 000 f continuous reference (`40k-ref.bin` dump) | 168 s | 40 000 | 238 |
| 10 cp with 3 saves inside the script (save-run) | ~22 s | 4 000 | ~180 |

**The axis that makes any of these comparable is turbo vs paced**, and the correct baseline for the
gate arithmetic is the **paced 40.9 f/s lockstep pair**, not the 117.7 figure above. Two consequences:

- **Lockstep rate is `min(A, B)`.** Going turbo on the A side buys nothing for a *correctness* gate
  unless the reference side is unpaced too, and the reference side is precisely what pins today's cost
  (21–40 f/s). So a 4–6× single-side turbo figure does not translate into a 4–6× shorter gate; the
  30–45 min target stays unreachable on A-side speed alone.
- These are **turbo** (unpaced) numbers, measured under 12–27 concurrent agent loads, so they are an
  **underestimate** of the single-host turbo rate rather than an optimistic one.

**No meaningful speed-up from segmentation was measured**, because the
pairs needed for a real split could not be started; the numbers above are
single-side throughputs. The only speed-up the mechanism can deliver is
the one the lead's own design gives: **resumability**, i.e. not paying the
2 894-fault / 200-fault penalty again on re-runs (that part is intact and
usable today).

## 4. Correctness results

### 4.1 The resume chain is correct — measured
A 2 000-frame window (10 cp at stride 200) on the A side, three runs:

- continuous reference (no save): ruler `142 896 746 → 786 159 134`, 10 cp;
- save-at-frame-1000 then continue to 2 000: first 5 cp **byte-identical**
  to the reference (`cpu/ram/ppu/dma/cart` + ruler), i.e. **the snapshot
  write itself is non-intrusive** (measured 18:4x, `spike3.py`);
- fresh process, `loadstate 1` at boot, then continue: its 5 cp land on
  the reference's rows 6–10 **exactly** — ruler
  `500 264 750 / 571 738 338 / 643 211 948 / 714 685 540 / 786 159 134`
  and the full `cpu,ram,ppu,dma,cart` identity matched in all 5 of 5.
  `STITCH PASS`.

That is the proof that segment-boundary resume is bit-exact for the
AOT side. A ≥4-segment split over a 40 000-frame window was **not**
completed: the run that would produce it died when the lead killed it (see
§6). The mechanism is proven at 1 split point; the 4-point generalisation
is unverified.

### 4.2 `combined` is not a valid identity (measured twice)
Two runs of the same binary + same script + same movie produce different
`apu` and `dsp` sub-hashes while `cpu`, `ram`, `ppu`, `dma`, `cart`,
`spc`, `pace` and the ruler are identical (`apu=93780F62…` vs
`0395FF06…` at cp1). So any "segment equals continuous" test must use the
identity **`cpu,ram,ppu,dma,cart` + `mcyc`** (the fields the gate
compares; `combined` additionally mixes in the APU partition).

### 4.3 The known game divergence re-appeared in a split
Under `--compare ram,ppu,cart` the split A/B pair diverged at cp 5 on
`ram`/`apu`/`sio` — reproduced twice, deterministic, and consistent with
the Phase-3 `bankc0/c1` divergence already documented (docs 16/20/21).
This is **not** caused by segmentation: the same split passes the
identity check on the A side alone.

## 5. What a correct implementation needs in the fork

Ordered by cost; the first two are the blocker and the second is the one
that makes the 40k-frame checkpoints cheap enough to matter.

1. **`--b-load-state <slot>` (or a slot-path env) on the reference host**
   — so the B side can start from a snapshot like the A side can.
   *Cost:* ~30 lines (one arg, one `loadstate`-style host command, one
   path plumbing), plus the `saves/` path gap below. Nothing else in the
   pair logic changes.
2. **`--a-load-state` / `--b-load-state`** for the *segment-pair* design,
   or equivalently a `--resume-from <ruler>` that the coordinator
   translates into a script command — so N pairs cover N windows of the
   same movie with all four hosts starting from a boundary snapshot.
   *Cost:* same mechanism, plus the ruler/segment-boundary bookkeeping
   the coordinator already keeps (`s_frame`, `s_cp`).
3. **`SNESRECOMP_SAVE_DIR` env override** (gap 1) — the snapshot dir must
   be per-tree, not per-exe, or parallel pairs collide on `saves/`.
   *Cost:* ~10 lines in `RtlSaveSlotPath`.
4. **A "resume from" flag on the script channel that is not frame-bound**
   (gap: today `loadstate` is a script entry that costs one frame and
   cannot be sequenced relative to a checkpoint). ~15 lines, optional.

With 1–3, a 4-pair split of the 885 k-frame movie would run the windows
in parallel on the available cores and each pair only pays its own segment
(~2 200 checkpoints / 4 = ~550 checkpoints ≈ 1–2 h at 10 cp/min, plus the
LLE reference cost of 21–40 f/s for the reference side).

## 6. Gaps (explicitly labelled)

- **Gap:** the 40 000-frame, 4-segment A-side stitch (4 split points) was
  not completed; the driver was killed at the 20th checkpoint of the first
  segment when the machine load and memory availability dropped
  below the launch gate. The 2-split-point result in §4.1 is the
  evidence the mechanism works; the 4-point generalisation is unverified.
- **Gap:** the 30–45 min target is unreachable without fork changes 1–3.
- **Gap:** no measurement of the *paired* segmented gate (A-side and
  B-side from snapshots) exists at all — the B side cannot be resumed,
  so no such pair was ever started.
- **Gap:** the resume run's own snapshot files (`saves/*.sav`) land in
  the host tree's `saves/` dir; with two trees that is already fine, but
  nothing validates slot hygiene across runs (a leftover `save.srm` in
  the host dir caused a self-inflicted "divergence" once — zeroing it
  from `build/replay/sram_zero.bin` per run fixes it).
- **Gap:** `snes_rewind`'s 60-snapshot ring (71.3 MB) is allocated per
  host; 4 pairs × 2 hosts ≈ 570 MB of RAM for the rings alone, plus the
  ~1.2 MB slot files — relevant only if the fork change is made and
  pairs are actually parallelised.

## 7. Operational facts worth keeping

- `wait N` in a script is counted from the **process** start, not the
  movie's absolute frame; a `savestate`/`loadstate` entry consumes one
  frame itself (`host_main.c:1087`, `e->hold_frames = 1`), so every
  budget in a script must absorb the frames its own entries cost.
- The coordinator's `close()` sends `quit`; if the host has already
  exited on its own script `quit`, the coordinator's next read sees a
  closed socket and dies with `FATAL`. Scripts therefore need the
  driver to close the socket *after* the host is gone, or a longer
  `wait` so the host's own exit lands first (this is what `seg40k.py`
  does; the last script `quit` is placed ~100 frames after the last
  checkpoint the driver will request).
- Slot-file hygiene: zero `saves/save.srm` from `sram_zero.bin` per run
  and delete the `.bak` left beside it.
