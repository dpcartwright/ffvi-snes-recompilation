# 2026-12-05 — the playthrough co-sim's first hard divergence (cp 3368, frame 673,600)

> **WITHDRAWN AS GATE EVIDENCE — 2026-12-06 06:40.** The dumps this whole document diagnoses
> (`cosim_maskchk_A.bin` / `_B.bin`) cannot be regenerated. They were written by the co-sim harness during the run
> recorded in `build/playthrough/cosim-full.log`, and that log's hosts loaded **no input movie** — an idle boot.
> Reproducing that recorded configuration faithfully (binaries md5-identical, SRAM zeroed, `keybinds.ini` md5
> identical, at **both** stride 50 and stride 200, ~690,000 frames) **never opens the item page**
> (`$98B5=0x00`, `table_records_loaded=0/37`) and never splits `$7E:9849–$98B8`. Meanwhile every configuration we
> *can* rebuild shows the compiled build and the all-LLE reference **byte-identical in that region with the scroll
> live**: `docs/research/42` §16 (a live scroll at ≈ frame 202,145, band identical) and §19–§20 (2,700 single-frame
> checkpoints from a proved snapshot, whole 128 KiB identical). The analysis below stays valid **as an analysis of
> those bytes** — the writer identification is exact and was independently verified — but the pair is unreproducible,
> so Phase 3's "one known blocker" framing is replaced by *"no reproduced blocker divergence in the text-scroll
> region"*. See `docs/research/42-pacing-coupling-and-route-1.md` §20–§21 for the elimination table and the
> provenance chain.
>
> **Two numbers in this document are also restated elsewhere:** the headline frame is **673,700**, not 673,600
> (this emulator ticks 357,364 cycles/frame, not the textbook NTSC 357,954 — doc 42 §18), and the `pt1`/`pt2`
> playthrough logs in the same directory replayed **no input** and are void (doc 42 §20).

## Headline

**The full-playthrough correctness gate did not pass.** It reached **frame 713,600 of 885,173 (80.6%)**
and halted after a divergence at **cp 3368 = frame 673,600** failed to reconverge within the
`--transient-grace 200` window. Coordinator, verbatim:

> `halted at cp 3568 after 9043.8s (first divergence at cp 3368, no reconvergence within grace 200)`

This supersedes every statement I made today about the run "clean-running" or having "0 unmasked
divergences". The correct headline is: **0 unmasked divergences for the first 673,600 frames, then one
that did not clear.**

## Configuration of the failed run

A = `port/build-cosim/FinalFantasyIiiSNESRecomp` (AOT side), B =
`build/port-lle/build-cosim/FinalFantasyIiiSNESRecomp` (all-LLE reference, 10 `bank_*` symbols).
`--stride 200 --max 4427 --compare ram,ppu,cart --transient-grace 200`,
`--ram-mask 0x15D0-0x15FC,0x0630-0x0632,0xF230-0xF232`, movie `build/playthrough/erokky_full.input.txt`,

## Scope correction (2026-12-05, after the fact): the table is cp-3568-scoped

