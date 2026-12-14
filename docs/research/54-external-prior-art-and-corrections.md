# 54 — External prior art on the two "irreducible" blockers, and corrections to our own claims

Status: draft for commit. Date 2026-12-08. Companion to an internal planning note
and the live census (`docs/research/55-*`, committed with this set). Evidence saved verbatim under
`<notes>/external/` and quoted with URLs below.

## Verdict first

Two mechanisms this project has treated as **irreducible design facts** are demonstrated working in
public sibling projects:

1. **Exact, bit-identical wait-loop fast-forward** — a port that must stay lockstep-identical to a
   reference interpreter skips provably-identical wait iterations while charging their cycles
   exactly. Measured there at 1.05–1.48x, with wait loops up to 83% of a CPU's cycles.
2. **RAM-resident / self-modifying code compiled rather than refused** — image-based compilation
   plus a per-byte write-watch that demotes any compiled view whose folded bytes change; reported
   as **100.0% of ROM CPU cycles executed by recompiled code**.

Neither invalidates our measurements, but together they invalidate the *wording* of our earlier
conclusion (`docs/research/55`, §4 of the census write-up, and the chat report of 2026-12-08) that
the residual "is by design" and "at its practical floor". It is at the floor **of the current
mechanism**, which is a different and weaker claim.

## 1. Wait loops: our replay already is an exact fast-forward, minus one lap

Measured by `PollReplayDesign` against the live census (deliverable `<notes>/pollreplay.md`):

- The whole declared idle-poll lap set is **15,907,970 instructions = 4.5417%** of the 350,268,133
  residual (47,512,588 cycles = 3.6244% of 1,310,897,913).
- Removing its cost entirely takes the headline **3.2527% -> 3.1348%, a ceiling of -0.118 points**.
- Our replay (`interp_bridge.c:2889-2997`) already charges the interpreter's exact per-lap cost
  sequence; the prior art's contribution is only an *a-priori* iteration count `k`, which removes
  **one confirmation lap**: **-0.059 points** versus the current behaviour.
- The naive alternative is confirmed worse: `FF3_NO_IDLE_POLL=1` falls back to *stepping* the loop
  and moves the 20k window from 9.3192% to 13.0398%.

