# 2026-12-05 — capture-driven dispatch directives: the menu task dispatcher

Gate: story corpus mean interpreted share, `tools/corpus-summary.py`.
Build under test: `port/build` at `0b9a3d6` (fork pin `3dbf8bd`, `external.pins`).

## What changed

`tools/dispatch_from_capture.py` (new) reads tier-2 capture manifests and turns the computed jumps
the replay corpus **observed** but the analyzer could not resolve into `indirect_dispatch`
directives; `tools/aot-trial.sh` now runs it on the generated cfg overlay (`CAPTURE_DISPATCH=0`
opts out, `COV_DIR=` points it elsewhere). `tools/corpus-summary.py` (new) summarises a
`save-corpus-run.sh` run and diffs it against a baseline — the Phase 3 gate number was previously
re-derived by hand each time.

## Why this lever

A fresh tier-2 capture over all 55 corpus saves on the current build (`build/cov-current`, 55
manifests) ranked the interpreted work by what the *current* build does, not by the captures quoted
in earlier notes:

| quantity | measured |
|---|---|
| discovery transfer hits, total | 3,230,521 |
| `missing_entry` / `missing_exact_variant` | 2,252,712 / 977,809 |
| …of `missing_entry`, `goto_gap` (a computed jump with no known target set) | 1,311,321 — **88% of it in bank `$C3`** (1,153,639) |
| sites with ≥ 2 observed targets | 23 |

The mechanism that makes this worth attacking is documented in `docs/research/05`: an unresolved
indirect edge (`has_lle_indirect_edge`) keeps the **whole containing function** interpreter-only. So
one unmarked table costs its own body as well as every routine reachable only through it — which is
why `$C3:11CE/11D1/11F5/11F6/11F7/11FA`, instructions *inside* the dispatcher, were each 1.58% of
all interpreted instructions in the capture.

`$C3:1203` is the menu task dispatcher: 14 distinct targets observed (`$C3:07B8`, `$C3:0B12`,
`$C3:2F42`, `$C3:7B42`, …), 583,062 transfers. Thirteen further sites are the task bodies' own
chained tails (each 2 targets). None of them were in any cfg: `grep -c indirect_dispatch
port/recomp/*.cfg` was 0 across every bank before this change.

## Why the directive is safe

`ptrtail` is **value-matched**: the emitted dispatch compares the runtime pointer against the listed
targets, and anything not on the list falls back to the interpreter (same path as today). An
incomplete capture can therefore only under-cover; it cannot diverge. Two classes are deliberately
not emitted:

- **`call_gap` sites (941,391 hits)** — a call pushes a return frame that `ptrcall` models as a
  `PEA`/`JSR (ptr)` idiom. The shape of these sites has not been verified against that model, so
  guessing would risk the stack, not just coverage.
- **WRAM sites (157,680 hits, `$7E:5539…`)** — a RAM bank has no `bankXX.cfg`, and recompiling a
  RAM-resident chain is the `ram_routine` route, not this one. See "Follow-ups".

## Gates

Determinism first: a fresh corpus run with capture enabled reproduced the previous baseline
bit-for-bit (`build/saverun/capcur` vs `build/saverun/c7`: identical on every save to the last digit),
so `port/build` is the build the earlier notes describe and the comparison below is like for like.

**Units, because they are easy to get wrong — and one earlier revision of this note got them wrong.**
The host's percentage is **interpreted CPU cycles / all CPU cycles** (`port/src/game_rtl.c:59-64`:
`interp816_cycles_total() / g_cpu.cycles`). The `insns=` field on the same line is a separate count,
*not* the percentage's numerator; dividing it by the total cycles is meaningless.
`tools/corpus-summary.py` now keeps the two strictly in kind and prints both.

- **Analyzer** (`build/gen-aot.log` → `build/gen-disp.log`): 14146 → **14245** exact variants,
  232,750 → 233,205 edges, `11840 AOT-eligible, 2306 LLE-only` → **`12000 AOT-eligible, 2245
  LLE-only`** (+160 variants, −61 LLE-only) from 14 directives.
- **Story corpus, 55 saves** (`build/saverun/disp` vs `build/saverun/c7`): mean interpreted-cycle
  share **2.4789% → 2.1391%** (−0.3398 points, −13.7% relative); cycle-weighted aggregate
  1,253,098,209/50,663,710,523 = **2.4734% → 2.1344%**; interpreted instructions
  **357,778,663 → 306,702,480 (−14.3%)**; **no save regresses**.
- **Replay `boot_newgame`** (AOT | LLE | snes9x oracle): `title` 100.00% AOT~LLE, `opening_1`
  100.00%, `opening_2` 100.00%, `opening_3` 100.00%, `after_newgame` 99.99% — the same single
  known transient (`$131E`, the sound command counter) as the pre-change notes.
- **Co-sim New Game, 6370 checkpoints** (`tools/cosim.sh --max 6370
  --script replay/boot_newgame.port.txt --port-base 4600`): **GATE PASS** — no unmasked persistent
  divergence, 8 transient (the same count as the pinned baseline), 5164 masked (`$0630`, `$15E3`,
  `$15FB`: profiler scratch and dead stack residue, byte-verified per occurrence).
- **AOT trial's own frame check**: `LLE vs AOT WRAM: 2622 frames, 1922 differ, first [22, 23, 24]`
  — byte-identical to the line every previous trial printed (`grep -h "LLE vs AOT WRAM"
  build/aot-trial-*.log`), i.e. unchanged timing-byte behaviour, not a regression.
