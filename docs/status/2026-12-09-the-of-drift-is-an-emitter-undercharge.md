# The truncation `of` drift is an emitter undercharge — JSR/JMP (abs,X) skipped the table read

2026-12-09, late evening. Follows `2026-12-09-the-truncation-delta-is-measured-node-set-gated.md`, which measured
the 13-row exit-fact delta (−8.90 % interpreted cycles, 0 saves regress) and left one blocker: guest `of`
moved on 41/55 saves, so ADR 0033's `of`-exact gate could not pass. This note localises that drift to a
framework bug, fixes it on a fork branch, and measures what the fix changes.

Program identities: base `b8926465…`, r02 `12df40cb…`, clean7 `dd8b37ab…`, all-LLE reference `bbdb49b7…`
(base cfg + every `emit = true` in `symbols.toml` stripped to `false`, the `tools/cosim.sh` recipe). The
fix does not change any manifest digest — it changes emitted code, not the node set.

## 1. Bisection: one row carries the drift, and one row's fact is false

Single-row variants (old emitter), each built on its host and run on the 6-save drift set against the base
program on the same host (`build/trunc-exp3/vres-*.txt`):

| row | fact | Δ interpreted cycles | `of` drift |
|---|---|---:|---|
| r02 | `exit_mx_variant c1022a 1 0 1 0` | −67,757,626 | 6/6 saves, Darill's Tomb −15,837 |
| r04 | `exit_mx_at c1369f 1 0` | −27,618,839 | none |
| r05 | `exit_mx_at c136df 1 0` | −40,918,954 | none |
| r06 | `exit_mx_at c14501 1 1` | **+1,800,039** | none |
| r07 | `exit_mx_variant c193e0 1 0 1 0` | −10,901,430 | none |
| r09 | `exit_mx_variant c226d3 1 1 1 1` | −85,465 | none |
| r10 | `exit_mx_at c2527d 1 1` | −1,125,997 | ff3_save04-s2 −1,403 |
| r01 r03 r08 r11 r12 r13 | | 0 on this set | none |

r06 makes things worse, and its fact is false: C1:4501 has a BNE→RTS path that keeps the entry widths, and
`tools/prove_exit_widths.py` returns `(None, None)` for c14501 M1X0. Drop it. The prover proves r11–r13 (and
c00397 from M1X0). clean7 = r04 r05 r07 r09 r11 r12 r13 (manifest `dd8b37ab…`).

## 2. Root cause: the compiled indexed dispatch never read its pointer

`SNESRECOMP_CYC_WATCH` on Darill's Tomb, base vs r02, frames 1716–1724 (`build/trunc-exp3/loc/cw-*`): the
first **persistent** offset is −12 master clocks at **C2:C085, `$FC` JSR (abs,X)**. Interpreted, it costs
52 master; compiled, 40 — two FastROM reads (6 + 6) short. (An earlier −40 at C1:C655 is the DRAM refresh
landing one instruction later; it cancels at the next instruction.)

The emitter (`recompiler/v2/codegen.py`, `_emit_indirect_dispatch`, index-switch form) reads the table
entry only inside the out-of-range arm (`live_target`). The normal path does the return pushes and
switches on `X/2` without the hardware's two-byte pointer fetch. The region-pacing byte-count check
(`region_pacing.py`, `plan()`) counts bus calls in the emitted *text*, so it counted the cold-path read as
if it ran every time and accepted the undercharging JSR sites (2 pushes + 1 read16 = 4 = the expected
count). `JMP (abs,X)` sites whose text read the pointer twice (two cold arms) failed the same check and
fell to the interpreter as "unmodeled region-paced instruction". Base already carried the bug at 14 C3
JSR sites; r02 made more of it reachable, which is why r02 moved `of`.

**Fix** (fork branch `ffvi/jsr-absx-pointer-read`, commit `97601865`, local only — not pushed): read the
live pointer once, before the bounds guard, into `_live_ptr`; the miss arms reuse it. The text now matches
the bus recipe: JSR sites are charged their two reads, and 22 JMP sites the check used to reject now
compile (base: 17 dispatch calls + 19 terminators touched; "unmodeled region-paced" sites 80 → 58).
New test `tests/v2/test_indirect_dispatch_pointer_read_charged.py` fails on the old emitter (2 failed) and
passes on the new. Fork suite: 10 failed / 1,160 passed with the patch, the same 10 failed without it
(`host_args_test` cannot build `sha256.c` and other C fixtures in a fresh worktree — environmental, not
introduced). Patch authored from my brief, applied and reviewed by me.

## 3. What the fix does — all 55 entries, paired per host

| comparison | mean share | interpreted cycles | `of` equal | entries that regress |
|---|---|---:|---:|---:|
| base → fixed base (fork fix alone) | 14.919 % → 14.707 % | −1.40 % | 21/55 | 0 |
| fixed base → fixed clean7 (7 rows) | 14.707 % → 14.051 % | −4.40 % | **49/55** | 0 |
| base → clean7 (old emitter, for contrast) | 14.919 % → 14.263 % | −4.33 % | 50/55 | 0 |

