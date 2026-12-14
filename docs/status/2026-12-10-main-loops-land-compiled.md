# Main loops entered by a jump run compiled: playthrough 0.3098 % → 0.1375 %, corpus −43.4 %

Status: landed 2026-12-10. Fork MR 45, MR 47, MR 46 (merged as `2d067c76`), program c9pk2 → c9pk5 (manifest
`d7707a9b…` unchanged: only emitted code moved, see §4). Predecessor:
`2026-12-10-field-interrupt-handlers-compile.md` (fork MR 44, 0.3098 %).

## 1. What was left

After c9pk2 about half of the playthrough residual was the field main loop (`$C0:0085…$C0:0179`) and the
menu loop (`$C3:01BD–01D6`). Each is entered once by a jump, never returns, and calls compiled routines on
every frame. A jump arrival is never bounced, so every scheduler slice resumed the loop in the interpreter.

## 2. Three fork changes

1. **MR 46 `ffvi/loop-landing` — a scheduler run lands its jump.** A JMP/JML/BRA/BRL by a scheduler run onto
   a compiled entry now runs that body frameless, as an interrupt handler's jump already did (MR 44). A
   landed body that returns by RTS at its own level pops a mid-caller PC; codegen's frameless RTS
   dispatches on it (`cpu_dispatch_pc_from`), and a miss used to return NORMAL with that PC lost. The miss
   now records the PC (`g_cpu_dispatch_miss_pc24/_seq`) and the run goes on interpreting there, as after
   an interpreted return. A frame tail-entered from the landing, frame by frame, resumes compiled like the
   landing itself (FF III's field loop lands at `$C0:C62B`, which tail-calls `$C0:0179`, which tail-calls
   `$C0:0085`). `SNESRECOMP_LOOP_LANDING=0` turns it off; `SNESRECOMP_LOOP_LANDING_LOG=<frame>` logs it.
2. **MR 45 `ffvi/ptrcall-oob-interp` — no silently skipped calls.** The `default:` arm of a call-form
   `ptrcall` (a pointer outside the listed targets) skipped the call. Nothing reached it before MR 46; with
   loop landing, TriangleIsland's `of` drifted. It now runs the target on the interpreter tier inside the
   call frame.
3. **MR 47 `ffvi/aot-refresh-settle` — a compiled hardware access sees the interpreter's clock.** The first
   gate of MR 46 (c9pk4) still drifted `of` on 4 of 27 saves and 885k segment 8 (+6). Cause, not in the
   landing: the interpreter charges each DRAM refresh point (40 master clocks) after the opcode that
   crossed it, so the next opcode starts 40 clocks later; generated code settles refresh once per block.
   `bridge_aot_hw_access_begin` timed a compiled MMIO access from an instruction start that could still
   owe refreshes. FF III's field loop latches its frame-time scanline at `$C0:0153` (`LDA $2137`, then
   `$213C/$213D`, keep the maximum in `$0632`); compiled, the latch landed 40 clocks before the
   interpreter's (`SNESRECOMP_HV_LOG`: h=2 vs h=42 on the same line), the `BCC` at `$C0:016E` went the
   other way, and ff3_save07-s2 drifted 15 cycles from frame 11,804. The bracket now settles the owed
   points up to the instruction start first. New bridge test case; interp816 89/89, bridge 543/543,
   native yield 14/14.

## 3. Gates

Runtime on every stage: c9pkS = the fork merge base + MR 47 (`interp_bridge.c` `0e8c40e1…`, `cpu_state.c` `4a309b0e…`);
c9pk5 = `2d067c76`'s runtime (`d5324cdb…`, `35f9add8…`, `cpu_state.h` `297cd1d4…`), byte-identical to the
merged fork. Scripts `build/trunc-exp3/fx/c9pk5-*.sh`; shard results `fx/{the x86 host,the ARM host,the other ARM host}-{c9pkS,c9pk5}.tsv`.