Prior art: **Thorhax/ChaotixRecompiled, `docs/IDLE_SKIP.md`**
(<https://github.com/Thorhax/ChaotixRecompiled/blob/main/docs/IDLE_SKIP.md>), saved at
`external/chaotix-idle-skip.md`. Its mechanism: at the branch-back of a self-loop whose lap reads
only provably-stable values, compute `k` = further laps certain to read what this lap read, subtract
`min(n,k)*cost` cycles exactly, and return at the cycle the interpreter's boundary check would stop;
skipped laps' state is overwritten by the real lap that follows. Verified there by lockstep
comparison against the interpreter every frame, a `--no-idle-skip` A/B, and a state-hash test
asserting skip-on == skip-off. Its honest limits: waits spread over several blocks or calls are not
skipped, and only provably-stable reads are predicted (everything else `k=0`).

**Consequence.** The poll is not the roadblock. The cheap refutation named by the analysis — a
2-line `>= 2` -> `>= 1` lap-condition A/B on 20k frames, expecting ~9.32% -> ~9.15% — is the right
first experiment, and it also validates the two-lap floor.

## 2. RAM code: refusing to resume RAM banks is a choice, not a necessity

Prior art: **mstan/nesrecomp, `runner/cyc/README.md`**
(<https://github.com/mstan/nesrecomp/blob/master/runner/cyc/README.md>), saved at
`external/nesrecomp-cyc.md`. It reports *"100.0% of its ROM code's CPU cycles executed by
recompiled code"* and describes exactly our problem class under "Code in RAM":

- RAM code is compiled from **images** (loaded files, and snapshots a run captured — "routines the
  program copies or generates");
- each compiled view folds **only its own instructions' bytes**, recorded as an `(address, length)`
  dependency;
- at run time a view is entered only while RAM still holds its dependency; an unknown view is
  compared with RAM first;
- a **write watch** marks every RAM byte some view folds, and a store that changes a watched byte
  demotes every view folding it; a store that can reach a folded byte ends the block and returns to
  the scheduler, which re-validates the next instruction;
- data and code may share a page; the interpreter is left only for code no valid view covers.

Corroborating prior art for the same technique: a writable code cache for RAM/self-modifying code
with invalidation (belek666/**TempGBA**, `source/cpu.h:179-180`), **QEMU**'s translated-code
invalidation for self-modifying code
(<https://qemu-project.gitlab.io/qemu/devel/tcg.html>), **Yabause**'s SH2 dynamic recompiler, and
**PocketLucho/Planet-Harriers---Recompilation** (`docs/TECHNICAL.md`: *"blockgen decodes basic
blocks from a RAM image starting at the seed addresses"*), saved at `external/harriers-technical.md`.

**Consequence.** Our refusal (`cpu_state.c:1429-1433`, `docs/research/24 §3.3`) is a deliberate
restriction of the *current* resume table, not a property of the machine. The open question is cost,
not feasibility — and our own `docs/research/30` already names the related blocker (the bridge
bounces `JSR`/`JSL` and NMI landings but never the indirect `JMP` a WRAM jump table uses).

## 3. Mid-body entries: exact boundaries and execution-derived seeds are both established practice

- **JRickey/gba-recomp** (<https://github.com/JRickey/gba-recomp>) ships an exact per-game function
  map — "every function's address, length, and ARM/Thumb mode, keyed by ROM SHA-256 … The
  recompiler seeds from those boundaries" — i.e. boundaries as data, not inference.
- **nesrecomp** derives seeds from a *run* (`--miss-log` records the bank and address of every
  instruction that executed), which is precisely what our capture census already records: the set
  of addresses that executed interpreted while lying inside no compiled body *is* a seed list.

## 4. Verification practice worth borrowing

- ChaotixRecompiled's equivalence test — **state hash every N frames identical with the mechanism on
  and off**, plus lockstep comparison against the interpreter — is directly portable to our
  `--interp-only`/all-LLE reference, and is stronger than "the gate did not diverge".
- **NESRecomp** verifies against an independent oracle (TriCNES) on *every bus access of every
  cycle* and every pixel, and against an HDL APU implementation channel-for-channel. That is a
  materially stronger standard than our co-sim gate's comparison surfaces; see the adversarial
  correctness review in this set for what our gate cannot see.
- **mzzvxm/LARecomp** (`documentation/TECHNICAL_NOTES.md`, saved at `external/larecomp-notes.md`)
  documents a *"Verification method. Sum the delta actually used across every substep-loop"* — the
  same family of accounting proof our replay needs.

## 5. Corrections to our own record

| Claim | Where | Correction |
|---|---|---|
| "The remaining residual is largely IRREDUCIBLE … deliberate mechanism, not a coverage gap … at its practical floor" | `docs/research/55` §4 as drafted 2026-12-08; chat report the same day | True only *relative to the current mechanism*. Exact fast-forward and RAM-image compilation are demonstrated elsewhere; the poll's own ceiling is small (-0.118 pts) but that is a measurement, not an irreducibility proof. |
| **The poll A/B measures the poll** | `live-census.md` §4; the 20 k `ea20k` 9.3192 % vs `noPidle20k` 13.0398 % comparison | **Void as an A/B of the replay.** `interp-stats` prints `interp816_insns_total()`/`interp816_cycles_total()` (`port/src/game_rtl.c:62-65`), incremented **only** in the interpreter's own opcode step (`interp816.c:391-392`); the replay never enters `interp816` — it advances `cpu->master_cycles` directly (`interp_bridge.c:2956-2957`). Both arms were blind; neither had `SNESRECOMP_IDLE_POLL_STATS=1`. The correct status of the poll's ceiling is **unmeasured**, not "at its floor". `docs/research/21:60-63` already recorded the blindness; it was never propagated. |
| **Corpus shares apply to the game** | `docs/research/21`, `docs/research/24` percentages | The same poll class is **30.78 %** of the control-corpus captures' instructions but **3.38 %** of the 885 k movie's residual. Every corpus-derived share is corpus-weighted and must not be quoted as a game-wide share. |
| **`$00:049A` is the biggest lever (19.44 %)** | `<notes>/entrygap/BRIEF.md` | Spent, and worse: **zero sites in both corpora**, and the quoted 512,642×/511,795× is unreproducible on an 885,173-frame movie (1.7 polls/frame against the brief's own 0.587). Bank-0 residual is all `$00:$8000+` mirror code. Retract the write-up. |
| **`docs/research/30` §8.4: "the guard log is a tautology"** | `docs/research/30` | **False on the current tree.** `_ram_guard_blocks` *is* consulted inside `_cpu_dispatch_lookup` (`cpu_state.c:1216,1238`), reached by the bounce. Its §1 "2.18 % of the game" is corpus-derived; the movie says 0.73 %. |
| **The residual's composition** | all residual notes to date | Bank `$C1` is **49.58 %** of the movie residual and is named in none of them. Two `$C1` loops (`$0662-$06BD`: 8.15 %/7.32 %; `$28F2-$2960`: 9.29 %/8.10 %) are neither polls nor WRAM, and their `discoveries[].fallback_reason` was never joined. |
| **The RAM-routine pass is complete** | `interp_bridge.c:4466` `RAM_ROUTINE_MAX = 64` | It is starved: `sepcap/seg1.json` reports **`ram_routines_overflow = 1029`** (1,093 seen, 64 recorded, 32 declared). Raising the cap is bounded by the 0.73 % WRAM share — not a lever, but it disproves the "the refusal is structural" argument. |
| "The poll/`$EE049A` is the biggest lever (19.44%)" | `docs/research/24`-era brief (`<notes>/entrygap/BRIEF.md`) | Spent. `$EE049A` now executes **zero** interpreted instructions; the whole declared-poll lap set is 4.5417% of the residual and its ceiling is -0.118 pts. The brief predates the emit=all promotion and must not be reused for ranking. |
| "Removing the idle-poll replay is an optimisation" (measured 9.3192% -> 13.0398%) | chat 2026-12-08 | Correct as measured, but it does not test fast-forward: `FF3_NO_IDLE_POLL` falls back to stepping. Do not use it to dismiss the technique; the correct comparison is against the current replay. |

## 6. What this does not do

None of the above transfers for free. This project binds itself to a deterministic master clock and a
bit-exact co-sim gate, so a technique that shifts *when* things happen (a pure emulator-style idle
skip) is inadmissible, while one that preserves cycle accounting exactly (Chaotix's) is admissible —
that distinction must be applied per technique, not assumed. The cost of the RAM-image machinery on
this engine, and whether the ~0.73% WRAM share justifies it, remain open and are covered by the
WramResume and EndgameArchitecture deliverables in this set.