(fixed binaries: arm64 base `a2c0d02d…` / clean7 `f2d5b935…` identical on the ARM host and the other ARM host; the x86 host
`e5c27116…` / clean7 `6afd831e…`. The `ff3_save01-s1` anchor ran on all three hosts: identical rows.)

Row r02 under the fixed emitter, 7 saves (`fx/fxr02.tsv` vs `fx/merged-fxbase.tsv`): interpreted cycles
**−6.47 %**, and `of` now equal on Darill's Tomb (was −15,837) and ff3_save04-s2 (was +131). Two small
residuals remain (ff3_save05-s2 +57, ff3_save06-s3 +16).

Every clean7 row on its own under the fixed emitter, same 7 saves (`fx/fxr-arm.log`, `fx/fxr-arm2.log`):

| row | Δ interpreted cycles | `of` drift |
|---|---:|---|
| r02 | −92,920,841 | ff3_save05-s2 +57, ff3_save06-s3 +16 |
| r04 | −36,793,215 | none |
| r05 | −54,473,896 | none |
| r07 | −14,141,712 | none |
| r09 | −130,622 | none |
| r11 r12 r13 | 0 on this set | none |

So no clean7 row moves `of` alone, yet clean7 as a whole moves it on 6 ff3 saves (+75 … −287). The effect is
**not additive** — the signature of §5's mechanism, where moving code between tiers shifts sub-instruction
alignment and only some combinations tip an APU poll loop over an iteration boundary.

## 4. Against the all-LLE reference

10 saves, guest `of` minus the all-LLE `of` (the x86 host, same machine for every column):

| entry | LLE `of` | base | fixed base | fixed clean7 | fixed base, `paced_mmio="off"` |
|---|---:|---:|---:|---:|---:|
| ff3_save01-s1 | 912,561,424 | +272 | **+0** | +0 | −1,885 |
| ff3_save01-s3 | 922,351,437 | +173 | **+0** | −39 | +1,184 |
| ff3_save02-s1 | 947,663,204 | +402 | −36 | +39 | −617 |
| ff3_save04-s2 | 950,440,154 | +463 | −7 | −294 | −2,114 |
| ff3_save05-s2 | 907,170,121 | +244 | **+0** | +25 | −10,393 |
| ff3_save06-s3 | 917,410,585 | +372 | +12 | +16 | +2,491 |
| ff3_save08-s1 | 943,928,803 | −2,894 | −1,245 | −1,245 | +1,696 |
| ff6save17 Darill's Tomb | 951,622,351 | +16,373 | +7,974 | +7,974 | +1,081,608 |
| ff6save20 Phoenix Cave | 948,791,525 | +2,829 | +2,851 | +2,851 | −2,122 |
| ff6save28 Kefka's Tower | 943,374,444 | −6,686 | −6,400 | −6,400 | −11,915 |
| **Σ\|Δ\| / exact** | | 30,708 / 0 | **18,525 / 3** | 18,883 / 1 | 1,116,025 / 0 |

Two facts follow. **The shipped program was never `of`-exact against its own LLE reference** — not on one
of these 10 saves — so ADR 0033's `of = 40,302,065,620` is a cross-machine identity for one program, not a
correctness value. And the fix moves every summary measure toward the reference.

`SNESRECOMP_EXECUTION_MODE=off` does **not** produce an LLE run through `tas-run.sh` (the 10-save run gave
the compiled shares unchanged); use the `emit = false` program. That program still compiles 15–30 % of
cycles (cfg-directed dispatches and RAM routines), so it is the project's reference, not a pure interpreter.

## 5. The residual is an APU handshake, not a cycle table

Fixed base vs LLE on ff3_save06-s3, per frame (`fclk.txt`): master clocks agree at frame end from f=16,402
but the CPU-cycle count stays +12. Per instruction (`[cyc]`/`[acyc]` with a `tot=` CPU-cycle column
added in a scratch diagnostic build, frames 926–943): both programs reach the sound driver's APU poll at
**C5:01B5 `CMP abs` / C5:01B8 `BNE`** at the same master clock and the same CPU-cycle count, both
interpreted, and LLE spins 6 more iterations than fixed base. The SPC700 answered earlier in fixed base,
so its catch-up point already differed before frame 926. A loop that exits on a device reply converts any
sub-instruction APU timing difference into whole iterations, and so into `of`.