- `tools/check-no-rom.sh` clean.

## Verification on the landed build

Re-captured all 55 corpus saves on the build the directives are in (`build/cov-disp`, so the capture
and the build agree by construction):

- **Bank `$C3`: no `goto_gap`/`missing_entry` discoveries remain.** The 14 directives closed the whole
  class they covered: total `goto_gap` missing_entry hits **1,311,321 → 157,682**, and the remainder
  (157,680) is exactly the WRAM class deliberately left to the `ram_routine` route — not a partial
  success on the menu dispatcher. `call_gap` is unchanged as expected (941,391 → 941,230).
- **Story-save co-sim, Albrook, 6,000 checkpoints** (`--sram …/ff6save13Perfect_Albrook-s1.srm`,
  `--port-base 4800`): **GATE PASS** — no unmasked persistent divergence, 9 transient, 770 masked.
  Albrook is the most timing-sensitive save in the corpus (it is where the f1891 ±18-clock residual
  lives), and menu dispatch is exactly what the story saves exercise; the previous note recorded 74
  transients on this save, so it is both unchanged in kind and quieter.

## Second slice measured and set aside: per-variant exit widths

`tools/exit_variant_pass.py make` over the **1,090** `unproven_call_at_*` reasons in the
post-change manifest (`port/src/gen/program_manifest.json`) produced 32 `(callee, variant)` asks that
had no exit fact yet. a wide batch run: 32 replies in
64 s; `check` **accepted 13, rejected 19** (`no single answer` — the callee's returns disagree on a
flag, which is the honest answer and the checker's guard).

Gate (`TAG=ev1`, `build/saverun/ev1`, against `build/saverun/disp`): analysis `12000 AOT-eligible /
2245 LLE-only` → `12020 / 2229`, but corpus mean **2.1391% → 2.1391%** (cycle-weighted 2.1344% →
2.1343%; interpreted instructions 306,702,480 → 306,689,585, −0.004%), no save regressing. The
promoted variants are on code the replay corpus never reaches.

**Set aside, not kept.** The batch buys compiled variants and build time for no movement on the gate
that defines Phase 3, so the pair was deleted (the exitvar2 artifacts) and `port/build` regenerated
without it (`TAG=base`). What is kept is the enabling change to `tools/aot-trial.sh`: it now applies
every `exitvar*.prompts.jsonl` / `exitvar*.results.jsonl` pair instead of one hardcoded name, so a
future batch lands alongside the ones already gated rather than replacing them.

Yield record, which `docs/research/02` asks to record: the batch answered all 32 asks in 64 s and 41%
survived the checker, yet the accepted set was worth **0.00 percentage points**. The per-variant
exit-width lever is **exhausted for corpus-visible work** — the residual reasons are dominated by
callees the replay never reaches. Do not push more volume there; the buckets below are all measured on
executed paths.

## Cycle time: the compile cache (same day)

The rebuild — not the analysis — was the bottleneck, so it was measured before and after enabling
`ccache` (built from source into a private tool dir; no sudo on the host. Wired in `port/CMakeLists.txt`,
inert when `ccache` is absent, so CI images need not carry it):

| full compile, 403 generated translation units | time |
|---|---|
| empty cache | **548.7 s** |
| same content, mtimes touched, warm cache | **5.0 s** — 403/403 direct hits |

A directive-level change now costs a link, not a compile: the experiment cycle drops from ~55 min to
~10–15 (generate 54 s + build ~5 s + 55-save corpus ~4.5 min + gates). Cache footprint after a whole
tree: a fraction of the private cache cap.

## Follow-ups, ranked by the same capture

1. **`missing_exact_variant` (977,809 hits)** — the compiled body exists but not for the (M,X)
   variant entered: `$C0:18A3` `CheckEntrances` 388,189 (from `$C0:00E5`), `$C0:18E4` and `$C0:1A77`
   249,498 each, `$C3:11B0` `ExecTasks` 88,368. Width facts, not tables.
2. **`call_gap` (941,391 hits)** — needs the return-frame shape confirmed per site before `ptrcall`
   can be emitted.
3. **WRAM (`ram_routine`): written as blocked here, unblocked the same day — the block was
   misread.** The capture exports 64 distinct `ram_routines[]` blobs with `terminated: false`, which
   was read as "the tracker cannot bound them". It can and does: `interp_bridge.c:4478-4491` leaves
   `likely_len = 0` **deliberately**, because extent is meant to be established *offline*. The offline
   pass is `tools/ram_routines_from_capture.py`, which derives extent from the addresses the corpus
   actually executed; 32 bodies landed for **−0.088 points** and the whole route is documented in
   `docs/status/2026-12-05-throughput-and-wram.md`. Lesson kept: read a `0` for what the comment says
   before treating it as a failure.

4. **Idle polls.** `$C0:0566/0568` (WaitVblank) and `$C5:00A3/00A6` (sound acknowledgements) are 6.7%
   and 3.1% of captured interpreted instructions although declared (`port/src/game_rtl.c:191-197`).
   **The explanation first written here — that the corpus runs unpaced so the replay never arms — was
   wrong and is retracted**: measuring with `FF3_NO_IDLE_POLL=1` shows the replay engages and is
   load-bearing (one save, 2,000 frames: interpreted instructions 3,680,480 → 22,416,756), and pacing
   the whole corpus changes nothing because the budget is in guest cycles. The remaining wait cost is
   the replay **declining**, for reasons the framework does not currently record. See
   `docs/status/2026-12-05-throughput-and-wram.md` and its next-lever item 0.
