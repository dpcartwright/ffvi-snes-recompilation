# 40 — What the Top Gear PC port teaches this campaign

Source: `https://github.com/thebradshaw/topgear-pc` @ `7079aa36`, reviewed 2026-12-06. Full notes:
`build/bisect/topgear-lessons.md` (git-ignored). Claim-level citations below were opened; note the clone's
`lockstep.c` and `coverage.c` sit at `src/`, not `src/port/`.

## What it is

A hand-written C **deport**, not a recompilation: each routine is translated to named C, registered by address
(372 routines), and entered from an embedded cycle-level emulator (LakeSnes, MIT, vendored with 6 marked hooks)
that runs the original ROM alongside and checks the C code call by call. The method is zelda3's, chosen over
static recompilation — and `docs/PLAN.md` evaluates **snesrecomp, the upstream of our own `external/snesrecomp`**,
and passes on it because machine-generated C is hard to extend by hand.

## The technique that matters: read-replay / clock-write-replay

They **do not attempt cycle fidelity**: "Translated code takes no time" (`src/port/port.c:30-31`). Instead every
channel by which CPU time reaches observable state is enumerated and neutralised, each with a per-routine
declaration:

1. **Clock-dependent reads are recorded from the reference and replayed into C** — APU ports `$2140-43` and the
   H/V counters `$213C/$213D` (`src/lockstep.c:179-216`, shim `src/port/port.c:46-57`). Not academic: Top Gear 2's
   RNG is *stirred with the PPU's beam position* (`src/port2/race.c:73-90`).
2. **Clock-generated writes are replayed after C** — HDMA B-bus traffic captured and re-applied (`lockstep.c:218-224`).
3. **DMA is an effect, not time** — `$420B` runs pending transfers immediately (`port.c:59-68`).
4. **Coprocessor readiness** — the DSP-4 is run until ready before each access (`port.c:30-43`); the general
   stand-in for "the original's timing gave it time to be".
5. **Open bus** — a single declared `bus_noise` byte, adopting the original's value (`port.c:96-97`).
6. **Waits are first-class** — `TG_WAITS` routines run on a fiber; the wait records its resume point
   `(pc,sp,k,idle)` and yields with the CPU in WAI, resuming only when the interpreter returns to that triple
   (`port.c:97-101`).
7. **Frame pace is policy** — where C burns no time, the frame period is pinned (`port.c:166-171`).
8. **Raster admission rule** — a stage may be compiled **only if its writes do not depend on the write's dot**;
   the dot-critical stage stays interpreted and is called from the compiled ones.
9. **The differential check abstains when time invalidates it** (next-vblank, PPU memory touched, DMA started),
   counts those as "unchecked", and continues from the reference.
10. **Handler writes are distinguished from routine writes** by an interrupt-depth counter.

**Verification** is six layers; two are worth copying directly: `TG_DEAD_*` registers are **poisoned with junk**
so any caller that wrongly reads one breaks a recording hash (the exact gap behind our doc 13 §8
mis-attribution), and "compiles more" is accepted only under **piecewise timing-shift equivalence** — a 30-frame
window of exact picture-hash agreement.

**Absent, and said plainly:** no generator, no generated bodies, no per-instruction resume table, no JIT, no
interior-PC problem (their fallback is a whole emulator). They keep an emulator for the last percent and call it
a feature.

## What it says about our two blockers

**Our beam desync and their raster rule are the same phenomenon.** Our own runner states it
(`external/snesrecomp/runner/src/common_rtl.c:1929-1948`): "AOT-compiled code never advances the PPU beam… The
interpreter does the opposite: it calls `snes_sync_master_clock` after every opcode. That asymmetry is what loses
raster splits scheduled close together." Our mitigation is a beam sync at every hardware touch
(`WriteReg`/`ReadRegOpenBus`, `common_rtl.c:1929`, `:2013-2020`), syncing to the AOT's *charged*
`g_cpu.master_cycles` — i.e. our beam position is the interpreter's clock only if our cycle charging matches.

Their conclusion is the inverse of ours: do not make the compiled clock equal the reference clock
(unfalsifiable); **intercept the clock-dependent read surface and replay the values** (finite, testable). The
translation of our blocker is then: the beam stops needing to *be* right and becomes a table of read values we
already produce.

**Concrete hypotheses for the 2-of-55 divergence**, in their order of suspicion: (a) a clock- or beam-dependent
read taken inside a compiled body whose charged clock differs (their beam-as-entropy case is a game whose DP
state is stirred by beam position — and our divergence is *in DP state*); (b) peripheral readiness (APU/co-proc
"run until ready"); (c) HDMA/open-bus traffic re-applied at the wrong point. Our divergence surfaces first in DP
zero-page and the PPU/DMA register snapshot, which is consistent with (a).

## What is not transferable

The verification architecture rests on a hand-written registry and per-call contracts; we have 13,820 generated
nodes, so per-routine declarations do not scale. The auditability of their host surface (5 functions + `g_ram`)
is a property of hand porting, not of a generator. Retargeting is not addressed at all (Windows + experimental
Linux; no wasm).
