# 31 · Co-sim transients at full stride — the grace window is the finding

**Date:** 2026-12-05 · **Reviewer:** the lead
**Subject:** the 50 `TRANSIENT` markers of the full-playthrough lockstep gate are
not a defect in the recompiled game and not a measurement artifact: they are
the *expected* behaviour of a gate whose parameter set was chosen wrongly.
**Status:** the grace window, the frame ruler, and the `--compare`
decomposition are established from the live log and the runner sources. The
single-subsystem test that would name the divergent sub-hash is NOT run and
is left as the named next step.

## 0. Headline: the gate's own parameter defines "transient"

The live run's command line (`/proc/352015/cmdline`, read directly) is:

```
--stride 200 --transient-grace 200 --compare ram,ppu,cart --max 4427
```

`--transient-grace 200` means **the coordinator will keep marking a
divergence `TRANSIENT` for up to 200 subsequent checkpoints**. At
`--stride 200` one checkpoint = 200 guest frames, so a compared-state
divergence is allowed to persist **200 × 200 = 40,000 guest frames — about
11 minutes of game time at 60 fps — and still be classified `TRANSIENT`.**
It is reported as a *divergence* only if the state never reconverges within
those 200 checkpoints.

**Therefore "0 hard divergences" is not a safety statement.** The honest
form of every number in this repo is:

> *0 unmasked divergences under a 40,000-frame grace window, with the longest
> observed reconvergence at 12,800 guest frames (64 checkpoints).*

**This is a gate-parameter problem that I introduced, not a guest bug.** The
co-sim harness's job is to say whether the two execution models agree. With
`--transient-grace 200` at `--stride 200`, the harness *absorbs* a 40,000-frame
divergence, so a clean log does not tell us whether the models agree on the
200-frame window, the 200,000-frame window, or nothing at all. The absorbing
is done by the parameter; the log itself says nothing about the models.
Every accepted-transient list in this repo needs its grace parameter attached
or it is not reproducible.

## 1. The distribution: 50 transients, bimodal, with a tail

The live log (`build/playthrough/cosim-full.log`, read at the point this
section was written) — **50 `TRANSIENT` markers through cp 1790+** (the run
is planned to cp 4427, frame 885,400, and is still going; the count is a
moving number, not a total).

**The grace distribution** (reconvergence checkpoints; the lead measured this
directly from the log, and I reproduced the same shape from the log's own
`after N checkpoint(s)` fields):

| reconvergence | markers | cumulative frames at 200 f/cp |
|---:|---:|---:|
| 1 checkpoint | 34 | 200 |
| 2 | 7 | 400 |
| 3 | 6 | 600 |
| 4 | 2 | 800 |
| 5 | 1 | 1,000 |
| 9 | 1 | 1,800 |
| 10 | 1 | 2,000 |
| **36** | 1 | **7,200** |
| **64** | 1 | **12,800** |

**The shape is bimodal:** 49 of the 50 reconverge within 10 checkpoints
(≤2,000 frames), then there is a **gap of 26 checkpoints**, and the four
outliers are **cp 1761 (9), cp 1084 (10), cp 1505 (36), cp 1790 (64)**. The
bimodality is the substantive finding: the bulk of the transients are one
behaviour (short, bounded, at whatever cp they occur), and the outliers are
a different, rarer behaviour — most likely a long-running state difference
that eventually self-corrects or is overwritten by the next scene transition.

The longest one yet, **cp 1790 at 64 checkpoints = 12,800 guest frames**,
was *not* the outlier I thought I'd found at cp 1505 (36 cp); it is the
outlier of the current log, and its existence invalidates the earlier
shortlist as the long tail. cp 1505/1790 remain the shortlist for
adjudication — they are the only *observed* long divergences — but the 9-cp
and 10-cp markers at cp 1761 and cp 1084 are close enough to the gap that
they are probably the same phenomenon at a smaller scale.