| gate | result |
|---|---|
| 885k `of`, per segment | ✔ c9pk5 and c9pkS: all 8 segments equal to c9pk2 (`of` 40,302,065,620). x86 (the x86 host) = arm64 (the ARM host), interpreted cycles included. Share 0.3098 % → **0.1375 %** (124.9M → 55.4M cycles, −55.6 %). c9pkS alone: 0.3098 %, instruction for instruction |
| corpus 55, no regression | ✔ 0 regressions. Interpreted cycles 317.1M → 179.4M (**−43.4 %**), mean per-entry share 0.6254 % → 0.3501 %. `of` equal on 55/55 between c9pkS and c9pk5: loop landing is guest-neutral. The overlap entry `ff3_save01-s1` gives the same result on all three hosts |
| `of` against c9pk2 | ✘ by design: MR 47 alone moves `of` on 18/55 entries, −39 … +50 cycles (sum +86 over 50.66 Gcycles), share unchanged. **Owner accepted on 2026-12-10 as a timing correction** (§5) |
| co-sim stride-100 | ✔ the other ARM host on c9pk5: 60 checkpoints, 1 transient at cp 59, 8 masked RAM. GATE PASS (as c9pk2) |
| co-sim New Game 6,370 | ✔ Same 8 transients at the same checkpoints as c9pk2 (1167, 1835, 1837, 4053, 1846, 2731, 2745, 2758), 5,164 masked RAM. GATE PASS |

## 4. The landed program

MR 45 only changes emitted code, so c9pk5's program is c9pk2's recipe regenerated with `2d067c76`'s codegen
(the only non-runtime file that moved since `f76722af`). The manifest digest does not see emitted code,
so it stays `d7707a9b…`; the `src/gen` tree hash (`LC_ALL=C`, sorted `sha256sum`) is `d6f77bc5…` on the
the ARM host regen, on the gated stage and in this tree. `port/gen.lock` was rewritten for the pin.

## 5. Why the `of` changes are a correction

There is no pure-interpreter build to compare against (`SNESRECOMP_EXECUTION_MODE` selects HLE
replacements, not tiers), so the check is made where the interpreter's answer is known: the beam position
a `$2137` latch sees, logged per latch by `SNESRECOMP_HV_LOG=1` (`[hv] h= v= dot= at=`). Scripts
`fx/proof-1.sh`, `fx/proof-2.sh`, the x86 host.

1. **Compiled now equals interpreted, latch for latch.** ff3_save07-s2, 20,000 frames, 15,806 latches.
   Reference: the field loop run interpreted (`SNESRECOMP_LOOP_LANDING=0`). c9pk4 (loop compiled, no MR 47)
   differs at 196 latches. c9pk5 (loop compiled, with MR 47) differs at **0**, and so does c9pk5 with the loop
   interpreted; `of` 908,739,279 both ways.
2. **The `of` moves have the refresh signature and nothing else.** c9pk2 against c9pkS (= c9pk2 + MR 47) on
   two moved entries, comparing latches up to the first frame whose clock differs:
   - ff3_save02-s1 (+30): 4,532 latches; all 15 that differ before frame 10,362 are exactly **+40** master
     clocks (one owed refresh), same scanline, earlier latches identical.
   - ff3_save06-s2 (+50): 14,643 latches; every difference before frame 5,761 is +40 (e.g. `h=1320 v=96`
     → `h=1360 v=96`). One crosses a line start (`h=1362 v=99` → `h=38 v=100`): the scanline the game
     reads changes, the code path follows, and that is where `of` moves.

So MR 47 moves only accesses that were 40 clocks early per owed refresh against the interpreter's rule, and
the `of` changes are the game reacting to the corrected scanline.

## 6. Deployed

the public site, 2026-12-10 12:53 UTC: the web platform's pin `3c5d1ae4` (pins FF6 `7fda064`, fork `2d067c76`,
core fingerprint `44f475d8…`), the push pipeline with every automatic test green, the publish job then the
the push pipeline's deploy job (the web container healthy on the new site image). The served FF III `sim.wasm` (`c4fd6ac9…`)
is byte-identical to the pipeline's `build:client` artifact; the site answers 200.

## 7. Next

A tier-2 capture of the c9pk5 residual (885k on the ARM host, corpus shard on the other ARM host) is running; its ranking goes in
the next note. Known candidates from the c9pk1 capture that this change does not touch:
- the vector trampolines `$00:FF10/FF14` and `$00:1500/1504` (about 4 % of the c9pk1 residual, so a larger
  share now): interpreted until the host can enter a compiled vector;
- the NMI/IRQ handler tails that end in RTI (`$C0:0261`, `$C0:0298`) and `$C3:13C6`, a bare RTI reached
  by JMP;
- bank `$C5` (sound driver upload/handshake), `$EE:Axxx`, and the remaining `$C3` menu code.
