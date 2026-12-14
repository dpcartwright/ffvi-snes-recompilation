# 2026-12-11 — c9pk28: the opening (Magitek march), the title-screen states and the title NMI compile

Program c9pk25 (`a27b5f0d…`) → c9pk27 (`06e68541…`) → **c9pk28 (`0c352275…`)**. Fork pin unchanged at `21fd2a24`
(cfg-only change: `port/recomp/bank7e.cfg`). 885k interpreted cycles 9,947 → 9,105 → **924** (240 instructions
of 40,302,065,620 guest cycles, 0.000002 %). Corpus (the x86 measurement host shard, 27 saves × 20,000 frames) 38,552 →
31,595 → **28,267**.

## 1. The changes (all in `bank7e.cfg`, the cutscene/title program FF III decompresses to `$7E:5000`)

| step | change | evidence it was the lever |
|---|---|---|
| c9pk27 | `indirect_dispatch 5879 4 ptrcall`: `OpeningLoop` `$7E:5872` calls `JSR ($58AD,X)` (OpeningStateTbl, exactly 4 entries). `ram_routine` bodies for OpeningState_02/03 (`$5A66`, `$5A70`) and CreateTownLightsThread `$5CBD`; the missing `$5CBD` body had left OpeningState_01 `$5A4C` `lle_only` (`unproven_callee_exit`). | the loop + states were 17.3 % of the c9pk25 corpus capture |
| c9pk28 | The title/cinematic NMI `$7E:7233` (opens `PHP / REP #$30`) also at M0X0, M0X1, M1X1 (it interrupts code at any width). | ~10 % of the c9pk27 corpus capture |
| c9pk28 | Eight bodies from a **tier-2 capture of the 885k playthrough itself**: TitleState_02 `$5297` (added to the `$50AF` ptrcall list), task `$56F9` (added to the `$755C` ptrtail list) and its `JMP ($56FD,X)` pair `$5701`/`$5736` (`indirect_dispatch 56fa 2 ptrtail`), `$55EB`'s branch targets `$5609`/`$55FD`, their callee `$7575`, and `$5620`. | 90 % of the c9pk27 **885k** residual (the corpus never reaches the title screen) |
| c9pk28 | `$7E:7897` (HDMA setup called by `$5297`). Without it, adding `$5297` to the `$50AF` list made the whole title loop `$50A8` and `$5000` `lle_only` — caught by comparing node dispositions before gating. | first c9pk28 regen: 2 nodes regressed |

Where the bytes came from: every body is a capture snapshot (never typed in). Bytes for blobs the tool could not
take were cut from snapshots that cover them (`$5CBD` from c9pk17's `$5AEB` snapshot, `$7897` from five c9p
snapshots that agree), and each was checked against every non-relocated byte of
`external/ff6/build/en/lst/cutscene.lst`. The live byte guard still decides at runtime.

**Tool trap:** `tools/ram_routines_from_capture.py` keeps one width per entry PC, so running it over a cfg that
holds several widths of one routine (now `$7233`) collapses them. Merge its output by hand.

**Method note:** the corpus residual is now dominated by the cost of resuming after a state load (about 500
cycles per save at `$C0:0020-0160`, one `C0:001B missing_entry` per save), which a real boot never pays. Rank
the **885k capture** (`SNESRECOMP_TIER2_CAPTURE=1 SNESRECOMP_COVERAGE_DIR=… playthrough-segments.sh …`) to find
what players actually run interpreted.

## 2. Gates (runtime = fork `21fd2a24`, staged as rec18 on the hosts)

| gate | c9pk27 | c9pk28 |
|---|---|---|
| corpus the x86 measurement host (27) | `of` equal 27/27; −18.4 % vs c9pk25 | `of` equal 27/27; −10.8 % vs c9pk27 |
| corpus the ARM host / the other ARM host (15 / 15) | `of` equal 15/15, 15/15 | `of` equal 15/15, 15/15 |
| 885k x86 (the x86 measurement host) | 9,105 cycles, every segment `of` equal | 924 cycles, every segment `of` equal |
| 885k arm64 (the ARM host) | 9,105, = x86 | 924, = x86 |
| co-sim stride-100 / New Game 6,370 (the other ARM host, candidate runtime held in place through both runs) | GATE PASS, transients as baseline | GATE PASS, transients as baseline (cp 59; cps 1167, 1835, 1837, 4053, 1846, 2731, 2745, 2758) |
| node dispositions vs previous program | 0 lost, 7 gained | 0 lost, 12 gained; every `$7E` node `aot_eligible` |

Segment `of` values (all programs since c9pk22): 4,956,975,213 / 9,964,319,009 / 15,107,907,748 /
20,270,632,411 / 25,218,033,468 / 30,343,301,280 / 35,326,933,566 / 40,302,065,620.

## 3. What is left (c9pk28 885k capture, 924 cycles)

`$C0` 62 % (`$C0:C651-C65C` and the field entry `$C0:004F/0053` — paced/resume work after the 8 segment state
loads), `$C3` 29 % (`$C3:0386-0394`, and `C3:01CA → $C3:1BE5` `missing_entry` once, with two
`missing_exact_variant` call gaps to `$C3:1C01/1C0A`), `$C2:00CA/00CB` (no resume variant), `$7E:5745`
(`$573D → $5744`, 2 hits). Each is under 4 % of a residual that is itself 2 × 10⁻⁸ of guest work; the 885k
starts its 8 segments from save states, so part of it is the same state-load artifact as the corpus.
