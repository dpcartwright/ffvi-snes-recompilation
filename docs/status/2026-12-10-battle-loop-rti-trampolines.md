# Battle loop, RTI and the interrupt handlers compile: playthrough 0.1375 % → 0.0004 %, corpus −97 %

Status: landed 2026-12-10. Program c9pk5 → c9pk17 (manifest `d7707a9b…` → `7fb70275…`). Fork pin
`2d067c76` → `8fcdee1d`: MR 48 (`a5d5b646`), MR 49 `ffvi/paced-rti` (`47b179bd`), MR 50 `ffvi/vector-trampolines`
(`763af4b3`), MR 51 `ffvi/interrupt-roots` (`8fcdee1d`), each merged after its gates.
Predecessor: `2026-12-10-main-loops-land-compiled.md` (c9pk5, 0.1375 %).

## 1. What was left after c9pk5

Two tier-2 captures over the 885k playthrough ranked it (`SNESRECOMP_TIER2_CAPTURE=1`, the costs of the final
checkpoint of each segment's capture added up):

- c9pk5: the battle main loop `$C2:0000` (entered by a jump, never returned from) and the menu loop's
  `BRA $01BD` back into the middle of `sub_C301BA` (no dispatch row there, only a resume label);
- c9pk10 (after the first four changes below, 0.0284 %): **76 % of the remainder was two interrupt
  trampolines**: NMI `$00:FF10` (`JML $001500`) → WRAM `$1500` (`JML $C1:0BA7` or the field handler)
  and IRQ `$00:FF14` → `$1504`, two interpreted JMLs on every interrupt, then
  `$C3:8183` (a menu handler reached through the `$C3:1203` task table, 3.4 % + its own table at
  `$C3:8184`).

## 2. The changes

1. **FF6 `tools/prove_exit_widths.py`: callees that call themselves, order, non-local exits.**
   - Recursion: a callee whose walk reaches its own (or an ancestor's) entry used to give up. It now
     assumes a width set for the recursive call and accepts it only if the walk reproduces it (fixed point;
     the candidates are the entry widths).
   - Order: proofs depended on the order the callees were visited. `settle()` repeats the pass, keeping only
     full results, until nothing changes.
   - Non-local exits: `PLA PLA` + `JMP`/`BRA` out of a subroutine (FF III's `CheckFinalBattle`) is a return
     to the caller's caller. It is accepted when every such exit drops the same frame as the callee's own
     returns.
   Plus `tools/add_dispatches.py` reads `JMP (Tbl-2,X)` tables (an index that starts at 2: `CheckBattleEnd`,
   `$C2:47F8`). Result: +275 proven `exit_mx_variant` facts in `bankc1/c2.cfg`; `prove_exit_widths.py --check` is at a fixed
   point ("0 variants on 23 callees … 5893 existing facts agree"). The battle main loop `$C2:0000` and seven
   other nodes compile (c9pk8). Tests: `tools/tests/test_prove_exit_widths.py` (9).
2. **Fork MR 49 `ffvi/paced-rti` — RTI is region-paced.** RTI was in `region_pacing._SPECIAL`, so every
   compiled handler's RTI fell back to the interpreter ("unmodeled region-paced instruction"). It is now
   paced as 1 fetch + 2 internal + 4 pulls (7 cycles), and codegen pulls the PC low byte then high byte in
   bus order. 10 more RTIs compile (66 → 56 fallbacks). Tests: `test_region_pacing` 20 passed, negative
   control fails.
3. **Fork MR 48 `ffvi/landing-resume-labels` (merged `a5d5b646`).** A landing onto a PC with no dispatch row
   but a resume label (FF III's menu loop, `BRA $01BD` inside `sub_C301BA`) runs the body from that label,
   frameless.
4. **Fork MR 50 `ffvi/vector-trampolines`.** A host interrupt run now lands on its vector target when it is
   compiled (`I_NMI`, `I_IRQ`): `SNESRECOMP_VECTOR_LANDING=0` turns it off. And where a landing could be
   taken, a JML stored in WRAM whose destination has a compiled entry runs as the generated code for a JML
   does: the same instruction boundary, open bus and per-byte region clocks, reading the operand from WRAM.
   `SNESRECOMP_WRAM_JML_FOLD=0` turns it off. The game rewrites `$1501-$1503` to switch handlers, so no
   build-time analysis can compile that hop. Tests: 4 cases in `bridge_landing_test`; each lever at 0 fails
   its cases.
5. **FF6 `tools/dispatch_from_capture.py` (`b198d20`).** It now adds a committed site's fallbacks to
   pointers outside its list (`$C3:1203` += `$C38183`, `$C308D1`, `$C335D4`, `$C3361F`;
   `$C3:0B13` += 3). It also no longer drops every cfg section after its block (it would have deleted
   505/1,501/1,639 lines of facts from bankc0/c1/c2).

6. **FF6 `port/recomp/bankc5.cfg`: the sound-driver command dispatch.** `JMP ($06FE,X)` at `$C5:0160`
   has two targets (`$C5:0171`, `$C5:0180`) read from the ROM table. With it `sub_C50004` compiles and the
   `$C5` upload loops that were 55 % of c9pk12's remainder run compiled (c9pk13, 0.0018 %).
7. **FF6 `bankc1/c2/c3/ee.cfg`: 20 dispatch tables from the disassembly authority.** Nodes with an
   unresolved indirect edge: 42 → 15 (c9pk14).
8. **Fork MR 51 `ffvi/interrupt-roots`, FF6 `symbols.toml`: interrupt handlers are rooted at every width.**
   The c9pk14 capture (885k, the x86 host) put 74.7 % of the remainder in the battle NMI handler
   `$C1:0BA7…0DFF`, each instruction interpreted exactly 897 times, together with the `$001500` JML. These
   are the battle NMIs that arrive while the interrupted code is in M0X0 (16-bit A). The handler was compiled
   only at its `symbols.toml` width, M1X0, and an NMI keeps the interrupted M/X. A diagnostic bridge
   (`fx/interp_bridge.c.rec10dg`, `SNESRECOMP_VEC_DIAG=1`, 885k) printed no trampoline execution outside a
   landing context, which rules out the landing itself. A `[[func]]` with `interrupt = true` now roots all
   four widths, as the hardware vectors already are. It is set on the three trampoline-reached handlers
   (`$C1:0BA7`, `$C0:0182`, `$C0:0262`); all 12 variants are `aot_eligible` (c9pk15, 4,768 eligible of 5,347
   nodes). Test: `test_interrupt_symbol_roots_every_width`, which fails without the change.

9. **FF6 `symbols.toml`: every handler the game installs in the trampolines.** A capture of the x86 host
   corpus shard (27 story saves, c9pk15) put **87.5 %** of the corpus's interpreted cycles in bank `$EE`, the
   routine from `$EE:A509` (2,756 entries, its loop `$EE:A728…A94C` about 70,000 laps). In the disassembly
   that is `world/interrupt.asm`: `VehicleNMI`, and `WorldNMI` after it. Searching the disassembly for stores
   to `$1501`/`$1505` gives every handler the game installs: field (`$C0:0182`/`0262`), battle
   (`$C1:0BA7`), menu (`$C3:1387`/`13C7`), world map (`$EE:A509`, `A6B7`, `A6CF`, `A707`, `A728`, `A93A`,
   `A94D`, `AA35`, `AB4D`) and the ending (`$E5:FCDF`/`FE15`). All are now `interrupt = true` roots, and all
   52 variants of the new ones compile. `CutsceneNMI`/`IRQ` run from WRAM; BattleIRQ is the RTI that ends
   BattleNMI. The `bankee.cfg` "no-node band" of 2026-12-06 (17 `func ee_band_*` cut points at interpreter
   run heads, `eea502…eea94c`) was these handlers seen from outside and is removed (c9pk16).
10. **FF6 `bankc0/c1/c2/c3.cfg`: committed dispatch sites completed from the authority.** In the c9pk16 corpus
    capture, 44 % of the remainder was `$C1:67FD…6811` (battle menu, character slot 4). The committed
    `indirect_dispatch 67c9` (from an old capture) listed 2 of the table's 4 targets and `6811` 4 of 7. 25
    committed sites missed targets that the disassembly authority lists (301 targets; `$C0:9B59`, the event
    command table, alone 111). They are added; the directive is value-matched, so a target never taken
    costs nothing (c9pk17: 5,100 eligible of 5,697 nodes, c9pk16 4,819 of 5,398).

## 3. Gates

Variants (all with the loop `cpu_state` files of `2d067c76`; bridge files `fx/interp_bridge.c.rec*`):

| variant | generated tree | bridge | 885k interpreted | notes |
|---|---|---|---|---|
| c9pk5 | c9pk3 | rec8 `d5324cdb` (= `2d067c76`) | 0.1375 % | landed, live |
| c9pk6 | c9pk3 | rec9 `ff3fdeb2` (= `a5d5b646`, MR 48) | 0.0906 % | MR 48 gate |
| c9pk8 | c9pk8 (prover facts) | rec8 | 0.0943 % | |
| c9pk9 | c9pk9 (c9pk8 + MR 49 codegen, `.c` `0cb06d1b`) | rec8 | 0.0753 % | MR 49 gate |
| c9pk10 | c9pk9 | rec9 | 0.0284 % | = main after MR 49 |
| c9pk11 | c9pk9 | rec10 `538da390` (MR 50) | 0.0068 % | MR 50 gate |
| c9pk12 | c9pk12 (+ `$C3` dispatch targets, `.c` `9cfb287e`) | rec10 | 0.0047 % | |
| c9pk13 | c9pk13 (+ `$C5:0160` sound-driver dispatch, `.c` `acca1e19`) | rec10 | 0.0018 % | |
| c9pk14 | c9pk14 (+ 20 dispatch tables from the authority, `.c` `0819ca07`) | rec10 | 0.0016 % | |
| c9pk15 | c9pk15 (+ MR 51, three handlers rooted at every width, `.c` `65d7c273`) | rec10 | 0.0004 % | MR 51 gate |
| c9pk16 | c9pk16 (+ 12 more trampoline handlers, `.c` `ef993d08`) | rec10 | 0.0004 % | corpus −88.7 % |
| c9pk17 | c9pk17 (+ 301 authority dispatch targets, `.c` `969a8d5b`, manifest `7fb70275`) | rec10 | 0.0004 % | **landing candidate** |

Gates (ADR 0033). The 885k run is 8 segments of the 885,173-frame playthrough; the corpus is 55 story saves
in three shards, 20,000 frames each, compared entry by entry with the previous variant on the same host
(`cmp.sh`); "overlap" is ff3_save01-s1, run on every host.

| variant | 885k x86 = arm64 | corpus the x86 host (27) | the ARM host (15) | the other ARM host (15) | overlap identical | co-sims (the other ARM host) |
|---|---|---|---|---|---|---|
| c9pk10 (MR 49) | yes | 27/27 `of` = c9pk6 | 15/15 = c9pk6 | 15/15 = c9pk5 | yes | stride-100 PASS (cp 59), NG PASS (8 baseline) |
| c9pk11 (MR 50) | yes | 27/27 = c9pk10, −7.8 % | 15/15, −8.2 % | 15/15, −9.2 % | yes | covered by c9pk15 |
| c9pk13 | yes | 27/27 = c9pk12, −25.0 % | 15/15 = c9pk11, −27.1 % | — | yes | — |
| c9pk14 | — | 27/27 = c9pk13, −0.6 % | 15/15, −0.5 % | — | yes | — |
| c9pk15 (MR 51) | yes | 27/27 = c9pk14, −11.3 % | 15/15, −18.5 % | 15/15 = c9pk11, −30.1 % | yes | stride-100 PASS (cp 59), NG PASS (8 baseline) |
| c9pk16 | — | 27/27 = c9pk15, −88.7 % | 15/15, −81.7 % | 15/15, −90.6 % | yes | stride-100 PASS (cp 59), NG PASS (8 baseline) |
| c9pk17 | **yes** | 26/27 = c9pk16 (KefkasTower +752, §4), −44.4 % | 15/15, −61.1 % | 15/15 = c9pk16, −33.5 % | yes | stride-100 PASS (cp 59), NG PASS (8 baseline) |

The two co-sims are the other ARM host's `tools/cosim.sh --ref lle`: stride-100 over 60 checkpoints, and New Game for
6,370 frames. Their transients are the baseline's (stride-100 cp 59; New Game cps 1167, 1835, 1837, 4053,
1846, 2731, 2745, 2758) and nothing new. The co-sim tree builds against the swapped bridge, so c9pk15's
co-sims also gate MR 50.

## 4. Why some corpus `of` values move: APU sync points

Against c9pk5, four corpus entries end on a different `of`. Three are in the x86 host shard (ff3_save03-s2
−14, ff6save20Perfect_PheonixCave-s1 +284, ff6save28Perfect_KefkasTower-s1 −752) and one in the ARM host's
(ff3_save08-s1 −23). They appeared with MR 48 (c9pk6) and nothing since has changed them: c9pk10, c9pk11
and c9pk12 have c9pk6's `of` on every entry.

Cause: the interpreter brings the SPC up to date (`bridge_apu_flush`) at every exit from an interpreter
run, and the lazy SPC catch-up stops on whole SPC instructions. When a stretch of code changes tier,
the runs start and stop at different PCs, so the SPC stops at different instruction boundaries. A CPU read
of an APU port can then see a value change one SPC cycle earlier or later, and the game's handshake loop
takes one more or one fewer lap. CPU clocks, WRAM, VRAM and every register up to that read are identical;
`SNESRECOMP_PORT_LOG=1` (`[pl]`) and the flush-log bridges `fx/interp_bridge.c.rec{8,9}fl`
(`SNESRECOMP_FLUSH_LOG=<frame>`) show the read and the flush that moved.

Proof: with `SNESRECOMP_LLE_APU_FLUSH_THRESH=0` both tiers sync the SPC at every instruction boundary,
which takes the sync points out of the comparison. `fx/proof-9.sh` (the x86 host), c9pk5 against c9pk12,
the four entries, 20,000 frames each:

| entry | `of` c9pk5 | `of` c9pk12 |
|---|---|---|
| ff3_save03-s2 | 916,986,906 | 916,986,906 |
| ff6save20Perfect_PheonixCave-s1 | 948,826,928 | 948,826,928 |
| ff6save28Perfect_KefkasTower-s1 | 943,473,647 | 943,473,647 |
| ff3_save08-s1 | 944,003,013 | 944,003,013 |

Equal on all four, while interpreted cycles drop 16.9 % on these entries under the same setting. The
earlier `fx/proof-8.sh` showed the same for c9pk5 against c9pk6 on the first three.

c9pk17 moves one entry again: KefkasTower +752 against c9pk16 (943,473,082 → 943,473,834), which is
c9pk5's own `of` (943,473,834); against c9pk5, c9pk17 differs only on ff3_save03-s2 and PheonixCave. `fx/proof-10.sh` reruns it with `SNESRECOMP_LLE_APU_FLUSH_THRESH=0`: c9pk16 and c9pk17
both end on **943,473,647**, the value c9pk5 and c9pk12 gave in proof9 (interpreted cycles 298,766 →
99,763).

## 5. The landed program

c9pk17: manifest `7fb70275…` (5,697 nodes, 5,100 `aot_eligible`; c9pk5: 5,080 and 4,522), generated by fork
`8fcdee1d` from `port/recomp` at this commit. The 175 files under the fork's `recompiler/` and `tools/` at
`8fcdee1d` are byte-identical to the ARM host tree (`external-irt`) that generated the gated variant, and the
local `port/src/gen` is that variant's tree (`port/gen.lock`).

| | c9pk5 | c9pk17 |
|---|---|---|
| 885k interpreted | 55,416,865 cycles, 0.1375 % | 162,617 cycles, **0.0004 %** |
| corpus mean share, the x86 host shard | 0.360 % | 0.011 % (−97.0 %) |

## 6. c9pk18: WRAM jump tables (landed)

The c9pk17 corpus capture (the x86 host shard, 2,648,550 interpreted cycles over 27 saves): 84 % is WRAM code
(`$7E`). Most of it is `TAX; JMP (abs,X)` at the head of `ram_routine` snapshots, a table that lies inside
the snapshot: `$7E:553A`, `55A1`, `55C9`, `5A93`, `5F7F`, `5FC1`, `735B`, `76DC`, the exact list of WRAM
sites the capture handed back. c9pk18 adds `indirect_dispatch` for the eight in `port/recomp/bank7e.cfg`
(targets read from the snapshot, from the operand up to the first target) and the six routines
`tools/ram_routines_from_capture.py` finds in that capture. Manifest `752b92ea…` (5,703 nodes, 5,106
`aot_eligible`), same fork pin `8fcdee1d`.

| gate | result |
|---|---|
| 885k, the x86 host (x86) and the ARM host (arm64) | 33,455 insns, 130,283 cycles of 40,302,065,620 (0.0003 %) on both; c9pk17 162,617; every segment `of` equal |
| corpus, the x86 host / the ARM host / the other ARM host shards vs c9pk17 | `of` equal 27/27, 15/15, 15/15; mean share −15.6 / −14.3 / −14.6 % |
| overlap ff3_save01-s1 | 18,306 insns / 70,853 cycles on all three hosts |
| co-sim stride-100, New Game 6,370 (the other ARM host) | GATE PASS; transients cp 59 and cps 1167, 1835, 1837, 4053, 1846, 2731, 2745, 2758, as baseline |

## 7. Next

The c9pk18 capture (2,236,674 cycles): the title/cinematic NMI `$7E:7233`–`7263` and its `$00:1500`
trampoline are about 45 % of it, `$7E:755C` (`JMP ($001B)`, the title task executor) 9.5 %, bank `$C1`
8.9 %. c9pk19 dispatches `755C` (its targets come from the 35 `JSR $74DC` create-task calls in the
disassembly); fork MR 52 snapshots a WRAM interrupt handler reached through a JML trampoline, which makes
`$7233` a `ram_routine` in c9pk20. Both are in the gates.

## 8. Deploying c9pk18: the snapshot carries the compiled-resume state

the web platform's `test:snapshot-parity` (native authority drives to tick 64 and snapshots; the wasm core loads
the snapshot and plays 60 more frames) failed on c9pk18 at tick 65 (job 18867496769); it had passed on c9pk5.
Reproduced on the ARM host from the pipeline's own artifacts: a wasm core booted cold matches the authority on all 125
ticks, so the two builds are the same machine and only the load diverges. With `SNESRECOMP_AOT_RESUME_LOG=1` the
authority shows a `push`/`take` of a compiled frame at `$C5:01B5` (the sound driver's wait, compiled since c9pk17)
on every frame: suspended at the deadline, resumed compiled through its `AotResumeRec` on the next frame. The
rollback load cleared those records, so the loaded core ran that frame interpreted, and the two tiers do not
always settle the APU at the same instruction (the same effect as §4). Fork MR 53 (`1edc5a44`) carries the
records and frame notes in the bridge's rollback state, inside its existing 1,024 bytes; blobs from before
load as before. Gates: the same `TITLE=ff3` gate passed on a branch pipeline (3183684324), and the corpus with
that runtime is `of`-equal to the merge base (27 saves, of-equal 27, +0.00 %).

The FF III native build also outgrew the CI's 1 h job limit with c9pk17's program (3,677 s on the ARM host, killed at
3,600 s twice); `build:native` now has `timeout: 2h` (the web platform `1e96e80f2`).