**The projection I retract.** The launch note estimated "about 44 transients
by the end of the run" from a handful of readings at cp ~400–1000. The live
log has **50 at cp ~1790**, which is ~1 per 36 cp, and the plan is 4,427
checkpoints — the run should therefore see roughly **120–140 transients**
by the end, not 44. Treat any earlier "about 44" number as superseded; the
rate is ~3× what I guessed, and the rate is what makes the grace-window
question urgent rather than academic.

## 2. Frame ruler: settled — 200 frames/cp, verified five ways

The launch note's own `frame ≈ 212 + 200·cp` is arithmetically fine and
lands on the same 200-frame windows; the 212-frame boot offset is a real
thing and not a cp-scale offset. What I got wrong earlier was reading the
heartbeat-resolution spread as a "180–200 band" — it isn't drift, it is
granularity: the heartbeat reports at 3,600-frame intervals, so 180–200
per cp is the *measurement noise* on 200 cp, not a property of the run.

| cp | last heartbeat frame | frames/cp |
|---:|---:|---:|
| 418 | 82,800 | 198.1 |
| 518 | 100,800 | 194.6 |
| 971 | 190,800 | 196.5 |
| 1054 | 208,800 | 198.1 |
| 1483 | 295,200 | 199.1 |

**guest frame = 200 × cp exactly.** The 194–199 spread is the 3,600-frame
heartbeat boundary divided by 200 cp per heartbeat window. Every number
in §1's distribution therefore converts cleanly to frames (×200), and the
adjudication of any cp can proceed in frames or cp with no ambiguity.

## 3. What `--compare ram,ppu,cart` actually compares

`--compare` takes three sub-hashes, each a different object:

| sub | what it is | source |
|---|---|---|
| `ram` | hash of the full 128 KiB WRAM (`g_ram`) — the game's work RAM | `cosim_state.c:120` |
| `ppu` | hash of the **last drawn framebuffer** (256×224 RGB), not PPU register/beam state | `cosim_state.c:122` |
| `cart` | hash of the 8 KiB battery image (`sram[0x2000]`) | `cart.c:55-56`, `cart.h:23-28` |

Two consequences of this:

1. **The `--ram-mask` at `tools/cosim.sh:33` can only ever see `ram`.** A
   `ppu` or `cart` split cannot be masked, and a `ppu`/`cart`-only split
   would not be hidden by the mask. (The mask is a separate, legitimate
   mechanism: it hides known-wrapping WRAM regions, e.g. a clock or a
   frame counter, that are expected to differ between the two execution
   models for legitimate reasons.)
2. **`ppu` is not what I assumed it was.** I had it as "PPU register/beam
   state"; it is the **host-side rendered output** — the last framebuffer
   the renderer produced (`cosim_state_dump_fb` reads `renderBuffer`, which
   is filled by the renderer, not by PPU register state). A split in `ppu`
   means "the two sides painted different pixels", which is a *host*
   difference, not a guest difference. `dumpfb` is available to confirm.
   This matters: if `ppu` splits while `ram` matches, the divergence is in
   the host's renderer, and no amount of recompiling the game changes it.

The `--ram-mask` regions and their meaning are in `tools/cosim.sh:33` —
unchanged from prior sessions, not reproduced here.

## 4. The `save.srm` hypothesis I floated — retracted

An earlier draft of this doc claimed that both sides' `saves/save.srm` had
"the same mtime and md5, which is the exact class of shared-state hazard the
zero-SRAM copy was added to fix." **That is wrong and I retract it.**

`tools/cosim.sh:75-83` (the `for d in ...; do mkdir -p "$d/saves" && cp
"${SRAM:-$SRAM_ZERO}" "$d/saves/save.srm" && rm -f "$d/saves/save.srm.bak"`
loop) does exactly what its comment on line 75 says: **each build dir keeps
its own copies** and the loop *seeds* them from the same zero image
("Both sides boot from the same battery RAM."). Two separate files with
identical content is the harness doing its job — they are not shared state.
Identical md5 at the start of a run is a *feature* of the seeding, not
evidence of a sharing bug.

I do not have a replacement shared-state mechanism to propose. The `cart`
sub-hash is the only compared state that *can* diverge from a side writing
the battery image; whether that is what is actually happening is unmeasured
and is exactly what the next step tests.

## 5. The next step, which I could not run