Tested and **eliminated**: compiled MMIO as the cause. Regenerating fixed base with `paced_mmio = "off"`
moves `of` *further* from LLE on all 10 saves (Σ|Δ| 1,116,025; Darill's Tomb +1,081,608), so the
interpreter hand-back is the less exact of the two. Also noted, not yet acted on: with `paced_mmio="all"`
the `plain_mmio_access` branch in `emit_function.py` takes precedence over `apu_port_guard`, so APU-port
stores compile unguarded despite the guard's docstring ("Those stores stay interpreted"); the generate.toml
comment says this is intended (APU caught up through the previous instruction).

## 6. The 885 k ladder keeps `of` — no re-baseline needed

I expected the fix to move the 885 k ruler, because it charges reads that were missing. It does not. K=8
measure-only ladder (`playthrough-segments.sh --frames 885173 --segments 8 --offset 212`, the shared
`states885k` boundary states, identical movie/states/script by sha256/md5 on both hosts):

| program | host | `of` | interpreted cycles | share |
|---|---|---:|---:|---:|
| base `57fd00c4` (control) | x86 | **40,302,065,620** | 631,019,767 | 1.5657 % |
| base `99b613e0` (control) | the ARM host arm64 | **40,302,065,620** | 631,019,767 | 1.5657 % |
| fixed base `e5c27116` | x86 | **40,302,065,620** | 599,873,564 | **1.4884 %** |
| fixed base `a2c0d02d` | the ARM host arm64 | **40,302,065,620** | 599,873,564 | **1.4884 %** |
| fixed clean7 `6afd831e` | x86 | **40,302,065,620** | 492,135,634 | **1.2211 %** |

Both controls reproduce the ruler exactly on both ISAs. All 8 per-segment cumulative `of` values are
identical between base and fixed base, so this is not a cancellation in the sum. On the playthrough the fix
alone takes interpreted cycles down 4.9 %, and **fixed clean7 down 22.0 % (1.5657 % → 1.2211 %)** with `of`
exact. The corpus `of` movements of §3 are real, but the APU-poll residual of §5 doesn't reach this movie's
ruler, and the ruler is what ADR 0033 gates on.

## 7. Gate status

| gate (ADR 0033 §6) | fixed base | fixed clean7 |
|---|---|---|
| fork suites | ✔ no new failures | — |
| 885 k `of` = 40,302,065,620 | ✔ x86 + arm64 | ✔ x86 (arm64 queued) |
| corpus, 55 entries, no regression | ✔ −1.40 %, 0 regress | ✔ −4.40 % vs fixed base, 0 regress |
| co-sim vs all-LLE, `--stride 100 --max 60` | ✔ GATE PASS (1 transient, 8 masked) | queued |
| co-sim vs all-LLE, New Game 6,370 | running | queued |

Co-sims ran on the other ARM host from a clone of `3fa8a64` with pre-generated A (fixed base) and B (the `emit = false`
program, B `gen=bbdb49b7`, the same reference digest as the 2026-12-09 iteration gates), with
`GEN_LOCK_SKIP=1`. The lock check failed only on `dispatch_digest` (the clone lacks the untracked
ROM-derived `authority/ff3_us_v1.1.dispatch.json`) and on `gen_bytes_total` (the fix emits more code);
`manifest_digest` equals the lock.

New Game 6,370 on fixed base then passed too: no unmasked persistent divergence, 8 transients (the
baseline count). The fork fix was merged as fork MR 37 (`00a70f41`) and pinned in `48f8a1b`.

## 8. c8 landed

c8 = clean7 + r02 (program `5e10a1fb…`), on pin `00a70f41`:

| gate | result |
|---|---|
| 885 k `of` | 40,302,065,620 on x86 and arm64 (`c0b55cbc…`); **1.1269 %** interpreted, cycles 454,163,041 |
| corpus, 55 entries vs fixed base | interpreted cycles **−9.17 %** (ff3 −8.59 %, ff6 −9.76 %), **0 regress**; corpus `of` equal on 39/55 |
| co-sim vs all-LLE | **GATE PASS** both: stride-100 × 60 (1 transient at cp 59, 8 masked, as fixed base) and New Game 6,370 (8 transients at cps 1167/1835/1837/4053/1846/2731/2745/2758, the same checkpoints as fixed base; A `gen=5e10a1fb`). Run on the other ARM host after landing; the owner had authorised landing ahead of it. **Re-verified 2026-12-10** on a full rebuild (A `f07af8bb…`, all 93 gen objects compiled): the original chain copied the variant preserving mtimes, so the build system could skip sources older than the previous build's objects; the rerun reproduces both verdicts with the same transients (`docs/status/2026-12-10-c9pc-ptrcall-tables-and-the-wram-analyzer.md` §2) |

Landed on the owner's instruction ("You can land c8"). The cfg rows are appended verbatim from the measured
variant, so `port/src/gen` regenerates byte-identical to the measured program (`diff -rq`). If a co-sim
fails, revert the cfg rows and the lock together.

## 9. Next

1. ~~Record the c8 co-sim verdicts~~ — both passed (§8). . Local `port/build` rebuilt on c8 (`4fcb7ee5…`), fully served..
2. APU residual (§5): extend the cycle-watch window back from f=926 to the last compiled APU-port access,
   and compare the SPC catch-up clocks there. That is what still moves corpus `of` on 16/55 saves.
3. r10 (`exit_mx_at c2527d 1 1`, −1.1 M interpreted cycles on the drift set) has not been retested on the
   fixed pin; r01 r03 r08 are neutral on every set measured.