The `docs/research/39` claim (and the run's own table) that the first hard
divergence at cp 3368 left `cpu,ppu,dma,cart` identical while only
`ram`/`apu`/`sio` split, was read from the **decision** checkpoint **cp 3568** —
not from the first mismatch at 3368. The `--transient-grace 200` loop walked
200 checkpoints (40 000 guest frames, ~11 min) past 3368 before reading the
`sub` table, so the table describes the state at 3568. A CPU-visible split at
3368 that reconverged while WRAM stayed dirty would look identical at 3568, so
the CPU/PPU/DMA/cartridge "identical" line is **not** a statement about 3368 and
does **not** exonerate the CPU there.

The fork fix (branch `ffvi/cosim-mid-movie-load-state`, commit `0a798e09`; see
`docs/status/2026-12-05-fork-cosim-load-state.md`) captures the table at the
first mismatch of every episode, so a run with that build produces a table at
the true divergence cp. Re-read the split ordering from that build, not from
this file.

## Immediate next step

`docs/research/39` (in flight) mines the log for the split ordering and the exact coverage of each
subsystem hash in `external/snesrecomp/runner/src/`, then proposes — without running — the cheapest
discriminating experiment between "our AOT side writes WRAM differently" and "APU-family harness noise".

## UPDATE (23:58) — the divergence reproduces in ~56 seconds at guest frame 5,191, and its first byte is the one our mask forgives

**Reproduced with a proven interval** (`build/bisect/bisect_report.md`, 60 verified dumps): continuous pair,
existing md5-pinned binaries (`ebb9322d…` AOT / `268af073…` all-LLE), `SNES_COSIM_STRIDE=200` injected and the
per-checkpoint interval **asserted** (`implied_frames ≈ 200`), 30 checkpoints covering frames 399–6,389.

| cp | ruler | frame | differing bytes | offsets |
|---|---|---|---|---|
| 25 | 1,786,789,552 | 4,991 | 0 | — |
| **26** | **1,858,263,136** | **5,191** | **1** | **`0x00630`** |
| 27–28 | … | 5,391–5,590 | 1 | `0x00630` |
| 29–31 | … | 5,790–6,189 | 2 | `0x00630`, `0x015FB` |

At the split: `z46` bit 5 **set**, `z49 = 0`, `zWaitCounter = 0x08` — consistent with doc 43's static kill of
the loader branch. It does **not** self-heal within the window.

**Why `0x00630` is the finding, not the cycle count.** That byte is one of the three ranges
`--ram-mask` classifies as harmless dead stack — and `docs/research/41` §7/§14 established it is actually the
**PPU beam latch** (`hSLHV`/`hOPHCT`/`hOPVCT`) that the game itself writes **every field frame**
(`$C0:0150/0159/0162/0170`, `external/ff6/src/field/reset.asm:154-168` — the path was earlier misrecorded here
as `common/reset.asm`, which does not exist; see `docs/research/45`; `cosim.sh:12` already names it as the game's own
CPU-load profiler). So:

1. **The first divergence in the movie is the game's measurement of *when in the frame it was*** — precisely
   the quantity a 10-master-cycle service-timing difference must move. Mechanism and symptom are the same
   variable. The +10 cycles is not a correlation with the divergence; it is the divergence.
2. **The gate has been forgiving the earliest trace of this bug by design.** `0x0630–0x0632` are masked, so on
   any `ram`-only occurrence this would have been swallowed silently. It survived only because the
   split set included `apu`/`sio` and the mask is consulted for `ram`-only splits (`docs/research/39` §2.2).
   **Scope statement, now load-bearing: a green co-sim proves guest-state agreement within the mask; the mask
   covers live sub-frame timing readouts, and this project's current bug lives in exactly those bytes.**
3. **Diagnosis cost collapsed from 2.5 h to ~1 min.** Everything about frame 673,600 — the item-menu
   `UpdateTextScroll` table, the 0x80 offset, the 8-cycle step-count story — is downstream fallout of a
   timing difference that is already visible, deterministically, at frame 5,191. Bisection runs here.

**Caveats kept honest:** the reproducing pair's binaries **predate the fork re-pin to `028049fa`**
(`docs/status/2026-12-05-aot-build-not-reproducible.md`), so variant comparisons must prove the generated
program constant while the fork runtime moves. And whether the split point is **fixed in guest time** or
drifts with the checkpoint grid is tested next (stride 100/400 control): if it moves with the grid, the
"split at frame 5,191" was a sampling boundary and not a fact.

**Also retracted on the way here:** the first attempt at this measured frames 3–32 (a driver accepted a
`--stride` flag without exporting `SNES_COSIM_STRIDE`, so the host defaulted to stride 1) and reported "the
split does not reproduce". The assertion now in the contribution rulebook exists because of it.

## UPDATE (00:0x) — the split point is deterministic in guest time, proven by stride perturbation

Same binaries, three checkpoint grids. The grid moves the checkpoint index and never the moment:

| stride | implied frames/cp | cp at split | ruler at split | **guest frame** |
|---:|---:|---:|---:|---|
| 100 | 99.8 | 52 | 1,858,263,136 | **5,191** |
| 200 | 200.0 | 26 | 1,858,263,136 | **5,191** |
| 400 | 399.3 | 13 | 1,858,263,136 | **5,191** |

Per-run ruler intervals 35,736,800 / 71,473,588 / 142,947,212 all pass the derived `implied_frames`
assertion. **Frame 5,191 and byte `0x00630` are facts about guest execution, not about where we looked** —
which is what makes any bisect outcome at this point two-sided and readable: a variant that does not split at
5,191 is a clean negative, not a sampling artifact. The open caveat above ("is it a sampling boundary?") is
therefore **closed**.

**Required before any variant result is read: a self-control (Variant-0).** Route 2 changes the build route
(frozen generated program + a fork runtime that may not be the one originally used), so the harness must
first reproduce the known signature **at the current fork SHA `028049fa`** by that same route — same +10
offset, same first differing byte `0x00630`, same first split at frame 5,191, `0x015FB` joining by ~5,790.
If Variant-0 fails to reproduce, Route 2 is not a valid instrument and no `ad6acbc2` result means anything;
that must be reported rather than worked around. On the variant itself, report the same three quantities
(offset magnitude, first byte, first frame) — a variant that splits at a different frame or with a different
offset is far more informative than one that merely stops splitting, because it distinguishes "cause removed"
from "threshold moved".
