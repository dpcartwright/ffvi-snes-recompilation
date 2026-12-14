# 2026-12-11 — c9pk22: WRAM task dispatch, the title NMI, splash/title loops and battle menu tables compile

Program c9pk18 (`752b92ea…`) → c9pk22 (`b9d5a44c…`, 5,711 nodes, 5,117 `aot_eligible`), fork pin `8fcdee1d` →
`1edc5a44` (MR 52, MR 53; runtime only). 885k interpreted cycles 130,283 → **22,397** (0.0001 %).

## 1. The changes

Each step was taken from the corpus capture of the step before (the x86 measurement host shard, 27 saves, `rank.py`).

| step | change | evidence it was the lever |
|---|---|---|
| c9pk19 | `indirect_dispatch 755c` (10 targets) in `bank7e.cfg`: the title/intro task executor `$7E:7530` stores the task pointer from `$3200,X` in `$1B` and `$755C` is `JMP ($001B)`. Only the create-task routine `$74DC` writes that table (Y = task address); the disassembly's 35 `JSR $74DC` give 21 addresses, 10 of which start a committed `ram_routine` (the rest have no captured body and stay interpreted, value-matched). | `$7E:755C` 9.5 % of the c9pk18 capture |
| c9pk20 | `ram_routine 7e7233 M1X0`: the title/cinematic NMI `$7E:7233`–`7263` (ends in RTI). No dispatch reaches it (`$00:FF10` → `JML $001500` → `JML $7E:7233`), so the capture never snapshotted it; fork MR 52 notes a WRAM destination of the WRAM JML fold for `ram_routine` capture. `tools/ram_routines_from_capture.py` then kept the wrong width (the last ranked, M1X1, 2 hits, over M1X0, 10,169); fixed in `dbba1c2` with a test that fails on the old tool. | the handler and its trampoline about 45 % of the c9pk18 capture |
| c9pk21 | `indirect_dispatch 50fe` / `50af` (`ptrcall`): the splash and title screen main loops `$7E:50F7` and `$50A8` call `JSR ($5131,X)` / `JSR ($50DF,X)` every frame; without a dispatch the compiled loop handed back at the call and the interpreter ran the loop. Listed: the entries with a committed body. | about 40 % of the c9pk20 capture |
| c9pk22 | `indirect_dispatch 587c`, `58b8`, `c26d` in `bankc1.cfg`: MakeThrowListTbl, MakeToolsListTbl (battle menu item lists) and WeaponTypeTbl, three `JMP (abs,X)` sites the analyzer left as LLE indirect edges. Sites and tables from the US v1.1 build of the disassembly (`external/ff6/build/en`, `ROM_VERSION=1`, byte-identical to the ROM). | the list builders about 40 % of the c9pk21 capture |

**Trap, found on c9pk22:** `external/ff6/notes/ff3u.asm` is the US **v1.0** listing; in bank `$C1` it is 3 bytes
off v1.1 (`set_buf_item` is `$C1:57EE` there, `$C1:57EB` in the ROM). A first c9pk22 regen with sites taken
from it named instructions that do not exist and changed nothing (manifest identical). Take `$C0`–`$C3`
addresses from `build/en/rom/ff6-en.dbg` / `build/en/lst/*.lst`. The `$7E` work above is unaffected: its
targets were checked against captured snapshots at exactly those addresses.

## 2. Gates (c9pk22 against c9pk18)

| gate | result |
|---|---|
| 885k, the x86 measurement host (x86, runtime = MR 52) and the ARM host (arm64, runtime = 8fcdee1d) | 5,924 insns, 22,397 cycles of 40,302,065,620 (0.0001 %) on both; every segment's `of` equal to c9pk18 |
| corpus, the x86 measurement host / the ARM host / the other ARM host shards | `of` equal 27/27, 15/15, 15/15; mean share −90.6 / −91.7 / −94.5 % |
| overlap ff3_save01-s1 | 1,522 insns / 5,536 cycles on all three hosts |
| co-sim stride-100, New Game 6,370 (the other ARM host) | GATE PASS; transients cp 59 and cps 1167, 1835, 1837, 4053, 1846, 2731, 2745, 2758, as baseline |
| runtime `1edc5a44` (MR 53) vs `8fcdee1d`, c9pk21 program, the x86 measurement host corpus | `n 27 of-equal 27`, +0.00 % |
| runtime MR 52 vs `8fcdee1d`, c9pk19 and c9pk20 programs, the x86 measurement host corpus | `n 27 of-equal 27`, +0.00 % each |

Every intermediate step was also `of`-equal on the x86 measurement host (27/27): c9pk19 −9.5 %, c9pk20 −63.2 %, c9pk21
−45.8 %, c9pk22 −48.0 %, each against the step before; and on the other ARM host (15/15) with its co-sims passing for c9pk19,
c9pk20 and c9pk21.

## 3. What is left

The c9pk22 corpus capture (the x86 measurement host shard): 209,063 interpreted cycles over 27 saves × 20,000 frames, from
2,648,550 for c9pk17. Bank `$C2` 53 % (the battle engine's `_MagicFunc` `$C2:387E` and AI script code around
`$C2:1A30`, both behind dispatches that exist, so a width or entry question), `$C3:1370` 26 % (the menu's
wait-for-VBlank spin, `LDA $24 / BNE`, inside `sub_C31368`, which compiles at both entry widths: it runs
interpreted after an interrupt-driven yield), `$C0` 7 %, WRAM 6 %. Per frame that is about 0.4 guest cycles.