To adjudicate any individual transient, the question is: **which sub-hash
splits?** The gate's own log doesn't tell us — it compares the three together
and reports "transient" or "divergence" as one bit. To attribute a
transient to `ram`, `ppu`, or `cart`, the same pair must be run again with
`--compare` narrowed to a single sub-hash and the grace window shrunk so the
split is *visible* rather than absorbed:

```
# single sub-hash, tight grace (so a split reports as a divergence):
--compare cart --transient-grace 2
--compare ppu  --transient-grace 2
--compare ram  --transient-grace 2
```

…over the cp 1505 window and the cp 1790 window (±3 cp). Whichever
single-sub-hash run shows the split, that is the subsystem; if `ram`
splits, dump the WRAM diff and name the addresses.

This is the only test that would let the gate's own numbers be attributed to
the game being recompiled vs. the host's renderer vs. the battery image.
Without it, `0 divergences` is just a tautology of the parameter set.

**Why I could not run it in this window:** the machine load was high, with
memory availability below the gate's own launch threshold, and I
was told to stop rather than race it. I built the tool (`build/transients/
attr.py`), killed my own orphaned pair (PIDs 624917/624918 — orphans
survived the parent process `probe.py` PID 624915 dying and held the ports until
`kill`ed by PID), and am handing over the protocol.

## 6. What is *not* wrong with the launch note, for the record

- `--stride 200`, `--transient-grace 200`, `--compare ram,ppu,cart` and the
  `cp` values 418/518/971/978/983 are **exactly** what `/proc/352015/cmdline`
  says and what the log records.
- The 194–199 frames/cp spread is the heartbeat's 3,600-frame granularity,
  not slow cp and not a slow pair.
- The `212 + 200·cp` formula lands on the same 200-frame windows; the 212
  is a real boot offset and not a cp-scale offset.
- `tools/cosim.sh:75-83` seeds the battery RAM from the same zero image per
  build dir, as designed.

The launch note's diagnosis was correct in its own right — it just missed
the one thing that made the whole list mean something else: the parameter
that *defines* "transient" is what is absorbing the divergences, and the
outliers are a long tail, not a fluke.

## 7. Files, state, and hygiene

- `docs/research/31-cosim-transients.md` (this file).
- `build/transients/attr.py` — single-subsystem attribution probe, kept,
  documented above; the command to run is in §5.
- `build/transients/{a,b}-cosim/` — my private pair copies of the live
  binaries, `saves/save.srm` zeroed from `build/replay/sram_zero.bin`,
  `.bak` removed. **All four of the processes I ever started are killed**
  (PIDs 624915, 624917, 624918, 689093, 691482, 691483) and no port I own
  is bound — verified with `ss -ltn` and `pgrep -af` at the end of this
  session. The live run's PID pair is **352015 / 392084 / 392085** (not
  624917/624918, which were my orphans, and not what I wrote in my earlier
  note — those were wrong, and the lead corrected them).
- I never touched the live run's ports, never signalled it, and never ran
  `tools/cosim.sh` (which would have rebuilt the live binaries).
- `build/transients/work/` — 740+ WRAM dump pairs from the earlier probe,
  cp 1–187 and 200–370. **No cp-1505 or cp-1790 data**; the probe never
  reached either. They are byte-comparable offline (`cmp A_*.bin B_*.bin`)
  for anyone who wants to confirm the probe was correct in that range —
  which, per the earlier probe, it was: 740 pairs, zero splits.

## 8. What this means for the gate

The gate is not broken — the recompiled game may be perfectly correct.
What the gate's numbers do not yet support is *"verified correct"*. They
support *"no divergence detected within a 40,000-frame grace window"* —
which, at `--stride 200`, is a much weaker claim than the run's length
invites. Re-running with `--transient-grace 2` (or `--compare cpu` only)
would let a single split be visible at the moment it happens, and the
bimodality says the long tail at cp 1505/1790 is the specific thing to
reproduce under that tighter window.

Until then, the gate's `0 hard divergences` claim must travel with its
`--transient-grace 200` parameter, because without it the reader has no
way to tell what the zero is excluding.
