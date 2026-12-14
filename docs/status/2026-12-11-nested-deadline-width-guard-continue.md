# 2026-12-11 — c9pk25: frame cuts no longer depend on the tier, width guards resume compiled code

Program c9pk22 (`b9d5a44c…`) → c9pk25 (`a27b5f0d…`), fork pin `1edc5a44` → `21fd2a24` (MR 54 nested deadline +
start landing, MR 55 width-guard continue + symmetric 512-slot recomp stack). 885k interpreted cycles 22,397 →
**9,947** (0.00002 %). Corpus (the x86 measurement host shard, 27 saves × 20,000 frames) 209,063 (c9pk22) → 53,039 (c9pk23
cfgs on MR 54) → **38,552**.

## 1. The changes

| step | change | evidence it was the lever |
|---|---|---|
| c9pk23 (cfgs) | `tools/add_dispatches.py` bounds a pointer table at the next label; `tools/prove_exit_widths.py` records `exit_mx_set`; 39 width facts; 14 dispatch lines trimmed to their real tables (`bankc1/c2/c3/ee.cfg`). | the `$C2` battle-engine dispatches of the c9pk22 capture |
| fork MR 54 | **Start landing**: a quiescent interpreted run lands on its start PC. **Nested deadline**: an interpreted frame nested inside another bridge frame (`s_interp_bridge_depth > 1`) now honours the LLE frame deadline and unwinds to the compiled caller (`SNESRECOMP_NESTED_DEADLINE=0` reverts). | see §2 |
| fork MR 55 | **Width-guard continue**: a PLP or call-exit width guard calls `cpu_width_guard_continue`, which resumes the AOT variant at the live widths through `cpu_dispatch_resume_paired`, and hands back to the interpreter only when no variant exists (`SNESRECOMP_WIDTH_GUARD_CONTINUE=0` reverts). **Recomp slot stack**: a push at the cap skipped the increment but the pop always decremented; pushes past the cap now count overflow, and the cap is 64 → 512. | c9pk23 capture: about 30 % behind PLP/call-exit guards |

## 2. Why the program changed `of` with the runtime, and the proof that it is the APU clock

Before MR 54, nested interpreted frames ignored the LLE deadline, so where a frame was cut depended on which
tier was running. FF III's APU clock is anchored to the frame start, so moving the cut moved APU sync points.
Different programs therefore gave different `of` on a few saves (PheonixCave: c9pk22 948,826,928 vs c9pk23
948,827,217). Proof: with `SNESRECOMP_LLE_APU_FLUSH_THRESH=0`, 20,000 frames, the old runtime still differs
between the two programs, while on MR 54 c9pk22 = c9pk23 = 948,827,217. Since MR 54, the programs are `of`-equal
27/27 across c9pk22/c9pk23/c9pk24 on the x86 measurement host shard.

## 3. A dead end, recorded so nobody repeats it (c9pk24)

Adding the guard targets (`sub_C5017D`, `sub_C256FD`, `sub_C2642A`, `sub_C200CB`) as `[[func]]` roots in
`symbols.toml` compiled them, but the capture did not move (53,039). The handback deliberately skips the
compiled body at the resume PC and runs it interpreted, so roots there are unreachable. The fix had to be in
codegen: that is MR 55's `cpu_width_guard_continue`. (`func` lines in a cfg only add widths to an existing
symbol; they never create a root.)

The first MR 55 build regressed three battle saves. Cause: the asymmetric slot stack. FF III compiled tail
chains (ValidateSpellList's loop, ~78 deep; the event-script interpreter `$C0:B2C8/B61F/B66F`) run past 64
slots, and the extra pops unwound into the wrong slots. The overflow counter alone fixed `of` but left
ImperialBase +92,954 cycles: the `$C5:03B9–03E1` SPC upload loop ran interpreted under the 64-deep event-script
chain (found with `SNESRECOMP_STACK_CAP_ABORT=1`). Hence 512 slots.

## 4. Gates (c9pk25 on MR 55 against c9pk23/c9pk24 on MR 54)

| gate | result |
|---|---|
| corpus the x86 measurement host shard | `of` equal 27/27; −27.0 % vs c9pk23 on MR 54 |
| 885k x86 (the x86 measurement host) | 2,477 insns, 9,947 cycles; every segment's `of` equal to c9pk22 (… 40,302,065,620) |
| corpus the ARM64 host / the other ARM host shards | `of` equal 15/15 and 15/15; −29.6 / −29.3 % vs c9pk24 on MR 54, −81.3 / −77.2 % vs c9pk22 |
| 885k arm64 (the ARM64 host) | 2,477 insns, 9,947 cycles; every segment's `of` equal, x86 = arm64 |
| co-sim stride-100, New Game 6,370 (the other ARM host, MR 55 runtime built in) | GATE PASS; transients cp 59 and cps 1167, 1835, 1837, 4053, 1846, 2731, 2745, 2758, as baseline; executable `e9c2e0ab…` before and after both runs |
| landing regen at `21fd2a24` (the ARM64 host) | from a clean `git archive` of 214c38c0 (tree-identical to 21fd2a24): every generated file byte-identical to the gated c9pk25 tree |
| fork CI | MR 54 pipeline success; MR 55 pipeline success |

**Co-sim trap, found here:** `tools/cosim.sh` rebuilds `port/build-cosim`. A gate job that swaps a candidate
runtime in, builds, restores the stock runtime and *then* calls `cosim.sh` co-simulates the stock runtime.
The first c9pk25 co-sim run failed to compile that way (`cpu_width_guard_continue` undeclared), which is
how this came to light. The gate jobs on the other ARM host for c9pk22 and MR 54's rec15 used the same ordering (checked in `c9pk22job.sh`),
so those co-sim passes exercised the new program on the host's stock runtime (`interp_bridge.c` `eb2be906…`),
not the candidate runtime. The corpus and 885k gates were unaffected: they build before the restore. The rows above were rerun with
the runtime swapped in until both co-sims finished; they cover MR 54's behaviour too.

The MR 54 runtime was gated on its own first: the x86 measurement host 27/27 between programs plus the flush-threshold proof;
the ARM64 host 15/15 and arm64 885k with every segment equal (10,947 cycles, c9pk24 program); the other ARM host 15/15 (its co-sims, per the trap above, ran
the old runtime).

## 5. What is left

c9pk25 capture (the x86 measurement host shard): 38,552 cycles. `$C0` 36 %, WRAM 35 %, `$C2` 19 %, `$C1` 6.5 %. No PC is
above 2.2 %. The biggest are `$C1:5E91` (a runtime-paced dialog wait, not a lever), the WRAM `ram_routine`s
`$7E:5879…58A3` / `$5A4C…5A65` (`missing_exact_variant`, about 95 instructions per site over the whole shard,
which suggests a few runs after each state load) and `$7E:7528` M0X0. That is about 0.07 guest cycles per
frame.
