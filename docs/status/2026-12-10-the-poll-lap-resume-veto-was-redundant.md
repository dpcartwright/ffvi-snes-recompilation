# The poll-lap resume veto was redundant: removing it cuts the playthrough's interpreted cycles by 18.5 %

Status: measured and merged 2026-12-10. Fork `42b0c27f`, fork MR 41, merged as `fdd7a505`.
Predecessor: `2026-12-09-the-verdict-the-residual-is-legitimately-interpreted.md`, which ruled this lever
"correctness-critical" by reading the source rather than by measuring it. This note measures it.

## 1. What the veto was, and why it was never isolated

`bridge_in_idle_poll_lap()` (fork `interp_bridge.c`, before this change) refused compiled resume at a
declared idle poll or the branch that closes its lap. A compiled frame that a deadline suspended inside
`WaitVblank` (`$C0:0566 LDA $55 / $C0:0568 BEQ`) therefore stayed interpreted until the wait ended. The same
held for the other declared polls (`$C1:1A26`, `$C5:00A3`, …).

The veto came from fork `30195ead`, which fixed two causes of compiled-resume runs parting from interpreted
ones on the hour TAS:

1. Beam events were charged wherever the next batched sync fell, which differed between the two tiers. That
   commit added `snes_beam_event_due()`, which charges each event at the first instruction boundary at or
   after it, in both tiers.
2. The veto itself.

Its evidence was one measurement of the pair together: frame-end clocks agreed to frame 67,668, against
10,669 before. The veto's own contribution was never measured. Its comment ("the resumed compiled lap spun
… with the beam synced lazily") describes exactly what fix 1 removed.

## 2. The experiment: one binary, the veto behind an env gate

`SNESRECOMP_LAP_RESUME=1` made `bridge_in_idle_poll_lap()` return 0. The rest of the runtime was the
shipped fork's.
- Program: c9pcr2 (`560760f8`).
- Binary: the x86 host `b0bfff61…`, at `the scratch dir`.
- Scripts: `build/trunc-exp3/fx/lap-the x86 host.sh` and `fx/lap-tas.sh`.

**Control.** With the gate unset, the 885k run matches the shipped c9pcr2 build on all 8 segments,
interpreted cycles included (`fx/lap-off.txt` vs `fx/the x86 host-885k-c9pcr2.txt`, `diff` empty).

**885k playthrough, 8 segments from shared states:**

| segment | `of` | interpreted cycles, veto → no veto |
|---|---|---|
| 1 | equal | 43,430,722 → 34,743,514 (−20.0 %) |
| 2 | equal | 30,506,860 → 20,024,998 (−34.4 %) |
| 3 | equal | 8,177,917 → 8,177,917 |
| 4 | equal | 7,792,415 → 7,753,061 (−0.5 %) |
| 5 | equal | 65,224,215 → 53,493,329 (−18.0 %) |
| 6 | equal | 7,591,245 → 7,591,245 |
| 7 | equal | 50,365,730 → 41,634,398 (−17.3 %) |
| 8 | equal | 58,725,083 → 48,053,221 (−18.2 %) |
| **sum** | | **271,814,187 → 221,471,683 (−18.5 %); share 0.6744 % → 0.5495 %** |

**Hour TAS (72,000 frames, `tools/tas-run.sh`, zero SRAM, offset 212).** All three arms ran in parallel on the
same binary:

| arm | interpreted | `of` at f=72,000 |
|---|---:|---:|
| veto (shipped behaviour) | 0.9745 % | 3,235,521,467 |
| no veto (`SNESRECOMP_LAP_RESUME=1`) | 0.7474 % | 3,235,521,467 |
| no compiled resume at all (`SNESRECOMP_AOT_RESUME=0`) | 2.9145 % | 3,235,489,059 |

- **Veto vs no veto: 0 of 71,999 frame-end master clocks differ**, including frame 10,669, the frame the
  veto's comment names.
- Both resume arms part from the no-resume arm at frame 10,783, and 61,217 clocks differ after that. This
  is the "still differ after it, under investigation" remainder that `30195ead` itself recorded. It exists
  with or without the veto, so it is not this change. No-resume is not the all-LLE oracle; the co-sim is.

## 3. The change

Fork `42b0c27f` deletes `bridge_in_idle_poll_lap()` and its two call sites: the resume-record take, and the
frame-note take at a quiescent run's start. `docs/IDLE_POLL.md` now states the contract: a declaration does
not keep compiled code out of the lap. The idle-poll replay itself is unchanged. FF III is the only title
that declares idle polls (`port/src/game_rtl.c:201-207`). In the fork, only `tests/interp816/bridge_test.c`
declares any, and none of its checks covers the veto.

## 4. Gates on the real commit (program c9pcr4 + the change = "c9pcr4L")

Queued 03:22 UTC behind c9pcr4's own gates (`fx/c9pcr4L-*.sh`). Each host swaps the stage's
`interp_bridge.c` to the commit's (`914cf7ee…`) and restores the original (`eb2be906…`) afterwards.

| gate | result |
|---|---|
| 885k `of`, per segment, x86 and arm64 | ✔ all 8 equal to c9pcr4. x86 (the x86 host `d166da3d…`) = arm64 (the ARM host `6ad15466…`), interpreted cycles included. Interpreted cycles −18.4 % (segments 1/2/5/7/8: −20.1/−34.4/−18.0/−17.3/−18.2 %); share 0.6741 % → **0.5492 %** |
| corpus 55, no regression | ✔ 55/55 ran, `of` equal on all 55, 0 regressions. Interpreted cycles −17.71 %; mean per-entry share 1.5877 % → 1.3057 % (`fx/merged-c9pcr4L.tsv`; the x86 host 27, the ARM host 15, the other ARM host 15) |
| co-sim stride-100 | ✔ the other ARM host, A `e1bc05ab…` (interp_bridge.c recompiled, since `the cosim checkout` is a symlink to the stage's). 60 checkpoints, no unmasked persistent divergence: 1 transient at cp 59, 8 masked RAM. GATE PASS |
| co-sim New Game 6,370 | ✔ the other ARM host, same binary. 6,370 checkpoints, no unmasked persistent divergence: 8 transients, 5,164 masked RAM. GATE PASS (`cosim-ng-c9pcr4L.log`) |

All four gates passed, so MR 41 was merged as fork `fdd7a505` at 04:47 UTC.

## 5. What this exposed: suspended frames inside WRAM code never resumed compiled

The c9pcr4L corpus capture (a capture tree) still has the `$7E:750F` per-object scan as its
largest interpreted site. `[aot_resume_log]` shows why: `take at=$7E753C … fn=none`. `$7E:755C` is
`JMP ($001B)` to handlers with no compiled entry, so every call yields. The resume record for the return
exists, but `cpu_aot_resume_fn` refused all bank `$7E/$7F` PCs. That refusal dates from fork `fbe18e39`,
which gives no rationale for it. So the rest of the 128-slot loop ran interpreted.

Fork `30b56aa5` (fork MR 42, on top of MR 41) allows the resume only while every snapshot covering the PC still
hash-matches the live bytes, and at least one covers it. It is tested by `known_lle_entry_test`, where the
"taken" case fails on the old runtime. Its gates run as c9pcr4LR (`fx/c9pcr4LR-*.sh`). Each host swaps both
`interp_bridge.c` and `cpu_state.c` (`bd96275a…` → `4a309b0e…`) and restores both afterwards.

| gate | result |
|---|---|
| 885k `of`, per segment | x86 (the x86 host `77b6944b…`): ✔ all 8 equal to c9pcr4L. Interpreted cycles −1.17 %, all of it in segment 1 (−7.5 %); share 0.5492 % → **0.5428 %**. arm64 (the ARM host `f02a2398…`) = x86 on all 8 segments, interpreted cycles included |
| corpus 55, no regression | ✔ 55/55 ran, `of` equal on all 55, 0 regressions. Interpreted cycles 658.8M → 572.9M (**−13.05 %**); mean per-entry share 1.3057 % → 1.1358 % (`fx/merged-c9pcr4LR.tsv`). The overlap entry `ff3_save01-s1` gives the same result on all three hosts |
| co-sim stride-100 | ✔ the other ARM host, A `a4d29ce2…` (94 objects rebuilt). Same verdict line as c9pcr4: 60 checkpoints, 1 transient at cp 59, 8 masked RAM. GATE PASS |
| co-sim New Game 6,370 | ✔ the same 8 transients at the same checkpoints as c9pcr4L, 5,164 masked RAM. GATE PASS |

All gates passed, so MR 42 was merged as fork `3a93739d` at 05:18 UTC. FF6 re-pinned to it: the regen (on
the ARM host, since the x86 host's available memory is under the contribution-rulebook floor while the long-held host service is resident) gives manifest `8759f230`,
the same program, and only `module_v2.c`'s `build_digest` differs.

The corpus moves 11 times as much as the playthrough because its saves spend far more time in the `$7E:750F`
object scan.
